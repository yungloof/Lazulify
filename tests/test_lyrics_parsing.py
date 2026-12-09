"""Reading lyrics (LRC, plain text, LRCLIB records, Spotify's model) and matching names.

Every line of lyrics in this file is made up for the test.
"""

from __future__ import annotations

import base64
from types import SimpleNamespace
from typing import Any

import pytest

from lazulify import lyrics

LRC = """[ti:Mapa de Papel]
[ar:Banda Fictícia]
[length:03:20]
[00:01.50]O relógio da cozinha aprendeu a nadar
[00:04.00]Guardei três nuvens na gaveta do meio
[00:07.25]
[00:09.00]A escada desceu sozinha para o jardim
"""


def texts(lines: list[dict[str, Any]]) -> list[str]:
    return [line["text"] for line in lines]


def times(lines: list[dict[str, Any]]) -> list[int | None]:
    return [line["t"] for line in lines]


# ---------------------------------------------------------------- LRC stamps


def test_timed_reads_one_line_per_stamp() -> None:
    lines = lyrics._timed(LRC)
    assert lines == [
        {"t": 1500, "text": "O relógio da cozinha aprendeu a nadar"},
        {"t": 4000, "text": "Guardei três nuvens na gaveta do meio"},
        {"t": 7250, "text": ""},
        {"t": 9000, "text": "A escada desceu sozinha para o jardim"},
    ]


@pytest.mark.parametrize(
    ("stamp", "expected"),
    [
        ("[00:01]", 1000),
        ("[00:01.5]", 1500),
        ("[00:01.05]", 1050),
        ("[00:01.50]", 1500),
        ("[00:01.123]", 1123),
        ("[00:01:50]", 1500),
        ("[1:02.00]", 62_000),
        ("[12:34.56]", 754_560),
        ("[100:00.00]", 6_000_000),
    ],
)
def test_timed_stamp_shapes(stamp: str, expected: int) -> None:
    assert lyrics._timed(f"{stamp}Linha de teste") == [{"t": expected, "text": "Linha de teste"}]


@pytest.mark.parametrize(
    "row",
    ["[00:61.00]Segundos demais", "[aa:01.00]Sem minutos", "Sem carimbo nenhum", "00:01.00 Sem colchetes"],
)
def test_timed_ignores_rows_without_a_valid_stamp(row: str) -> None:
    assert lyrics._timed(row) == []


def test_timed_repeats_a_row_for_each_of_its_stamps() -> None:
    lines = lyrics._timed("[00:10.00][00:30.00][01:00.00]O refrão que volta\n[00:20.00]O verso do meio")
    assert lines == [
        {"t": 10_000, "text": "O refrão que volta"},
        {"t": 20_000, "text": "O verso do meio"},
        {"t": 30_000, "text": "O refrão que volta"},
        {"t": 60_000, "text": "O refrão que volta"},
    ]


def test_timed_sorts_rows_that_arrive_out_of_order() -> None:
    lines = lyrics._timed("[00:09.00]Terceira\n[00:01.00]Primeira\n[00:05.00]Segunda")
    assert texts(lines) == ["Primeira", "Segunda", "Terceira"]


def test_timed_takes_word_stamps_out_of_the_text() -> None:
    row = "[00:02.00]<00:02.00>Cada <00:02.40>palavra <00:02:80>marcada<00:03.10>"
    assert lyrics._timed(row) == [{"t": 2000, "text": "Cada palavra marcada"}]


def test_timed_drops_headers_and_keeps_blank_rows_that_have_a_stamp() -> None:
    lines = lyrics._timed("[ar:Banda Fictícia]\n[offset:+250]\n[by:alguém]\n[00:03.00]\n[00:05.00]Uma linha")
    assert lines == [{"t": 3000, "text": ""}, {"t": 5000, "text": "Uma linha"}]


def test_timed_accepts_windows_line_endings_and_surrounding_spaces() -> None:
    assert lyrics._timed("[00:01.00]  Com espaços  \r\n[00:02.00]Outra\r\n") == [
        {"t": 1000, "text": "Com espaços"},
        {"t": 2000, "text": "Outra"},
    ]


# ---------------------------------------------------------------- plain text


def test_plain_keeps_rows_and_blank_rows_between_verses() -> None:
    assert lyrics._plain("\n\nPrimeiro verso\nSegundo verso\n\nOutra estrofe\n\n") == [
        {"t": None, "text": "Primeiro verso"},
        {"t": None, "text": "Segundo verso"},
        {"t": None, "text": ""},
        {"t": None, "text": "Outra estrofe"},
    ]


