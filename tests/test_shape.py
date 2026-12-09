"""Shaping Spotify's answers into the records the interface reads.

The inputs are small hand-made payloads. The image addresses use the reserved ``.test``
domain and are never fetched.
"""

from __future__ import annotations

from typing import Any

import pytest

from lazulify import shape

Json = dict[str, Any]
IMG = "https://img.test"


def sources(*widths: int | None, name: str = "capa") -> list[Json]:
    return [
        {"url": f"{IMG}/{name}-{width or 'x'}.jpg", **({"width": width, "height": width} if width else {})}
        for width in widths
    ]


def track_obj(ident: str = "T1", name: str = "Faixa Um", **extra: Any) -> Json:
    return {
        "uri": f"spotify:track:{ident}",
        "name": name,
        "duration": {"total_milliseconds": 180_000},
        "artists": {"items": [{"uri": "spotify:artist:A1", "profile": {"name": "Banda Fictícia"}}]},
        **extra,
    }


def album_obj(ident: str = "AL1", name: str = "Disco Azul", **extra: Any) -> Json:
    return {
        "uri": f"spotify:album:{ident}",
        "name": name,
        "type": "ALBUM",
        "date": {"year": 2021, "iso_string": "2021-03-05T00:00:00Z"},
        "cover_art": {
            "sources": sources(64, 300, 640),
            "extracted_colors": {"color_dark": {"hex": "#1E3A8A"}},
        },
        "artists": {"items": [{"uri": "spotify:artist:A1", "profile": {"name": "Banda Fictícia"}}]},
        **extra,
    }


# ------------------------------------------------------------------------ dig


def test_dig_walks_mappings_and_lists() -> None:
    data = {"a": {"b": [{"c": 1}, {"c": 2}]}}
    assert shape.dig(data, "a", "b", 0, "c") == 1
    assert shape.dig(data, "a", "b", 1, "c") == 2
    assert shape.dig(data, "a", "b", -1, "c") == 2
    assert shape.dig(data, "a") == {"b": [{"c": 1}, {"c": 2}]}
    assert shape.dig(data) is data


@pytest.mark.parametrize(
    "path",
    [
        ("x",),
        ("a", "x"),
        ("a", "b", 2),
        ("a", "b", -3),
        ("a", "b", "c"),  # a key asked of a list
        ("a", 0),  # an index asked of a mapping
        ("a", "b", 0, "c", "d"),  # a step past a number
    ],
)
def test_dig_gives_none_for_any_missing_step(path: tuple[str | int, ...]) -> None:
    assert shape.dig({"a": {"b": [{"c": 1}, {"c": 2}]}}, *path) is None


@pytest.mark.parametrize("value", [None, 42, "texto", [], 3.5, True])
def test_dig_on_things_that_are_not_mappings(value: Any) -> None:
    assert shape.dig(value, "a") is None
    assert shape.dig(value, "a", 0, "b") is None


def test_dig_does_not_index_strings_or_tuples() -> None:
    assert shape.dig({"a": "texto"}, "a", 0) is None
    assert shape.dig({"a": (1, 2)}, "a", 0) is None


def test_dig_returns_falsy_values_as_they_are() -> None:
    assert shape.dig({"a": 0}, "a") == 0
    assert shape.dig({"a": ""}, "a") == ""
    assert shape.dig({"a": False}, "a") is False
    assert shape.dig({"a": None}, "a", "b") is None


# --------------------------------------------------------------- small helpers


def test_rows_is_the_list_itself_or_no_rows_at_all() -> None:
    found = [1, {"a": 2}, None]
    assert shape.rows(found) is found
    assert shape.rows([]) == []
    for wrong in (None, 7, 0, 3.5, True, "texto", {"items": [1]}, (1, 2), {1, 2}):
        assert shape.rows(wrong) == []


def test_snake_converts_keys_all_the_way_down() -> None:
    raw = {
        "__typename": "Track",
        "albumOfTrack": {"coverArt": {"sources": [{"maxWidth": 64, "url": "x"}]}},
        "trackNumber": 3,
        "already_snake": {"isPlayable": True},
        "items": [{"addedAt": "2024"}, "texto", 7],
        5: "chave que não é texto",
    }
    assert shape.snake(raw) == {
        "typename": "Track",
        "album_of_track": {"cover_art": {"sources": [{"max_width": 64, "url": "x"}]}},
        "track_number": 3,
        "already_snake": {"is_playable": True},
        "items": [{"added_at": "2024"}, "texto", 7],
        5: "chave que não é texto",
    }


@pytest.mark.parametrize("value", [None, 3, "camelCase fica como está", [1, "a"]])
def test_snake_leaves_plain_values_alone(value: Any) -> None:
    assert shape.snake(value) == value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('Uma <a href="spotify:artist:x">banda</a> que n&atilde;o existe.', "Uma banda que não existe."),
        ("  Rock &amp; Samba  ", "Rock & Samba"),
        ("<b>negrito</b><br/>linha", "negritolinha"),
        ("sem marcação", "sem marcação"),
        ("", ""),
        (None, ""),
        (42, ""),
    ],
)
def test_plain(text: Any, expected: str) -> None:
    assert shape.plain(text) == expected


@pytest.mark.parametrize(
    ("uri", "kind", "ident"),
    [
        ("spotify:track:T1", "track", "T1"),
        ("spotify:album:AL1", "album", "AL1"),
        ("spotify:artist:A1", "artist", "A1"),
        ("spotify:playlist:P1", "playlist", "P1"),
        ("spotify:episode:E1", "episode", "E1"),
        ("spotify:user:fulano:collection", "collection", "collection"),
        ("spotify:user:fulano:playlist:P1", "user", "P1"),
        ("local:track:localabc", "track", "localabc"),
        ("spotify:track", "", "track"),
        ("sem-dois-pontos", "", "sem-dois-pontos"),
        ("", "", ""),
    ],
)
def test_uri_kind_and_id(uri: str, kind: str, ident: str) -> None:
    assert shape.uri_kind(uri) == kind
    assert shape.uri_id(uri) == ident


# --------------------------------------------------------------------- images


