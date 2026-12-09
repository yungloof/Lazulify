"""Lyrics: what the account or the file already has, then public sources, timed before plain.

The order is fixed. Spotify's own lyrics (or, for a local file, the lyrics kept with the
file) come first. When those are missing or untimed, the public sources are asked one by
one for the same recording, and the first timed answer wins. Untimed text is the fallback:
the earliest one found is kept.

Every public source here answers a plain request with no login, and each answer is
checked against the title, the artist and the length before it is used. Sites that only answer
after a bot check (Genius, Letras) are not asked: this module does not work around one.
"""

from __future__ import annotations

import base64
import json
import re
import unicodedata
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import aiohttp

from . import __version__

Json = dict[str, Any]

_STAMP = re.compile(r"\[(\d{1,3}):([0-5]\d)(?:[.:](\d{1,3}))?\]")
_WORD_STAMP = re.compile(r"<\d{1,3}:[0-5]\d(?:[.:]\d{1,3})?>")
_HEADER = re.compile(r"^\[[a-z#]{1,12}:.*\]$", re.IGNORECASE)
_CREDIT = re.compile(
    r"^\s*(?:作词|作曲|编曲|制作人|制作|混音|母带|录音|监制|出品|和声|吉他|词|曲"
    r"|lyrics by|written by|composed by|produced by|arranged by|mixed by|mastered by"
    r"|lyricist|composer|arranger|producer)\s*[:：]",
    re.IGNORECASE,
)
_LRCLIB = "https://lrclib.net/api"
_NETEASE = "https://music.163.com/api"
_KUGOU_SEARCH = "https://krcs.kugou.com/search"
_KUGOU_LYRIC = "https://lyrics.kugou.com/download"
_KUGOU_TRIES = 3
#: KuGou writes its credits as "Producer：Name", with a full-width colon no sung line has.
_LABELLED = re.compile(r"^[^：]{1,40}：")
#: How KuGou signs a transcription made by a machine.
_MACHINE = re.compile(r"^\[by:[^\]]*AI生成", re.MULTILINE)
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_OVH = "https://api.lyrics.ovh/v1"
_HEADERS = {"User-Agent": f"Lazulify/{__version__} (desktop music client)"}
_TIMEOUT = aiohttp.ClientTimeout(total=6)
_NOISE = {"e", "and", "y", "the", "feat", "ft", "with", "com", "part"}

#: Public sources, in the order they are asked, with the name shown under the lyrics.
SOURCES: dict[str, str] = {
    "lrclib": "LRCLIB",
    "kugou": "KuGou",
    "netease": "NetEase Cloud Music",
    "lyricsovh": "lyrics.ovh",
}


class LyricsUnavailable(Exception):
    """No source has lyrics for this recording."""


# ------------------------------------------------------------------ reading


def _timed(text: str) -> list[Json]:
    """LRC rows as timed lines: one per time stamp, in order."""
    lines: list[Json] = []
    for row in text.splitlines():
        stamps: list[int] = []
        while stamp := _STAMP.match(row):
            minutes, seconds, fraction = stamp.groups()
            stamps.append(60_000 * int(minutes) + 1000 * int(seconds) + int((fraction or "").ljust(3, "0")))
            row = row[stamp.end() :]
        words = _WORD_STAMP.sub("", row).strip()
        lines.extend({"t": time, "text": words} for time in stamps)
    lines.sort(key=lambda line: line["t"])
    return lines


def _plain(text: str) -> list[Json]:
    """Untimed text as lines, with stamps and LRC headers taken out."""
    rows = [_WORD_STAMP.sub("", _STAMP.sub("", row)).strip() for row in text.strip().splitlines()]
    return [{"t": None, "text": row} for row in rows if not _HEADER.match(row)]


def from_text(text: Any, provider: str) -> Json | None:
    """Lyrics from one block of text: timed when it carries LRC stamps, plain otherwise."""
    if not isinstance(text, str) or not text.strip():
        return None
    lines = [line for line in _timed(text) if not _CREDIT.match(line["text"])]
    if len(lines) >= 2 and any(line["text"] for line in lines):
        return {"synced": True, "provider": provider, "lines": lines}
    plain = _plain(text)
    if not any(line["text"] for line in plain):
        return None
    return {"synced": False, "provider": provider, "lines": plain}