def test_plain_takes_out_stamps_word_stamps_and_headers() -> None:
    lines = lyrics._plain("[ti:Mapa de Papel]\n[re:editor]\n[00:01.00]Uma <00:01.50>linha\n[Refrão]\nOutra linha")
    assert texts(lines) == ["Uma linha", "[Refrão]", "Outra linha"]
    assert times(lines) == [None, None, None]


# ------------------------------------------------------------------ from_text


def test_from_text_is_timed_when_the_text_has_stamps() -> None:
    found = lyrics.from_text(LRC, "Arquivo local")
    assert found is not None
    assert found["synced"] is True
    assert found["provider"] == "Arquivo local"
    assert times(found["lines"]) == [1500, 4000, 7250, 9000]


def test_from_text_is_plain_when_there_are_no_stamps() -> None:
    found = lyrics.from_text("Primeiro verso\nSegundo verso", "Fonte de teste")
    assert found == {
        "synced": False,
        "provider": "Fonte de teste",
        "lines": [{"t": None, "text": "Primeiro verso"}, {"t": None, "text": "Segundo verso"}],
    }


@pytest.mark.parametrize("text", [None, "", "   \n  ", 42, b"bytes", ["lista"], "[ti:Só cabeçalho]\n[ar:Ninguém]"])
def test_from_text_has_nothing_to_give(text: Any) -> None:
    assert lyrics.from_text(text, "Fonte de teste") is None


def test_from_text_needs_two_stamped_lines_to_count_as_timed() -> None:
    found = lyrics.from_text("[00:01.00]Uma linha só", "Fonte de teste")
    assert found == {"synced": False, "provider": "Fonte de teste", "lines": [{"t": None, "text": "Uma linha só"}]}


def test_from_text_with_only_empty_stamped_rows_is_nothing() -> None:
    assert lyrics.from_text("[00:01.00]\n[00:02.00]\n[00:03.00]", "Fonte de teste") is None


@pytest.mark.parametrize(
    "credit",
    [
        "作词 : Fulano de Tal",
        "作曲 : Beltrano",
        "编曲：Sicrano",
        "制作人 : Alguém",
        "词：Fulano",
        "曲：Beltrano",
        "Lyrics by: Fulano de Tal",
        "written by : Beltrano",
        "COMPOSED BY：Sicrano",
        "Produced by: Alguém",
        "  Lyrics by: com espaço antes",
    ],
)
def test_from_text_drops_credit_rows_from_timed_lyrics(credit: str) -> None:
    text = f"[00:00.00]{credit}\n[00:05.00]A primeira linha cantada\n[00:09.00]A segunda linha cantada"
    found = lyrics.from_text(text, "Fonte de teste")
    assert found is not None and found["synced"] is True
    assert texts(found["lines"]) == ["A primeira linha cantada", "A segunda linha cantada"]


def test_from_text_keeps_sung_lines_that_only_look_like_credits() -> None:
    text = (
        "[00:01.00]Escrevi: não volto mais\n"
        "[00:04.00]O produtor da chuva dormiu\n"
        "[00:07.00]Letra por letra, sem pressa"
    )
    found = lyrics.from_text(text, "Fonte de teste")
    assert found is not None
    assert len(found["lines"]) == 3


def test_from_text_falls_back_to_plain_when_credits_were_all_there_was_but_one() -> None:
    found = lyrics.from_text("[00:00.00]作词 : Fulano\n[00:05.00]Uma linha cantada", "Fonte de teste")
    assert found is not None
    assert found["synced"] is False  # one timed line is not enough to follow along


# --------------------------------------------------------------- parse_lrclib


def test_parse_lrclib_prefers_the_timed_text() -> None:
    record = {
        "instrumental": False,
        "plainLyrics": "Primeiro verso\nSegundo verso",
        "syncedLyrics": "[00:01.00]Primeiro verso\n[00:03.00]Segundo verso",
    }
    assert lyrics.parse_lrclib(record) == {
        "synced": True,
        "provider": lyrics.SOURCES["lrclib"],
        "lines": [{"t": 1000, "text": "Primeiro verso"}, {"t": 3000, "text": "Segundo verso"}],
    }