def test_images_picks_a_list_sized_cover_and_the_largest() -> None:
    assert shape.images({"cover_art": {"sources": sources(64, 300, 640)}}) == (f"{IMG}/capa-300.jpg", f"{IMG}/capa-640.jpg")
    assert shape.images({"cover_art": {"sources": sources(640, 200)}}) == (f"{IMG}/capa-200.jpg", f"{IMG}/capa-640.jpg")
    assert shape.images({"cover_art": {"sources": sources(160, 320, 1000)}}) == (f"{IMG}/capa-320.jpg", f"{IMG}/capa-1000.jpg")


def test_images_with_one_source_uses_it_for_both() -> None:
    assert shape.images({"sources": sources(640)}) == (f"{IMG}/capa-640.jpg", f"{IMG}/capa-640.jpg")


@pytest.mark.parametrize(
    "wrap",
    [
        lambda found: {"cover_art": {"sources": found}},
        lambda found: {"visuals": {"avatar_image": {"sources": found}}},
        lambda found: {"images": {"items": [{"sources": found}]}},
        lambda found: {"avatar": {"sources": found}},
        lambda found: {"image": {"sources": found}},
        lambda found: {"album_of_track": {"cover_art": {"sources": found}}},
        lambda found: {"cover": {"sources": found}},
        lambda found: {"sources": found},
    ],
)
def test_images_finds_the_sources_wherever_the_resource_keeps_them(wrap: Any) -> None:
    assert shape.images(wrap(sources(64, 300, 640))) == (f"{IMG}/capa-300.jpg", f"{IMG}/capa-640.jpg")


def test_images_reads_height_when_there_is_no_width() -> None:
    found = [
        {"url": f"{IMG}/pequena.jpg", "height": 64},
        {"url": f"{IMG}/grande.jpg", "height": 640},
        {"url": f"{IMG}/media.jpg", "height": 300},
    ]
    assert shape.images({"sources": found}) == (f"{IMG}/media.jpg", f"{IMG}/grande.jpg")


def test_images_treats_a_source_without_a_size_as_list_sized() -> None:
    found = [{"url": f"{IMG}/sem-tamanho.jpg"}, {"url": f"{IMG}/grande.jpg", "width": 640}]
    assert shape.images({"sources": found}) == (f"{IMG}/sem-tamanho.jpg", f"{IMG}/grande.jpg")


def test_images_skips_sources_without_an_address() -> None:
    found = [{"width": 300}, {"url": "", "width": 300}, "lixo", None, {"url": f"{IMG}/boa.jpg", "width": 640}]
    assert shape.images({"sources": found}) == (f"{IMG}/boa.jpg", f"{IMG}/boa.jpg")


@pytest.mark.parametrize(
    "obj",
    [
        None,
        {},
        [],
        "texto",
        42,
        {"cover_art": None},
        {"cover_art": {"sources": []}},
        {"sources": [{"width": 300}]},
        {"sources": "texto"},
    ],
)
def test_images_with_nothing_to_show(obj: Any) -> None:
    assert shape.images(obj) == (None, None)


def test_color() -> None:
    assert shape.color({"cover_art": {"extracted_colors": {"color_dark": {"hex": "#1E3A8A"}}}}) == "#1E3A8A"
    assert shape.color({"visuals": {"avatar_image": {"extracted_colors": {"color_dark": {"hex": "#0A0F2C"}}}}}) == "#0A0F2C"
    assert shape.color({"images": {"items": [{"extracted_colors": {"color_dark": {"hex": "#ABCDEF"}}}]}}) == "#ABCDEF"
    assert shape.color({"cover_art": {"extracted_colors": {"color_dark": {"hex": "1E3A8A"}}}}) is None
    assert shape.color({"cover_art": {"extracted_colors": {"color_dark": {"hex": 255}}}}) is None
    assert shape.color({}) is None
    assert shape.color(None) is None


# -------------------------------------------------------------------- artists


def test_artists_gathers_every_list_once_in_order() -> None:
    obj = {
        "first_artist": {"items": [{"uri": "spotify:artist:A2", "profile": {"name": "Segunda"}}]},
        "artists": {
            "items": [
                {"uri": "spotify:artist:A1", "profile": {"name": "Primeira"}},
                {"uri": "spotify:artist:A2", "profile": {"name": "Segunda de novo"}},
            ]
        },
        "other_artists": {"items": [{"uri": "spotify:artist:A3", "name": "Terceira"}]},
    }
    assert shape.artists(obj) == [
        {"name": "Primeira", "uri": "spotify:artist:A1"},
        {"name": "Segunda de novo", "uri": "spotify:artist:A2"},
        {"name": "Terceira", "uri": "spotify:artist:A3"},
    ]


def test_artists_skips_rows_without_a_name_or_an_address() -> None:
    junk = [{"uri": "spotify:artist:A1"}, {"profile": {"name": "Sem endereço"}}, None, "lixo", {"uri": 5, "name": "x"}]
    obj = {"artists": {"items": junk}}
    assert shape.artists(obj) == []
    assert shape.artists({}) == []
    assert shape.artists(None) == []
    assert shape.artists({"artists": {"items": "lixo"}}) == []


# ---------------------------------------------------------------------- track


def test_track_full_record() -> None:
    obj = track_obj(
        album_of_track=album_obj(),
        content_rating={"label": "EXPLICIT"},
        playability={"playable": True},
        playcount="4321",
        track_number=3,
        disc_number=1,
        saved=True,
    )
    assert shape.track(obj, uid="u1") == {
        "type": "track",
        "uri": "spotify:track:T1",
        "id": "T1",
        "name": "Faixa Um",
        "artists": [{"name": "Banda Fictícia", "uri": "spotify:artist:A1"}],
        "album": {"name": "Disco Azul", "uri": "spotify:album:AL1"},
        "image": f"{IMG}/capa-300.jpg",
        "image_lg": f"{IMG}/capa-640.jpg",
        "color": "#1E3A8A",
        "duration_ms": 180_000,
        "explicit": True,
        "playable": True,
        "playcount": 4321,
        "number": 3,
        "disc": 1,
        "saved": True,
        "uid": "u1",
    }


