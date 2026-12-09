"""The chain of public lyric sources, each source against a stand-in session, and the store.

Nothing here leaves the machine: the chain is tested with fake sources, and each real source
function is given a fake session that answers from a table. Every lyric line is made up.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import aiohttp
import pytest

from lazulify import lyrics

Json = dict[str, Any]

SONG = {"name": "Mapa de Papel", "artist": "Banda Fictícia", "album": "Disco Azul", "duration_ms": 200_000}
HTTP = object()  # the chain only passes the session along


def timed(provider: str) -> Json:
    return {
        "synced": True,
        "provider": provider,
        "lines": [{"t": 1000, "text": "Uma linha inventada"}, {"t": 3000, "text": "Outra linha inventada"}],
    }


def untimed(provider: str) -> Json:
    return {"synced": False, "provider": provider, "lines": [{"t": None, "text": "Uma linha inventada"}]}


def middle_sources() -> list[str]:
    """The sources between LRCLIB and lyrics.ovh, whichever they are today."""
    return [key for key in lyrics.SOURCES if key not in {"lrclib", "lyricsovh"}]


# ------------------------------------------------------------------ the chain


def test_the_two_ends_of_the_chain() -> None:
    order = list(lyrics.SOURCES)
    assert order[0] == "lrclib"
    assert order[-1] == "lyricsovh"
    assert set(lyrics._FETCH) == set(lyrics.SOURCES)  # every source listed can be asked
    assert all(isinstance(name, str) and name for name in lyrics.SOURCES.values())


async def test_sources_are_asked_in_order_until_the_end(fake_sources: Any) -> None:
    assert await lyrics.public_lyrics(HTTP, **SONG) is None
    assert fake_sources.asked == list(lyrics.SOURCES)
    assert fake_sources.asked[0] == "lrclib"
    assert fake_sources.asked[-1] == "lyricsovh"


async def test_each_source_gets_the_session_and_the_recording(fake_sources: Any) -> None:
    await lyrics.public_lyrics(HTTP, **SONG)
    assert fake_sources.requests
    for request in fake_sources.requests:
        assert request["http"] is HTTP
        assert {key: request[key] for key in SONG} == SONG


async def test_the_first_timed_answer_wins_and_ends_the_search(fake_sources: Any) -> None:
    fake_sources.answers["lrclib"] = timed("primeira")
    fake_sources.answers["lyricsovh"] = untimed("última")
    found = await lyrics.public_lyrics(HTTP, **SONG)
    assert found == timed("primeira")
    assert fake_sources.asked == ["lrclib"]


async def test_timed_beats_plain_text_found_earlier(fake_sources: Any) -> None:
    later = middle_sources()[-1]
    fake_sources.answers["lrclib"] = untimed("texto sem tempo")
    fake_sources.answers[later] = timed("com tempo")
    found = await lyrics.public_lyrics(HTTP, **SONG)
    assert found == timed("com tempo")
    assert fake_sources.asked[0] == "lrclib"
    assert fake_sources.asked[-1] == later  # nothing after the timed answer is asked
    assert "lyricsovh" not in fake_sources.asked


async def test_the_earliest_plain_text_is_kept(fake_sources: Any) -> None:
    fake_sources.answers["lrclib"] = untimed("primeira")
    for key in middle_sources():
        fake_sources.answers[key] = untimed(f"do meio: {key}")
    fake_sources.answers["lyricsovh"] = untimed("última")
    found = await lyrics.public_lyrics(HTTP, **SONG)
    assert found == untimed("primeira")


async def test_plain_text_from_the_last_source_is_the_fallback(fake_sources: Any) -> None:
    fake_sources.answers["lyricsovh"] = untimed("última")
    found = await lyrics.public_lyrics(HTTP, **SONG)
    assert found == untimed("última")
    assert fake_sources.asked == list(lyrics.SOURCES)


async def test_lyricsovh_is_not_asked_when_plain_text_is_already_in_hand(fake_sources: Any) -> None:
    mine = untimed("Arquivo local")
    fake_sources.answers["lyricsovh"] = untimed("última")
    found = await lyrics.public_lyrics(HTTP, **SONG, plain=mine)
    assert found is mine
    assert "lyricsovh" not in fake_sources.asked
    assert fake_sources.asked == [key for key in lyrics.SOURCES if key != "lyricsovh"]


async def test_plain_text_in_hand_wins_over_plain_text_from_a_source(fake_sources: Any) -> None:
    mine = untimed("Arquivo local")
    fake_sources.answers["lrclib"] = untimed("da fonte")
    assert await lyrics.public_lyrics(HTTP, **SONG, plain=mine) is mine


async def test_a_timed_answer_still_beats_plain_text_in_hand(fake_sources: Any) -> None:
    fake_sources.answers["lrclib"] = timed("com tempo")
    found = await lyrics.public_lyrics(HTTP, **SONG, plain=untimed("Arquivo local"))
    assert found == timed("com tempo")


async def test_sources_turned_off_are_not_asked(fake_sources: Any) -> None:
    fake_sources.answers["lrclib"] = timed("não deveria ser usada")
    fake_sources.answers["lyricsovh"] = untimed("última")
    found = await lyrics.public_lyrics(HTTP, **SONG, sources=["lyricsovh"])
    assert found == untimed("última")
    assert fake_sources.asked == ["lyricsovh"]


async def test_only_the_chosen_source_is_asked(fake_sources: Any) -> None:
    await lyrics.public_lyrics(HTTP, **SONG, sources=("lrclib",))
    assert fake_sources.asked == ["lrclib"]


async def test_the_order_asked_is_the_chain_order_not_the_callers(fake_sources: Any) -> None:
    await lyrics.public_lyrics(HTTP, **SONG, sources=["lyricsovh", "lrclib"])
    assert fake_sources.asked == ["lrclib", "lyricsovh"]


async def test_with_every_source_off_only_what_is_in_hand_is_left(fake_sources: Any) -> None:
    mine = untimed("Arquivo local")
    assert await lyrics.public_lyrics(HTTP, **SONG, sources=[]) is None
    assert await lyrics.public_lyrics(HTTP, **SONG, sources=[], plain=mine) is mine
    assert fake_sources.asked == []


async def test_unknown_source_names_are_ignored(fake_sources: Any) -> None:
    await lyrics.public_lyrics(HTTP, **SONG, sources=["fonte-que-nao-existe", "lrclib"])
    assert fake_sources.asked == ["lrclib"]


@pytest.mark.parametrize("missing", [{"name": ""}, {"artist": ""}, {"name": "", "artist": ""}])
async def test_without_a_title_or_an_artist_nothing_is_asked(fake_sources: Any, missing: dict[str, str]) -> None:
    fake_sources.answers["lrclib"] = timed("não deveria ser usada")
    mine = untimed("Arquivo local")
    assert await lyrics.public_lyrics(HTTP, **{**SONG, **missing}) is None
    assert await lyrics.public_lyrics(HTTP, **{**SONG, **missing}, plain=mine) is mine
    assert fake_sources.asked == []


# ------------------------------------------------------------ a fake session


class Reply:
    """What a source gets back: a status and a JSON body, as an async context manager."""

    def __init__(self, payload: Any = None, status: int = 200) -> None:
        self.payload = payload
        self.status = status

    async def __aenter__(self) -> Reply:
        if isinstance(self.payload, BaseException):
            raise self.payload
        return self

    async def __aexit__(self, *_error: object) -> bool:
        return False

    async def json(self, content_type: str | None = None) -> Any:
        if isinstance(self.payload, type) and issubclass(self.payload, BaseException):
            raise self.payload("corpo que não é JSON")
        return self.payload


class Session:
    """Stands in for aiohttp.ClientSession. ``answer(method, url, sent)`` decides each reply."""

    def __init__(self, answer: Callable[[str, str, Json], Reply]) -> None:
        self._answer = answer
        self.calls: list[tuple[str, str, Json]] = []

    def get(self, url: str, **kwargs: Any) -> Reply:
        sent = dict(kwargs.get("params") or {})
        self.calls.append(("GET", url, sent))
        return self._answer("GET", url, sent)

    def post(self, url: str, **kwargs: Any) -> Reply:
        sent = dict(kwargs.get("data") or {})
        self.calls.append(("POST", url, sent))
        return self._answer("POST", url, sent)

    def urls(self) -> list[str]:
        return [url for _, url, _ in self.calls]


def lrc(*rows: tuple[str, str]) -> str:
    return "\n".join(f"[{stamp}]{text}" for stamp, text in rows)


SUNG = lrc(("00:05.00", "A primeira linha cantada"), ("00:09.50", "A segunda linha cantada"))


# --------------------------------------------------------------------- LRCLIB


async def test_lrclib_exact_match() -> None:
    def answer(method: str, url: str, sent: Json) -> Reply:
        assert url == f"{lyrics._LRCLIB}/get"
        return Reply({"syncedLyrics": SUNG, "plainLyrics": "sem tempo"})

    http = Session(answer)
    found = await lyrics.lrclib(http, **SONG)
    assert found is not None and found["synced"] is True
    assert found["provider"] == lyrics.SOURCES["lrclib"]
    assert [line["t"] for line in found["lines"]] == [5000, 9500]
    assert http.calls == [
        (
            "GET",
            f"{lyrics._LRCLIB}/get",
            {"track_name": "Mapa de Papel", "artist_name": "Banda Fictícia", "duration": "200", "album_name": "Disco Azul"},
        )
    ]


async def test_lrclib_leaves_the_album_out_when_there_is_none() -> None:
    http = Session(lambda *_: Reply({"syncedLyrics": SUNG}))
    await lyrics.lrclib(http, **{**SONG, "album": ""})
    assert "album_name" not in http.calls[0][2]


@pytest.mark.parametrize("duration_ms", [0, 400, 3_600_600, -5000])
async def test_lrclib_is_not_asked_about_lengths_it_cannot_match(duration_ms: int) -> None:
    http = Session(lambda *_: Reply({"syncedLyrics": SUNG}))
    assert await lyrics.lrclib(http, **{**SONG, "duration_ms": duration_ms}) is None
    assert http.calls == []


async def test_lrclib_searches_when_the_exact_lookup_finds_nothing() -> None:
    rows = [
        {
            "trackName": "Mapa de Papel",
            "artistName": "Banda Fictícia",
            "duration": 260,
            "syncedLyrics": lrc(("00:01.00", "Outra gravação"), ("00:02.00", "Mais longa")),
        },
        {"trackName": "Mapa de Papel", "artistName": "Banda Fictícia", "duration": 203, "plainLyrics": "Perto, mas sem tempo"},
        {"trackName": "Mapa de Papel", "artistName": "Banda Fictícia", "duration": 198, "syncedLyrics": SUNG},
        "lixo",
    ]

    def answer(method: str, url: str, sent: Json) -> Reply:
        return Reply(status=404) if url.endswith("/get") else Reply(rows)

    http = Session(answer)
    found = await lyrics.lrclib(http, **SONG)
    assert found is not None and found["synced"] is True
    assert [line["text"] for line in found["lines"]] == ["A primeira linha cantada", "A segunda linha cantada"]
    assert http.urls() == [f"{lyrics._LRCLIB}/get", f"{lyrics._LRCLIB}/search"]
    assert http.calls[1][2] == {"track_name": "Mapa de Papel", "artist_name": "Banda Fictícia"}


async def test_lrclib_also_searches_the_title_without_what_the_catalogue_added() -> None:
    def answer(method: str, url: str, sent: Json) -> Reply:
        if url.endswith("/get"):
            return Reply(status=404)
        if sent["track_name"] == "Mapa de Papel":
            return Reply([{"trackName": "Mapa de Papel", "artistName": "Banda Fictícia", "duration": 200, "syncedLyrics": SUNG}])
        return Reply([])

    http = Session(answer)
    found = await lyrics.lrclib(http, **{**SONG, "name": "Mapa de Papel (feat. Fulano) - Ao Vivo"})
    assert found is not None and found["synced"] is True
    assert [sent.get("track_name") for _, _, sent in http.calls] == [
        "Mapa de Papel (feat. Fulano) - Ao Vivo",
        "Mapa de Papel (feat. Fulano) - Ao Vivo",
        "Mapa de Papel",
    ]


async def test_lrclib_uses_another_recording_for_its_words_only() -> None:
    """The studio take of a live track: the words still hold, the timings do not."""
    rows = [
        {
            "trackName": "Outra Música",
            "artistName": "Banda Fictícia",
            "duration": 320,
            "syncedLyrics": lrc(("00:01.00", "Não é esta"), ("00:02.00", "Nem de longe")),
        },
        {
            "trackName": "Mapa de Papel",
            "artistName": "Outro Artista",
            "duration": 320,
            "syncedLyrics": lrc(("00:01.00", "Mesmo nome, outra gente"), ("00:02.00", "Não serve")),
        },
        {"trackName": "Mapa de Papel", "artistName": "Banda Fictícia", "duration": 320, "syncedLyrics": SUNG},
    ]
    http = Session(lambda method, url, sent: Reply(status=404) if url.endswith("/get") else Reply(rows))
    found = await lyrics.lrclib(http, **SONG)
    assert found is not None
    assert found["synced"] is False
    assert found["lines"] == [
        {"t": None, "text": "A primeira linha cantada"},
        {"t": None, "text": "A segunda linha cantada"},
    ]


async def test_lrclib_finds_nothing() -> None:
    http = Session(lambda method, url, sent: Reply(status=404) if url.endswith("/get") else Reply([]))
    assert await lyrics.lrclib(http, **SONG) is None


async def test_lrclib_instrumental_track_has_no_lyrics() -> None:
    http = Session(lambda method, url, sent: Reply({"instrumental": True}) if url.endswith("/get") else Reply([]))
    assert await lyrics.lrclib(http, **SONG) is None


async def test_lrclib_gives_up_when_the_server_is_in_trouble() -> None:
    http = Session(lambda *_: Reply(status=503))
    assert await lyrics.lrclib(http, **SONG) is None
    assert len(http.calls) == 1  # no search after a server error


@pytest.mark.parametrize("failure", [aiohttp.ClientError("sem rede"), TimeoutError()])
async def test_lrclib_survives_a_failed_request(failure: BaseException) -> None:
    http = Session(lambda *_: Reply(failure))
    assert await lyrics.lrclib(http, **SONG) is None


async def test_lrclib_survives_an_answer_that_is_not_json() -> None:
    http = Session(lambda *_: Reply(ValueError))
    assert await lyrics.lrclib(http, **SONG) is None


# -------------------------------------------------------------------- NetEase


def netease_session(songs: Any, lyric: Any = SUNG, *, lyric_status: int = 200) -> Session:
    def answer(method: str, url: str, sent: Json) -> Reply:
        if url == f"{lyrics._NETEASE}/search/get":
            assert method == "POST"
            return Reply({"result": {"songs": songs}})
        assert url == f"{lyrics._NETEASE}/song/lyric"
        return Reply({"lrc": {"lyric": lyric}}, status=lyric_status)

    return Session(answer)


def netease_song(**changes: Any) -> Json:
    return {"id": 77, "name": "Mapa de Papel", "duration": 201_000, "artists": [{"name": "Banda Fictícia"}], **changes}


async def test_netease_match() -> None:
    credits = lrc(("00:00.00", "作词 : Fulano de Tal"), ("00:01.00", "作曲 : Beltrano"))
    http = netease_session([netease_song()], credits + "\n" + SUNG)
    found = await lyrics.netease(http, **SONG)
    assert found is not None and found["synced"] is True
    assert found["provider"] == lyrics.SOURCES["netease"]
    assert [line["text"] for line in found["lines"]] == ["A primeira linha cantada", "A segunda linha cantada"]
    assert http.calls[0][2]["s"] == "Mapa de Papel Banda Fictícia"
    assert http.calls[1][2]["id"] == "77"


async def test_netease_searches_with_the_clean_title() -> None:
    http = netease_session([])
    await lyrics.netease(http, **{**SONG, "name": "Mapa de Papel (feat. Fulano) - Ao Vivo"})
    assert http.calls[0][2]["s"] == "Mapa de Papel Banda Fictícia"


@pytest.mark.parametrize(
    "song",
    [
        netease_song(duration=240_000),
        netease_song(name="Mapa de Pano"),
        netease_song(artists=[{"name": "Outro Artista"}]),
        netease_song(duration="201000"),
        netease_song(artists=[]),
        "lixo",
    ],
)
async def test_netease_passes_over_a_different_recording(song: Any) -> None:
    http = netease_session([song])
    assert await lyrics.netease(http, **SONG) is None
    assert len(http.calls) == 1  # the lyric itself is never asked for


async def test_netease_takes_the_first_song_that_really_matches() -> None:
    http = netease_session(
        [
            netease_song(id=1, duration=260_000),
            netease_song(id=2, artists=[{"name": "Banda Fictícia"}, {"name": "Convidado"}]),
        ]
    )
    found = await lyrics.netease(http, **SONG)
    assert found is not None
    assert http.calls[1][2]["id"] == "2"


async def test_netease_tries_the_next_match_when_a_lyric_is_empty() -> None:
    calls = 0

    def answer(method: str, url: str, sent: Json) -> Reply:
        nonlocal calls
        if url.endswith("/search/get"):
            return Reply({"result": {"songs": [netease_song(id=1), netease_song(id=2)]}})
        calls += 1
        return Reply({"lrc": {"lyric": "" if sent["id"] == "1" else SUNG}})

    found = await lyrics.netease(Session(answer), **SONG)
    assert found is not None and found["synced"] is True
    assert calls == 2


@pytest.mark.parametrize(
    "answer",
    [{}, {"result": None}, {"result": {"songs": None}}, {"result": {"songs": "lixo"}}, [], None, "texto"],
)
async def test_netease_survives_any_shape_of_answer(answer: Any) -> None:
    http = Session(lambda *_: Reply(answer))
    assert await lyrics.netease(http, **SONG) is None


async def test_netease_gives_up_on_an_error_status() -> None:
    http = Session(lambda *_: Reply(status=500))
    assert await lyrics.netease(http, **SONG) is None


@pytest.mark.parametrize("failure", [aiohttp.ClientError("sem rede"), TimeoutError()])
async def test_netease_survives_a_failed_request(failure: BaseException) -> None:
    assert await lyrics.netease(Session(lambda *_: Reply(failure)), **SONG) is None


# ----------------------------------------------------------------- lyrics.ovh


async def test_lyricsovh_plain_text() -> None:
    http = Session(lambda *_: Reply({"lyrics": "Primeiro verso\r\nSegundo verso\r\n\r\nOutra estrofe"}))
    found = await lyrics.lyrics_ovh(http, **SONG)
    assert found == {
        "synced": False,
        "provider": lyrics.SOURCES["lyricsovh"],
        "lines": [
            {"t": None, "text": "Primeiro verso"},
            {"t": None, "text": "Segundo verso"},
            {"t": None, "text": ""},
            {"t": None, "text": "Outra estrofe"},
        ],
    }
    assert http.urls() == [f"{lyrics._OVH}/Banda%20Fict%C3%ADcia/Mapa%20de%20Papel"]


async def test_lyricsovh_escapes_names_that_would_change_the_address() -> None:
    http = Session(lambda *_: Reply(status=404))
    await lyrics.lyrics_ovh(http, **{**SONG, "artist": "AC/DC?", "name": "50% #1"})
    assert http.urls() == [f"{lyrics._OVH}/AC%2FDC%3F/50%25%20%231"]


async def test_lyricsovh_drops_the_opening_line_and_the_double_spacing() -> None:
    text = "Paroles de la chanson Mapa de Papel par Banda Fictícia\nPrimeiro verso\n\nSegundo verso\n\nTerceiro verso"
    found = await lyrics.lyrics_ovh(Session(lambda *_: Reply({"lyrics": text})), **SONG)
    assert found is not None
    assert [line["text"] for line in found["lines"]] == ["Primeiro verso", "Segundo verso", "Terceiro verso"]


async def test_lyricsovh_tries_the_clean_title_next() -> None:
    def answer(method: str, url: str, sent: Json) -> Reply:
        return Reply({"lyrics": "Um verso só"}) if url.endswith("/Mapa%20de%20Papel") else Reply(status=404)

    http = Session(answer)
    found = await lyrics.lyrics_ovh(http, **{**SONG, "name": "Mapa de Papel (Ao Vivo)"})
    assert found is not None and found["synced"] is False
    assert len(http.calls) == 2


@pytest.mark.parametrize("answer", [{"lyrics": ""}, {"lyrics": "  \n "}, {"lyrics": None}, {}, [], "texto"])
async def test_lyricsovh_finds_nothing(answer: Any) -> None:
    assert await lyrics.lyrics_ovh(Session(lambda *_: Reply(answer)), **SONG) is None


@pytest.mark.parametrize("failure", [aiohttp.ClientError("sem rede"), TimeoutError()])
async def test_lyricsovh_survives_a_failed_request(failure: BaseException) -> None:
    assert await lyrics.lyrics_ovh(Session(lambda *_: Reply(failure)), **SONG) is None


# ---------------------------------------------------------------------- KuGou


def b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def kugou_row(ident: int, **changes: Any) -> Json:
    return {
        "id": ident,
        "accesskey": f"chave{ident}",
        "song": "Mapa de Papel",
        "singer": "Banda Fictícia",
        "duration": 200_500,
        **changes,
    }


def kugou_session(candidates: Any, texts: dict[str, str]) -> Session:
    def answer(method: str, url: str, sent: Json) -> Reply:
        if url == lyrics._KUGOU_SEARCH:
            return Reply({"candidates": candidates})
        assert url == lyrics._KUGOU_LYRIC
        text = texts.get(sent["id"])
        return Reply({"content": b64(text)}) if text is not None else Reply(status=404)

    return Session(answer)


async def test_kugou_match_without_the_credits_around_the_words() -> None:
    text = lrc(
        ("00:00.00", "Mapa de Papel - Banda Fictícia"),
        ("00:01.00", "Producer：Fulano de Tal"),
        ("00:05.00", "A primeira linha cantada"),
        ("00:09.50", "A segunda linha cantada"),
    )
    http = kugou_session([kugou_row(7)], {"7": text})
    found = await lyrics.kugou(http, **SONG)
    assert found is not None and found["synced"] is True
    assert found["provider"] == lyrics.SOURCES["kugou"]
    assert found["lines"] == [
        {"t": 5000, "text": "A primeira linha cantada"},
        {"t": 9500, "text": "A segunda linha cantada"},
    ]
    assert http.calls[0][2]["keyword"] == "Banda Fictícia - Mapa de Papel"
    assert http.calls[0][2]["duration"] == "200000"
    assert (http.calls[1][2]["id"], http.calls[1][2]["accesskey"]) == ("7", "chave7")


@pytest.mark.parametrize(
    "row",
    [
        kugou_row(1, duration=260_000),
        kugou_row(1, song="Mapa de Pano"),
        kugou_row(1, singer="Outro Artista"),
        kugou_row(1, duration=None),
        "lixo",
    ],
)
async def test_kugou_passes_over_a_different_recording(row: Any) -> None:
    http = kugou_session([row], {"1": SUNG})
    assert await lyrics.kugou(http, **SONG) is None
    assert len(http.calls) == 1


async def test_kugou_passes_over_a_translation_and_takes_the_next() -> None:
    translation = lrc(("00:05.00", "这是一行测试文字"), ("00:09.50", "这是另一行测试文字"))
    http = kugou_session([kugou_row(1), kugou_row(2)], {"1": translation, "2": SUNG})
    found = await lyrics.kugou(http, **SONG)
    assert found is not None
    assert [line["text"] for line in found["lines"]] == ["A primeira linha cantada", "A segunda linha cantada"]


async def test_kugou_prefers_a_transcription_made_by_a_person() -> None:
    machine = "[by:AI生成]\n" + lrc(("00:05.00", "Linha transcrita por máquina"), ("00:09.50", "Outra linha da máquina"))
    http = kugou_session([kugou_row(1), kugou_row(2)], {"1": machine, "2": SUNG})
    found = await lyrics.kugou(http, **SONG)
    assert found is not None
    assert found["provider"] == lyrics.SOURCES["kugou"]
    assert found["lines"][0]["text"] == "A primeira linha cantada"


async def test_kugou_uses_a_machine_transcription_only_as_a_last_resort_and_says_so() -> None:
    machine = "[by:AI生成]\n" + lrc(("00:05.00", "Linha transcrita por máquina"), ("00:09.50", "Outra linha da máquina"))
    http = kugou_session([kugou_row(1)], {"1": machine})
    found = await lyrics.kugou(http, **SONG)
    assert found is not None and found["synced"] is True
    assert found["provider"] != lyrics.SOURCES["kugou"]
    assert found["provider"].startswith(lyrics.SOURCES["kugou"])
    assert found["lines"][0]["text"] == "Linha transcrita por máquina"


async def test_kugou_ignores_untimed_text() -> None:
    http = kugou_session([kugou_row(1)], {"1": "Um verso sem tempo\nOutro verso sem tempo"})
    assert await lyrics.kugou(http, **SONG) is None


async def test_kugou_downloads_only_a_few_transcriptions() -> None:
    candidates = [kugou_row(number) for number in range(1, 9)]
    http = kugou_session(candidates, {})  # every download answers 404
    assert await lyrics.kugou(http, **SONG) is None
    assert len(http.calls) == 1 + lyrics._KUGOU_TRIES


@pytest.mark.parametrize("duration_ms", [0, -1])
async def test_kugou_is_not_asked_without_a_length(duration_ms: int) -> None:
    http = kugou_session([kugou_row(1)], {"1": SUNG})
    assert await lyrics.kugou(http, **{**SONG, "duration_ms": duration_ms}) is None
    assert http.calls == []


@pytest.mark.parametrize("answer", [{}, {"candidates": None}, {"candidates": "lixo"}, [], None])
async def test_kugou_survives_any_shape_of_answer(answer: Any) -> None:
    assert await lyrics.kugou(Session(lambda *_: Reply(answer)), **SONG) is None


@pytest.mark.parametrize("failure", [aiohttp.ClientError("sem rede"), TimeoutError()])
async def test_kugou_survives_a_failed_request(failure: BaseException) -> None:
    assert await lyrics.kugou(Session(lambda *_: Reply(failure)), **SONG) is None


async def test_kugou_gives_up_on_an_error_status() -> None:
    http = Session(lambda *_: Reply(status=500))
    assert await lyrics.kugou(http, **SONG) is None
    assert len(http.calls) == 1


# ---------------------------------------------------------------------- store


def test_store_round_trip(tmp_path: Path) -> None:
    store = lyrics.LyricsStore(tmp_path / "letras")
    saved = {
        "synced": True,
        "provider": "Fonte de teste",
        "lines": [
            {"t": 1500, "text": "Coração de papelão"},
            {"t": 4000, "text": "这是一行测试文字"},
            {"t": 6000, "text": ""},
        ],
    }
    assert store.load("abc123") is None
    store.save("abc123", saved)
    assert store.load("abc123") == saved
    assert lyrics.LyricsStore(tmp_path / "letras").load("abc123") == saved  # it is on disk
    assert store.load("outra") is None


def test_store_creates_its_folder(tmp_path: Path) -> None:
    folder = tmp_path / "a" / "b" / "letras"
    lyrics.LyricsStore(folder)
    assert folder.is_dir()


def test_store_writes_readable_utf8(tmp_path: Path) -> None:
    store = lyrics.LyricsStore(tmp_path)
    store.save("abc123", {"synced": False, "provider": "x", "lines": [{"t": None, "text": "Coração"}]})
    raw = (tmp_path / "abc123.json").read_text("utf-8")
    assert "Coração" in raw
    assert json.loads(raw)["lines"][0]["text"] == "Coração"


@pytest.mark.parametrize(
    ("track_id", "file_name"),
    [
        ("4uLU6hMCjMI75M1A2tKUQC", "4uLU6hMCjMI75M1A2tKUQC.json"),
        ("../../fora", "fora.json"),
        ("local:track:abc", "localtrackabc.json"),
        ("C:\\Windows\\x", "CWindowsx.json"),
        ("", "unknown.json"),
        ("../..", "unknown.json"),
        ("a" * 200, "a" * 64 + ".json"),
    ],
)
def test_store_never_writes_outside_its_folder(tmp_path: Path, track_id: str, file_name: str) -> None:
    folder = tmp_path / "letras"
    store = lyrics.LyricsStore(folder)
    store.save(track_id, {"synced": False, "provider": "x", "lines": []})
    assert [path.name for path in folder.iterdir()] == [file_name]
    assert {path.name for path in tmp_path.iterdir()} <= {"letras", "home"}  # nothing beside it
    assert store.load(track_id) == {"synced": False, "provider": "x", "lines": []}


@pytest.mark.parametrize("content", ["{ quebrado", "", "[1, 2]", '"texto"', '{"synced": true}', '{"lines": "texto"}'])
def test_store_ignores_a_damaged_file(tmp_path: Path, content: str) -> None:
    store = lyrics.LyricsStore(tmp_path)
    (tmp_path / "abc123.json").write_text(content, "utf-8")
    assert store.load("abc123") is None


def test_store_overwrites(tmp_path: Path) -> None:
    store = lyrics.LyricsStore(tmp_path)
    store.save("abc123", {"synced": False, "provider": "primeira", "lines": []})
    store.save("abc123", {"synced": True, "provider": "segunda", "lines": []})
    assert store.load("abc123") == {"synced": True, "provider": "segunda", "lines": []}