def test_parse_lrclib_uses_plain_text_without_inventing_timings() -> None:
    found = lyrics.parse_lrclib({"plainLyrics": "Primeiro verso\n\nSegundo verso", "syncedLyrics": None})
    assert found is not None
    assert found["synced"] is False
    assert found["provider"] == lyrics.SOURCES["lrclib"]
    assert found["lines"] == [
        {"t": None, "text": "Primeiro verso"},
        {"t": None, "text": ""},
        {"t": None, "text": "Segundo verso"},
    ]


def test_parse_lrclib_can_be_told_to_ignore_the_timings() -> None:
    record = {"plainLyrics": "Verso sem tempo", "syncedLyrics": "[00:01.00]Verso com tempo\n[00:02.00]Outro"}
    found = lyrics.parse_lrclib(record, timed=False)
    assert found is not None
    assert found["synced"] is False
    assert texts(found["lines"]) == ["Verso sem tempo"]


def test_parse_lrclib_untimed_falls_back_to_the_timed_text_without_its_stamps() -> None:
    found = lyrics.parse_lrclib({"plainLyrics": "  ", "syncedLyrics": "[00:01.00]Um verso\n[00:02.00]Outro verso"}, timed=False)
    assert found is not None
    assert found["synced"] is False
    assert found["lines"] == [{"t": None, "text": "Um verso"}, {"t": None, "text": "Outro verso"}]


def test_parse_lrclib_timed_text_without_stamps_counts_as_plain() -> None:
    found = lyrics.parse_lrclib({"syncedLyrics": "Sem carimbo\nNenhum mesmo"})
    assert found is not None
    assert found["synced"] is False
    assert texts(found["lines"]) == ["Sem carimbo", "Nenhum mesmo"]


@pytest.mark.parametrize(
    "record",
    [
        None,
        "texto",
        [],
        {},
        {"instrumental": True, "plainLyrics": "Não deveria aparecer", "syncedLyrics": "[00:01.00]Nem isto"},
        {"plainLyrics": "", "syncedLyrics": ""},
        {"plainLyrics": "   ", "syncedLyrics": None},
        {"plainLyrics": 12, "syncedLyrics": ["lista"]},
    ],
)
def test_parse_lrclib_has_nothing_to_give(record: Any) -> None:
    assert lyrics.parse_lrclib(record) is None


# --------------------------------------------------------------- from_spotify


def spotify(sync_type: str, rows: list[tuple[int, str]], provider: str | None = "ProvedorTeste") -> SimpleNamespace:
    """A stand-in for SpotAPI's Lyrics model: just the attributes Lazulify reads."""
    return SimpleNamespace(
        sync_type=sync_type,
        provider=provider,
        lines=[SimpleNamespace(start_time_ms=start, words=words) for start, words in rows],
    )


@pytest.mark.parametrize("sync_type", ["LINE_SYNCED", "SYLLABLE_SYNCED"])
def test_from_spotify_timed(sync_type: str) -> None:
    found = lyrics.from_spotify(spotify(sync_type, [(1000, "Uma linha inventada"), (2500, "♪"), (4000, "Outra linha")]))
    assert found == {
        "synced": True,
        "provider": "Spotify · ProvedorTeste",
        "lines": [
            {"t": 1000, "text": "Uma linha inventada"},
            {"t": 2500, "text": ""},
            {"t": 4000, "text": "Outra linha"},
        ],
    }


def test_from_spotify_untimed_has_no_times() -> None:
    found = lyrics.from_spotify(spotify("UNSYNCED", [(0, "Uma linha inventada"), (0, "Outra linha")]))
    assert found is not None
    assert found["synced"] is False
    assert times(found["lines"]) == [None, None]
    assert texts(found["lines"]) == ["Uma linha inventada", "Outra linha"]


@pytest.mark.parametrize("provider", [None, ""])
def test_from_spotify_without_a_provider_is_just_spotify(provider: str | None) -> None:
    found = lyrics.from_spotify(spotify("LINE_SYNCED", [(0, "Uma linha")], provider=provider))
    assert found is not None
    assert found["provider"] == "Spotify"


@pytest.mark.parametrize("rows", [[], [(0, "♪"), (5000, "♪")], [(0, "")]])
def test_from_spotify_with_no_words_is_nothing(rows: list[tuple[int, str]]) -> None:
    assert lyrics.from_spotify(spotify("LINE_SYNCED", rows)) is None