def test_track_bare_record_has_safe_defaults() -> None:
    assert shape.track({"uri": "spotify:track:T9"}) == {
        "type": "track",
        "uri": "spotify:track:T9",
        "id": "T9",
        "name": "",
        "artists": [],
        "album": None,
        "image": None,
        "image_lg": None,
        "color": None,
        "duration_ms": 0,
        "explicit": False,
        "playable": True,
    }


def test_track_takes_cover_and_title_from_the_album_it_is_listed_in() -> None:
    record = shape.track(track_obj(), album=album_obj())
    assert record is not None
    assert record["album"] == {"name": "Disco Azul", "uri": "spotify:album:AL1"}
    assert record["image"] == f"{IMG}/capa-300.jpg"
    assert record["color"] == "#1E3A8A"


def test_track_prefers_its_own_album_over_the_one_given() -> None:
    record = shape.track(track_obj(album_of_track=album_obj("AL2", "Disco Verde")), album=album_obj())
    assert record is not None
    assert record["album"] == {"name": "Disco Verde", "uri": "spotify:album:AL2"}


def test_track_reads_the_other_place_spotify_keeps_the_length() -> None:
    record = shape.track({"uri": "spotify:track:T1", "track_duration": {"total_milliseconds": 99_000}})
    assert record is not None and record["duration_ms"] == 99_000


def test_track_flags() -> None:
    blocked = shape.track(track_obj(playability={"playable": False}, content_rating={"label": "NONE"}, saved=False))
    assert blocked is not None
    assert blocked["playable"] is False
    assert blocked["explicit"] is False
    assert blocked["saved"] is False
    unknown = shape.track(track_obj(saved="sim", playcount=True, track_number="x", disc_number=None))
    assert unknown is not None
    assert not {"saved", "playcount", "number", "disc", "uid"} & set(unknown)


def test_track_accepts_episodes() -> None:
    record = shape.track({"uri": "spotify:episode:E1", "name": "Episódio de teste"})
    assert record is not None
    assert (record["type"], record["id"], record["name"]) == ("track", "E1", "Episódio de teste")


@pytest.mark.parametrize(
    "obj",
    [None, {}, "texto", {"uri": None}, {"uri": 5}, {"uri": "spotify:album:AL1"}, {"uri": "spotify:artist:A1"}, {"uri": "T1"}],
)
def test_track_refuses_what_is_not_a_track(obj: Any) -> None:
    assert shape.track(obj) is None


# --------------------------------------------------------------- playlist row


def test_playlist_row_keeps_when_it_was_added_and_its_tempo_and_key() -> None:
    entry = {
        "uid": "linha1",
        "added_at": "2024-05-01T12:00:00Z",
        "item": track_obj(
            playlist_audio_attributes={
                "bpm": 127.6,
                "key": {"key": "A", "mode": "MODE_MINOR", "camelot_key": {"value": "8A"}},
            }
        ),
    }
    record = shape.playlist_row(entry)
    assert record is not None
    assert record["uid"] == "linha1"
    assert record["added_at"] == "2024-05-01T12:00:00Z"
    assert record["bpm"] == 128
    assert record["key"] == "Am"
    assert record["camelot"] == "8A"


def test_playlist_row_major_key_and_missing_extras() -> None:
    entry = {
        "uid": "linha2",
        "added_at": "1970-01-01T00:00:00Z",  # Spotify's way of saying "unknown"
        "item": track_obj(playlist_audio_attributes={"bpm": 0, "key": {"key": "C", "mode": "MODE_MAJOR"}}),
    }
    record = shape.playlist_row(entry)
    assert record is not None
    assert "added_at" not in record
    assert "bpm" not in record
    assert record["key"] == "C"
    assert "camelot" not in record


def test_playlist_row_without_audio_attributes() -> None:
    record = shape.playlist_row({"uid": "linha3", "item": track_obj()})
    assert record is not None
    assert not {"added_at", "bpm", "key", "camelot"} & set(record)


@pytest.mark.parametrize("entry", [None, {}, {"item": None}, {"item": {"uri": "spotify:album:AL1"}}, {"uid": "x"}])
def test_playlist_row_refuses_what_is_not_a_track(entry: Any) -> None:
    assert shape.playlist_row(entry) is None


# ---------------------------------------------------------------------- cards


def test_album_card() -> None:
    assert shape.album_card(album_obj()) == {
        "type": "album",
        "uri": "spotify:album:AL1",
        "id": "AL1",
        "name": "Disco Azul",
        "artists": [{"name": "Banda Fictícia", "uri": "spotify:artist:A1"}],
        "image": f"{IMG}/capa-300.jpg",
        "image_lg": f"{IMG}/capa-640.jpg",
        "color": "#1E3A8A",
        "year": 2021,
        "kind": "album",
    }


def test_album_card_year_and_kind_fallbacks() -> None:
    single = shape.album_card({"uri": "spotify:album:AL2", "type": "SINGLE", "date": {"iso_string": "1999-12-31T00:00:00Z"}})
    assert single is not None
    assert (single["year"], single["kind"], single["name"], single["artists"]) == (1999, "single", "", [])
    bare = shape.album_card({"uri": "spotify:album:AL3", "date": {"iso_string": "sem data"}})
    assert bare is not None
    assert (bare["year"], bare["kind"], bare["image"], bare["color"]) == (None, "album", None, None)


def test_artist_card() -> None:
    obj = {
        "uri": "spotify:artist:A1",
        "profile": {"name": "Banda Fictícia"},
        "visuals": {
            "avatar_image": {
                "sources": sources(160, 320, 640, name="rosto"),
                "extracted_colors": {"color_dark": {"hex": "#0A0F2C"}},
            }
        },
        "on_platform_reputation_trait": {"verification": {"is_verified": True}},
    }
    assert shape.artist_card(obj) == {
        "type": "artist",
        "uri": "spotify:artist:A1",
        "id": "A1",
        "name": "Banda Fictícia",
        "image": f"{IMG}/rosto-320.jpg",
        "image_lg": f"{IMG}/rosto-640.jpg",
        "color": "#0A0F2C",
        "verified": True,
    }