def parse_lrclib(record: Any, *, timed: bool = True) -> Json | None:
    """Read LRC timings when present; otherwise keep plain text without inventing timings."""
    if not isinstance(record, dict) or record.get("instrumental") is True:
        return None
    provider = SOURCES["lrclib"]
    synced = record.get("syncedLyrics")
    if timed and isinstance(synced, str):
        lines = _timed(synced)
        if lines:
            return {"synced": True, "provider": provider, "lines": lines}
    text = record.get("plainLyrics")
    if not (isinstance(text, str) and text.strip()):
        text = synced if isinstance(synced, str) else None
    if isinstance(text, str) and text.strip():
        return {"synced": False, "provider": provider, "lines": _plain(text)}
    return None


def from_spotify(lyrics: Any) -> Json | None:
    """Convert SpotAPI's Lyrics model."""
    synced = lyrics.sync_type in {"LINE_SYNCED", "SYLLABLE_SYNCED"}
    lines = [
        {"t": line.start_time_ms if synced else None, "text": "" if line.words == "♪" else line.words}
        for line in lyrics.lines
    ]
    if not any(line["text"] for line in lines):
        return None
    return {
        "synced": synced,
        "provider": f"Spotify · {lyrics.provider}" if lyrics.provider else "Spotify",
        "lines": lines,
    }


# ----------------------------------------------------------------- matching


def clean_title(name: str) -> str:
    """The song's own name, without what a catalogue adds: "(feat. X)", " - Ao Vivo"."""
    base = re.sub(r"\s+-\s+.*$", "", name)
    base = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", base).strip()
    return base or name


def _fold(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.sub(r"[\W_]+", " ", text).split())


def _same_title(found: Any, wanted: str) -> bool:
    if not isinstance(found, str) or not found.strip():
        return False
    return _fold(found) == _fold(wanted) or _fold(clean_title(found)) == _fold(clean_title(wanted))


def _same_artist(wanted: str, found: Any) -> bool:
    """Whether the names agree once joiners and accents are set aside."""
    ours = set(_fold(wanted).split()) - _NOISE
    theirs = set(_fold(found).split()) - _NOISE
    return bool(ours) and bool(theirs) and (ours <= theirs or theirs <= ours)


def _decoded(content: Any) -> str | None:
    """Text that arrives as base64."""
    if not isinstance(content, str) or not content:
        return None
    try:
        return base64.b64decode(content).decode("utf-8", errors="replace")
    except ValueError:
        return None


def _without_credits(lines: list[Json], name: str, artist: str) -> list[Json]:
    """Drop what KuGou puts around the words: an opening "Title - Artist" and labelled credits."""
    kept: list[Json] = []
    for index, line in enumerate(lines):
        text = line["text"]
        if _LABELLED.match(text):
            continue
        if index < 3 and " - " in text:
            title, _, by = text.rpartition(" - ")
            if _same_title(title, name) and _same_artist(artist, by):
                continue
        kept.append(line)
    return kept


def _translated(lines: list[Json], name: str, artist: str) -> bool:
    """Whether the words are in Chinese, Japanese or Korean writing when the song is not."""
    if _CJK.search(name) or _CJK.search(artist):
        return False
    sung = [line["text"] for line in lines if line["text"]]
    return bool(sung) and sum(1 for text in sung if _CJK.search(text)) > len(sung) * 0.3


# ------------------------------------------------------------------ sources


