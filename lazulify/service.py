"""The core of Lazulify: one catalogue, one optional account, one player, and their caches."""

from __future__ import annotations

import asyncio
import contextvars
import logging
import os
import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing, asynccontextmanager
from typing import Any

import aiohttp
from spotapi import Account, AsyncClient, Catalogue, LyricsClient, to_dict
from spotapi.library import Library, LikedTracks
from spotapi.operations import Operations
from spotapi.types import LoginExpired, SpotAPIError

from . import __version__, covers, lyrics, shape
from .cache import TimedCache
from .config import Settings, data_dir
from .diskcache import DiskCache, dumps, scope_for
from .players import DemoPlayer, LivePlayer, PlayerError
from .sources import LocalLibrary, Source, resolve_source

Json = dict[str, Any]
log = logging.getLogger("lazulify")

LANGUAGE = "pt-BR"
CHARTS: tuple[tuple[str, str], ...] = (
    ("Top 50 Brasil", "37i9dQZEVXbMXbN3EUUhlg"),
    ("Top 50 Global", "37i9dQZEVXbMDoHDwVN2tF"),
    ("Viral 50 Brasil", "37i9dQZEVXbMOkSwG072hV"),
    ("Today's Top Hits", "37i9dQZF1DXcBWIGoYBM5M"),
    ("Top Songs Global", "37i9dQZEVXbNG2KDcFcKOF"),
)
PAGE = 100
RENEW_DELAY = 0.05


class NotFound(Exception):
    """Spotify answered, and the answer is not the item that was asked for."""


class NotSignedIn(Exception):
    """The request needs the user's own Spotify session."""


_DEPTH: contextvars.ContextVar[int] = contextvars.ContextVar("lazulify_borrow_depth", default=0)
#: The path the interface asked for, so it can be told when that answer was built on an old copy.
ASKED: contextvars.ContextVar[str | None] = contextvars.ContextVar("lazulify_asked_path", default=None)
#: Inside a read that goes to Spotify, everything it needs is read fresh too, never from an old copy.
_FRESH: contextvars.ContextVar[bool] = contextvars.ContextVar("lazulify_fresh", default=False)


class Gate:
    """Let many requests borrow the session while a sign-in or sign-out waits for them.

    Borrowing is re-entrant within one task, so a request that fans out into further
    cached reads never waits on a swap that is itself waiting for that request.
    """

    def __init__(self) -> None:
        self._borrowed = 0
        self._idle = asyncio.Event()
        self._idle.set()
        self._open = asyncio.Event()
        self._open.set()
        self._swap = asyncio.Lock()

    @asynccontextmanager
    async def borrow(self) -> AsyncIterator[None]:
        depth = _DEPTH.get()
        if depth:
            token = _DEPTH.set(depth + 1)
            try:
                yield
            finally:
                _DEPTH.reset(token)
            return
        await self._open.wait()
        self._borrowed += 1
        self._idle.clear()
        token = _DEPTH.set(1)
        try:
            yield
        finally:
            _DEPTH.reset(token)
            self._borrowed -= 1
            if self._borrowed == 0:
                self._idle.set()

    @asynccontextmanager
    async def exclusive(self) -> AsyncIterator[None]:
        async with self._swap:
            self._open.clear()
            try:
                await self._idle.wait()
                yield
            finally:
                self._open.set()


class TrackIndex:
    """Remember every track that passed through, so queue rows never wait on the network."""

    def __init__(self, size: int = 8000) -> None:
        self._size = size
        self._items: OrderedDict[str, Json] = OrderedDict()

    def get(self, uri: str) -> Json | None:
        found = self._items.get(uri)
        if found is not None:
            self._items.move_to_end(uri)
        return found

    def put(self, record: Json | None) -> None:
        if not record or record.get("type") != "track" or not record.get("name"):
            return
        uri = record["uri"]
        known = self._items.get(uri)
        # Keep the richer record: album rows carry covers, artist top tracks do not.
        if known is not None and known.get("image") and not record.get("image"):
            return
        clean = {key: value for key, value in record.items() if key not in {"uid", "provider", "added_at"}}
        self._items[uri] = clean
        self._items.move_to_end(uri)
        while len(self._items) > self._size:
            self._items.popitem(last=False)

    def put_many(self, records: list[Json]) -> None:
        for record in records:
            self.put(record)