def test_artist_card_fallbacks() -> None:
    card = shape.artist_card({"uri": "spotify:artist:A2", "name": "Nome Simples"})
    assert card == {
        "type": "artist",
        "uri": "spotify:artist:A2",
        "id": "A2",
        "name": "Nome Simples",
        "image": None,
        "image_lg": None,
        "color": None,
        "verified": False,
    }
    unnamed = shape.artist_card(
        {"uri": "spotify:artist:A3", "on_platform_reputation_trait": {"verification": {"is_verified": "sim"}}}
    )
    assert unnamed is not None
    assert (unnamed["name"], unnamed["verified"]) == ("", False)


def test_playlist_card() -> None:
    obj = {
        "uri": "spotify:playlist:P1",
        "name": "Para Testar",
        "description": 'Feita por <a href="spotify:user:x">alguém</a> &amp; amigos',
        "images": {
            "items": [
                {"sources": sources(60, 300, 640, name="mosaico"), "extracted_colors": {"color_dark": {"hex": "#123456"}}}
            ]
        },
        "owner_v2": {"data": {"name": "Fulano de Tal", "uri": "spotify:user:fulano"}},
    }
    assert shape.playlist_card(obj) == {
        "type": "playlist",
        "uri": "spotify:playlist:P1",
        "id": "P1",
        "name": "Para Testar",
        "description": "Feita por alguém & amigos",
        "image": f"{IMG}/mosaico-300.jpg",
        "image_lg": f"{IMG}/mosaico-640.jpg",
        "color": "#123456",
        "owner": {"name": "Fulano de Tal", "uri": "spotify:user:fulano"},
    }


def test_playlist_card_without_an_owner() -> None:
    card = shape.playlist_card({"uri": "spotify:playlist:P2"})
    assert card is not None
    assert card["owner"] == {"name": "", "uri": None}
    assert (card["name"], card["description"], card["image"]) == ("", "", None)


@pytest.mark.parametrize(
    ("shaper", "right"),
    [
        (shape.album_card, "spotify:album:X"),
        (shape.artist_card, "spotify:artist:X"),
        (shape.playlist_card, "spotify:playlist:X"),
    ],
)
def test_cards_refuse_the_wrong_kind(shaper: Any, right: str) -> None:
    assert shaper({"uri": right}) is not None
    for wrong in ("spotify:track:X", "spotify:album:X", "spotify:artist:X", "spotify:playlist:X"):
        if wrong != right:
            assert shaper({"uri": wrong}) is None
    for junk in (None, {}, "texto", 42, [], {"uri": None}, {"uri": 7}):
        assert shaper(junk) is None


def test_compact_drops_the_gaps() -> None:
    assert shape.compact([{"a": 1}, None, {"b": 2}, None]) == [{"a": 1}, {"b": 2}]
    assert shape.compact(iter([])) == []


# --------------------------------------------------------------------- search


def test_search_shapes_each_kind_and_drops_what_does_not_fit() -> None:
    results = {
        "query": "disco azul",
        "tracks": [track_obj(), {"uri": "spotify:album:nao-e-faixa"}, None],
        "artists": [{"uri": "spotify:artist:A1", "profile": {"name": "Banda Fictícia"}}, {}],
        "albums": [album_obj(), {"uri": "spotify:track:nao-e-album"}],
        "playlists": [{"uri": "spotify:playlist:P1", "name": "Para Testar"}],
    }
    found = shape.search(results)
    assert found["query"] == "disco azul"
    assert [item["uri"] for item in found["tracks"]] == ["spotify:track:T1"]
    assert [item["name"] for item in found["artists"]] == ["Banda Fictícia"]
    assert [item["uri"] for item in found["albums"]] == ["spotify:album:AL1"]
    assert [item["type"] for item in found["playlists"]] == ["playlist"]


@pytest.mark.parametrize("results", [None, {}, "texto", {"tracks": None, "albums": []}])
def test_search_on_an_empty_answer(results: Any) -> None:
    assert shape.search(results) == {"query": "", "tracks": [], "artists": [], "albums": [], "playlists": []}


# ---------------------------------------------------------------------- album


def test_album_page() -> None:
    obj = album_obj(
        label="Selo de Teste",
        saved=True,
        copyright={"items": [{"text": "© 2021 Ninguém"}, {"text": ""}, {"type": "P"}]},
        tracks_v2={
            "total_count": 12,
            "items": [
                {"uid": "a", "track": track_obj("T1", "Faixa Um", track_number=1)},
                {"uid": "b", "track": track_obj("T2", "Faixa Dois", track_number=2, duration={"total_milliseconds": 60_000})},
                {"uid": "c", "track": {"uri": "spotify:album:nao-e-faixa"}},
            ],
        },
        more_albums_by_artist={
            "items": [
                {
                    "discography": {
                        "popular_releases_albums": {
                            "items": [album_obj("AL1"), album_obj("AL2", "Disco Verde"), {"uri": "lixo"}]
                        }
                    }
                }
            ]
        },
    )
    page = shape.album(obj)
    assert page["uri"] == "spotify:album:AL1"
    assert page["name"] == "Disco Azul"
    assert page["date"] == "2021-03-05T00:00:00Z"
    assert page["label"] == "Selo de Teste"
    assert page["copyright"] == ["© 2021 Ninguém"]
    assert page["total"] == 12
    assert page["duration_ms"] == 240_000
    assert page["saved"] is True
    assert [row["uid"] for row in page["tracks"]] == ["a", "b"]
    assert [row["number"] for row in page["tracks"]] == [1, 2]
    for row in page["tracks"]:  # every row carries the album it sits in, cover included
        assert row["album"] == {"name": "Disco Azul", "uri": "spotify:album:AL1"}
        assert row["image"] == f"{IMG}/capa-300.jpg"
    assert [item["uri"] for item in page["more"]] == ["spotify:album:AL2"]  # itself left out


def test_album_page_counts_its_rows_when_spotify_gives_no_total() -> None:
    page = shape.album(album_obj(tracks_v2={"items": [{"uid": "a", "track": track_obj()}]}))
    assert page["total"] == 1
    assert page["saved"] is False
    assert page["label"] == ""
    assert page["copyright"] == []
    assert page["more"] == []