async def lrclib(http: aiohttp.ClientSession, *, name: str, artist: str, album: str, duration_ms: int) -> Json | None:
    """Match a recording on LRCLIB by title, artist, album and length."""
    seconds = round(duration_ms / 1000)
    if not 1 <= seconds <= 3600:
        return None
    query = {"track_name": name, "artist_name": artist, "duration": str(seconds)}
    if album:
        query["album_name"] = album
    rows: list[Any] = []
    try:
        async with http.get(f"{_LRCLIB}/get", params=query, headers=_HEADERS, timeout=_TIMEOUT) as r:
            if r.status == 200:
                found = parse_lrclib(await r.json(content_type=None))
                if found is not None:
                    return found
            elif r.status not in {400, 404}:
                return None
        # The exact lookup is strict about album and length; search too, with and without
        # what the catalogue appended to the title.
        for title in dict.fromkeys((name, clean_title(name))):
            search = {"track_name": title, "artist_name": artist}
            async with http.get(f"{_LRCLIB}/search", params=search, headers=_HEADERS, timeout=_TIMEOUT) as r:
                if r.status != 200:
                    continue
                answer = await r.json(content_type=None)
            if isinstance(answer, list):
                rows.extend(row for row in answer if isinstance(row, dict))
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return None
    close = [
        row
        for row in rows
        if isinstance(row.get("duration"), (int, float)) and abs(row["duration"] - seconds) <= 3
    ]
    close.sort(key=lambda row: (not row.get("syncedLyrics"), abs(row["duration"] - seconds)))
    for row in close:
        found = parse_lrclib(row)
        if found is not None:
            return found
    # Another recording of the same song (the studio take of a live track): the words still
    # hold, the timings do not.
    for row in rows:
        if _same_title(row.get("trackName"), name) and _same_artist(artist, row.get("artistName")):
            found = parse_lrclib(row, timed=False)
            if found is not None:
                return found
    return None


async def kugou(http: aiohttp.ClientSession, *, name: str, artist: str, album: str, duration_ms: int) -> Json | None:
    """Timed lyrics from KuGou, only for the same title, artist and length.

    KuGou keeps several transcriptions of one song. A translation into Chinese of a song
    that is not Chinese is passed over. One made by a machine is used only when none made
    by a person is there, and its credit says so.
    """
    if duration_ms <= 0:
        return None
    query = {
        "ver": "1",
        "man": "yes",
        "client": "mobi",
        "keyword": f"{artist} - {clean_title(name)}",
        "duration": str(duration_ms),
        "hash": "",
    }
    machine: Json | None = None
    try:
        async with http.get(_KUGOU_SEARCH, params=query, headers=_HEADERS, timeout=_TIMEOUT) as r:
            if r.status != 200:
                return None
            answer = await r.json(content_type=None)
        rows = answer.get("candidates") if isinstance(answer, dict) else None
        tries = 0
        for row in rows if isinstance(rows, list) else []:
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("duration"), (int, float))
                or abs(row["duration"] - duration_ms) > 3000
                or not _same_title(row.get("song"), name)
                or not _same_artist(artist, row.get("singer"))
            ):
                continue
            if tries == _KUGOU_TRIES:
                break
            tries += 1
            params = {
                "ver": "1",
                "client": "pc",
                "id": str(row.get("id")),
                "accesskey": str(row.get("accesskey")),
                "fmt": "lrc",
                "charset": "utf8",
            }
            async with http.get(_KUGOU_LYRIC, params=params, headers=_HEADERS, timeout=_TIMEOUT) as r:
                if r.status != 200:
                    continue
                detail = await r.json(content_type=None)
            text = _decoded(detail.get("content") if isinstance(detail, dict) else None)
            found = from_text(text, SOURCES["kugou"])
            if found is None or not found["synced"]:
                continue
            found["lines"] = _without_credits(found["lines"], name, artist)
            if len(found["lines"]) < 2 or _translated(found["lines"], name, artist):
                continue
            if text is not None and _MACHINE.search(text):
                machine = machine or {**found, "provider": f"{SOURCES['kugou']} (transcrição automática)"}
                continue
            return found
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return machine
    return machine


