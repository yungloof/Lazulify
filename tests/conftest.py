"""What every test runs with: a throwaway home, a throwaway music folder, and no way out.

Nothing here may reach the user's own data. ``LAZULIFY_HOME`` and the default music folder
point inside pytest's temporary folder for every test, and any attempt to leave the machine
(a name lookup, a connection, opening the Spotify catalogue, signing in) fails the test.
"""

from __future__ import annotations

import asyncio
import base64
import os
import shutil
import socket
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

Json = dict[str, Any]

FFMPEG = shutil.which("ffmpeg")
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}

#: A one-pixel PNG, used wherever a test needs "some picture".
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)

_CODECS: dict[str, list[str]] = {
    "mp3": ["-c:a", "libmp3lame", "-b:a", "32k"],
    "flac": ["-c:a", "flac"],
    "ogg": ["-c:a", "libvorbis"],
    "m4a": ["-c:a", "aac", "-b:a", "32k"],
    "wav": ["-c:a", "pcm_s16le"],
}


# ----------------------------------------------------------------- isolation


@pytest.fixture(scope="session", autouse=True)
def _session_home(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """A home for anything that runs outside a single test, and a tripwire for the real one."""
    real_music = Path.home() / "Music" / "Lazulify"
    was_there = real_music.exists()
    before = os.environ.get("LAZULIFY_HOME")
    os.environ["LAZULIFY_HOME"] = str(tmp_path_factory.mktemp("lazulify-session-home"))
    yield
    if before is None:
        os.environ.pop("LAZULIFY_HOME", None)
    else:
        os.environ["LAZULIFY_HOME"] = before
    assert was_there or not real_music.exists(), "a test created the user's real music folder"


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point Lazulify's data folder and its default music folder inside ``tmp_path``."""
    from lazulify import sources

    folder = tmp_path / "home"
    monkeypatch.setenv("LAZULIFY_HOME", str(folder))
    monkeypatch.delenv("SPOTIFY_COOKIE", raising=False)
    monkeypatch.setattr(sources, "DEFAULT_FOLDER", tmp_path / "default-music")
    return folder


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Refuse anything that is not loopback, and fail the test that asked for it."""
    import spotapi

    attempts: list[str] = []

    def local(host: object) -> bool:
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        if host is None or host == "":
            return True
        return isinstance(host, str) and (host.lower() in _LOOPBACK or host.startswith("127."))

    def check(address: object) -> None:
        host = address[0] if isinstance(address, tuple) and address else None
        if isinstance(address, tuple) and not local(host):
            attempts.append(f"connect {host}")
            raise OSError(f"network is off in tests (connect to {host})")

    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not local(host):
            attempts.append(f"lookup {host}")
            raise socket.gaierror(socket.EAI_NONAME, f"network is off in tests (lookup of {host})")
        return real_getaddrinfo(host, *args, **kwargs)

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def connect(self: socket.socket, address: Any) -> Any:
        check(address)
        return real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> Any:
        check(address)
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)

    # asyncio connects through the event loop, not through socket.connect.
    loops: list[type] = [asyncio.selector_events.BaseSelectorEventLoop]
    try:
        from asyncio import proactor_events

        loops.append(proactor_events.BaseProactorEventLoop)
    except ImportError:  # pragma: no cover - not on this platform
        pass

    def guard(loop_class: type) -> None:
        real = loop_class.sock_connect

        async def sock_connect(self: Any, sock: Any, address: Any) -> Any:
            check(address)
            return await real(self, sock, address)

        monkeypatch.setattr(loop_class, "sock_connect", sock_connect)

    for loop_class in loops:
        guard(loop_class)

    # SpotAPI has its own HTTP client, so its two ways in are closed by name.
    async def no_catalogue(self: Any) -> Any:
        attempts.append("spotapi.Catalogue")
        raise RuntimeError("network is off in tests (Spotify catalogue)")

    async def no_sign_in(*_args: Any, **_kwargs: Any) -> Any:
        attempts.append("spotapi.AsyncClient.from_cookies")
        raise RuntimeError("network is off in tests (Spotify sign-in)")

    monkeypatch.setattr(spotapi.Catalogue, "__aenter__", no_catalogue)
    monkeypatch.setattr(spotapi.AsyncClient, "from_cookies", staticmethod(no_sign_in))

    yield attempts
    assert not attempts, f"the test tried to reach the network: {attempts}"


# -------------------------------------------------------------------- folders


@pytest.fixture
def music_dir(tmp_path: Path) -> Path:
    """An empty music folder for this test."""
    folder = tmp_path / "music"
    folder.mkdir()
    return folder


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Catch the call that would open the system's file manager; nothing is really opened."""
    calls: list[str] = []
    monkeypatch.setattr(os, "startfile", lambda folder: calls.append(str(folder)), raising=False)
    if sys.platform != "win32":  # elsewhere the folder is opened with "open" or "xdg-open"
        monkeypatch.setattr(subprocess, "Popen", lambda command, *_a, **_k: calls.append(str(command[-1])))
    return calls


@pytest.fixture
def settings(music_dir: Path) -> Any:
    """Settings kept in the temporary home, already pointing at the temporary music folder."""
    from lazulify.config import Settings

    made = Settings()
    made.set("music_dir", str(music_dir))
    return made


# ---------------------------------------------------------------------- audio


@pytest.fixture(scope="session")
def tones(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """One second of a sine wave in each format ffmpeg can write here, made once per run."""
    if FFMPEG is None:
        pytest.skip("ffmpeg is not on PATH")
    folder = tmp_path_factory.mktemp("tones")
    made: dict[str, Path] = {}
    for suffix, codec in _CODECS.items():
        target = folder / f"tone.{suffix}"
        command = [
            FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-ac", "1", "-ar", "22050", "-map_metadata", "-1", *codec, str(target),
        ]  # fmt: skip
        try:
            done = subprocess.run(command, capture_output=True, timeout=60, check=False)  # noqa: S603
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0 and target.is_file() and target.stat().st_size > 0:
            made[suffix] = target
    return made


@pytest.fixture
def tone(tones: dict[str, Path], music_dir: Path) -> Callable[[str], Path]:
    """Put a fresh copy of a generated file in the music folder: ``tone("Álbum/01 Nome.mp3")``."""

    def make(relative: str) -> Path:
        suffix = relative.rsplit(".", 1)[-1].lower()
        if suffix not in tones:
            pytest.skip(f"this ffmpeg cannot write .{suffix}")
        target = music_dir.joinpath(*relative.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tones[suffix], target)
        return target

    return make


def _pair(value: int | str) -> tuple[int, int]:
    first, _, total = str(value).partition("/")
    return int(first), int(total or 0)


def tag_file(
    path: Path,
    *,
    title: str | None = None,
    artist: str | list[str] | None = None,
    album: str | None = None,
    album_artist: str | None = None,
    number: int | str | None = None,
    disc: int | str | None = None,
    date: str | None = None,
    lyrics: str | None = None,
    lyrics_key: str = "lyrics",
    cover: bytes | None = None,
) -> None:
    """Write tags with mutagen, in whatever way the file's format keeps them."""
    suffix = path.suffix.lower()
    names = [artist] if isinstance(artist, str) else artist
    if suffix == ".mp3":
        from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TPE2, TPOS, TRCK, USLT, ID3NoHeaderError

        try:
            frames = ID3(path)
        except ID3NoHeaderError:
            frames = ID3()
        if title:
            frames.add(TIT2(encoding=3, text=[title]))
        if names:
            frames.add(TPE1(encoding=3, text=names))
        if album:
            frames.add(TALB(encoding=3, text=[album]))
        if album_artist:
            frames.add(TPE2(encoding=3, text=[album_artist]))
        if number is not None:
            frames.add(TRCK(encoding=3, text=[str(number)]))
        if disc is not None:
            frames.add(TPOS(encoding=3, text=[str(disc)]))
        if date:
            frames.add(TDRC(encoding=3, text=[date]))
        if lyrics:
            frames.add(USLT(encoding=3, lang="por", desc="", text=lyrics))
        if cover:
            frames.add(APIC(encoding=3, mime="image/png", type=3, desc="capa", data=cover))
        frames.save(path)
        return
    if suffix == ".m4a":
        from mutagen.mp4 import MP4, MP4Cover

        atoms = MP4(path)
        if title:
            atoms["\xa9nam"] = [title]
        if names:
            atoms["\xa9ART"] = names
        if album:
            atoms["\xa9alb"] = [album]
        if album_artist:
            atoms["aART"] = [album_artist]
        if number is not None:
            atoms["trkn"] = [_pair(number)]
        if disc is not None:
            atoms["disk"] = [_pair(disc)]
        if date:
            atoms["\xa9day"] = [date]
        if lyrics:
            atoms["\xa9lyr"] = [lyrics]
        if cover:
            atoms["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_PNG)]
        atoms.save()
        return
    import mutagen
    from mutagen.flac import FLAC, Picture

    comments = mutagen.File(path)
    assert comments is not None, f"mutagen cannot open {path.name}"
    if comments.tags is None:
        comments.add_tags()
    if title:
        comments["title"] = [title]
    if names:
        comments["artist"] = names
    if album:
        comments["album"] = [album]
    if album_artist:
        comments["albumartist"] = [album_artist]
    if number is not None:
        comments["tracknumber"] = [str(number)]
    if disc is not None:
        comments["discnumber"] = [str(disc)]
    if date:
        comments["date"] = [date]
    if lyrics:
        comments[lyrics_key] = [lyrics]
    if cover:
        picture = Picture()
        picture.type = 3
        picture.mime = "image/png"
        picture.data = cover
        if isinstance(comments, FLAC):
            comments.add_picture(picture)
        else:
            comments["metadata_block_picture"] = [base64.b64encode(picture.write()).decode("ascii")]
    comments.save()


@pytest.fixture
def tag() -> Callable[..., None]:
    return tag_file


@pytest.fixture
def png() -> bytes:
    """A real (one-pixel) picture."""
    return PNG


# ----------------------------------------------------------- Spotify's answers


def artist_overview_payload(ident: str = "A1", name: str = "Banda Fictícia") -> Json:
    """One artist's overview as Spotify sends it (camelCase), cut down to what Lazulify reads.

    Hand-made: the names are invented and the image addresses use the reserved ``.test`` domain.
    """

    def pictures(stem: str, *widths: int) -> list[Json]:
        return [{"url": f"https://img.test/{stem}-{width}.jpg", "width": width, "height": width} for width in widths]

    def release(album: str, title: str, kind: str = "ALBUM") -> Json:
        return {
            "uri": f"spotify:album:{album}",
            "name": title,
            "type": kind,
            "date": {"year": 2021},
            "coverArt": {"sources": pictures(album.lower(), 64, 300, 640)},
        }

    uri = f"spotify:artist:{ident}"
    return {
        "__typename": "Artist",
        "id": ident,
        "uri": uri,
        "saved": False,
        "profile": {
            "name": name,
            "biography": {"type": "AUTOBIOGRAPHY", "text": 'Uma <a href="spotify:artist:x">banda</a> que n&atilde;o existe.'},
        },
        "onPlatformReputationTrait": {"verification": {"isVerified": True}},
        "visuals": {
            "avatarImage": {
                "sources": pictures("rosto", 160, 320, 640),
                "extractedColors": {"colorDark": {"hex": "#0A0F2C"}},
            }
        },
        "headerImage": {
            "data": {
                "sources": [
                    {"url": f"https://img.test/topo-{width}.jpg", "maxWidth": width, "maxHeight": width // 2}
                    for width in (640, 1500, 2660)
                ]
            }
        },
        "stats": {
            "followers": 1234,
            "monthlyListeners": 5678,
            "worldRank": 0,
            "topCities": {"items": [{"city": "Cidade Inventada", "country": "BR", "numberOfListeners": 99}]},
        },
        "discography": {
            "topTracks": {
                "items": [
                    {
                        "uid": "t1",
                        "track": {
                            "id": "T1",
                            "uri": "spotify:track:T1",
                            "name": "Faixa Um",
                            "playcount": "4321",
                            "discNumber": 1,
                            "duration": {"totalMilliseconds": 180_000},
                            "contentRating": {"label": "EXPLICIT"},
                            "playability": {"playable": True},
                            "artists": {
                                "items": [
                                    {"uri": uri, "profile": {"name": name}},
                                    {"uri": "spotify:artist:A9", "profile": {"name": "Convidada"}},
                                ]
                            },
                            "albumOfTrack": {"uri": "spotify:album:AL1", "coverArt": {"sources": pictures("al1", 64, 300, 640)}},
                        },
                    },
                    {
                        "uid": "t2",
                        "track": {
                            "id": "T2",
                            "uri": "spotify:track:T2",
                            "name": "Faixa Dois",
                            "playcount": "99",
                            "duration": {"totalMilliseconds": 60_000},
                            "contentRating": {"label": "NONE"},
                        },
                    },
                ]
            },
            "popularReleasesAlbums": {"items": [release("AL1", "Disco Azul")]},
            "albums": {"items": [{"releases": {"items": [release("AL1", "Disco Azul")]}}]},
            "singles": {"items": [{"releases": {"items": [release("S1", "Compacto", "SINGLE")]}}]},
            "compilations": {"items": []},
        },
        "relatedContent": {
            "relatedArtists": {
                "items": [
                    {
                        "uri": f"spotify:artist:R{number}",
                        "profile": {"name": f"Vizinhos Imaginários {number}"},
                        "visuals": {"avatarImage": {"sources": pictures(f"r{number}", 160, 320, 640)}},
                    }
                    for number in range(1, 15)
                ]
            }
        },
    }


@pytest.fixture
def overview_of() -> Callable[..., Json]:
    return artist_overview_payload


# -------------------------------------------------------------- lyric sources


class FakeSources:
    """Stand-ins for every public lyric source: each answers from a table and is recorded."""

    def __init__(self) -> None:
        self.answers: dict[str, Any] = {}
        self.asked: list[str] = []
        self.requests: list[Json] = []

    def fetcher(self, key: str) -> Callable[..., Awaitable[Json | None]]:
        async def fetch(http: Any, **wanted: Any) -> Json | None:
            self.asked.append(key)
            self.requests.append({"source": key, "http": http, **wanted})
            answer = self.answers.get(key)
            return answer(**wanted) if callable(answer) else answer

        return fetch


@pytest.fixture
def fake_sources(monkeypatch: pytest.MonkeyPatch) -> FakeSources:
    """Replace every entry of ``lyrics._FETCH``, whatever sources exist, so none is real."""
    from lazulify import lyrics

    fakes = FakeSources()
    for key in set(lyrics.SOURCES) | set(lyrics._FETCH):
        monkeypatch.setitem(lyrics._FETCH, key, fakes.fetcher(key))
    return fakes


# ------------------------------------------------------------------------ app


class Api:
    """The running app, its core, and a client that talks to it as the interface would."""

    def __init__(self, client: Any, core: Any, port: int) -> None:
        self.client = client
        self.core = core
        self.port = port
        self.origin = f"http://127.0.0.1:{port}"

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.client.get(path, **kwargs)

    def post(self, path: str, body: Any = None, **kwargs: Any) -> Any:
        return self.client.post(path, json={} if body is None else body, **kwargs)

    async def json(self, path: str, body: Any = None, *, status: int = 200) -> Any:
        """GET (or POST when a body is given) and return the JSON, checking the status."""
        request = self.get(path) if body is None else self.post(path, body)
        async with request as response:
            assert response.status == status, await response.text()
            return await response.json()


@pytest.fixture
async def make_api(home: Path, music_dir: Path) -> AsyncIterator[Callable[..., Awaitable[Api]]]:
    """Start the app on loopback. ``demo`` picks the simulated player or no player at all."""
    from aiohttp.test_utils import TestClient, TestServer, unused_port

    from lazulify.config import data_dir
    from lazulify.server import create_app
    from lazulify.service import Core

    clients: list[Any] = []

    async def make(*, demo: bool = True, dev: bool = False) -> Api:
        assert data_dir() == home, "the app must never start on the user's real data folder"
        core = Core(demo=demo)
        core.settings.set("music_dir", str(music_dir))
        port = unused_port()
        client = TestClient(TestServer(create_app(core, port=port, dev=dev), host="127.0.0.1", port=port))
        clients.append(client)
        await client.start_server()
        return Api(client, core, port)

    yield make
    for client in clients:
        await client.close()


@pytest.fixture
async def api(make_api: Callable[..., Awaitable[Api]]) -> Api:
    """The app in demonstration mode: no account, simulated player."""
    return await make_api()