@pytest.mark.parametrize("obj", [None, {}, "texto"])
def test_album_page_on_junk_is_an_empty_page(obj: Any) -> None:
    assert shape.album(obj) == {
        "date": None,
        "label": "",
        "copyright": [],
        "total": 0,
        "duration_ms": 0,
        "saved": False,
        "tracks": [],
        "more": [],
    }


# -------------------------------------------------------------- artist extras


def overview(header: list[Json] | None = None, related: Any = None) -> Json:
    """The artist overview as Spotify sends it (camelCase), cut down to what is read."""
    return {
        "uri": "spotify:artist:A1",
        "headerImage": {"data": {"sources": header}} if header is not None else None,
        "relatedContent": {"relatedArtists": {"items": related if related is not None else []}},
    }


def header(*widths: int, key: str = "maxWidth") -> list[Json]:
    return [{"url": f"{IMG}/topo-{width}.jpg", key: width} for width in widths]


@pytest.mark.parametrize(
    ("widths", "chosen"),
    [
        ((640, 1500, 2660), 1500),  # the smallest that still fills the page
        ((2660, 1500, 640), 1500),  # whatever the order
        ((1400, 2000), 1400),  # exactly wide enough counts
        ((1399, 640), 1399),  # none wide enough: the largest there is
        ((640, 1200, 1024), 1200),
        ((3000,), 3000),
        ((320,), 320),
    ],
)
def test_header_photo_choice(widths: tuple[int, ...], chosen: int) -> None:
    assert shape.HEADER_WIDTH == 1400
    extras = shape.artist_extras({"artistUnion": overview(header(*widths))})
    assert extras["header"] == f"{IMG}/topo-{chosen}.jpg"


def test_header_photo_reads_plain_width_too() -> None:
    extras = shape.artist_extras({"artistUnion": overview(header(640, 1500, 2660, key="width"))})
    assert extras["header"] == f"{IMG}/topo-1500.jpg"


def test_header_photo_only_from_secure_addresses() -> None:
    found = [
        {"url": "http://img.test/sem-tls.jpg", "maxWidth": 1500},
        {"url": "data:image/png;base64,AAAA", "maxWidth": 1600},
        {"url": None, "maxWidth": 1700},
        {"maxWidth": 1800},
        "lixo",
        {"url": f"{IMG}/topo-2660.jpg", "maxWidth": 2660},
    ]
    assert shape.artist_extras({"artistUnion": overview(found)})["header"] == f"{IMG}/topo-2660.jpg"
    assert shape.artist_extras({"artistUnion": overview(found[:5])})["header"] is None


def test_header_photo_without_a_size_is_the_last_choice() -> None:
    found = [{"url": f"{IMG}/sem-tamanho.jpg"}, {"url": f"{IMG}/topo-800.jpg", "maxWidth": 800}]
    assert shape.artist_extras({"artistUnion": overview(found)})["header"] == f"{IMG}/topo-800.jpg"
    assert shape.artist_extras({"artistUnion": overview(found[:1])})["header"] == f"{IMG}/sem-tamanho.jpg"


RELATED = [
    {
        "uri": "spotify:artist:R1",
        "profile": {"name": "Vizinhos Imaginários"},
        "visuals": {"avatarImage": {"sources": sources(160, 320, 640, name="r1")}},
    },
    {"uri": "spotify:artist:R2", "profile": {"name": "Sem Retrato"}},
    {"uri": "spotify:artist:R3", "visuals": {"avatarImage": {"sources": []}}},
    {"uri": "spotify:playlist:P1", "profile": {"name": "Não é artista"}},
    {"profile": {"name": "Sem endereço"}},
    {"uri": 5},
    None,
    "lixo",
]


def test_related_artists_come_with_their_pictures() -> None:
    extras = shape.artist_extras({"artistUnion": overview(related=RELATED)})
    assert extras["header"] is None
    assert extras["related"] == [
        {
            "type": "artist",
            "uri": "spotify:artist:R1",
            "id": "R1",
            "name": "Vizinhos Imaginários",
            "image": f"{IMG}/r1-320.jpg",
            "image_lg": f"{IMG}/r1-640.jpg",
        },
        {"type": "artist", "uri": "spotify:artist:R2", "id": "R2", "name": "Sem Retrato", "image": None, "image_lg": None},
        {"type": "artist", "uri": "spotify:artist:R3", "id": "R3", "name": "", "image": None, "image_lg": None},
    ]


def test_artist_extras_reads_both_envelopes_the_same_way() -> None:
    artist = overview(header(640, 1500, 2660), RELATED)
    bare = shape.artist_extras({"artistUnion": artist})
    wrapped = shape.artist_extras({"data": {"artistUnion": artist}})
    assert bare == wrapped
    assert bare["header"] == f"{IMG}/topo-1500.jpg"
    assert [item["id"] for item in bare["related"]] == ["R1", "R2", "R3"]


@pytest.mark.parametrize(
    "raw",
    [
        None,
        {},
        [],
        "texto",
        42,
        True,
        {"artistUnion": None},
        {"artistUnion": "texto"},
        {"artistUnion": []},
        {"artistUnion": {}},
        {"data": None},
        {"data": "texto"},
        {"data": {"artistUnion": None}},
        {"errors": [{"message": "algo deu errado"}]},
        {"artistUnion": {"headerImage": None, "relatedContent": None}},
        {"artistUnion": {"headerImage": {"data": None}, "relatedContent": {"relatedArtists": None}}},
        {"artistUnion": {"headerImage": {"data": {"sources": []}}, "relatedContent": {"relatedArtists": {"items": None}}}},
        {
            "artistUnion": {
                "headerImage": {"data": {"sources": ["lixo", None, 3]}},
                "relatedContent": {"relatedArtists": {"items": [None, 3, "x", {}]}},
            }
        },
        {"artistUnion": {"headerImage": "texto", "relatedContent": {"relatedArtists": {"items": "texto"}}}},
    ],
)
def test_artist_extras_on_junk(raw: Any) -> None:
    assert shape.artist_extras(raw) == {"header": None, "related": []}