# ---------------------------------------------------------------- clean_title


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Mapa de Papel", "Mapa de Papel"),
        ("Mapa de Papel (feat. Fulano)", "Mapa de Papel"),
        ("Mapa de Papel - Ao Vivo", "Mapa de Papel"),
        ("Mapa de Papel - Remasterizado 2011", "Mapa de Papel"),
        ("Mapa de Papel [Deluxe] (Versão Acústica)", "Mapa de Papel"),
        ("Mapa de Papel (com Beltrano) - Ao Vivo", "Mapa de Papel"),
        ("Meio-Dia", "Meio-Dia"),
        ("(Intro)", "(Intro)"),
        ("  Mapa de Papel  ", "Mapa de Papel"),
    ],
)
def test_clean_title(name: str, expected: str) -> None:
    assert lyrics.clean_title(name) == expected


# ------------------------------------------------------------------- matching


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Coração Valente!", "coracao valente"),
        ("  MAPA   de_papel ", "mapa de papel"),
        ("Zé & Zézinho", "ze zezinho"),
        ("Straße", "strasse"),
        ("ﬁm", "fim"),
        ("São João, Pt. 2", "sao joao pt 2"),
        ("", ""),
        (None, ""),
        (42, ""),
    ],
)
def test_fold(text: Any, expected: str) -> None:
    assert lyrics._fold(text) == expected


@pytest.mark.parametrize(
    ("found", "wanted"),
    [
        ("Mapa de Papel", "Mapa de Papel"),
        ("mapa de papel", "MAPA DE PAPEL"),
        ("Coracao de Vidro", "Coração de Vidro"),
        ("Mapa de Papel (feat. Fulano)", "Mapa de Papel"),
        ("Mapa de Papel", "Mapa de Papel (feat. Fulano)"),
        ("Mapa de Papel - Ao Vivo", "Mapa de Papel"),
        ("Mapa de Papel", "Mapa de Papel - Remasterizado 2011"),
        ("Mapa de Papel!", "Mapa, de Papel"),
    ],
)
def test_same_title(found: str, wanted: str) -> None:
    assert lyrics._same_title(found, wanted) is True


@pytest.mark.parametrize(
    ("found", "wanted"),
    [
        ("Mapa de Pano", "Mapa de Papel"),
        ("Mapa", "Mapa de Papel"),
        ("", "Mapa de Papel"),
        ("   ", "Mapa de Papel"),
        (None, "Mapa de Papel"),
        (42, "42"),
    ],
)
def test_not_the_same_title(found: Any, wanted: str) -> None:
    assert lyrics._same_title(found, wanted) is False


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        ("Banda Fictícia", "Banda Fictícia"),
        ("Banda Fictícia", "banda ficticia"),
        ("Zé Ninguém", "ZE NINGUEM"),
        ("Fulano", "Fulano & Beltrano"),
        ("Fulano & Beltrano", "Fulano"),
        ("Fulano feat. Beltrano", "Beltrano, Fulano"),
        ("Fulano e Beltrano", "Fulano y Beltrano"),
        ("Fulano com Beltrano", "Fulano ft. Beltrano"),
        ("The Inventados", "Inventados"),
        ("Fulano", "Fulano, Beltrano and Sicrano"),
    ],
)
def test_same_artist(wanted: str, found: str) -> None:
    assert lyrics._same_artist(wanted, found) is True


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        ("Fulano", "Beltrano"),
        ("Fulano & Beltrano", "Fulano & Sicrano"),
        ("Fulano", ""),
        ("", "Fulano"),
        ("Fulano", None),
        ("The", "The"),
        ("feat.", "Fulano"),
    ],
)
def test_not_the_same_artist(wanted: str, found: Any) -> None:
    assert lyrics._same_artist(wanted, found) is False


# -------------------------------------------------------------- KuGou helpers


def test_decoded_reads_base64_text() -> None:
    text = "[00:01.00]Uma linha com acentuação\n[00:02.00]これはテストの行です"
    assert lyrics._decoded(base64.b64encode(text.encode("utf-8")).decode("ascii")) == text


@pytest.mark.parametrize("content", [None, "", 42, b"Zm9v", ["Zm9v"], "abc", "isto não é base64"])
def test_decoded_gives_none_on_junk(content: Any) -> None:
    assert lyrics._decoded(content) is None


def test_decoded_never_yields_text_out_of_symbols() -> None:
    assert not lyrics._decoded("!!!!")


