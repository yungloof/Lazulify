"""The HTTP surface, through aiohttp's test client, for the routes that need no network.

The app runs on loopback with a temporary home and a temporary music folder. Routes that
read Spotify's catalogue (home, search with a query, album, artist, playlist, charts) and
the sign-in routes are not exercised here; ``conftest.py`` fails any test that reaches out.
Every lyric line is made up.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from spotapi.types import HTTPError, SpotAPIError
from yarl import URL

from lazulify import lyrics, sources, tags
from lazulify.config import WEB_DIR, Settings
from lazulify.service import Core

Json = dict[str, Any]
Tone = Callable[[str], Path]
Tag = Callable[..., None]

TIMED = "[00:01.00]O relógio da cozinha aprendeu a nadar\n[00:04.00]Guardei três nuvens na gaveta do meio"
PLAIN = "O relógio da cozinha aprendeu a nadar\nGuardei três nuvens na gaveta do meio"
JSON = {"Content-Type": "application/json"}


def switches(state: Json) -> dict[str, bool]:
    return {item["id"]: item["on"] for item in state["sources"]}


def known_track(ident: str, name: str = "Mapa de Papel", duration_ms: int = 200_000) -> Json:
    """A track as the catalogue would have described it, so nothing has to be looked up."""
    return {
        "type": "track",
        "uri": f"spotify:track:{ident}",
        "id": ident,
        "name": name,
        "artists": [{"name": "Banda Fictícia", "uri": "spotify:artist:A1"}],
        "album": {"name": "Disco Azul", "uri": "spotify:album:AL1"},
        "image": "https://img.test/capa-300.jpg",
        "image_lg": "https://img.test/capa-640.jpg",
        "color": None,
        "duration_ms": duration_ms,
        "explicit": False,
        "playable": True,
    }


def found_lyrics(provider: str, *, synced: bool = True) -> Json:
    return {
        "synced": synced,
        "provider": provider,
        "lines": [
            {"t": 1000 if synced else None, "text": "Uma linha inventada"},
            {"t": 3000 if synced else None, "text": "Outra linha inventada"},
        ],
    }


# -------------------------------------------------------------- lyric sources


async def test_lyric_sources_are_listed_in_order_and_start_on(api: Any) -> None:
    async with api.get("/api/lyric-sources") as response:
        assert response.status == 200
        assert response.content_type == "application/json"
        assert response.headers["Cache-Control"] == "no-store"
        state = await response.json()
    assert state == {"sources": [{"id": key, "name": name, "on": True} for key, name in lyrics.SOURCES.items()]}
    assert state["sources"][0]["id"] == "lrclib"
    assert state["sources"][-1]["id"] == "lyricsovh"


async def test_lyric_source_can_be_turned_off_and_on(api: Any, home: Path) -> None:
    state = await api.json("/api/lyric-sources", {"id": "lrclib", "on": False})
    assert switches(state) == {key: key != "lrclib" for key in lyrics.SOURCES}
    assert [item["id"] for item in state["sources"]] == list(lyrics.SOURCES)  # off, but still listed in place
    assert await api.json("/api/lyric-sources") == state
    assert api.core.lyric_sources() == [key for key in lyrics.SOURCES if key != "lrclib"]

    # The choice is kept for the next run, in the temporary home and nowhere else.
    assert (home / "settings.json").is_file()
    assert Core(demo=True).lyric_sources_state() == state

    state = await api.json("/api/lyric-sources", {"id": "lyricsovh", "on": False})
    assert switches(state) == {key: key not in {"lrclib", "lyricsovh"} for key in lyrics.SOURCES}
    state = await api.json("/api/lyric-sources", {"id": "lrclib", "on": True})
    assert switches(state) == {key: key != "lyricsovh" for key in lyrics.SOURCES}
    state = await api.json("/api/lyric-sources", {"id": "lyricsovh"})  # without "on", it means on
    assert all(switches(state).values())


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"id": "genius", "on": False}, "Fonte de letra desconhecida."),
        ({"id": "", "on": True}, "Fonte de letra desconhecida."),
        ({"on": False}, "Fonte de letra desconhecida."),
        ({}, "Fonte de letra desconhecida."),
        ({"id": 7}, "Fonte de letra desconhecida."),
        ({"id": None}, "Fonte de letra desconhecida."),
        ({"id": ["lrclib"]}, "Pedido inválido."),
        ({"id": {"lrclib": True}}, "Pedido inválido."),
        (["lrclib"], "Pedido inválido."),
        ("lrclib", "Pedido inválido."),
        (7, "Pedido inválido."),
    ],
)
async def test_an_unknown_lyric_source_answers_400(api: Any, body: Any, message: str) -> None:
    async with api.client.post("/api/lyric-sources", json=body) as response:
        assert response.status == 400
        assert await response.json() == {"error": "bad_request", "message": message}
    assert all(switches(await api.json("/api/lyric-sources")).values())  # nothing changed


async def test_a_body_that_is_not_json_answers_400(api: Any) -> None:
    async with api.client.post("/api/lyric-sources", data=b"{ isto nao e json", headers=JSON) as response:
        assert response.status == 400
        assert await response.json() == {"error": "bad_request", "message": "Pedido inválido."}
    async with api.client.post("/api/lyric-sources", headers=JSON) as response:  # no body at all
        assert response.status == 400
        assert (await response.json())["message"] == "Fonte de letra desconhecida."


# ---------------------------------------------------------------- the guard


async def test_guard_accepts_the_apps_own_addresses(api: Any) -> None:
    for host in (f"127.0.0.1:{api.port}", f"localhost:{api.port}", f"LOCALHOST:{api.port}"):
        async with api.get("/api/lyric-sources", headers={"Host": host}) as response:
            assert response.status == 200, host
    for origin in (
        f"http://127.0.0.1:{api.port}",
        f"http://localhost:{api.port}",
        f"http://localhost:{api.port}/",
        f"HTTP://LocalHost:{api.port}",
    ):
        async with api.get("/api/lyric-sources", headers={"Origin": origin}) as response:
            assert response.status == 200, origin
        async with api.post("/api/lyric-sources", {"id": "lrclib"}, headers={"Origin": origin}) as response:
            assert response.status == 200, origin


@pytest.mark.parametrize(
    "host",
    [
        "evil.test",
        "evil.test:{port}",
        "127.0.0.1",
        "localhost",
        "127.0.0.1:{other}",
        "localhost:{other}",
        "127.0.0.1.evil.test:{port}",
        "[::1]:{port}",
        "0.0.0.0:{port}",
    ],
)
async def test_guard_refuses_a_foreign_host(api: Any, host: str) -> None:
    """What stops a page that rebinds its own name to 127.0.0.1."""
    header = host.format(port=api.port, other=api.port + 1)
    for path in ("/api/lyric-sources", "/", "/ws", "/media/a.mp3", "/art/x"):
        async with api.get(path, headers={"Host": header}) as response:
            assert response.status == 403, path
            assert await response.json() == {"error": "forbidden", "message": "Host não permitido."}
    async with api.post("/api/lyric-sources", {"id": "lrclib", "on": False}, headers={"Host": header}) as response:
        assert response.status == 403
    assert all(switches(await api.json("/api/lyric-sources")).values())


@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.test",
        "https://evil.test",
        "null",
        "",
        "http://127.0.0.1",
        "https://127.0.0.1:{port}",
        "http://127.0.0.1:{other}",
        "http://localhost:5173",
        "http://127.0.0.1:{port}.evil.test",
        "file://",
    ],
)
async def test_guard_refuses_a_foreign_origin(api: Any, origin: str) -> None:
    header = {"Origin": origin.format(port=api.port, other=api.port + 1)}
    for path in ("/api/lyric-sources", "/api/recents", "/ws", "/"):
        async with api.get(path, headers=header) as response:
            assert response.status == 403, path
            assert await response.json() == {"error": "forbidden", "message": "Origem não permitida."}
    async with api.post("/api/lyric-sources", {"id": "lrclib", "on": False}, headers=header) as response:
        assert response.status == 403
    assert all(switches(await api.json("/api/lyric-sources")).values())


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
async def test_guard_refuses_writes_the_browser_says_came_from_elsewhere(api: Any, site: str) -> None:
    async with api.post("/api/lyric-sources", {"id": "lrclib", "on": False}, headers={"Sec-Fetch-Site": site}) as response:
        assert response.status == 403
        assert (await response.json())["error"] == "forbidden"
    assert all(switches(await api.json("/api/lyric-sources")).values())


@pytest.mark.parametrize("site", ["same-origin", "none"])
async def test_guard_accepts_writes_from_the_app_itself(api: Any, site: str) -> None:
    async with api.post("/api/lyric-sources", {"id": "lrclib", "on": False}, headers={"Sec-Fetch-Site": site}) as response:
        assert response.status == 200


@pytest.mark.parametrize(
    "kwargs",
    [
        {"data": {"id": "lrclib", "on": "false"}},  # a form, as a cross-site page could send
        {"data": b'{"id":"lrclib","on":false}', "headers": {"Content-Type": "text/plain"}},
        {"data": b'{"id":"lrclib","on":false}', "headers": {"Content-Type": "application/x-www-form-urlencoded"}},
        {"data": b'{"id":"lrclib","on":false}'},
        {},
    ],
    ids=["form", "text", "urlencoded", "untyped", "empty"],
)
async def test_guard_wants_writes_as_json(api: Any, kwargs: Json) -> None:
    for path in ("/api/lyric-sources", "/api/local/folder", "/api/player/pause", "/api/library/save"):
        async with api.client.post(path, **kwargs) as response:
            assert response.status == 415, path
            assert await response.json() == {"error": "unsupported", "message": "Envie JSON."}
    assert all(switches(await api.json("/api/lyric-sources")).values())


async def test_guard_accepts_json_with_a_charset(api: Any) -> None:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    async with api.client.post("/api/lyric-sources", data=b'{"id":"lrclib","on":false}', headers=headers) as response:
        assert response.status == 200
        assert switches(await response.json())["lrclib"] is False


async def test_guard_applies_to_every_way_of_writing(api: Any) -> None:
    for method in ("put", "patch", "delete"):
        async with getattr(api.client, method)("/api/lyric-sources", data=b"x") as response:
            assert response.status == 415, method


async def test_dev_mode_also_accepts_the_vite_server(make_api: Callable[..., Awaitable[Any]]) -> None:
    plain, dev = await make_api(), await make_api(dev=True)
    for port in (5173, 5174):
        for headers in ({"Host": f"localhost:{port}"}, {"Host": f"127.0.0.1:{port}"}, {"Origin": f"http://localhost:{port}"}):
            async with dev.get("/api/lyric-sources", headers=headers) as response:
                assert response.status == 200, headers
            async with plain.get("/api/lyric-sources", headers=headers) as response:
                assert response.status == 403, headers
    async with dev.get("/api/lyric-sources", headers={"Origin": "http://evil.test"}) as response:
        assert response.status == 403


# ------------------------------------------------------------ pages and files


async def test_index_page_comes_with_its_content_policy(api: Any) -> None:
    async with api.get("/") as response:
        assert response.status == 200
        assert response.content_type == "text/html"
        policy = response.headers["Content-Security-Policy"]
        assert "default-src 'self'" in policy and "frame-ancestors 'none'" in policy
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Cache-Control"] == "no-cache"
        assert "<" in await response.text()


async def test_built_assets_may_be_cached_for_good(api: Any) -> None:
    assets = sorted(path for path in (WEB_DIR / "assets").glob("*") if path.is_file()) if (WEB_DIR / "assets").is_dir() else []
    if not assets:
        pytest.skip("the interface has not been built")
    async with api.get(f"/assets/{assets[0].name}") as response:
        assert response.status == 200
        assert response.headers["Cache-Control"] == "public, max-age=31536000, immutable"


async def test_unknown_addresses_answer_404(api: Any) -> None:
    for path in ("/api/nao-existe", "/nao-existe", "/api/lyric-sources/extra"):
        async with api.get(path) as response:
            assert response.status == 404, path
    async with api.post("/api/recents") as response:  # a route that only reads
        assert response.status == 405


# ----------------------------------------------- without an account or network


@pytest.mark.parametrize("demo", [True, False])
async def test_recents_without_an_account_is_empty(make_api: Callable[..., Awaitable[Any]], demo: bool) -> None:
    api = await make_api(demo=demo)
    async with api.get("/api/recents") as response:
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert await response.json() == {"items": [], "account": False}


@pytest.mark.parametrize("path", ["/api/search", "/api/search?q=", "/api/search?q=%20%20"])
async def test_an_empty_search_asks_nobody(api: Any, path: str) -> None:
    assert await api.json(path) == {"query": "", "tracks": [], "artists": [], "albums": [], "playlists": []}


async def test_a_bad_stats_period_answers_400(api: Any) -> None:
    assert await api.json("/api/stats?range=sempre", status=400) == {"error": "bad_request", "message": "Período inválido."}


async def test_desktop_commands_need_the_app_window(api: Any) -> None:
    async with api.post("/api/desktop/minimize") as response:
        assert response.status == 409
        assert (await response.json())["error"] == "no_desktop"


async def test_signed_out_routes_answer_401(make_api: Callable[..., Awaitable[Any]]) -> None:
    api = await make_api(demo=False)  # no demo player and nobody signed in
    signed_out = {"error": "signed_out", "message": "Entre com sua conta do Spotify para usar isso."}
    for path in ("/api/library", "/api/liked", "/api/stats", "/api/stats?range=long_term"):
        assert await api.json(path, status=401) == signed_out, path
    writes = [
        ("/api/library/contains", {"uris": ["spotify:track:T1"]}),
        ("/api/library/save", {"uris": ["spotify:track:T1"], "saved": True}),
        ("/api/player/pause", {}),
        ("/api/player/refresh", {}),
    ]
    for path, body in writes:
        assert await api.json(path, body, status=401) == signed_out, path
    # Asking about nothing needs no account.
    assert await api.json("/api/library/contains", {"uris": []}) == {}
    assert await api.json("/api/library/save", {"uris": []}) == {"ok": True}

    snapshot = await api.json("/api/player")
    assert snapshot["status"] == "signed_out"
    assert (snapshot["demo"], snapshot["track"], snapshot["devices"], snapshot["queue"]) == (False, None, [], [])


# ----------------------------------------- the artist page, on a fake catalogue


class FakeCatalogue:
    """Stands in for the Spotify catalogue: one raw overview per artist, and nothing else."""

    def __init__(self) -> None:
        self.overviews: dict[str, Any] = {}
        self.asked: list[str] = []
        self.queries = SimpleNamespace(query=self._query)

    async def _query(self, _operation: str, variables: Json) -> Any:
        uri = variables["uri"]
        self.asked.append(uri)
        answer = self.overviews.get(uri, {"data": {"artistUnion": None}})
        if isinstance(answer, BaseException):
            raise answer
        return answer

    async def get_tracks(self, _uris: list[str]) -> list[Any]:
        return []  # no further detail about the top tracks


@pytest.fixture
def catalogue(api: Any, monkeypatch: pytest.MonkeyPatch) -> FakeCatalogue:
    """Give the running app a catalogue that answers from a table instead of from Spotify."""
    fake = FakeCatalogue()

    async def opened() -> FakeCatalogue:
        return fake

    monkeypatch.setattr(api.core, "_cat", opened)
    return fake


async def test_artist_page(api: Any, catalogue: FakeCatalogue, overview_of: Any) -> None:
    catalogue.overviews["spotify:artist:A1"] = {"data": {"artistUnion": overview_of("A1")}}
    page = await api.json("/api/artist/A1")
    assert (page["uri"], page["name"], page["verified"]) == ("spotify:artist:A1", "Banda Fictícia", True)
    assert page["header"] == "https://img.test/topo-1500.jpg"
    assert page["bio"] == "Uma banda que não existe."
    assert [track["name"] for track in page["top_tracks"]] == ["Faixa Um", "Faixa Dois"]
    assert page["top_tracks"][0]["image"] == "https://img.test/al1-300.jpg"
    assert page["top_tracks"][0]["explicit"] is True
    assert len(page["related"]) == 14
    assert page["related"][0]["image"] == "https://img.test/r1-320.jpg"
    assert catalogue.asked == ["spotify:artist:A1"]

    assert await api.json("/api/artist/A1") == page  # answered from memory
    related = await api.json("/api/artist/A1/related")
    assert related == page["related"][:12]  # nothing more is read for the related artists
    assert catalogue.asked == ["spotify:artist:A1"]


async def test_artist_page_top_tracks_take_the_cover_the_app_already_knows(
    api: Any, catalogue: FakeCatalogue, overview_of: Any
) -> None:
    catalogue.overviews["spotify:artist:A1"] = {"artistUnion": overview_of("A1")}
    api.core.tracks.put(known_track("T2", "Faixa Dois"))  # seen before, on its album
    page = await api.json("/api/artist/A1")
    bare = page["top_tracks"][1]
    assert bare["image"] == "https://img.test/capa-300.jpg"
    assert bare["album"] == {"name": "Disco Azul", "uri": "spotify:album:AL1"}


async def test_artist_page_survives_a_biography_with_no_text(api: Any, catalogue: FakeCatalogue, overview_of: Any) -> None:
    union = overview_of("A1")
    union["profile"]["biography"] = {"type": "BLURB"}
    catalogue.overviews["spotify:artist:A1"] = {"data": {"artistUnion": union}}
    page = await api.json("/api/artist/A1")
    assert (page["name"], page["bio"]) == ("Banda Fictícia", "")


async def test_artist_that_spotify_does_not_have_answers_404(api: Any, catalogue: FakeCatalogue, overview_of: Any) -> None:
    not_found = {"error": "not_found", "message": "O Spotify não encontrou esse item."}
    catalogue.overviews["spotify:artist:OUTRO"] = {"data": {"artistUnion": overview_of("A1")}}  # about somebody else
    catalogue.overviews["spotify:artist:SEMNOME"] = {"data": {"artistUnion": {"uri": "spotify:artist:SEMNOME"}}}
    for ident in ("NAOEXISTE", "OUTRO", "SEMNOME"):
        assert await api.json(f"/api/artist/{ident}", status=404) == not_found, ident
        assert await api.json(f"/api/artist/{ident}/related", status=404) == not_found, ident
    assert catalogue.asked.count("spotify:artist:NAOEXISTE") == 2  # a miss is not remembered


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (HTTPError("recusado", status_code=404), 404, "not_found"),
        (HTTPError("devagar", status_code=429), 429, "rate_limited"),
        (HTTPError("quebrou", status_code=500), 502, "spotify"),
        (HTTPError("sem resposta"), 502, "spotify"),
        (SpotAPIError("formato inesperado"), 502, "spotify"),
        (TimeoutError(), 504, "timeout"),
        (ValueError("Valor de teste inválido."), 400, "bad_request"),
        (KeyError("campo"), 400, "bad_request"),
        (RuntimeError("erro de teste, esperado"), 500, "internal"),
    ],
)
async def test_failures_reading_spotify_become_clear_answers(
    api: Any, catalogue: FakeCatalogue, failure: BaseException, status: int, code: str
) -> None:
    catalogue.overviews["spotify:artist:A1"] = failure
    answer = await api.json("/api/artist/A1", status=status)
    assert answer["error"] == code
    assert answer["message"]  # always something to show
    assert "Traceback" not in answer["message"] and "erro de teste" not in answer["message"]
    if isinstance(failure, ValueError):
        assert answer["message"] == "Valor de teste inválido."  # the app's own refusals are shown as written


# ---------------------------------------------------------------- local music


async def test_local_listing_of_an_empty_folder(api: Any, music_dir: Path) -> None:
    async with api.get("/api/local") as response:
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        listing = await response.json()
    assert listing == {
        "folder": str(music_dir),
        "default": False,
        "exists": True,
        "total": 0,
        "bytes": 0,
        "duration_ms": 0,
        "untagged": 0,
        "tracks": [],
        "damaged": [],
        "formats": sorted(set(tags.FORMATS.values())),
    }


async def test_local_listing_reports_files_it_cannot_read(api: Any, music_dir: Path) -> None:
    (music_dir / "quebrada.mp3").write_bytes(b"isto nao e audio" * 50)
    listing = await api.json("/api/local?fresh=1")
    assert listing["total"] == 0
    assert listing["damaged"] == [{"path": "quebrada.mp3", "name": "quebrada.mp3"}]


async def test_local_listing_with_music(api: Any, tone: Tone, tag: Tag, music_dir: Path) -> None:
    first = tone("Banda Fictícia - Disco Azul/01 Abertura.mp3")
    tag(first, title="Abertura", artist="Banda Fictícia", album="Disco Azul", number=1)
    tone("Solta Sem Etiqueta.ogg")
    listing = await api.json("/api/local?fresh=1")
    assert listing["total"] == 2
    assert listing["untagged"] == 1
    assert [record["name"] for record in listing["tracks"]] == ["Solta Sem Etiqueta", "Abertura"]
    record = listing["tracks"][1]
    assert record["uri"] == f"local:track:{record['id']}"
    assert record["artists"] == [{"name": "Banda Fictícia", "uri": None}]
    assert record["source"]["kind"] == "local"
    assert record["source"]["path"] == str(first)

    # A plain look is answered from memory for a moment; "fresh" walks the folder again.
    tone("Mais Uma.flac")
    assert (await api.json("/api/local"))["total"] == 2
    assert (await api.json("/api/local?fresh=1"))["total"] == 3
    assert (await api.json("/api/local"))["total"] == 3


async def test_local_folder_can_be_changed(api: Any, tmp_path: Path, music_dir: Path) -> None:
    other = tmp_path / "outra pasta"
    other.mkdir()
    (other / "quebrada.flac").write_bytes(b"")
    listing = await api.json("/api/local/folder", {"path": str(other)})
    assert listing["folder"] == str(other)
    assert listing["default"] is False
    assert listing["damaged"] == [{"path": "quebrada.flac", "name": "quebrada.flac"}]
    assert (await api.json("/api/local"))["folder"] == str(other)
    assert Settings().get("music_dir") == str(other)  # remembered, in the temporary home

    listing = await api.json("/api/local/folder", {"path": ""})  # back to the default folder
    assert listing["default"] is True
    assert listing["folder"] == str(sources.DEFAULT_FOLDER)
    assert listing["exists"] is False
    assert tmp_path in sources.DEFAULT_FOLDER.parents and not sources.DEFAULT_FOLDER.exists()
    assert (await api.json("/api/local/folder", {}))["default"] is True


@pytest.mark.parametrize(("path", "fragment"), [("musicas/minhas", "caminho completo"), ("{tmp}/nao-existe", "não existe")])
async def test_local_folder_refuses_a_bad_path(api: Any, tmp_path: Path, music_dir: Path, path: str, fragment: str) -> None:
    answer = await api.json("/api/local/folder", {"path": path.format(tmp=tmp_path)}, status=400)
    assert answer["error"] == "bad_request"
    assert fragment in answer["message"]
    assert (await api.json("/api/local"))["folder"] == str(music_dir)  # the folder before stays


async def test_local_reveal(api: Any, music_dir: Path, tmp_path: Path, opened: list[str]) -> None:
    assert await api.json("/api/local/reveal", {}) == {"ok": True}
    assert opened == [str(music_dir)]
    api.core.settings.set("music_dir", str(tmp_path / "sumiu"))
    answer = await api.json("/api/local/reveal", {}, status=400)
    assert "não existe mais" in answer["message"]
    assert opened == [str(music_dir)]


# ------------------------------------------------------------------- /media


@pytest.fixture
def fake_audio(music_dir: Path, tmp_path: Path) -> bytes:
    """Bytes with an audio name. ``/media`` serves files; it does not look inside them."""
    content = bytes(range(256)) * 8
    (music_dir / "Disco Azul").mkdir()
    (music_dir / "Disco Azul" / "01 Faixa Número Um.mp3").write_bytes(content)
    (music_dir / "solta.flac").write_bytes(content)
    (music_dir / "notas.txt").write_bytes(b"segredo")
    (tmp_path / "fora.mp3").write_bytes(b"fora da pasta")
    return content


async def test_media_serves_a_file_from_the_music_folder(api: Any, fake_audio: bytes) -> None:
    async with api.get("/media/Disco%20Azul/01%20Faixa%20N%C3%BAmero%20Um.mp3") as response:
        assert response.status == 200
        assert response.content_type == "audio/mpeg"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Cache-Control"] == "no-cache"
        assert await response.read() == fake_audio
    async with api.get("/media/solta.flac") as response:
        assert response.status == 200
        assert response.content_type == "audio/flac"


async def test_media_answers_byte_ranges_so_seeking_works(api: Any, fake_audio: bytes) -> None:
    async with api.get("/media/solta.flac", headers={"Range": "bytes=100-199"}) as response:
        assert response.status == 206
        assert response.headers["Content-Range"] == f"bytes 100-199/{len(fake_audio)}"
        assert await response.read() == fake_audio[100:200]
    async with api.get("/media/solta.flac", headers={"Range": "bytes=-16"}) as response:
        assert response.status == 206
        assert await response.read() == fake_audio[-16:]


@pytest.mark.parametrize(
    "path",
    [
        "/media/nao-existe.mp3",
        "/media/notas.txt",
        "/media/Disco%20Azul",
        "/media/..%2Ffora.mp3",
        "/media/Disco%20Azul%2F..%2F..%2Ffora.mp3",
        "/media/..%5Cfora.mp3",
        "/media/%2E%2E/fora.mp3",
        "/media/Disco%20Azul/%2E%2E/%2E%2E/fora.mp3",
        "/media/C:%5CWindows%5Cwin.ini",
        "/media//solta.flac",
    ],
)
async def test_media_serves_nothing_else(api: Any, fake_audio: bytes, path: str) -> None:
    url = URL(f"http://127.0.0.1:{api.port}{path}", encoded=True)  # sent exactly as written
    async with api.client.session.get(url) as response:
        assert response.status == 404
        body = await response.read()
    assert b"fora da pasta" not in body and b"segredo" not in body


# --------------------------------------------- local tracks: art, source, lyrics


@pytest.fixture
async def album(api: Any, tone: Tone, tag: Tag, png: bytes) -> dict[str, Any]:
    """Two real files in the music folder, already seen by the app."""
    first = tone("Banda Fictícia - Disco Azul/01 Abertura.mp3")
    tag(first, title="Abertura", artist="Banda Fictícia", album="Disco Azul", number=1)
    second = tone("Banda Fictícia - Disco Azul/02 Segunda Parte.flac")
    tag(second, title="Segunda Parte", artist="Banda Fictícia", album="Disco Azul", number=2)
    (first.parent / "cover.png").write_bytes(png)
    loose = tone("Solta Sem Etiqueta.ogg")
    listing = await api.json("/api/local?fresh=1")
    records = {record["name"]: record for record in listing["tracks"]}
    return {
        "first": records["Abertura"],
        "second": records["Segunda Parte"],
        "loose": records["Solta Sem Etiqueta"],
        "first_path": first,
        "second_path": second,
        "loose_path": loose,
    }


async def test_art_of_a_local_track(api: Any, album: dict[str, Any], png: bytes) -> None:
    async with api.get(album["first"]["image"]) as response:
        assert response.status == 200
        assert response.content_type == "image/png"
        assert response.headers["Cache-Control"] == "private, max-age=604800"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert await response.read() == png
    for ident in (album["loose"]["id"], "local0000000000000000", "qualquer-coisa"):
        async with api.get(f"/art/{ident}") as response:
            assert response.status == 404
            assert (await response.json())["error"] == "not_found"


async def test_media_address_from_the_listing_plays_the_real_file(api: Any, album: dict[str, Any]) -> None:
    async with api.get(album["first"]["source"]["url"]) as response:
        assert response.status == 200
        assert response.content_type == "audio/mpeg"
        assert await response.read() == album["first_path"].read_bytes()


async def test_source_of_a_local_track(api: Any, album: dict[str, Any]) -> None:
    assert await api.json("/api/source", {"track": {"uri": album["first"]["uri"]}}) == album["first"]["source"]


async def test_source_of_a_spotify_track_that_is_also_in_the_folder(api: Any, album: dict[str, Any]) -> None:
    track = {**known_track("S1", "Abertura", duration_ms=1000)}
    assert await api.json("/api/source", {"track": track}) == album["first"]["source"]
    elsewhere = {**known_track("S2", "Outra Música", duration_ms=1000)}
    assert await api.json("/api/source", {"track": elsewhere}) == {"kind": "web", "url": "spotify:track:S2"}


async def test_source_of_a_local_file_that_is_gone_answers_404(api: Any, album: dict[str, Any]) -> None:
    album["first_path"].unlink()
    answer = await api.json("/api/source", {"track": {"uri": album["first"]["uri"]}}, status=404)
    assert answer == {"error": "file_missing", "message": "Esse arquivo não está mais na pasta de música."}
    answer = await api.json("/api/source", {"track": {"uri": "local:track:local0000000000000000"}}, status=404)
    assert answer["error"] == "file_missing"


async def test_source_with_an_empty_folder_is_spotify(api: Any) -> None:
    assert await api.json("/api/source", {"track": known_track("S1")}) == {"kind": "web", "url": "spotify:track:S1"}


@pytest.mark.parametrize("body", [{}, {"track": None}, {"track": "spotify:track:S1"}, {"track": ["x"]}])
async def test_source_needs_a_track(api: Any, body: Json) -> None:
    assert await api.json("/api/source", body, status=400) == {"error": "bad_request", "message": "Informe a faixa."}


async def test_canvas_of_a_local_track_is_none_without_asking_anyone(api: Any, album: dict[str, Any]) -> None:
    assert await api.json(f"/api/canvas/{album['first']['id']}") == {"url": None}


async def test_lyrics_of_a_local_track_from_its_lrc(api: Any, album: dict[str, Any], home: Path, fake_sources: Any) -> None:
    album["first_path"].with_suffix(".lrc").write_bytes(TIMED.encode("utf-8"))
    found = await api.json(f"/api/lyrics/{album['first']['id']}")
    assert found == {
        "synced": True,
        "provider": "Arquivo local",
        "lines": [
            {"t": 1000, "text": "O relógio da cozinha aprendeu a nadar"},
            {"t": 4000, "text": "Guardei três nuvens na gaveta do meio"},
        ],
    }
    assert fake_sources.asked == []  # timed lyrics kept with the file settle it
    assert (home / "lyrics" / f"{album['first']['id']}.json").is_file()  # kept in the temporary home


async def test_lyrics_of_a_local_track_plain_text_gives_public_sources_a_chance(
    api: Any, album: dict[str, Any], tag: Tag, fake_sources: Any
) -> None:
    tag(album["second_path"], lyrics=PLAIN)
    fake_sources.answers["lrclib"] = found_lyrics("Fonte de teste")
    found = await api.json(f"/api/lyrics/{album['second']['id']}")
    assert found == found_lyrics("Fonte de teste")
    assert fake_sources.asked == ["lrclib"]
    request = fake_sources.requests[0]
    assert (request["name"], request["artist"], request["album"]) == ("Segunda Parte", "Banda Fictícia", "Disco Azul")
    assert request["duration_ms"] == album["second"]["duration_ms"]
    assert request["http"] is api.core.http


async def test_lyrics_of_a_local_track_keeps_its_own_plain_text_when_nothing_is_timed(
    api: Any, album: dict[str, Any], tag: Tag, fake_sources: Any
) -> None:
    tag(album["second_path"], lyrics=PLAIN)
    fake_sources.answers["lrclib"] = found_lyrics("Fonte de teste", synced=False)
    found = await api.json(f"/api/lyrics/{album['second']['id']}")
    assert found["synced"] is False
    assert found["provider"] == "Arquivo local"
    assert [line["text"] for line in found["lines"]] == PLAIN.splitlines()
    assert "lyricsovh" not in fake_sources.asked  # a source with plain text only has nothing to add
    assert fake_sources.asked == [key for key in lyrics.SOURCES if key != "lyricsovh"]


async def test_lyrics_missing_everywhere_answers_404_and_is_asked_again_when_sources_change(
    api: Any, album: dict[str, Any], fake_sources: Any
) -> None:
    path = f"/api/lyrics/{album['loose']['id']}"
    no_lyrics = {"error": "no_lyrics", "message": "Não achamos a letra dessa faixa."}
    assert await api.json(path, status=404) == no_lyrics
    assert fake_sources.asked == []  # the file has no tags: without a title and an artist nobody can be asked

    path = f"/api/lyrics/{album['first']['id']}"
    assert await api.json(path, status=404) == no_lyrics
    assert fake_sources.asked == list(lyrics.SOURCES)
    assert await api.json(path, status=404) == no_lyrics
    assert fake_sources.asked == list(lyrics.SOURCES)  # the miss is remembered for a while

    await api.json("/api/lyric-sources", {"id": "lrclib", "on": False})
    fake_sources.asked.clear()
    fake_sources.answers["lyricsovh"] = found_lyrics("Fonte de teste", synced=False)
    found = await api.json(path)  # a new set of sources: the track gets another look
    assert found == found_lyrics("Fonte de teste", synced=False)
    assert fake_sources.asked == [key for key in lyrics.SOURCES if key != "lrclib"]


async def test_lyrics_of_a_known_spotify_track_come_from_the_public_sources(api: Any, home: Path, fake_sources: Any) -> None:
    api.core.tracks.put(known_track("abc123"))
    fake_sources.answers["lrclib"] = found_lyrics("Fonte de teste")
    found = await api.json("/api/lyrics/abc123")
    assert found == found_lyrics("Fonte de teste")
    request = fake_sources.requests[0]
    assert (request["name"], request["artist"], request["album"], request["duration_ms"]) == (
        "Mapa de Papel",
        "Banda Fictícia",
        "Disco Azul",
        200_000,
    )
    assert (home / "lyrics" / "abc123.json").is_file()

    fake_sources.asked.clear()
    assert await api.json("/api/lyrics/abc123") == found
    assert fake_sources.asked == []


async def test_lyrics_already_on_disk_are_served_without_asking(
    make_api: Callable[..., Awaitable[Any]], fake_sources: Any
) -> None:
    first = await make_api()
    first.core.lyrics_store.save("abc123", found_lyrics("Guardada"))
    again = await make_api()  # as after a restart: nothing in memory, the same home
    assert await again.json("/api/lyrics/abc123") == found_lyrics("Guardada")
    assert fake_sources.asked == []


@pytest.mark.xfail(reason="service.py:790 answers from the lyrics store first: an .lrc added to a local file later is never read")
async def test_an_lrc_added_later_replaces_what_was_stored_for_a_local_file(
    make_api: Callable[..., Awaitable[Any]], tone: Tone, tag: Tag, fake_sources: Any
) -> None:
    path = tone("Banda Fictícia - Disco Azul/01 Abertura.mp3")
    tag(path, title="Abertura", artist="Banda Fictícia", lyrics=PLAIN)
    first = await make_api()
    ident = (await first.json("/api/local?fresh=1"))["tracks"][0]["id"]
    assert (await first.json(f"/api/lyrics/{ident}"))["synced"] is False

    path.with_suffix(".lrc").write_bytes(TIMED.encode("utf-8"))
    again = await make_api()  # even after a restart
    await again.json("/api/local?fresh=1")
    assert (await again.json(f"/api/lyrics/{ident}"))["synced"] is True


# --------------------------------------------------------- the simulated player


async def test_demo_player_starts_idle(api: Any) -> None:
    snapshot = await api.json("/api/player")
    assert snapshot["demo"] is True
    assert snapshot["status"] == "idle"
    assert snapshot["track"] is None
    assert [device["id"] for device in snapshot["devices"]] == ["demo-web", "demo-phone"]


async def test_demo_player_commands_that_need_no_catalogue(api: Any) -> None:
    assert (await api.json("/api/player/volume", {"percent": 150}))["device"]["volume"] == 100
    assert (await api.json("/api/player/transfer", {"device": "demo-phone"}))["device"]["id"] == "demo-phone"
    assert (await api.json("/api/player/repeat", {"mode": "context"}))["repeat"] == "context"
    assert (await api.json("/api/player/shuffle", {"enabled": True}))["shuffle"] is True
    assert (await api.json("/api/player/sleep", {"seconds": 60}))["sleep_remaining"] > 59
    assert (await api.json("/api/player/refresh", {}))["status"] == "idle"


async def test_demo_player_refusals(api: Any) -> None:
    answer = await api.json("/api/player/toggle", {}, status=409)
    assert answer == {"error": "player", "message": "Nada tocando. Escolha uma música para começar."}
    answer = await api.json("/api/player/dancar", {}, status=409)
    assert answer == {"error": "player", "message": "Comando desconhecido."}
    answer = await api.json("/api/player/seek", {}, status=400)  # the position is missing
    assert answer == {"error": "bad_request", "message": "Pedido inválido."}
    answer = await api.json("/api/player/volume", {"percent": "alto"}, status=400)
    assert answer["error"] == "bad_request"


@pytest.mark.xfail(reason="server.py:93 shows Python's own ValueError text, in English, as the message to the user")
async def test_a_bad_number_is_refused_in_the_apps_own_words(api: Any) -> None:
    answer = await api.json("/api/player/volume", {"percent": "alto"}, status=400)
    assert answer["message"] == "Pedido inválido."


async def test_demo_player_plays_tracks_the_app_already_knows(api: Any, fake_sources: Any) -> None:
    api.core.tracks.put_many([known_track("T1", "Faixa Um"), known_track("T2", "Faixa Dois"), known_track("T3", "Faixa Três")])
    snapshot = await api.json("/api/player/play", {"uri": "spotify:track:T1"})
    assert snapshot["status"] == "ready"
    assert (snapshot["track"]["name"], snapshot["is_playing"], snapshot["duration_ms"]) == ("Faixa Um", True, 200_000)

    snapshot = await api.json("/api/player/queue_add", {"uris": ["spotify:track:T2", "spotify:track:T3"]})
    assert [item["name"] for item in snapshot["queue"]] == ["Faixa Dois", "Faixa Três"]
    assert (await api.json("/api/player/pause", {}))["is_playing"] is False
    snapshot = await api.json("/api/player/next", {})
    assert snapshot["track"]["name"] == "Faixa Dois"
    assert [item["name"] for item in snapshot["history"]] == ["Faixa Um"]
    assert (await api.json("/api/player"))["track"]["name"] == "Faixa Dois"


async def test_demo_likes(api: Any, fake_sources: Any) -> None:
    api.core.tracks.put_many([known_track("T1", "Faixa Um"), known_track("T2", "Faixa Dois")])
    uris = ["spotify:track:T1", "spotify:track:T2"]
    assert await api.json("/api/library/contains", {"uris": [*uris, "spotify:album:AL1"]}) == {uris[0]: False, uris[1]: False}
    assert await api.json("/api/liked") == {"total": 0, "offset": 0, "tracks": [], "context": "spotify:user:demo:collection"}

    assert await api.json("/api/library/save", {"uris": [uris[1]]}) == {"ok": True}
    assert await api.json("/api/library/contains", {"uris": uris}) == {uris[0]: False, uris[1]: True}
    liked = await api.json("/api/liked")
    assert (liked["total"], [track["name"] for track in liked["tracks"]]) == (1, ["Faixa Dois"])

    await api.json("/api/player/play", {"uri": uris[1]})
    assert (await api.json("/api/player"))["liked"] is True
    assert await api.json("/api/library/save", {"uris": [uris[1]], "saved": False}) == {"ok": True}
    assert await api.json("/api/library/contains", {"uris": uris}) == {uris[0]: False, uris[1]: False}
    assert (await api.json("/api/player"))["liked"] is False


# ------------------------------------------------------------------------ /ws


async def receive(ws: Any, kind: str) -> Json:
    """The next message of one kind; others (a player update, say) may come in between."""
    async with asyncio.timeout(3):
        while True:
            message = await ws.receive_json()
            if message["type"] == kind:
                return message


async def test_socket_opens_with_the_session_and_the_player(api: Any) -> None:
    async with api.client.ws_connect("/ws") as ws:
        first = await ws.receive_json(timeout=3)
        second = await ws.receive_json(timeout=3)
        assert [first["type"], second["type"]] == ["session", "player"]
        assert second["data"]["status"] == "idle"
        assert second["data"]["demo"] is True
        await ws.send_str("sync")
        assert (await receive(ws, "player"))["data"]["status"] == "idle"
        assert len(api.core._subscribers) == 1
    async with asyncio.timeout(3):  # leaving unsubscribes, as soon as the server notices
        while api.core._subscribers:
            await asyncio.sleep(0.01)


async def test_socket_pushes_what_changes(api: Any, fake_sources: Any) -> None:
    async with api.client.ws_connect("/ws") as ws:
        await receive(ws, "player")
        await api.json("/api/library/save", {"uris": ["spotify:track:T1"]})
        assert (await receive(ws, "liked"))["data"] == {"uri": "spotify:track:T1", "saved": True}
        await api.json("/api/player/volume", {"percent": 12})
        async with asyncio.timeout(3):
            while (await receive(ws, "player"))["data"]["device"]["volume"] != 12:
                pass
