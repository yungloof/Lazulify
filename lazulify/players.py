"""Two players behind one interface: the real Spotify Connect controller and a local simulation.

``LivePlayer`` wraps SpotAPI's ``Player``. It observes and commands devices that
already run Spotify; it never renders audio. ``DemoPlayer`` keeps the same state
in memory so the interface can be explored and tested without an account.
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any

from . import shape
from .config import Settings

Json = dict[str, Any]
Lookup = Callable[[str], Json | None]

QUEUE_LIMIT = 80
HISTORY_LIMIT = 30


class PlayerError(Exception):
    """A command could not be carried out; the message is safe to show."""


def _image(url: str | None) -> str | None:
    if not url:
        return None
    if url.startswith("spotify:image:"):
        return "https://i.scdn.co/image/" + url.rsplit(":", 1)[-1]
    return url if url.startswith("https://") else None


def playback_track(item: Any, lookup: Lookup) -> Json:
    """Merge a Connect queue occurrence with whatever catalogue detail is already known."""
    known = lookup(item.uri)
    if known is not None:
        record = dict(known)
    else:
        image = _image(item.image_url)
        record = {
            "type": "track",
            "uri": item.uri,
            "id": shape.uri_id(item.uri),
            "name": item.name,
            "artists": [{"name": item.artist, "uri": None}] if item.artist else [],
            "album": {"name": item.album, "uri": None} if item.album else None,
            "image": image,
            "image_lg": image,
            "color": None,
            "duration_ms": item.duration_ms,
            "explicit": False,
            "playable": True,
            "partial": True,
        }
    record["uid"] = item.uid
    record["provider"] = item.provider
    return record


def _is_media(uri: str) -> bool:
    return uri.startswith(("spotify:track:", "spotify:episode:"))


class LivePlayer:
    """Follow the account's Connect state and send commands to its devices."""

    demo = False

    def __init__(
        self,
        client: Any,
        *,
        settings: Settings,
        on_change: Callable[[], None],
        on_liked: Callable[[str, bool], None],
        on_track: Callable[[str], None],
    ) -> None:
        from spotapi import Player

        self.player = Player(client, name="Lazulify")
        self.settings = settings
        self._on_change = on_change
        self._on_liked = on_liked
        self._on_track = on_track
        self._task: asyncio.Task[None] | None = None
        self._liked: dict[str, bool] = {}
        self._pinned_at = 0.0
        self.failure: str | None = None

        for name in (
            "state_update",
            "devices_change",
            "volume_change",
            "ready",
            "disconnect",
            "reconnect",
            "sleep_timer_finished",
        ):
            self._listen(name, self._changed)
        self._listen("track_change", self._track_changed)
        self._listen("library_change", self._library_changed)
        self._listen("error", self._errored)

    def _listen(self, name: str, handler: Callable[..., None]) -> None:
        async def callback(*args: Any) -> None:
            handler(*args)

        self.player.add_listener(callback, name)

    # ------------------------------------------------------------- events
    def _changed(self, *_: Any) -> None:
        state = self.player.state
        if state is not None and state.active_device_id:
            # A pinned target exists only to route the first command or a transfer.
            # Once it lands, or after a few seconds, follow the active device again.
            pinned = self.player.target_device_id
            if pinned is not None and (
                pinned == state.active_device_id or time.monotonic() - self._pinned_at > 8
            ):
                self.player.target_device_id = None
            self.settings.set("last_device", state.active_device_id)
        if self.player.is_ready:
            self.failure = None
        self._on_change()

    def _track_changed(self, _before: Any, after: Any) -> None:
        if after is not None and after.uri.startswith("spotify:track:"):
            self._on_track(after.uri)
            if after.uri not in self._liked:
                asyncio.ensure_future(self._check_liked(after.uri))
        self._on_change()

    def _library_changed(self, uri: str, saved: bool) -> None:
        self._liked[uri] = saved
        self._on_liked(uri, saved)
        self._on_change()

    def _errored(self, error: BaseException) -> None:
        self.failure = type(error).__name__
        self._on_change()

    async def _check_liked(self, uri: str) -> None:
        try:
            flags = await self.player.library.contains([uri])
        except Exception:
            return
        self._liked[uri] = bool(flags and flags[0])
        self._on_change()

    # ---------------------------------------------------------- lifecycle
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self.player.start(), name="lazulify-player")
            self._task.add_done_callback(self._stopped)

    def _stopped(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled() and (error := task.exception()) is not None:
            self.failure = type(error).__name__
            self._on_change()

    async def close(self) -> None:
        task, self._task = self._task, None
        try:
            await self.player.close()
        finally:
            if task is not None:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def restart(self) -> None:
        """Reconnect after the supervisor stopped, for example after a long offline spell."""
        if self._task is not None and not self._task.done():
            if self.player.is_ready:
                await self.player.refresh()
            return
        self._task = None
        self.start()

    # ----------------------------------------------------------- snapshot
    def _devices(self) -> list[Json]:
        state = self.player.state
        active = state.active_device_id if state else None
        return [
            {
                "id": device.id,
                "name": device.name,
                "type": (device.type or "").lower(),
                "volume": device.volume_percent,
                "active": device.id == active,
            }
            for device in self.player.devices
            if device.can_play
        ]

    def snapshot(self, lookup: Lookup) -> Json:
        player = self.player
        state = player.state
        devices = self._devices()
        base: Json = {
            "demo": False,
            "devices": devices,
            "device": next((device for device in devices if device["active"]), None),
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
            "sleep_remaining": player.sleep_timer_remaining,
        }
        if not player.is_ready:
            base["status"] = "offline" if self._task is None or self._task.done() else "connecting"
            base["message"] = (
                "Não foi possível conectar ao Spotify. Verifique a internet e tente de novo."
                if base["status"] == "offline"
                else "Conectando ao Spotify…"
            )
            return base
        if state is None or state.track is None or not _is_media(state.track.uri):
            base["status"] = "idle" if devices else "no_device"
            base["message"] = (
                "Nada tocando. Escolha uma música para começar."
                if devices
                else "Nenhum aparelho com Spotify aberto. Abra o motor de áudio ou o Spotify em algum aparelho."
            )
            return base
        track = playback_track(state.track, lookup)
        track["duration_ms"] = state.duration_ms or track.get("duration_ms") or 0
        base.update(
            status="ready",
            message="",
            track=track,
            is_playing=state.is_playing and not state.is_paused,
            position_ms=state.position_ms,
            duration_ms=track["duration_ms"],
            speed=state.playback_speed,
            shuffle=state.shuffle,
            repeat=state.repeat_mode,
            context_uri=state.context_uri,
            allows={
                name: state.allows(name)  # type: ignore[arg-type]
                for name in ("pause", "resume", "seek", "next", "previous", "shuffle", "repeat")
            },
            queue=[
                playback_track(item, lookup) for item in state.next_tracks if _is_media(item.uri)
            ][:QUEUE_LIMIT],
            history=[
                playback_track(item, lookup) for item in state.prev_tracks if _is_media(item.uri)
            ][-HISTORY_LIMIT:],
            liked=self._liked.get(state.track.uri),
        )
        return base

    def missing_metadata(self, lookup: Lookup, limit: int = 24) -> list[str]:
        """Track URIs on screen whose catalogue detail is not known yet."""
        state = self.player.state
        if state is None:
            return []
        wanted: list[str] = []
        current = [state.track] if state.track else []
        for item in (*current, *state.next_tracks[:limit]):
            if item.uri.startswith("spotify:track:") and lookup(item.uri) is None:
                wanted.append(item.uri)
        return list(dict.fromkeys(wanted))

    # ----------------------------------------------------------- commands
    def _target(self) -> None:
        """Pick a device when none is active, so the first command has somewhere to go."""
        player = self.player
        state = player.state
        if state is not None and state.active_device_id:
            return
        devices = [device for device in player.devices if device.can_play]
        if not devices:
            raise PlayerError(
                "Nenhum aparelho com Spotify aberto. Abra o motor de áudio ou o Spotify em algum aparelho."
            )
        last = self.settings.get("last_device")
        chosen = next((device for device in devices if device.id == last), devices[0])
        player.select(chosen)
        self._pinned_at = time.monotonic()

    def _require_ready(self) -> None:
        if not self.player.is_ready:
            raise PlayerError("Ainda conectando ao Spotify. Tente de novo em instantes.")

    async def run(self, action: str, args: Json) -> None:
        self._require_ready()
        player = self.player
        try:
            await self._run(action, args)
        except PlayerError:
            raise
        except TimeoutError as error:
            raise PlayerError(
                "O Spotify não confirmou o comando. Veja se o aparelho ainda está ligado."
            ) from error
        except (ValueError, RuntimeError) as error:
            raise PlayerError(_translate(str(error))) from error
        finally:
            if action in {"volume", "transfer"} and player.is_ready:
                self._on_change()

    async def _run(self, action: str, args: Json) -> None:
        player = self.player
        if action == "like":
            uri = args.get("uri")
            saved = args.get("saved") is not False
            await (player.like(uri) if saved else player.unlike(uri))
            return
        if action == "sleep":
            seconds = args.get("seconds")
            await player.sleep_timer(float(seconds) if seconds else None)
            self._on_change()
            return
        if action == "transfer":
            device = str(args["device"])
            play = args.get("play")
            await player.transfer(device, play=play if isinstance(play, bool) else None)
            self._pinned_at = time.monotonic()
            self.settings.set("last_device", device)
            return

        self._target()
        state = player.state
        idle = state is None or not state.active_device_id

        if action == "play":
            await self._play(str(args["uri"]), args.get("context"))
        elif action == "toggle":
            if idle and player.target_device_id:
                await player.transfer(player.target_device_id, play=True)
            else:
                await player.toggle()
        elif action == "resume":
            if idle and player.target_device_id:
                await player.transfer(player.target_device_id, play=True)
            else:
                await player.resume()
        elif action == "pause":
            await player.pause()
        elif action == "next":
            await player.next()
        elif action == "previous":
            await player.previous()
        elif action == "seek":
            await player.seek(max(0, int(args["position_ms"])))
        elif action == "volume":
            await player.volume(max(0, min(100, int(args["percent"]))))
        elif action == "shuffle":
            await player.shuffle(bool(args["enabled"]))
        elif action == "repeat":
            mode = args.get("mode")
            if mode not in {"off", "context", "track"}:
                raise PlayerError("Modo de repetição inválido.")
            await player.repeat(mode)
        elif action == "queue_add":
            for uri in _uris(args):
                await player.add_to_queue(uri)
        elif action == "queue_remove":
            await player.remove_from_queue(self._occurrence(str(args["uid"])))
        elif action == "queue_clear":
            await player.clear_queue()
        elif action == "queue_jump":
            await self._jump(str(args["uid"]))
        else:
            raise PlayerError("Comando desconhecido.")

    def _occurrence(self, uid: str) -> Any:
        state = self.player.state
        found = next((item for item in (state.next_tracks if state else ()) if item.uid == uid), None)
        if found is None:
            raise PlayerError("Essa faixa não está mais na fila.")
        return found

    async def _jump(self, uid: str) -> None:
        """Skip ahead to one upcoming occurrence by dropping everything before it."""
        state = self.player.state
        upcoming = list(state.next_tracks) if state else []
        index = next((i for i, item in enumerate(upcoming) if item.uid == uid), None)
        if index is None:
            raise PlayerError("Essa faixa não está mais na fila.")
        if index:
            await self.player.set_queue(upcoming[index:])
        await self.player.next()

    async def _play(self, uri: str, context: Any) -> None:
        player = self.player
        if not isinstance(context, str) or not context:
            await player.play(uri)
            return
        kind = shape.uri_kind(context)
        target = uri if shape.uri_kind(uri) == "track" and uri != context else None
        if kind in {"album", "playlist", "artist"}:
            await player.play(context, track=target)
            return
        if kind == "collection":
            options: Json = {"initially_paused": False, "seek_to": 0}
            if target:
                options["skip_to"] = {"track_uri": target}
            await player.command(
                "play",
                context={"uri": context, "url": "context://" + context, "metadata": {}},
                play_origin={"feature_identifier": "spotapi", "referrer_identifier": "spotapi"},
                options=options,
            )
            return
        await player.play(uri)


def _uris(args: Json) -> list[str]:
    many = args.get("uris")
    if isinstance(many, list):
        return [str(item) for item in many][:100]
    return [str(args["uri"])]


def _translate(message: str) -> str:
    """Turn the library's English refusals into something the interface can show."""
    lowered = message.lower()
    if "does not allow" in lowered:
        return "O Spotify não permite essa ação agora (limite da conta ou do conteúdo)."
    if "no active player" in lowered or "not connected" in lowered:
        return "Nenhum aparelho ativo. Escolha um aparelho para tocar."
    if "not in the upcoming queue" in lowered:
        return "Essa faixa não está mais na fila."
    return "O Spotify recusou o comando."


class DemoPlayer:
    """Simulate playback locally: same snapshot, same commands, no audio and no account."""

    demo = True

    def __init__(
        self,
        *,
        on_change: Callable[[], None],
        on_liked: Callable[[str, bool], None],
        on_track: Callable[[str], None],
        load_context: Callable[[str], Awaitable[list[Json]]],
        load_track: Callable[[str], Awaitable[Json | None]],
    ) -> None:
        self._on_change = on_change
        self._on_liked = on_liked
        self._on_track = on_track
        self._load_context = load_context
        self._load_track = load_track
        self.failure: str | None = None
        self.tracks: list[Json] = []
        self.index = 0
        self.manual: list[Json] = []
        self.playing = False
        self._anchor_ms = 0
        self._anchor_at = time.monotonic()
        self.shuffle = False
        self.repeat = "off"
        self.context: str | None = None
        self.liked: set[str] = set()
        self._serial = 0
        self._timer: asyncio.TimerHandle | None = None
        self._sleep_deadline: float | None = None
        self.devices: list[Json] = [
            {"id": "demo-web", "name": "Motor de áudio (demonstração)", "type": "computer", "volume": 70, "active": True},
            {"id": "demo-phone", "name": "Celular", "type": "smartphone", "volume": 55, "active": False},
        ]

    def start(self) -> None:
        self._on_change()

    async def close(self) -> None:
        if self._timer is not None:
            self._timer.cancel()

    async def restart(self) -> None:
        self._on_change()

    # -------------------------------------------------------------- state
    @property
    def current(self) -> Json | None:
        return self.tracks[self.index] if 0 <= self.index < len(self.tracks) else None

    def _position(self) -> int:
        current = self.current
        if current is None:
            return 0
        elapsed = (time.monotonic() - self._anchor_at) * 1000 if self.playing else 0
        return int(min(current["duration_ms"], self._anchor_ms + elapsed))

    def _stamp(self, items: list[Json]) -> list[Json]:
        out = []
        for item in items:
            self._serial += 1
            out.append({**item, "uid": f"demo{self._serial:06d}", "provider": "context"})
        return out

    def _arm(self) -> None:
        """Schedule the automatic advance at the end of the current track."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        current = self.current
        if current is None or not self.playing:
            return
        remaining = max(0.05, (current["duration_ms"] - self._position()) / 1000)
        self._timer = asyncio.get_running_loop().call_later(remaining, self._ended)

    def _ended(self) -> None:
        if self.repeat == "track":
            self._seek(0)
        else:
            self._advance(1, automatic=True)
        self._commit()

    def _seek(self, position_ms: int) -> None:
        self._anchor_ms = max(0, position_ms)
        self._anchor_at = time.monotonic()

    def _advance(self, step: int, *, automatic: bool = False) -> None:
        if step > 0 and self.manual:
            self.tracks.insert(self.index + 1, self.manual.pop(0))
        target = self.index + step
        if target >= len(self.tracks):
            if self.repeat == "context" and self.tracks:
                target = 0
            else:
                self.playing = False
                self._seek(self.current["duration_ms"] if self.current and automatic else 0)
                return
        self.index = max(0, target)
        self._seek(0)
        if self.current is not None:
            self._on_track(self.current["uri"])

    def _commit(self) -> None:
        self._arm()
        self._on_change()

    def snapshot(self, lookup: Lookup) -> Json:
        current = self.current
        device = next((item for item in self.devices if item["active"]), None)
        remaining = (
            max(0.0, self._sleep_deadline - time.monotonic()) if self._sleep_deadline else None
        )
        if current is None:
            return {
                "demo": True,
                "status": "idle",
                "message": "Nada tocando. Escolha uma música para começar.",
                "devices": self.devices,
                "device": device,
                "track": None,
                "is_playing": False,
                "position_ms": 0,
                "duration_ms": 0,
                "speed": 1.0,
                "shuffle": self.shuffle,
                "repeat": self.repeat,
                "context_uri": None,
                "allows": {},
                "queue": [],
                "history": [],
                "liked": None,
                "sleep_remaining": remaining,
            }
        return {
            "demo": True,
            "status": "ready",
            "message": "",
            "devices": self.devices,
            "device": device,
            "track": current,
            "is_playing": self.playing,
            "position_ms": self._position(),
            "duration_ms": current["duration_ms"],
            "speed": 1.0,
            "shuffle": self.shuffle,
            "repeat": self.repeat,
            "context_uri": self.context,
            "allows": {
                name: True
                for name in ("pause", "resume", "seek", "next", "previous", "shuffle", "repeat")
            },
            "queue": [
                *({**item, "provider": "queue"} for item in self.manual),
                *self.tracks[self.index + 1 :],
            ][:QUEUE_LIMIT],
            "history": self.tracks[max(0, self.index - HISTORY_LIMIT) : self.index],
            "liked": current["uri"] in self.liked,
            "sleep_remaining": remaining,
        }

    def missing_metadata(self, lookup: Lookup, limit: int = 24) -> list[str]:
        return []

    # ----------------------------------------------------------- commands
    async def run(self, action: str, args: Json) -> None:
        if action == "play":
            await self._play(str(args["uri"]), args.get("context"))
        elif action == "like":
            uri = str(args.get("uri") or (self.current or {}).get("uri") or "")
            saved = args.get("saved") is not False
            if uri:
                (self.liked.add if saved else self.liked.discard)(uri)
                self._on_liked(uri, saved)
        elif action in {"toggle", "pause", "resume"}:
            if self.current is None:
                raise PlayerError("Nada tocando. Escolha uma música para começar.")
            position = self._position()
            self.playing = (not self.playing) if action == "toggle" else action == "resume"
            self._seek(position)
        elif action == "next":
            self._advance(1)
        elif action == "previous":
            if self._position() > 3000 or self.index == 0:
                self._seek(0)
            else:
                self._advance(-1)
        elif action == "seek":
            self._seek(int(args["position_ms"]))
        elif action == "volume":
            for device in self.devices:
                if device["active"]:
                    device["volume"] = max(0, min(100, int(args["percent"])))
        elif action == "shuffle":
            self.shuffle = bool(args["enabled"])
            if self.shuffle:
                rest = self.tracks[self.index + 1 :]
                random.shuffle(rest)
                self.tracks[self.index + 1 :] = rest
        elif action == "repeat":
            self.repeat = str(args.get("mode") or "off")
        elif action == "transfer":
            for device in self.devices:
                device["active"] = device["id"] == args.get("device")
        elif action == "queue_add":
            for uri in _uris(args):
                found = await self._load_track(uri)
                if found is not None:
                    self.manual.extend(self._stamp([found]))
        elif action == "queue_remove":
            uid = args.get("uid")
            self.manual = [item for item in self.manual if item.get("uid") != uid]
            keep = self.tracks[: self.index + 1]
            self.tracks = keep + [item for item in self.tracks[self.index + 1 :] if item.get("uid") != uid]
        elif action == "queue_clear":
            self.manual = []
        elif action == "queue_jump":
            uid = args.get("uid")
            position = next((i for i, item in enumerate(self.manual) if item.get("uid") == uid), None)
            if position is not None:
                chosen = self.manual.pop(position)
                self.tracks.insert(self.index + 1, chosen)
                self.index += 1
            else:
                found = next((i for i, item in enumerate(self.tracks) if item.get("uid") == uid), None)
                if found is None:
                    raise PlayerError("Essa faixa não está mais na fila.")
                self.index = found
            self._seek(0)
            self.playing = True
            self._on_track(self.tracks[self.index]["uri"])
        elif action == "sleep":
            seconds = args.get("seconds")
            self._sleep_deadline = time.monotonic() + float(seconds) if seconds else None
        else:
            raise PlayerError("Comando desconhecido.")
        self._commit()

    async def _play(self, uri: str, context: Any) -> None:
        source = context if isinstance(context, str) and context else uri
        if shape.uri_kind(source) == "track":
            found = await self._load_track(source)
            items = [found] if found else []
        else:
            items = await self._load_context(source)
        if not items:
            raise PlayerError("Não foi possível carregar essas faixas.")
        self.tracks = self._stamp(items)
        self.context = source if shape.uri_kind(source) != "track" else None
        self.index = next(
            (i for i, item in enumerate(self.tracks) if item["uri"] == uri), 0
        )
        self.manual = []
        self.playing = True
        self._seek(0)
        self._on_track(self.tracks[self.index]["uri"])