@pytest.mark.parametrize("wrong", [7, 3.5, True, "texto", {"uri": "spotify:artist:R1"}])
def test_artist_extras_on_something_else_where_a_list_belongs(wrong: Any) -> None:
    for artist in (
        {"relatedContent": {"relatedArtists": {"items": wrong}}},
        {"headerImage": {"data": {"sources": wrong}}},
    ):
        assert shape.artist_extras({"artistUnion": artist}) == {"header": None, "related": []}


# --------------------------------------------------------------------- artist


def test_artist_page_from_a_small_hand_made_answer() -> None:
    obj = {
        "uri": "spotify:artist:A1",
        "saved": True,
        "profile": {
            "name": "Banda Fictícia",
            "biography": {"text": 'Uma <a href="spotify:artist:x">banda</a> que n&atilde;o existe.'},
        },
        "visuals": {
            "avatar_image": {
                "sources": sources(160, 320, 640, name="rosto"),
                "extracted_colors": {"color_dark": {"hex": "#0A0F2C"}},
            }
        },
        "on_platform_reputation_trait": {"verification": {"is_verified": True}},
        "stats": {
            "followers": 1234,
            "monthly_listeners": 5678,
            "world_rank": 0,
            "top_cities": {"items": [{"city": "Cidade Inventada", "country": "BR", "number_of_listeners": 99}]},
        },
        "discography": {
            "top_tracks": {
                "items": [
                    {
                        "uid": "t1",
                        "track": {
                            "uri": "spotify:track:T1",
                            "name": "Faixa Um",
                            "duration": {"total_milliseconds": 180_000},
                            "playcount": "4321",
                        },
                    },
                    {
                        "uid": "t2",
                        "track": track_obj(
                            "T2",
                            "Faixa Dois",
                            artists={"items": [{"uri": "spotify:artist:A9", "profile": {"name": "Convidada"}}]},
                        ),
                    },
                    {"uid": "t3", "track": {"uri": "spotify:album:nao-e-faixa"}},
                    {"uid": "t4"},
                ]
            },
            "popular_releases_albums": {"items": [album_obj("AL1"), {"uri": "lixo"}]},
            "albums": {"items": [{"releases": {"items": [album_obj("AL1")]}}, {"releases": {"items": []}}]},
            "singles": {"items": [{"releases": {"items": [album_obj("S1", "Compacto", type="SINGLE")]}}]},
            "compilations": {"items": []},
        },
        "related_content": {
            "related_artists": {
                "items": [
                    {"uri": "spotify:artist:R1", "profile": {"name": "Vizinhos Imaginários"}},
                    {"uri": "spotify:artist:R2"},
                    {"profile": {"name": "Sem endereço"}},
                ]
            }
        },
    }
    page = shape.artist(obj)

    assert page["type"] == "artist"
    assert page["uri"] == "spotify:artist:A1"
    assert page["id"] == "A1"
    assert page["name"] == "Banda Fictícia"
    assert page["image"] == f"{IMG}/rosto-320.jpg"
    assert page["image_lg"] == f"{IMG}/rosto-640.jpg"
    assert page["color"] == "#0A0F2C"
    assert page["verified"] is True
    assert page["header"] is None  # filled in later, from the raw overview
    assert page["followers"] == 1234
    assert page["monthly_listeners"] == 5678
    assert page["world_rank"] is None  # zero means "not ranked"
    assert page["bio"] == "Uma banda que não existe."
    assert page["saved"] is True

    assert [row["uri"] for row in page["top_tracks"]] == ["spotify:track:T1", "spotify:track:T2"]
    first, second = page["top_tracks"]
    assert first["uid"] == "t1"
    assert first["playcount"] == 4321
    assert first["artists"] == [{"name": "Banda Fictícia", "uri": "spotify:artist:A1"}]  # a bare row is the artist's own
    assert second["artists"] == [{"name": "Convidada", "uri": "spotify:artist:A9"}]

    assert [item["uri"] for item in page["popular"]] == ["spotify:album:AL1"]
    assert [item["uri"] for item in page["albums"]] == ["spotify:album:AL1"]
    assert [(item["uri"], item["kind"]) for item in page["singles"]] == [("spotify:album:S1", "single")]
    assert page["compilations"] == []
    assert page["related"] == [
        {"type": "artist", "uri": "spotify:artist:R1", "id": "R1", "name": "Vizinhos Imaginários"},
        {"type": "artist", "uri": "spotify:artist:R2", "id": "R2", "name": ""},
    ]
    assert page["cities"] == [{"city": "Cidade Inventada", "country": "BR", "listeners": 99}]


def test_artist_page_keeps_a_world_rank_that_is_there() -> None:
    assert shape.artist({"uri": "spotify:artist:A1", "stats": {"world_rank": 42}})["world_rank"] == 42


@pytest.mark.parametrize("wrong", [7, True, "texto", {"uri": "spotify:album:AL1"}])
def test_artist_page_with_something_else_where_its_lists_belong(wrong: Any) -> None:
    obj = {
        "uri": "spotify:artist:A1",
        "profile": {"name": "Banda Fictícia"},
        "stats": {"top_cities": {"items": wrong}},
        "discography": {
            "top_tracks": {"items": wrong},
            "popular_releases_albums": {"items": wrong},
            "albums": {"items": wrong},
            "singles": {"items": wrong},
            "compilations": {"items": wrong},
        },
        "related_content": {"related_artists": {"items": wrong}},
    }
    page = shape.artist(obj)
    assert page["name"] == "Banda Fictícia"  # the page is still there, only the lists are empty
    for key in ("top_tracks", "popular", "albums", "singles", "compilations", "related", "cities"):
        assert page[key] == [], key


# ------------------------------------------------------------ artist overview

ARTIST = "spotify:artist:A1"


