"""Where a track's sound comes from.

Every play goes through :func:`resolve_source`. It answers with a :class:`Source`, and the
rest of the application plays that without asking how the file came to be there: a ``local``
source is a file in the music folder, a ``web`` source is Spotify's own player.

The music folder itself is the index. Nothing is stored about it; a scan walks the folder
and re-reads tags only for files that changed since the last walk.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import sys
import time
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from . import tags
from .config import Settings

Json = dict[str, Any]
log = logging.getLogger("lazulify.sources")

DEFAULT_FOLDER = Path.home() / "Music" / "Lazulify"
_LISTING_MAX_AGE = 3.0
_PLAY_MAX_AGE = 30.0
_FIRST_SCAN_WAIT = 0.4
_DURATION_SLACK_MS = 7000
_BRACKETS = re.compile(r"\s*[(\[][^)\]]*[)\]]")
_SUFFIX = re.compile(r"\s+-\s+.*$")


class LocalFileMissing(Exception):
    """A local track was asked for, but its file is no longer in the music folder."""


@dataclass(frozen=True, slots=True)
class Source:
    """One playable origin. ``url`` is all a player needs; the rest describes a local file."""

    kind: Literal["local", "web"]
    url: str
    path: str | None = None
    size: int | None = None
    format: str | None = None

    def json(self) -> Json:
        data: Json = {"kind": self.kind, "url": self.url}
        if self.kind == "local":
            data.update(path=self.path, size=self.size, format=self.format)
        return data


@dataclass(frozen=True, slots=True)
class _Entry:
    id: str
    path: Path
    tags: tags.Tags
    source: Source
    record: Json


@dataclass(slots=True)
class _Index:
    folder: Path
    exists: bool
    entries: list[_Entry] = field(default_factory=list)
    by_id: dict[str, _Entry] = field(default_factory=dict)
    exact: dict[tuple[str, str], list[_Entry]] = field(default_factory=dict)
    loose: dict[tuple[str, str], list[_Entry]] = field(default_factory=dict)
    damaged: list[Json] = field(default_factory=list)
    signature: str = ""
    scanned_at: float = 0.0


def _norm(text: str) -> str:
    """Fold case, accents and punctuation so two spellings of a name compare equal."""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in plain if not unicodedata.combining(char)).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


def _loose(text: str) -> str:
    """The same, also ignoring "(feat. …)", "[Deluxe]" and " - Remastered 2011"."""
    return _norm(_SUFFIX.sub("", _BRACKETS.sub("", text))) or _norm(text)


def _digest(text: str, length: int = 16) -> str:
    return hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:length]


class LocalLibrary:
    """The music folder: what is in it, and which file answers for a given track."""

    def __init__(self, settings: Settings, on_change: Callable[[], None] | None = None) -> None:
        self.settings = settings
        self._on_change = on_change
        self._index: _Index | None = None
        self._tags: dict[tuple[str, int, int], tags.Tags] = {}
        self._lock = asyncio.Lock()
        self._refresh: asyncio.Task[Any] | None = None

    # -------------------------------------------------------------- folder
    @property
    def folder(self) -> Path:
        chosen = self.settings.get("music_dir")
        return Path(chosen) if isinstance(chosen, str) and chosen else DEFAULT_FOLDER

    @property
    def is_default(self) -> bool:
        return self.folder == DEFAULT_FOLDER

    def choose(self, raw: object) -> Path:
        """Point the library at another folder, or back at the default with an empty value."""
        if not isinstance(raw, str) or not raw.strip():
            self.settings.set("music_dir", None)
            return self.folder
        path = Path(os.path.expandvars(raw.strip().strip('"'))).expanduser()
        if not path.is_absolute():
            raise ValueError("Informe o caminho completo da pasta, como C:\\Users\\você\\Music.")
        if not path.is_dir():
            raise ValueError("Essa pasta não existe. Confira o caminho e tente de novo.")
        self.settings.set("music_dir", str(path))
        return self.folder

    def reveal(self) -> None:
        """Open the folder in the system's file manager, creating the default one if needed."""
        folder = self.folder
        if self.is_default:
            folder.mkdir(parents=True, exist_ok=True)
        if not folder.is_dir():
            raise ValueError("Essa pasta não existe mais. Escolha outra pasta.")
        if sys.platform == "win32":
            os.startfile(folder)  # noqa: S606 - the user's own folder, opened at their request
        else:
            import subprocess

            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])  # noqa: S603

    def file_for(self, relative: str) -> Path | None:
        """Map a ``/media`` path to a file, refusing anything that leaves the folder."""
        parts = relative.split("/")
        if any(part in {"", ".", ".."} or "\\" in part or ":" in part or "\x00" in part for part in parts):
            return None
        if Path(parts[-1]).suffix.lower() not in tags.FORMATS:
            return None
        try:
            root = self.folder.resolve()
            target = root.joinpath(*parts).resolve()
        except (OSError, ValueError):
            return None
        if not target.is_relative_to(root) or not target.is_file():
            return None
        return target

    # ---------------------------------------------------------------- scan
    def _scan(self, folder: Path) -> _Index:
        index = _Index(folder=folder, exists=folder.is_dir(), scanned_at=time.monotonic())
        marks: list[str] = [str(folder)]
        if not index.exists:
            index.signature = _digest(str(folder), 40)
            self._tags = {}
            return index
        # Walk first, so only files that are new or changed since the last walk get opened.
        found: list[tuple[Path, str, os.stat_result, int | None]] = []
        for here, folders, files in os.walk(folder):
            folders[:] = sorted(name for name in folders if not name.startswith("."))
            base = Path(here)
            art_stamp: int | None = None
            art = next((name for name in sorted(files) if tags.is_folder_art(name)), None)
            if art is not None:
                try:
                    art_stamp = (base / art).stat().st_mtime_ns
                except OSError:
                    pass
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() not in tags.FORMATS:
                    continue
                path = base / name
                try:
                    stat = path.stat()
                except OSError:
                    continue
                found.append((path, path.relative_to(folder).as_posix(), stat, art_stamp))
        keys = [(relative, stat.st_mtime_ns, stat.st_size) for _, relative, stat, _ in found]
        fresh = [(key, path) for key, (path, *_) in zip(keys, found) if key not in self._tags]
        read: dict[tuple[str, int, int], tags.Tags] = {}
        if fresh:
            with ThreadPoolExecutor(max_workers=min(8, len(fresh)), thread_name_prefix="lazulify-tags") as pool:
                for (key, _), info in zip(fresh, pool.map(lambda job: tags.read(job[1], folder), fresh)):
                    read[key] = info
        seen: dict[tuple[str, int, int], tags.Tags] = {}
        for key, (path, relative, stat, art_stamp) in zip(keys, found):
            info = seen[key] = self._tags.get(key) or read[key]
            marks.append(f"{relative}|{stat.st_mtime_ns}|{stat.st_size}|{art_stamp or 0}")
            if info.damaged or stat.st_size == 0:
                index.damaged.append({"path": relative, "name": path.name})
                continue
            stamp = stat.st_mtime_ns if info.has_cover else art_stamp
            index.entries.append(self._entry(path, relative, stat.st_size, info, stamp))
        index.entries.sort(
            key=lambda entry: (
                _norm(entry.tags.album_artist),
                _norm(entry.tags.album),
                entry.tags.disc or 1,
                entry.tags.number or 999,
                _norm(entry.tags.title),
            )
        )
        for entry in index.entries:
            index.by_id[entry.id] = entry
            names = {_norm(name) for name in (*entry.tags.artists, entry.tags.album_artist) if name}
            for name in names:
                index.exact.setdefault((name, _norm(entry.tags.title)), []).append(entry)
                index.loose.setdefault((name, _loose(entry.tags.title)), []).append(entry)
        index.signature = _digest("\n".join(marks), 40)
        self._tags = seen
        return index

    @staticmethod
    def _entry(path: Path, relative: str, size: int, info: tags.Tags, art_stamp: int | None) -> _Entry:
        ident = "local" + _digest(relative)
        source = Source("local", "/media/" + quote(relative, safe="/"), str(path), size, info.format)
        image = f"/art/{ident}?v={art_stamp}" if art_stamp is not None else None
        album = None
        if info.album:
            album = {
                "name": info.album,
                "uri": "local:album:" + _digest(_norm(info.album_artist) + "\n" + _norm(info.album)),
                "artist": info.album_artist,
                "year": info.year,
            }
        record: Json = {
            "type": "track",
            "uri": f"local:track:{ident}",
            "id": ident,
            "name": info.title,
            "artists": [{"name": name, "uri": None} for name in info.artists],
            "album": album,
            "image": image,
            "image_lg": image,
            "color": None,
            "duration_ms": info.duration_ms,
            "explicit": False,
            "playable": True,
            "tagged": info.tagged,
            "source": source.json(),
        }
        if info.number is not None:
            record["number"] = info.number
        if info.disc is not None:
            record["disc"] = info.disc
        return _Entry(ident, path, info, source, record)

    async def _rescan(self, *, force: bool = False) -> _Index:
        async with self._lock:
            folder = self.folder
            current = self._index
            if (
                not force
                and current is not None
                and current.folder == folder
                and time.monotonic() - current.scanned_at < 1.0
            ):
                return current
            index = await asyncio.to_thread(self._scan, folder)
            changed = current is not None and current.signature != index.signature
            self._index = index
            if changed and self._on_change is not None:
                self._on_change()
            return index

    def warm(self) -> None:
        """Start reading the folder in the background, so the first play does not wait for it."""
        self._kick()

    def _kick(self) -> asyncio.Task[Any]:
        if self._refresh is None or self._refresh.done():
            self._refresh = asyncio.create_task(self._rescan(), name="lazulify-local-scan")
        return self._refresh

    async def _current(self, max_age: float, *, wait: bool) -> _Index:
        """The index, no older than ``max_age`` when ``wait`` is set.

        Without ``wait`` the answer is immediate: an old index is returned while a new walk
        runs behind it, and a folder never read yet gets a moment before it counts as empty.
        """
        index = self._index
        if index is None or index.folder != self.folder:
            if wait:
                return await self._rescan(force=True)
            try:
                return await asyncio.wait_for(asyncio.shield(self._kick()), _FIRST_SCAN_WAIT)
            except Exception:  # still reading, or unreadable: play goes on without local files
                return _Index(folder=self.folder, exists=False)
        if time.monotonic() - index.scanned_at <= max_age:
            return index
        if wait:
            return await self._rescan()
        self._kick()
        return index

    async def close(self) -> None:
        if self._refresh is not None and not self._refresh.done():
            self._refresh.cancel()
            await asyncio.gather(self._refresh, return_exceptions=True)

    # ------------------------------------------------------------- answers
    async def listing(self, *, fresh: bool = False) -> Json:
        """Every local source with its track, in album order, plus what could not be read."""
        index = await (self._rescan(force=True) if fresh else self._current(_LISTING_MAX_AGE, wait=True))
        return {
            "folder": str(index.folder),
            "default": index.folder == DEFAULT_FOLDER,
            "exists": index.exists,
            "total": len(index.entries),
            "bytes": sum(entry.source.size or 0 for entry in index.entries),
            "duration_ms": sum(entry.tags.duration_ms for entry in index.entries),
            "untagged": sum(1 for entry in index.entries if not entry.tags.tagged),
            "tracks": [entry.record for entry in index.entries],
            "damaged": index.damaged,
            "formats": sorted(set(tags.FORMATS.values())),
        }

    def track(self, ident: str) -> Json | None:
        """The track record behind a local id, if the last scan saw it."""
        entry = self._index.by_id.get(ident) if self._index is not None else None
        return entry.record if entry is not None else None

    async def lyrics(self, ident: str) -> str | None:
        """The lyrics kept with a local file: an .lrc beside it or the text in its tags."""
        entry = self._index.by_id.get(ident) if self._index is not None else None
        return await asyncio.to_thread(tags.lyrics, entry.path) if entry is not None else None

    async def art(self, ident: str) -> tuple[bytes, str] | None:
        entry = self._index.by_id.get(ident) if self._index is not None else None
        if entry is None:
            entry = (await self._current(_LISTING_MAX_AGE, wait=True)).by_id.get(ident)
        return await asyncio.to_thread(tags.cover, entry.path) if entry is not None else None

    async def resolve(self, track: Json) -> Source:
        uri = str(track.get("uri") or "")
        index = await self._current(_PLAY_MAX_AGE, wait=False)
        if uri.startswith("local:track:"):
            entry = index.by_id.get(uri.rpartition(":")[2])
            if entry is None or not await asyncio.to_thread(entry.path.is_file):
                raise LocalFileMissing()
            return entry.source
        entry = self._match(index, track)
        if entry is not None and await asyncio.to_thread(entry.path.is_file):
            return entry.source
        return Source("web", uri)

    @staticmethod
    def _match(index: _Index, track: Json) -> _Entry | None:
        """Find the file that is this recording: same artist and title, about the same length."""
        if not index.entries:
            return None
        title = str(track.get("name") or "")
        artists = track.get("artists")
        first = artists[0] if isinstance(artists, list) and artists else None
        artist = _norm(str(first.get("name") or "")) if isinstance(first, dict) else ""
        if not title or not artist:
            return None
        album = track.get("album")
        wanted_album = _loose(str(album.get("name") or "")) if isinstance(album, dict) else ""
        length = track.get("duration_ms")
        length = length if isinstance(length, int) and length > 0 else 0

        def close(entry: _Entry) -> bool:
            known = entry.tags.duration_ms
            return not length or not known or abs(known - length) <= _DURATION_SLACK_MS

        def same_album(entry: _Entry) -> bool:
            return bool(wanted_album) and _loose(entry.tags.album) == wanted_album

        exact = index.exact.get((artist, _norm(title))) or []
        for entry in sorted(exact, key=lambda item: not same_album(item)):
            if close(entry) or same_album(entry):
                return entry
        for entry in index.loose.get((artist, _loose(title))) or []:
            if same_album(entry) and close(entry):
                return entry
        return None


async def resolve_source(library: LocalLibrary, track: Json) -> Source:
    """The one question a player asks before making sound: where does this track come from?"""
    return await library.resolve(track)