class Core:
    """Own the Spotify sessions and answer every question the interface asks."""

    def __init__(self, *, demo: bool = False) -> None:
        self.demo = demo
        self.settings = Settings()
        self.gate = Gate()
        self.catalogue = Catalogue(language=LANGUAGE)
        self._catalogue_open = False
        self._catalogue_lock = asyncio.Lock()
        self.client: AsyncClient | None = None
        self.account: Account | None = None
        self.user: Json | None = None
        self.player: LivePlayer | DemoPlayer | None = None
        self.cache: TimedCache[Any] = TimedCache(size=600, ttl=600)
        self.disk = DiskCache(data_dir() / "cache")
        self._old: dict[tuple[Any, ...], set[str]] = {}
        self.tracks = TrackIndex()
        self.lyrics_store = lyrics.LyricsStore(data_dir() / "lyrics")
        self._lyrics_missing: set[str] = set()
        self.http: aiohttp.ClientSession | None = None
        self._epoch = 0
        self._subscribers: set[Callable[[Json], None]] = set()
        self._push_handle: asyncio.TimerHandle | None = None
        self._resolving: set[str] = set()
        self._tasks: set[asyncio.Task[Any]] = set()
        self._closed = False
        self.desktop: Json = {"available": False}
        self.local = LocalLibrary(self.settings, on_change=self._local_changed)

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        self.http = aiohttp.ClientSession()
        self.local.warm()
        if self.demo:
            self.player = DemoPlayer(
                on_change=self._push_player,
                on_liked=self._liked_changed,
                on_track=self._track_started,
                load_context=self._context_tracks,
                load_track=self._track_record,
            )
            self.player.start()
            return
        cookie = os.environ.get("SPOTIFY_COOKIE")
        if cookie:
            try:
                await self.authenticate(cookie)
            except Exception as error:
                log.warning("SPOTIFY_COOKIE was not accepted (%s)", type(error).__name__)

    async def close(self) -> None:
        self._closed = True
        if self._push_handle is not None:
            self._push_handle.cancel()
        for task in list(self._tasks):
            task.cancel()
        self.cache.cancel_pending()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self.local.close()
        async with self.gate.exclusive():
            await self._drop_session()
        if self.http is not None:
            await self.http.close()

    def _spawn(self, coroutine: Any, name: str) -> None:
        task = asyncio.create_task(coroutine, name=name, context=contextvars.Context())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # -------------------------------------------------------------- session
    def session_info(self) -> Json:
        return {
            "signed_in": self.client is not None,
            "demo": self.demo,
            "user": self.user,
            "version": __version__,
            "desktop": {key: value for key, value in self.desktop.items() if not callable(value)},
            "audio_engine": bool(self.settings.get("audio_engine")),
        }

    def session_changed(self) -> None:
        """Tell every open interface that the session or the desktop shell changed."""
        self._emit({"type": "session", "data": self.session_info()})

    def announce(self, text: str, tone: str = "info") -> None:
        """Show a short notice in every open interface."""
        self._emit({"type": "notice", "data": {"text": text, "tone": tone}})

    async def authenticate(self, cookie: str) -> Json:
        """Validate a session before swapping it in. The cookie is never echoed back."""
        if self.demo:
            raise ValueError("O modo demonstração não usa conta.")
        value = cookie.strip().strip('"')
        if not value:
            raise ValueError("Cole o valor do cookie sp_dc.")
        if not value.startswith("sp_dc="):
            if any(char in value for char in " ;="):
                raise ValueError("Cole somente o valor do cookie sp_dc.")
            value = "sp_dc=" + value
        client = await AsyncClient.from_cookies(value, language=LANGUAGE)
        try:
            account = Account(client)
            profile = await account.get_profile()
        except BaseException:
            await client.close()
            raise
        async with self.gate.exclusive():
            if self._closed:
                await client.close()
                raise RuntimeError("Lazulify is closing")
            await self._drop_session()
            self.client = client
            self.account = account
            self.catalogue = Catalogue(client)
            self._catalogue_open = False
            self.user = {
                "username": profile.username,
                "name": profile.username,
                "image": None,
                "country": profile.country,
                "premium": None,
                "plan": None,
            }
            self.player = LivePlayer(
                client,
                settings=self.settings,
                on_change=self._push_player,
                on_liked=self._liked_changed,
                on_track=self._track_started,
            )
            self.player.start()
        self._emit({"type": "session", "data": self.session_info()})
        self._spawn(self._load_user_details(profile.username), "lazulify-user")
        return self.session_info()

    async def _load_user_details(self, username: str) -> None:
        """Fill in the display name, avatar and plan without delaying sign-in."""
        account = self.account
        if account is None:
            return
        async with self.gate.borrow():
            try:
                public = to_dict(await account.profiles.get(username, playlist_limit=1))
                name = shape.dig(public, "name") or shape.dig(public, "display_name")
                image = shape.dig(public, "image_url") or shape.images(public)[0]
                if self.user is not None and account is self.account:
                    if isinstance(name, str) and name:
                        self.user["name"] = name
                    if isinstance(image, str):
                        self.user["image"] = image
            except Exception as error:
                log.debug("public profile unavailable (%s)", type(error).__name__)
            try:
                plan = await account.get_plan()
                if self.user is not None and account is self.account:
                    self.user["premium"] = plan.is_premium
                    self.user["plan"] = plan.name
            except Exception as error:
                log.debug("plan unavailable (%s)", type(error).__name__)
        self._emit({"type": "session", "data": self.session_info()})

    async def logout(self) -> None:
        async with self.gate.exclusive():
            await self._drop_session()
            self.catalogue = Catalogue(language=LANGUAGE)
            self._catalogue_open = False
            # Signing out leaves nothing of the catalogue behind, for any account.
            await asyncio.to_thread(self.disk.clear)
        self._emit({"type": "session", "data": self.session_info()})
        self._push_player()

    async def _drop_session(self) -> None:
        """Release the player first, then the catalogue, then the borrowed client."""
        self._epoch += 1
        self.cache.clear()
        self._old.clear()
        player = self.player if not self.demo else None
        if player is not None:
            self.player = None
        self.account = None
        self.user = None
        try:
            if player is not None:
                await player.close()
        finally:
            try:
                await self.catalogue.close()
            except Exception:
                pass
            finally:
                self._catalogue_open = False
                client, self.client = self.client, None
                if client is not None:
                    await client.close()

    def _require_account(self) -> Account:
        if self.account is None:
            raise NotSignedIn()
        return self.account

    # ------------------------------------------------------------- pushing
    def subscribe(self, callback: Callable[[Json], None]) -> None:
        self._subscribers.add(callback)

    def unsubscribe(self, callback: Callable[[Json], None]) -> None:
        self._subscribers.discard(callback)

    def _emit(self, message: Json) -> None:
        for callback in list(self._subscribers):
            try:
                callback(message)
            except Exception:
                self._subscribers.discard(callback)

    def _push_player(self) -> None:
        """Coalesce bursts of Connect events into one message per frame or so."""
        if self._closed or self._push_handle is not None:
            return
        self._push_handle = asyncio.get_running_loop().call_later(
            0.03, self._push_now, context=contextvars.Context()
        )

    def _push_now(self) -> None:
        self._push_handle = None
        self._emit({"type": "player", "data": self.player_snapshot()})
        player = self.player
        if player is None:
            return
        missing = [uri for uri in player.missing_metadata(self.tracks.get) if uri not in self._resolving]
        if missing:
            self._resolving.update(missing)
            self._spawn(self._resolve_tracks(missing), "lazulify-resolve")

    async def _resolve_tracks(self, uris: list[str]) -> None:
        try:
            await asyncio.gather(*(self._track_record(uri) for uri in uris), return_exceptions=True)
        finally:
            self._resolving.difference_update(uris)
        self._push_player()

    def _liked_changed(self, uri: str, saved: bool) -> None:
        self._emit({"type": "liked", "data": {"uri": uri, "saved": saved}})
        self.cache.drop(("liked", self._epoch, 0))

    def _track_started(self, uri: str) -> None:
        """Warm the lyrics for the track that just began, so the panel opens instantly."""
        self._spawn(self._warm(uri), "lazulify-warm")

    async def _warm(self, uri: str) -> None:
        try:
            await self.lyrics(shape.uri_id(uri))
        except Exception:
            pass

    # ------------------------------------------------------------ catalogue
    async def _cat(self) -> Catalogue:
        if not self._catalogue_open:
            async with self._catalogue_lock:
                if not self._catalogue_open:
                    await self.catalogue.__aenter__()
                    self._catalogue_open = True
        return self.catalogue

    def _scope(self) -> str:
        return scope_for((self.user or {}).get("username"))

    async def _cached(
        self,
        key: tuple[Any, ...],
        loader: Callable[[], Any],
        ttl: float | None = None,
        *,
        disk: bool = False,
        seen: Callable[[Any], None] | None = None,
    ) -> Any:
        """Answer from memory, else from disk while Spotify is asked again, else from Spotify.

        ``disk`` keeps the answer for the next time the app opens. An old copy from disk is
        handed over at once and renewed behind the scenes; when the new one differs, every
        path that was answered with the old one gets a ``stale`` message. ``seen`` is shown
        each answer read from disk, so its tracks are known again.
        """
        epoch = self._epoch
        full = (key[0], epoch, *key[1:])

        async def guarded() -> Any:
            token = _FRESH.set(True)
            try:
                async with self.gate.borrow():
                    try:
                        return await loader()
                    except LoginExpired:
                        self._spawn(self._expired(), "lazulify-expired")
                        raise
            finally:
                _FRESH.reset(token)

        if not disk:
            return await self.cache.fetch(full, guarded, ttl=ttl)

        scope = self._scope()
        generation = self.disk.generation

        async def kept() -> Any:
            value = await guarded()
            if self._epoch == epoch:
                self._keep(scope, key, value, generation)
            return value

        if _FRESH.get():
            if full in self._old:  # what memory holds is the old copy: read past it
                value = await kept()
                if self._epoch == epoch:
                    self.cache.put(full, value, ttl=ttl)
                return value
            return await self.cache.fetch(full, kept, ttl=ttl)

        asked = ASKED.get()
        cached = self.cache.get(full)
        if cached is None and full not in self._old:
            stored = self.disk.load(scope, key)
            if stored is not None:
                saved_at, cached = stored
                if cached is None:
                    return await self.cache.fetch(full, kept, ttl=ttl)
                if seen is not None:
                    try:
                        seen(cached)
                    except (KeyError, TypeError, AttributeError):
                        pass
                life = self.cache.ttl if ttl is None else ttl
                age = time.time() - saved_at
                if 0 <= age < life:
                    self.cache.put(full, cached, ttl=life - age)
                    return cached
                # Old, but good enough to show now. Memory keeps it until the new one arrives.
                self.cache.put(full, cached, ttl=ttl)
                self._old[full] = set()
                self._spawn(self._renew(full, epoch, kept, ttl, cached), "lazulify-renew")
        if cached is None:
            return await self.cache.fetch(full, kept, ttl=ttl)
        if asked and full in self._old:
            self._old[full].add(asked)
        return cached

    async def _renew(self, full: tuple[Any, ...], epoch: int, load: Callable[[], Any], ttl: float | None, old: Any) -> None:
        """Read again what was answered from an old copy, and say so when it changed."""
        try:
            # The answer that is going out now comes first; the renewal can wait a moment.
            await asyncio.sleep(RENEW_DELAY)
            value = await load()
        except Exception as error:
            log.debug("renewing %s failed (%s); the old copy stays", full[0], type(error).__name__)
            if self._epoch == epoch:
                self._old.pop(full, None)
            return
        if self._epoch != epoch:
            return
        paths = self._old.pop(full, set())
        self.cache.put(full, value, ttl=ttl)
        try:
            same = dumps(value) == dumps(old)
        except (TypeError, ValueError):
            same = False
        if not same:
            self._stale(paths)

    def _stale(self, paths: Any) -> None:
        """Tell the interface that what it got for these paths has a newer answer now."""
        for path in sorted(paths):
            self._emit({"type": "stale", "path": path, "data": {"path": path}})

    def _keep(self, scope: str, key: tuple[Any, ...], value: Any, generation: int | None = None) -> None:
        if value is None or self._closed:
            return
        # Turned into bytes here, where nothing else can be changing the answer; written elsewhere.
        data = self.disk.encode(key, value)
        if data is not None:
            mark = self.disk.generation if generation is None else generation
            self._spawn(asyncio.to_thread(self.disk.write, scope, key, data, generation=mark), "lazulify-keep")

    async def _expired(self) -> None:
        await self.logout()
        self._emit({"type": "session_expired", "data": {}})

    async def search(self, query: str) -> Json:
        query = query.strip()
        if not query:
            return {"query": "", "tracks": [], "artists": [], "albums": [], "playlists": []}

        async def load() -> Json:
            cat = await self._cat()
            found = await cat.search(query, types=("track", "artist", "album", "playlist"), limit=20)
            result = shape.search(to_dict(found))
            self.tracks.put_many(result["tracks"])
            return result

        return await self._cached(
            ("search", query.lower()), load, ttl=180, disk=True, seen=lambda found: self.tracks.put_many(found["tracks"])
        )

    async def album(self, ident: str) -> Json:
        uri = f"spotify:album:{ident}"

        async def load() -> Json:
            cat = await self._cat()
            detail = to_dict(await cat.get_album(uri))
            result = shape.album(detail)
            if result["total"] > len(result["tracks"]):
                rows: list[Json] = []
                async with aclosing(cat.get_album_tracks(uri)) as pages:
                    async for page in pages:
                        rows.extend(
                            shape.compact(shape.track(item, album=detail) for item in to_dict(list(page)))
                        )
                if len(rows) > len(result["tracks"]):
                    for row in rows:
                        row["album"] = {"name": result["name"], "uri": result["uri"]}
                    result["tracks"] = rows
                    result["duration_ms"] = sum(row["duration_ms"] for row in rows)
            self.tracks.put_many(result["tracks"])
            return result

        return await self._cached(
            ("album", ident), load, disk=True, seen=lambda found: self.tracks.put_many(found["tracks"])
        )

    async def artist(self, ident: str) -> Json:
        uri = f"spotify:artist:{ident}"

        async def load() -> Json:
            # The overview is read as Spotify sends it. SpotAPI's typed reading gives up on the
            # whole artist when a single field comes in a form it does not know.
            cat = await self._cat()
            variables = {"uri": uri, "locale": "", "preReleaseV2": False, "includeMusicVideoPreviews": False}
            raw = await cat.queries.query(Operations.QUERY_ARTIST_OVERVIEW.value, variables)
            result = shape.artist_overview(raw, uri)
            if result is None:
                raise NotFound(uri)
            # The overview already has each row's cover and artists. Only the album's name and
            # the large cover are missing: the page goes out now and they follow in a moment.
            missing = self._fill(result["top_tracks"])
            # Known from now on, so playing the artist right away does not look each one up.
            self.tracks.put_many(result["top_tracks"])
            if missing:
                self._spawn(
                    self._enrich_later(("artist", ident), result, missing, self._epoch, self._scope()),
                    "lazulify-enrich",
                )
            return result

        return await self._cached(
            ("artist", ident), load, disk=True, seen=lambda found: self.tracks.put_many(found["top_tracks"])
        )

    async def save_cover(self, url: object, name: object) -> Json:
        """Write a cover into the Downloads folder, under the name of what it belongs to."""
        data, kind = await self._cover(url)
        try:
            path = await asyncio.to_thread(covers.write, data, name, kind)
        except OSError as error:
            raise covers.CoverError("Não deu para gravar a capa na pasta de downloads.") from error
        return {"name": path.name, "folder": path.parent.name, "path": str(path)}

    async def _cover(self, url: object) -> tuple[bytes, str]:
        """The picture itself: a local file's own cover, or one from Spotify's picture servers. Nothing else is fetched."""
        if isinstance(url, str) and url.startswith("/art/"):
            found = await self.local.art(url[5:].partition("?")[0])
            if found is None:
                raise covers.CoverError("Esse arquivo não tem capa.")
            data, mime = found
            return data, mime if mime in covers.KINDS else "image/jpeg"
        if not covers.allowed(url) or self.http is None:
            raise covers.CoverError("Essa imagem não é uma capa que o Lazulify possa salvar.")
        try:
            async with self.http.get(str(url), timeout=aiohttp.ClientTimeout(total=30), allow_redirects=False) as answer:
                kind = answer.content_type
                if answer.status != 200 or kind not in covers.KINDS:
                    raise covers.CoverError("O Spotify não entregou essa capa.")
                parts: list[bytes] = []
                size = 0
                async for part in answer.content.iter_chunked(64 * 1024):
                    size += len(part)
                    if size > covers.LIMIT:
                        raise covers.CoverError("Essa imagem é grande demais para salvar.")
                    parts.append(part)
        except (aiohttp.ClientError, TimeoutError) as error:
            raise covers.CoverError("Não deu para baixar a capa. Veja a internet e tente de novo.") from error
        return b"".join(parts), kind

    async def _enrich(self, rows: list[Json], missing: list[str] | None = None) -> None:
        """Give bare track rows (artist top tracks) their covers and albums."""
        if missing is None:
            missing = [row["uri"] for row in rows if self.tracks.get(row["uri"]) is None]
        if missing:
            try:
                async with asyncio.timeout(6):
                    cat = await self._cat()
                    details = await cat.get_tracks(missing)
                self.tracks.put_many(shape.compact(shape.track(item) for item in to_dict(list(details))))
            except Exception as error:
                log.debug("track enrichment skipped (%s)", type(error).__name__)
        self._fill(rows)

    def _fill(self, rows: list[Json]) -> list[str]:
        """Complete rows with what is already known, and name the tracks nothing is known about."""
        missing: list[str] = []
        for row in rows:
            known = self.tracks.get(row["uri"])
            if known is None:
                missing.append(row["uri"])
                continue
            for key in ("artists", "album", "image", "image_lg", "color", "explicit"):
                if known.get(key):
                    row[key] = known[key]
        return missing

    async def _enrich_later(
        self, key: tuple[Any, ...], result: Json, missing: list[str], epoch: int, scope: str
    ) -> None:
        """Finish an artist page that already went out, then tell the interface it has more."""
        rows = result["top_tracks"]
        before = dumps(rows)
        async with self.gate.borrow():
            await self._enrich(rows, missing)
        if self._epoch != epoch or dumps(rows) == before:
            return
        self._keep(scope, key, result)
        self._stale({f"/api/artist/{key[1]}"})

    async def artist_related(self, ident: str) -> list[Json]:
        """The related artists as the artist's own page already has them: nothing more is read."""
        related: list[Json] = (await self.artist(ident))["related"]
        return related[:12]

    async def playlist(self, ident: str, offset: int = 0) -> Json:
        uri = f"spotify:playlist:{ident}"
        offset = max(0, offset)

        async def load() -> Json:
            cat = await self._cat()
            detail_task = asyncio.ensure_future(cat.get_playlist(uri)) if offset == 0 else None
            try:
                entries = await self._playlist_page(cat, uri, offset)
            except BaseException:
                if detail_task is not None:
                    detail_task.cancel()
                raise
            detail = to_dict(await detail_task) if detail_task is not None else {"uri": uri}
            result = shape.playlist(detail, entries, offset=offset)
            self.tracks.put_many(result["tracks"])
            return result

        return await self._cached(
            ("playlist", ident, offset), load, ttl=120, disk=True, seen=lambda found: self.tracks.put_many(found["tracks"])
        )

    async def _playlist_page(self, cat: Catalogue, uri: str, offset: int) -> list[Any]:
        """Read one page at an offset; the typed helper can only start from zero."""
        try:
            from spotapi.catalogue import _playlist_entry  # type: ignore[attr-defined]

            raw = await cat.queries.query(
                Operations.FETCH_PLAYLIST_CONTENTS.value,
                {
                    "uri": uri,
                    "offset": offset,
                    "limit": PAGE,
                    "enableWatchFeedEntrypoint": False,
                    "includeEpisodeContentRatingsV2": True,
                },
            )
            content = shape.dig(raw, "playlistV2", "content") or shape.dig(
                raw, "data", "playlistV2", "content"
            )
            items = content.get("items") if content is not None else None
            if isinstance(items, list):
                return to_dict([_playlist_entry(item) for item in items])
        except (ImportError, AttributeError, TypeError, SpotAPIError) as error:
            log.debug("direct playlist page failed (%s); using the typed pager", type(error).__name__)
        index = 0
        async with aclosing(cat.get_playlist_items(uri, limit=PAGE)) as pages:
            async for page in pages:
                if index == offset // PAGE:
                    return to_dict(list(page))
                index += 1
        return []

    async def _track_record(self, uri: str) -> Json | None:
        known = self.tracks.get(uri)
        if known is not None and known.get("image"):
            return known

        async def load() -> Json | None:
            cat = await self._cat()
            record = shape.track(to_dict(await cat.get_track(uri)))
            self.tracks.put(record)
            return record

        try:
            return await self._cached(("track", uri), load, ttl=3600)
        except (SpotAPIError, ValueError, TypeError):
            return None

    async def _context_tracks(self, uri: str) -> list[Json]:
        kind, ident = shape.uri_kind(uri), shape.uri_id(uri)
        if kind == "album":
            return (await self.album(ident))["tracks"]
        if kind == "playlist":
            return (await self.playlist(ident))["tracks"]
        if kind == "artist":
            return (await self.artist(ident))["top_tracks"]
        if kind == "collection":
            return (await self.liked())["tracks"]
        return []

    async def charts(self) -> list[Json]:
        async def one(name: str, ident: str) -> Json | None:
            try:
                cat = await self._cat()
                card = shape.playlist_card(to_dict(await cat.get_playlist(f"spotify:playlist:{ident}")))
            except (SpotAPIError, ValueError, TypeError):
                return None
            if card is not None:
                card["name"] = name
            return card

        async def load() -> list[Json]:
            return shape.compact(await asyncio.gather(*(one(name, ident) for name, ident in CHARTS)))

        return await self._cached(("charts",), load, ttl=3600, disk=True)

    async def home(self) -> Json:
        """Everything the first page shows, asked for at the same time."""
        sections: list[Json] = []
        signed = self.account is not None
        first = CHARTS[0][1]
        if signed:
            charts, recents, top = await asyncio.gather(
                self.charts(), self._recents(), self.stats("short_term"), return_exceptions=True
            )
            chart: Any = None
        else:
            # The first chart's tracks do not wait for the list of charts: its id is known.
            charts, chart = await asyncio.gather(self.charts(), self.playlist(first), return_exceptions=True)
            recents = top = None
        if isinstance(charts, BaseException):
            raise charts
        if isinstance(recents, list) and recents:
            sections.append(
                {"id": "recents", "title": "Tocadas recentemente", "kind": "cards", "items": recents[:12]}
            )
        if isinstance(top, dict):
            if top["tracks"]:
                sections.append(
                    {"id": "top_tracks", "title": "Suas mais ouvidas do mês", "kind": "tracks", "items": top["tracks"][:10]}
                )
            if top["artists"]:
                sections.append(
                    {"id": "top_artists", "title": "Seus artistas do mês", "kind": "cards", "items": top["artists"][:12]}
                )
        if charts:
            sections.append({"id": "charts", "title": "Paradas", "kind": "cards", "items": charts})
        if not signed and charts:
            try:
                if charts[0]["id"] != first:
                    chart = await self.playlist(charts[0]["id"])
                elif isinstance(chart, BaseException):
                    raise chart
                sections.append(
                    {
                        "id": "chart_tracks",
                        "title": charts[0]["name"],
                        "kind": "tracks",
                        "context": charts[0]["uri"],
                        "items": chart["tracks"][:10],
                    }
                )
            except (SpotAPIError, ValueError, TypeError):
                pass
        return {"sections": sections}

    # -------------------------------------------------------------- account
    async def _recents(self) -> list[Json]:
        async def load() -> list[Json]:
            from spotapi import ListeningHistory

            assert self.client is not None
            items = await ListeningHistory(self.client).get(limit=50)
            seen: set[str] = set()
            out: list[Json] = []
            for item in shape.compact(shape.recent(row) for row in to_dict(list(items))):
                if item["uri"] not in seen and item["type"] in {"album", "playlist", "artist", "collection"}:
                    seen.add(item["uri"])
                    out.append(item)
            return out[:48]

        self._require_account()
        return await self._cached(("recents",), load, ttl=60, disk=True)

    async def recents(self) -> Json:
        """Albums, playlists and artists played lately on the account. Empty without one."""
        if self.account is None:
            return {"items": [], "account": False}
        return {"items": await self._recents(), "account": True}

    async def library(self, *, query: str = "", filters: tuple[str, ...] = (), offset: int = 0) -> Json:
        if self.demo:
            return await self._demo_library()
        account = self._require_account()

        async def load() -> Json:
            variables = Library._variables(PAGE, offset, list(filters), None, query, None)  # noqa: SLF001
            response = await account.library.queries.pathfinder_query(variables, Operations.LIBRARY_V3)
            page = shape.snake(dict(Library._page(response)))  # noqa: SLF001
            rows = page.get("items") or []
            total = page.get("total_count") or 0
            return {
                "items": shape.compact(shape.library_item(row) for row in rows),
                "total": total,
                "offset": offset,
                # Rows without a page of their own (folders, shows) are dropped above, so the
                # next page starts where the raw rows ended, not where the shaped ones did.
                "next": offset + len(rows) if rows and offset + len(rows) < total else None,
                "filters": [
                    {"id": str(row.get("id")), "name": str(row.get("name"))}
                    for row in page.get("available_filters") or []
                ],
            }

        return await self._cached(("library", query, filters, offset), load, ttl=45, disk=not query)

    async def _demo_library(self) -> Json:
        charts = await self.charts()
        items = [
            {
                "type": "collection",
                "uri": "spotify:user:demo:collection",
                "id": "collection",
                "name": "Músicas curtidas",
                "subtitle": "Playlist",
                "image": None,
                "image_lg": None,
                "pinned": True,
            },
            *({**card, "subtitle": "Playlist · Spotify", "pinned": False} for card in charts),
        ]
        return {"items": items, "total": len(items), "offset": 0, "next": None, "filters": []}

    async def liked(self, offset: int = 0) -> Json:
        if isinstance(self.player, DemoPlayer):
            rows = [self.tracks.get(uri) for uri in self.player.liked]
            tracks = [row for row in rows if row]
            return {"total": len(tracks), "offset": 0, "tracks": tracks, "context": "spotify:user:demo:collection"}
        account = self._require_account()

        async def load() -> Json:
            response = await account.liked_tracks.queries.pathfinder_query(
                {"limit": PAGE, "offset": offset}, Operations.FETCH_LIBRARY_TRACKS
            )
            page = shape.snake(dict(LikedTracks._page(response)))  # noqa: SLF001
            tracks: list[Json] = []
            for row in page.get("items") or []:
                data = shape.dig(row, "track", "data") or {}
                uri = shape.dig(row, "track", "uri") or data.get("uri")
                record = shape.track({**data, "uri": uri})
                if record is not None:
                    added = shape.dig(row, "added_at", "iso_string")
                    if isinstance(added, str):
                        record["added_at"] = added
                    record["saved"] = True
                    tracks.append(record)
            self.tracks.put_many(tracks)
            username = (self.user or {}).get("username") or ""
            return {
                "total": page.get("total_count") or len(tracks),
                "offset": offset,
                "tracks": tracks,
                "context": f"spotify:user:{username}:collection",
            }

        return await self._cached(("liked", offset), load, ttl=45)

    async def stats(self, time_range: str = "short_term") -> Json:
        if time_range not in {"short_term", "medium_term", "long_term"}:
            raise ValueError("Período inválido.")
        if self.demo:
            charts = await self.charts()
            chart = await self.playlist(charts[0]["id"]) if charts else {"tracks": []}
            return {"range": time_range, "tracks": chart["tracks"][:50], "artists": [], "demo": True}
        account = self._require_account()

        async def load() -> Json:
            top = to_dict(await account.stats.get(time_range=time_range, limit=50))  # type: ignore[arg-type]
            tracks = shape.compact(shape.track(item) for item in top.get("tracks") or [])
            self.tracks.put_many(tracks)
            return {
                "range": time_range,
                "tracks": tracks,
                "artists": shape.compact(shape.artist_card(item) for item in top.get("artists") or []),
            }

        return await self._cached(
            ("stats", time_range), load, ttl=900, disk=True, seen=lambda found: self.tracks.put_many(found["tracks"])
        )

    async def contains(self, uris: list[str]) -> dict[str, bool]:
        """Which of these tracks are in Liked Songs."""
        uris = [uri for uri in dict.fromkeys(uris) if uri.startswith("spotify:track:")][:200]
        if not uris:
            return {}
        if isinstance(self.player, DemoPlayer):
            return {uri: uri in self.player.liked for uri in uris}
        account = self._require_account()
        async with self.gate.borrow():
            flags = await account.liked_tracks.contains(uris)
        return dict(zip(uris, (bool(flag) for flag in flags), strict=False))

    async def save(self, uris: list[str], saved: bool) -> None:
        """Like or unlike tracks; save or remove albums, playlists and artists."""
        uris = list(dict.fromkeys(uris))[:100]
        if not uris:
            return
        if isinstance(self.player, DemoPlayer):
            for uri in uris:
                await self.player.run("like", {"uri": uri, "saved": saved})
            return
        account = self._require_account()
        tracks = [uri for uri in uris if uri.startswith("spotify:track:")]
        others = [uri for uri in uris if uri not in tracks]
        async with self.gate.borrow():
            if tracks:
                await (account.liked_tracks.add(tracks) if saved else account.liked_tracks.remove(tracks))
            if others:
                await (account.library.add(others) if saved else account.library.remove(others))
        for uri in tracks:
            self._liked_changed(uri, saved)
        if others:
            self.cache.clear()
            self._old.clear()
            kinds = {"library", "recents", *(shape.uri_kind(uri) for uri in others)}
            await asyncio.to_thread(self.disk.drop, self._scope(), kinds)
            self._emit({"type": "library", "data": {}})

    # -------------------------------------------------------------- sources
    async def resolve_source(self, track: Json) -> Source:
        """Where this track's sound comes from. Players play the answer and ask nothing else."""
        return await resolve_source(self.local, track)

    def _local_changed(self) -> None:
        if not self._closed:
            self._emit({"type": "local", "data": {}})

    async def local_folder(self, path: object) -> Json:
        await asyncio.to_thread(self.local.choose, path)
        listing = await self.local.listing(fresh=True)
        self._local_changed()
        return listing

    # --------------------------------------------------------------- lyrics
    async def lyrics(self, track_id: str) -> Json:
        uri = f"spotify:track:{track_id}"
        stored = self.lyrics_store.load(track_id)
        if stored is not None:
            return stored

        async def load() -> Json:
            local = self.local.track(track_id)
            record = local or await self._track_record(uri)
            found: Json | None = None
            if local is not None:
                found = lyrics.from_text(await self.local.lyrics(track_id), "Arquivo local")
            elif self.client is not None:
                try:
                    found = lyrics.from_spotify(await LyricsClient(self.client).get(uri))
                except (SpotAPIError, ValueError):
                    found = None
            # Timed lyrics from the account or the file settle it. Anything less, and the
            # public sources get a chance to do better.
            if (found is None or not found["synced"]) and record is not None and self.http is not None:
                found = await lyrics.public_lyrics(
                    self.http,
                    name=record["name"],
                    artist=record["artists"][0]["name"] if record["artists"] else "",
                    album=(record.get("album") or {}).get("name") or "",
                    duration_ms=record["duration_ms"],
                    sources=self.lyric_sources(),
                    plain=found,
                )
            if found is None:
                self._lyrics_missing.add(track_id)
                return {"missing": True}
            self.lyrics_store.save(track_id, found)
            return found

        result = await self._cached(("lyrics", track_id), load, ttl=1800)
        if result.get("missing"):
            raise lyrics.LyricsUnavailable()
        return result

    def lyric_sources(self) -> list[str]:
        """The public lyric sources in use, in the order they are asked.

        What is kept is the ones turned off, so a source added later starts on.
        """
        off = self.settings.get("lyric_sources_off")
        return [key for key in lyrics.SOURCES if not (isinstance(off, list) and key in off)]

    def lyric_sources_state(self) -> Json:
        on = set(self.lyric_sources())
        return {"sources": [{"id": key, "name": name, "on": key in on} for key, name in lyrics.SOURCES.items()]}

    def set_lyric_source(self, ident: object, on: bool) -> Json:
        if ident not in lyrics.SOURCES:
            raise ValueError("Fonte de letra desconhecida.")
        off = set(lyrics.SOURCES) - set(self.lyric_sources())
        (off.discard if on else off.add)(ident)
        self.settings.set("lyric_sources_off", [key for key in lyrics.SOURCES if key in off])
        # Tracks that came up empty get another look with the new set of sources.
        for track_id in self._lyrics_missing:
            self.cache.drop(("lyrics", self._epoch, track_id))
        self._lyrics_missing.clear()
        return self.lyric_sources_state()

    async def canvas(self, track_id: str) -> Json:
        if self.local.track(track_id) is not None:
            return {"url": None}

        async def load() -> Json:
            try:
                cat = await self._cat()
                found = await cat.get_canvas(f"spotify:track:{track_id}")
            except (SpotAPIError, ValueError, TypeError):
                found = None
            return {"url": found.url if found is not None and found.url.startswith("https://") else None}

        return await self._cached(("canvas", track_id), load, ttl=3600)

    # --------------------------------------------------------------- player
    def player_snapshot(self) -> Json:
        if self.player is None:
            return {
                "demo": False,
                "status": "signed_out",
                "message": "Entre com sua conta do Spotify para tocar.",
                "devices": [],
                "device": None,
                "track": None,
                "is_playing": False,
                "position_ms": 0,
                "duration_ms": 0,
                "speed": 1.0,
                "shuffle": False,
                "repeat": "off",
                "context_uri": None,
                "allows": {},
                "queue": [],
                "history": [],
                "liked": None,
                "sleep_remaining": None,
            }
        return self.player.snapshot(self.tracks.get)

    async def player_command(self, action: str, args: Json) -> Json:
        player = self.player
        if player is None:
            raise NotSignedIn()
        if action == "refresh":
            async with self.gate.borrow():
                await player.restart()
            return self.player_snapshot()
        async with self.gate.borrow():
            try:
                await player.run(action, args)
            except LoginExpired:
                self._spawn(self._expired(), "lazulify-expired")
                raise
            except SpotAPIError as error:
                raise PlayerError("O Spotify recusou o comando.") from error
        return self.player_snapshot()