def test_artist_overview_builds_the_whole_page(overview_of: Any) -> None:
    page = shape.artist_overview({"data": {"artistUnion": overview_of()}}, ARTIST)
    assert page is not None
    assert (page["type"], page["uri"], page["id"], page["name"]) == ("artist", ARTIST, "A1", "Banda Fictícia")
    assert page["image"] == f"{IMG}/rosto-320.jpg"
    assert page["image_lg"] == f"{IMG}/rosto-640.jpg"
    assert page["color"] == "#0A0F2C"
    assert page["verified"] is True
    assert page["header"] == f"{IMG}/topo-1500.jpg"
    assert (page["followers"], page["monthly_listeners"], page["world_rank"]) == (1234, 5678, None)
    assert page["bio"] == "Uma banda que não existe."
    assert page["saved"] is False
    assert [(item["uri"], item["name"], item["year"]) for item in page["popular"]] == [("spotify:album:AL1", "Disco Azul", 2021)]
    assert [item["uri"] for item in page["albums"]] == ["spotify:album:AL1"]
    assert [(item["uri"], item["kind"]) for item in page["singles"]] == [("spotify:album:S1", "single")]
    assert page["albums"][0]["image"] == f"{IMG}/al1-300.jpg"
    assert page["compilations"] == []
    assert page["cities"] == [{"city": "Cidade Inventada", "country": "BR", "listeners": 99}]


def test_artist_overview_top_tracks_keep_what_the_raw_rows_carry(overview_of: Any) -> None:
    page = shape.artist_overview({"artistUnion": overview_of()}, ARTIST)
    assert page is not None
    first, second = page["top_tracks"]
    assert first == {
        "type": "track",
        "uri": "spotify:track:T1",
        "id": "T1",
        "name": "Faixa Um",
        "artists": [{"name": "Banda Fictícia", "uri": ARTIST}, {"name": "Convidada", "uri": "spotify:artist:A9"}],
        "album": {"name": "", "uri": "spotify:album:AL1"},
        "image": f"{IMG}/al1-300.jpg",
        "image_lg": f"{IMG}/al1-640.jpg",
        "color": None,
        "duration_ms": 180_000,
        "explicit": True,
        "playable": True,
        "playcount": 4321,
        "disc": 1,
        "uid": "t1",
    }
    # A bare row (no artists, no album) is the artist's own, and simply has no cover yet.
    assert second["artists"] == [{"name": "Banda Fictícia", "uri": ARTIST}]
    assert (second["album"], second["image"], second["explicit"], second["playcount"]) == (None, None, False, 99)


def test_artist_overview_related_artists_come_with_their_pictures(overview_of: Any) -> None:
    page = shape.artist_overview({"artistUnion": overview_of()}, ARTIST)
    assert page is not None
    assert len(page["related"]) == 14
    assert page["related"][0] == {
        "type": "artist",
        "uri": "spotify:artist:R1",
        "id": "R1",
        "name": "Vizinhos Imaginários 1",
        "image": f"{IMG}/r1-320.jpg",
        "image_lg": f"{IMG}/r1-640.jpg",
    }


def test_artist_overview_reads_both_envelopes_the_same_way(overview_of: Any) -> None:
    union = overview_of()
    bare = shape.artist_overview({"artistUnion": union}, ARTIST)
    assert bare is not None
    assert bare == shape.artist_overview({"data": {"artistUnion": union}}, ARTIST)


def test_artist_overview_a_biography_with_no_text_costs_only_the_biography(overview_of: Any) -> None:
    union = overview_of()
    union["profile"] = {"name": "Banda Fictícia", "biography": {"type": "BLURB"}}
    page = shape.artist_overview({"data": {"artistUnion": union}}, ARTIST)
    assert page is not None
    assert page["bio"] == ""
    assert page["name"] == "Banda Fictícia"
    assert len(page["top_tracks"]) == 2  # the rest of the page is all there


@pytest.mark.parametrize(
    "broken",
    [
        {"profile": {"name": "Banda Fictícia", "biography": None}},
        {"profile": {"name": "Banda Fictícia", "biography": "texto solto"}},
        {"profile": {"name": "Banda Fictícia", "biography": {"text": 7}}},
        {"visuals": None},
        {"visuals": {"avatarImage": {"sources": "texto"}}},
        {"headerImage": None},
        {"headerImage": {"data": {"sources": 7}}},
        {"stats": None},
        {"stats": {"topCities": {"items": 7}}},
        {"discography": None},
        {"discography": {"topTracks": {"items": 7}, "albums": "texto", "singles": {"items": [None, 7, {}]}}},
        {"relatedContent": None},
        {"relatedContent": {"relatedArtists": {"items": 7}}},
        {"relatedContent": {"relatedArtists": {"items": [None, 7, "x", {"uri": 5}]}}},
    ],
)
def test_artist_overview_a_field_in_an_unexpected_form_never_costs_the_page(overview_of: Any, broken: Json) -> None:
    page = shape.artist_overview({"data": {"artistUnion": {**overview_of(), **broken}}}, ARTIST)
    assert page is not None
    assert (page["uri"], page["name"]) == (ARTIST, "Banda Fictícia")
    for key in ("top_tracks", "popular", "albums", "singles", "compilations", "related", "cities"):
        assert isinstance(page[key], list), key
    assert isinstance(page["bio"], str)


def test_artist_overview_is_none_when_the_answer_is_not_this_artist(overview_of: Any) -> None:
    union = overview_of()
    assert shape.artist_overview({"data": {"artistUnion": union}}, "spotify:artist:OUTRO") is None
    assert shape.artist_overview({"data": {"artistUnion": overview_of("OUTRO")}}, ARTIST) is None
    assert shape.artist_overview({"data": {"artistUnion": {**union, "uri": None}}}, ARTIST) is None
    without = {key: value for key, value in union.items() if key != "uri"}
    assert shape.artist_overview({"data": {"artistUnion": without}}, ARTIST) is None


@pytest.mark.parametrize("profile", [None, {}, {"name": ""}, {"name": None}, {"biography": {"text": "Sem nome"}}, "texto"])
def test_artist_overview_is_none_without_a_name(overview_of: Any, profile: Any) -> None:
    assert shape.artist_overview({"data": {"artistUnion": {**overview_of(), "profile": profile}}}, ARTIST) is None