async def netease(http: aiohttp.ClientSession, *, name: str, artist: str, album: str, duration_ms: int) -> Json | None:
    """Timed lyrics from NetEase Cloud Music, only for the same title, artist and length."""
    form = {"s": f"{clean_title(name)} {artist}", "type": "1", "limit": "10", "offset": "0"}
    try:
        async with http.post(f"{_NETEASE}/search/get", data=form, headers=_HEADERS, timeout=_TIMEOUT) as r:
            if r.status != 200:
                return None
            answer = await r.json(content_type=None)
        result = answer.get("result") if isinstance(answer, dict) else None
        songs = result.get("songs") if isinstance(result, dict) else None
        for song in songs if isinstance(songs, list) else []:
            if not isinstance(song, dict) or not isinstance(song.get("duration"), (int, float)):
                continue
            names = " ".join(
                str(item.get("name") or "") for item in song.get("artists") or [] if isinstance(item, dict)
            )
            if (
                abs(song["duration"] - duration_ms) > 3000
                or not _same_title(song.get("name"), name)
                or not _same_artist(artist, names)
            ):
                continue
            params = {"id": str(song.get("id")), "lv": "1", "kv": "1", "tv": "-1"}
            async with http.get(f"{_NETEASE}/song/lyric", params=params, headers=_HEADERS, timeout=_TIMEOUT) as r:
                if r.status != 200:
                    continue
                detail = await r.json(content_type=None)
            lrc = detail.get("lrc") if isinstance(detail, dict) else None
            found = from_text(lrc.get("lyric") if isinstance(lrc, dict) else None, SOURCES["netease"])
            if found is not None:
                return found
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return None
    return None


async def lyrics_ovh(http: aiohttp.ClientSession, *, name: str, artist: str, album: str, duration_ms: int) -> Json | None:
    """Plain text from lyrics.ovh, which looks a song up by artist and title alone."""
    for title in dict.fromkeys((name, clean_title(name))):
        url = f"{_OVH}/{quote(artist, safe='')}/{quote(title, safe='')}"
        try:
            async with http.get(url, headers=_HEADERS, timeout=_TIMEOUT) as r:
                if r.status != 200:
                    continue
                answer = await r.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return None
        text = answer.get("lyrics") if isinstance(answer, dict) else None
        if not isinstance(text, str) or not text.strip():
            continue
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Some answers open with a line naming the song and are double spaced throughout.
        text = re.sub(r"^Paroles de la chanson [^\n]*\n", "", text)
        if text.count("\n\n") > text.count("\n") * 0.4:
            text = text.replace("\n\n", "\n")
        return {"synced": False, "provider": SOURCES["lyricsovh"], "lines": _plain(text)}
    return None


_FETCH: dict[str, Callable[..., Awaitable[Json | None]]] = {
    "lrclib": lrclib,
    "kugou": kugou,
    "netease": netease,
    "lyricsovh": lyrics_ovh,
}


async def public_lyrics(
    http: aiohttp.ClientSession,
    *,
    name: str,
    artist: str,
    album: str,
    duration_ms: int,
    sources: Iterable[str] = tuple(SOURCES),
    plain: Json | None = None,
) -> Json | None:
    """Timed lyrics from the first source that has them; failing that, the first plain text.

    `plain` is untimed text already in hand (Spotify's, or the file's own). It wins over any
    other untimed text, so a source that only has plain text is not asked when it is given.
    """
    if not name or not artist:
        return plain
    wanted = set(sources)
    for key in SOURCES:
        if key not in wanted or (key == "lyricsovh" and plain is not None):
            continue
        found = await _FETCH[key](http, name=name, artist=artist, album=album, duration_ms=duration_ms)
        if found is None:
            continue
        if found["synced"]:
            return found
        plain = plain or found
    return plain


class LyricsStore:
    """Keep fetched lyrics on disk so a replayed track shows them instantly."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, track_id: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9]", "", track_id)[:64] or "unknown"
        return self.folder / f"{safe}.json"

    def load(self, track_id: str) -> Json | None:
        try:
            data = json.loads(self._path(track_id).read_text("utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and isinstance(data.get("lines"), list) else None

    def save(self, track_id: str, lyrics: Json) -> None:
        try:
            self._path(track_id).write_text(json.dumps(lyrics, ensure_ascii=False), "utf-8")
        except OSError:
            pass