def test_decoded_survives_bytes_that_are_not_utf8() -> None:
    found = lyrics._decoded(base64.b64encode(b"\xff\xfeabc").decode("ascii"))
    assert isinstance(found, str) and found.endswith("abc")


def rows(*words: str) -> list[dict[str, Any]]:
    return [{"t": 1000 * index, "text": text} for index, text in enumerate(words)]


def test_without_credits_drops_the_opening_title_row() -> None:
    lines = rows("Mapa de Papel - Banda Fictícia", "A primeira linha cantada", "A segunda linha cantada")
    kept = lyrics._without_credits(lines, "Mapa de Papel", "Banda Fictícia")
    assert texts(kept) == ["A primeira linha cantada", "A segunda linha cantada"]
    assert times(kept) == [1000, 2000]  # the lines that stay keep their own times


def test_without_credits_matches_the_title_row_loosely() -> None:
    lines = rows("mapa de papel (ao vivo) - BANDA FICTICIA", "A primeira linha cantada")
    assert texts(lyrics._without_credits(lines, "Mapa de Papel", "Banda Fictícia")) == ["A primeira linha cantada"]


def test_without_credits_drops_rows_labelled_with_a_full_width_colon() -> None:
    lines = rows(
        "Producer：Fulano de Tal",
        "作词：Beltrano",
        "A primeira linha cantada",
        "Mixing Engineer：Sicrano",
        "A segunda linha cantada",
    )
    kept = lyrics._without_credits(lines, "Mapa de Papel", "Banda Fictícia")
    assert texts(kept) == ["A primeira linha cantada", "A segunda linha cantada"]


def test_without_credits_keeps_what_is_sung() -> None:
    lines = rows(
        "Um verso - com travessão no meio",
        "Outro título - Outra banda",
        "Ela disse: eu fico aqui",
        "Mapa de Papel - Banda Fictícia",  # the title again, but as the refrain further down
        "",
    )
    lines.insert(3, {"t": 2500, "text": "Mais um verso qualquer"})
    kept = lyrics._without_credits(lines, "Mapa de Papel", "Banda Fictícia")
    assert kept == lines


def test_without_credits_on_nothing() -> None:
    assert lyrics._without_credits([], "Mapa de Papel", "Banda Fictícia") == []


def test_translated_when_most_lines_are_in_cjk_writing_and_the_song_is_not() -> None:
    lines = rows("这是一行测试文字", "这是另一行测试文字", "A única linha em português")
    assert lyrics._translated(lines, "Mapa de Papel", "Banda Fictícia") is True


@pytest.mark.parametrize(
    "words",
    [
        ("テストの行です", "もうひとつの行です"),  # Japanese
        ("시험용 가사 한 줄", "시험용 가사 두 줄"),  # Korean
    ],
)
def test_translated_knows_japanese_and_korean_writing(words: tuple[str, ...]) -> None:
    assert lyrics._translated(rows(*words), "Mapa de Papel", "Banda Fictícia") is True


def test_translated_is_false_when_the_song_itself_is_in_cjk_writing() -> None:
    lines = rows("这是一行测试文字", "这是另一行测试文字")
    assert lyrics._translated(lines, "测试歌曲", "Banda Fictícia") is False
    assert lyrics._translated(lines, "Mapa de Papel", "测试乐队") is False


def test_translated_needs_more_than_three_lines_in_ten() -> None:
    latin = ["Linha inventada número %d" % number for number in range(7)]
    three_in_ten = rows(*latin, "这是一行测试文字", "这是第二行", "这是第三行")
    assert lyrics._translated(three_in_ten, "Mapa de Papel", "Banda Fictícia") is False
    four_in_eleven = rows(*latin, "这是一行测试文字", "这是第二行", "这是第三行", "这是第四行")
    assert lyrics._translated(four_in_eleven, "Mapa de Papel", "Banda Fictícia") is True


def test_translated_does_not_count_empty_lines() -> None:
    lines = rows("", "", "", "", "这是一行测试文字", "Uma linha em português")
    assert lyrics._translated(lines, "Mapa de Papel", "Banda Fictícia") is True  # one of the two sung lines


@pytest.mark.parametrize("words", [(), ("", ""), ("Só português aqui", "E aqui também")])
def test_not_translated(words: tuple[str, ...]) -> None:
    assert lyrics._translated(rows(*words), "Mapa de Papel", "Banda Fictícia") is False