def test_artist_overview_is_none_for_an_address_that_is_not_an_artist(overview_of: Any) -> None:
    union = {**overview_of(), "uri": "spotify:album:AL1"}
    assert shape.artist_overview({"data": {"artistUnion": union}}, "spotify:album:AL1") is None


@pytest.mark.parametrize(
    "raw",
    [
        None,
        {},
        [],
        "texto",
        42,
        {"artistUnion": None},
        {"artistUnion": "texto"},
        {"artistUnion": [{"uri": ARTIST}]},
        {"data": None},
        {"data": {"artistUnion": None}},
        {"data": {"artistUnion": {"__typename": "GenericError"}}},
        {"errors": [{"message": "algo deu errado"}], "data": {"artistUnion": None}},
    ],
)
def test_artist_overview_is_none_when_the_union_is_missing(raw: Any) -> None:
    assert shape.artist_overview(raw, ARTIST) is None


@pytest.mark.parametrize("obj", [None, {}, "texto"])
def test_artist_page_on_junk_is_an_empty_page(obj: Any) -> None:
    assert shape.artist(obj) == {
        "header": None,
        "followers": None,
        "monthly_listeners": None,
        "world_rank": None,
        "bio": "",
        "saved": False,
        "top_tracks": [],
        "popular": [],
        "albums": [],
        "singles": [],
        "compilations": [],
        "related": [],
        "cities": [],
    }


# ------------------------------------------------------------------- playlist


def test_playlist_page() -> None:
    obj = {"uri": "spotify:playlist:P1", "name": "Para Testar", "followers": 77, "content": {"total_count": 250}}
    entries = [
        {"uid": "a", "added_at": "2024-05-01T12:00:00Z", "item": track_obj("T1")},
        {"uid": "b", "item": {"uri": "spotify:local:arquivo"}},
        {"uid": "c", "item": track_obj("T2", "Faixa Dois")},
    ]
    page = shape.playlist(obj, entries, offset=100)
    assert page["uri"] == "spotify:playlist:P1"
    assert page["name"] == "Para Testar"
    assert page["followers"] == 77
    assert page["total"] == 250
    assert page["offset"] == 100
    assert [row["uid"] for row in page["tracks"]] == ["a", "c"]


def test_playlist_page_counts_its_rows_when_spotify_gives_no_total() -> None:
    page = shape.playlist({"uri": "spotify:playlist:P1"}, [{"uid": "a", "item": track_obj()}])
    assert (page["total"], page["offset"]) == (1, 0)
    assert shape.playlist({"uri": "spotify:playlist:P1"}, None)["tracks"] == []


def test_playlist_page_for_a_later_page_has_only_the_address() -> None:
    page = shape.playlist({"uri": "spotify:playlist:P1"}, [], offset=200)
    assert page["type"] == "playlist"
    assert page["id"] == "P1"
    assert page["offset"] == 200
    assert page["tracks"] == []


# ------------------------------------------------------------ recents, library


def test_recent() -> None:
    obj = {
        "uri": "spotify:album:AL1",
        "name": "Disco Azul",
        "contributors": ["Banda Fictícia", "Convidada"],
        "image_url": f"{IMG}/capa.jpg",
    }
    assert shape.recent(obj) == {
        "type": "album",
        "uri": "spotify:album:AL1",
        "id": "AL1",
        "name": "Disco Azul",
        "subtitle": "Banda Fictícia, Convidada",
        "image": f"{IMG}/capa.jpg",
        "image_lg": f"{IMG}/capa.jpg",
    }
    assert shape.recent({"uri": "spotify:user:fulano:collection"}) == {
        "type": "collection",
        "uri": "spotify:user:fulano:collection",
        "id": "collection",
        "name": "",
        "subtitle": "",
        "image": None,
        "image_lg": None,
    }
    assert shape.recent({}) is None
    assert shape.recent(None) is None


def library_row(uri: str | None, data: Json, *, pinned: bool = False) -> Json:
    return {"pinned": pinned, "item": {"uri": uri, "data": data}}


def test_library_item_album() -> None:
    row = library_row("spotify:album:AL1", album_obj(), pinned=True)
    assert shape.library_item(row) == {
        "type": "album",
        "uri": "spotify:album:AL1",
        "id": "AL1",
        "name": "Disco Azul",
        "subtitle": "Álbum · Banda Fictícia",
        "image": f"{IMG}/capa-300.jpg",
        "image_lg": f"{IMG}/capa-640.jpg",
        "pinned": True,
    }


def test_library_item_playlist_names_its_owner() -> None:
    row = library_row("spotify:playlist:P1", {"name": "Para Testar", "owner_v2": {"data": {"name": "Fulano de Tal"}}})
    item = shape.library_item(row)
    assert item is not None
    assert (item["type"], item["subtitle"], item["pinned"]) == ("playlist", "Playlist · Fulano de Tal", False)
    ownerless = shape.library_item(library_row("spotify:playlist:P2", {"name": "Sem dono"}))
    assert ownerless is not None and ownerless["subtitle"] == "Playlist"


def test_library_item_artist_and_liked_songs() -> None:
    artist = shape.library_item(library_row("spotify:artist:A1", {"profile": {"name": "Banda Fictícia"}}))
    assert artist is not None
    assert (artist["type"], artist["name"], artist["subtitle"]) == ("artist", "Banda Fictícia", "Artista")
    liked = shape.library_item(library_row("spotify:user:fulano:collection", {"name": "Músicas Curtidas"}))
    assert liked is not None
    assert (liked["type"], liked["id"], liked["subtitle"]) == ("collection", "collection", "Playlist")


def test_library_item_finds_the_address_inside_the_data() -> None:
    item = shape.library_item({"item": {"data": {"uri": "spotify:album:AL1", "name": "Disco Azul"}}})
    assert item is not None and item["uri"] == "spotify:album:AL1"


@pytest.mark.parametrize(
    "row",
    [
        None,
        {},
        {"item": None},
        {"item": {"uri": None, "data": None}},
        {"item": {"uri": "local:track:x", "data": {}}},
        {"item": {"uri": 5}},
    ],
)
def test_library_item_refuses_rows_without_a_spotify_address(row: Any) -> None:
    assert shape.library_item(row) is None
