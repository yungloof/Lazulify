"""The catalogue answers kept on disk: what survives a restart, and what must not.

The files live in the temporary home every test gets. The catalogue is a table in memory,
so nothing here leaves the machine. Every name is made up.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from spotapi.types import SpotAPIError

from lazulify.diskcache import DiskCache, scope_for
from lazulify.service import CHARTS

Json = dict[str, Any]


# ------------------------------------------------------------- the files alone


def test_what_was_saved_is_there_after_a_restart(tmp_path: Path) -> None:
    DiskCache(tmp_path).save("public", ("album", "AL1"), {"name": "Disco Azul", "tracks": [1, 2]})
    saved_at, value = DiskCache(tmp_path).load("public", ("album", "AL1"))  # type: ignore[misc]
    assert value == {"name": "Disco Azul", "tracks": [1, 2]}
    assert abs(time.time() - saved_at) < 5
    assert DiskCache(tmp_path).load("public", ("album", "AL2")) is None


def test_keys_with_many_parts_stay_apart(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.save("public", ("playlist", "P1", 0), "primeira página")
    cache.save("public", ("playlist", "P1", 100), "segunda página")
    cache.save("public", ("library", "", ("Playlists",), 0), "filtrada")
    assert cache.load("public", ("playlist", "P1", 0))[1] == "primeira página"  # type: ignore[index]
    assert cache.load("public", ("playlist", "P1", 100))[1] == "segunda página"  # type: ignore[index]
    assert cache.load("public", ("library", "", ("Playlists",), 0))[1] == "filtrada"  # type: ignore[index]
    assert cache.load("public", ("library", "", (), 0)) is None


def test_saving_again_replaces_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.save("public", ("album", "AL1"), "antes")
    cache.save("public", ("album", "AL1"), "depois")
    assert cache.load("public", ("album", "AL1"))[1] == "depois"  # type: ignore[index]
    assert [path.suffix for path in tmp_path.rglob("*") if path.is_file()] == [".json"]


def test_two_accounts_never_mix(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    ana, bia = scope_for("ana"), scope_for("bia")
    assert len({ana, bia, scope_for(None), scope_for("")}) == 3
    assert "ana" not in ana  # the folder does not say whose it is
    cache.save(ana, ("library", "", (), 0), "a biblioteca da Ana")
    assert cache.load(bia, ("library", "", (), 0)) is None
    assert cache.load(scope_for(None), ("library", "", (), 0)) is None
    assert cache.load(ana, ("library", "", (), 0))[1] == "a biblioteca da Ana"  # type: ignore[index]


@pytest.mark.parametrize(
    "junk",
    [b"", b"{", b"\xff\xfe\x00", b"[1,2,3]", b'{"v":1,"key":["album","OUTRO"],"at":1,"value":"de outro"}', b'{"v":99}'],
)
def test_a_file_that_cannot_be_read_counts_as_absent_and_goes_away(tmp_path: Path, junk: bytes) -> None:
    cache = DiskCache(tmp_path)
    cache.save("public", ("album", "AL1"), "bom")
    (file,) = list(tmp_path.rglob("*.json"))
    file.write_bytes(junk)
    assert cache.load("public", ("album", "AL1")) is None
    assert not file.exists()
    cache.save("public", ("album", "AL1"), "bom de novo")
    assert cache.load("public", ("album", "AL1"))[1] == "bom de novo"  # type: ignore[index]


def test_what_cannot_be_written_as_json_is_not_kept(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.save("public", ("album", "AL1"), {"coisa": object()})
    assert cache.load("public", ("album", "AL1")) is None
    assert list(tmp_path.rglob("*.*")) == []


def test_the_oldest_files_go_first_when_the_folder_is_full(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path, cap=4000)
    for index in range(8):
        cache.save("public", ("album", f"AL{index}"), "x" * 900)
        (file,) = [path for path in tmp_path.rglob("*.json") if json.loads(path.read_bytes())["key"][1] == f"AL{index}"]
        os.utime(file, (1_000_000 + index, 1_000_000 + index))
        cache._sizes[file] = (1_000_000 + index, cache._sizes[file][1])  # type: ignore[index]
    kept = [index for index in range(8) if cache.load("public", ("album", f"AL{index}")) is not None]
    assert kept == [5, 6, 7] or kept == [4, 5, 6, 7]
    assert sum(path.stat().st_size for path in tmp_path.rglob("*.json")) <= 4000
    assert kept[-1] == 7  # what was just written is never the one to go


def test_the_cap_counts_files_from_earlier_runs(tmp_path: Path) -> None:
    first = DiskCache(tmp_path, cap=10_000)
    for index in range(5):
        first.save("public", ("album", f"AL{index}"), "x" * 900)
    for index, file in enumerate(sorted(tmp_path.rglob("*.json"), key=lambda path: json.loads(path.read_bytes())["key"][1])):
        os.utime(file, (1_000_000 + index, 1_000_000 + index))
    again = DiskCache(tmp_path, cap=2500)
    again.save("public", ("album", "NOVO"), "x" * 900)
    assert again.load("public", ("album", "NOVO")) is not None
    assert again.load("public", ("album", "AL0")) is None  # the oldest went
    assert sum(path.stat().st_size for path in tmp_path.rglob("*.json")) <= 2500


def test_an_answer_larger_than_the_cap_is_not_kept(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path, cap=500)
    cache.save("public", ("album", "AL1"), "x" * 900)
    assert cache.load("public", ("album", "AL1")) is None


def test_drop_forgets_some_kinds_of_one_account(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    for scope in ("public", scope_for("ana")):
        cache.save(scope, ("library", "", (), 0), "biblioteca")
        cache.save(scope, ("album", "AL1"), "álbum")
        cache.save(scope, ("artist", "A1"), "artista")
    cache.drop(scope_for("ana"), {"library", "album"})
    assert cache.load(scope_for("ana"), ("library", "", (), 0)) is None
    assert cache.load(scope_for("ana"), ("album", "AL1")) is None
    assert cache.load(scope_for("ana"), ("artist", "A1")) is not None
    assert cache.load("public", ("library", "", (), 0)) is not None
    cache.drop("ninguem", {"library"})  # an account with nothing kept is not an error


def test_clear_forgets_every_account(tmp_path: Path) -> None:
    root = tmp_path / "cache"
    cache = DiskCache(root)
    cache.save("public", ("album", "AL1"), "álbum")
    cache.save(scope_for("ana"), ("album", "AL1"), "álbum")
    cache.clear()
    assert not root.exists() or list(root.rglob("*.*")) == []
    assert cache.load("public", ("album", "AL1")) is None
    cache.save("public", ("album", "AL1"), "de novo")  # and it keeps working afterwards
    assert DiskCache(root).load("public", ("album", "AL1"))[1] == "de novo"  # type: ignore[index]


def test_a_write_that_lost_the_race_with_clear_writes_nothing(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    before = cache.generation
    cache.clear()
    cache.save("public", ("album", "AL1"), "atrasado", generation=before)
    assert cache.load("public", ("album", "AL1")) is None
    cache.save("public", ("album", "AL1"), "em dia", generation=cache.generation)
    assert cache.load("public", ("album", "AL1")) is not None


# ------------------------------------------------- the running app, restarted


class FakeCatalogue:
    """One raw overview per artist, and a count of how many times each was asked for."""

    def __init__(self, overviews: dict[str, Any]) -> None:
        self.overviews = overviews
        self.asked: list[str] = []
        self.queries = SimpleNamespace(query=self._query)

    async def _query(self, _operation: str, variables: Json) -> Any:
        self.asked.append(variables["uri"])
        answer = self.overviews.get(variables["uri"], {"data": {"artistUnion": None}})
        if isinstance(answer, BaseException):
            raise answer
        return answer

    async def get_tracks(self, _uris: list[str]) -> list[Any]:
        return []


def with_catalogue(api: Any, overviews: dict[str, Any]) -> FakeCatalogue:
    fake = FakeCatalogue(overviews)

    async def opened() -> FakeCatalogue:
        return fake

    api.core._cat = opened
    return fake


async def settled(core: Any) -> None:
    """Wait for what the app does behind an answer: the write to disk, the renewal."""
    async with asyncio.timeout(5):
        while core._tasks:
            await asyncio.gather(*list(core._tasks), return_exceptions=True)
        await asyncio.sleep(0)


def files(home: Path) -> list[Path]:
    return sorted((home / "cache").rglob("*.json"))


def age(home: Path, seconds: float) -> None:
    """Pretend every kept answer was saved this long ago."""
    for file in files(home):
        record = json.loads(file.read_bytes())
        record["at"] -= seconds
        file.write_text(json.dumps(record), "utf-8")


def stale_messages(core: Any) -> list[Json]:
    seen: list[Json] = []
    core.subscribe(lambda message: seen.append(message) if message["type"] == "stale" else None)
    return seen


Make = Callable[..., Awaitable[Any]]


async def test_a_restart_answers_from_disk_without_asking_spotify(make_api: Make, home: Path, overview_of: Any) -> None:
    first = await make_api()
    asked = with_catalogue(first, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}})
    page = await first.json("/api/artist/A1")
    await settled(first.core)
    assert asked.asked == ["spotify:artist:A1"]
    assert [file.name.split("-")[0] for file in files(home)] == ["artist"]
    assert files(home)[0].parent.name == "public"  # nobody is signed in

    again = await make_api()
    nothing = with_catalogue(again, {})
    messages = stale_messages(again.core)
    assert await again.json("/api/artist/A1") == page
    assert await again.json("/api/artist/A1/related") == page["related"][:12]
    await settled(again.core)
    assert nothing.asked == []  # saved a moment ago: still good, nothing to renew
    assert messages == []
    # The tracks on the page are known again, as if the page had just been read.
    assert again.core.tracks.get(page["top_tracks"][0]["uri"])["name"] == page["top_tracks"][0]["name"]


async def test_an_old_copy_is_answered_at_once_and_replaced_behind_the_scenes(
    make_api: Make, home: Path, overview_of: Any
) -> None:
    first = await make_api()
    with_catalogue(first, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1", "Banda Fictícia")}}})
    old = await first.json("/api/artist/A1")
    await settled(first.core)
    age(home, 3600)

    again = await make_api()
    release = asyncio.Event()
    fake = with_catalogue(again, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1", "Banda Rebatizada")}}})
    real_query = fake.queries.query

    async def slow(operation: str, variables: Json) -> Any:
        await release.wait()
        return await real_query(operation, variables)

    fake.queries.query = slow
    messages = stale_messages(again.core)
    async with again.client.ws_connect("/ws") as ws:
        assert await again.json("/api/artist/A1") == old  # at once, while Spotify has not answered
        assert await again.json("/api/artist/A1/related") == old["related"][:12]
        assert messages == []
        release.set()
        async with asyncio.timeout(3):
            while True:
                message = await ws.receive_json()
                if message["type"] == "stale":
                    break
        assert message == {"type": "stale", "path": "/api/artist/A1", "data": {"path": "/api/artist/A1"}}
    await settled(again.core)
    # Every path that got the old copy is named, exactly as it was asked, and only once.
    assert sorted(item["path"] for item in messages) == ["/api/artist/A1", "/api/artist/A1/related"]
    assert fake.asked == ["spotify:artist:A1"]
    new = await again.json("/api/artist/A1")
    assert (old["name"], new["name"]) == ("Banda Fictícia", "Banda Rebatizada")
    assert fake.asked == ["spotify:artist:A1"]

    third = await make_api()  # and the new one is what the next restart finds
    with_catalogue(third, {})
    assert await third.json("/api/artist/A1") == new


async def test_an_old_copy_that_is_still_right_changes_nothing(make_api: Make, home: Path, overview_of: Any) -> None:
    overviews = {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}}
    first = await make_api()
    with_catalogue(first, overviews)
    page = await first.json("/api/artist/A1")
    await settled(first.core)
    age(home, 3600)

    again = await make_api()
    fake = with_catalogue(again, overviews)
    messages = stale_messages(again.core)
    assert await again.json("/api/artist/A1") == page
    await settled(again.core)
    assert fake.asked == ["spotify:artist:A1"]  # it was read again,
    assert messages == []  # and nobody was bothered, since nothing changed
    assert await again.json("/api/artist/A1") == page
    assert fake.asked == ["spotify:artist:A1"]
    assert json.loads(files(home)[0].read_bytes())["at"] > time.time() - 60  # the copy is young again


async def test_when_renewing_fails_the_old_copy_stays(make_api: Make, home: Path, overview_of: Any) -> None:
    first = await make_api()
    with_catalogue(first, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}})
    page = await first.json("/api/artist/A1")
    await settled(first.core)
    age(home, 3600)
    kept = files(home)[0].read_bytes()

    again = await make_api()  # opened with no internet, say
    with_catalogue(again, {"spotify:artist:A1": SpotAPIError("sem rede")})
    messages = stale_messages(again.core)
    assert await again.json("/api/artist/A1") == page
    await settled(again.core)
    assert await again.json("/api/artist/A1") == page
    assert messages == []
    assert files(home)[0].read_bytes() == kept


async def test_signing_out_clears_everything_kept(make_api: Make, home: Path, overview_of: Any) -> None:
    api = await make_api()
    fake = with_catalogue(api, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}})
    await api.json("/api/artist/A1")
    await settled(api.core)
    other = home / "cache" / scope_for("outra conta")
    other.mkdir(parents=True)
    (other / "album-0000.json").write_text("{}", "utf-8")
    assert len(files(home)) == 2

    await api.json("/api/session/logout", {})
    assert files(home) == []  # every account's, not just the one that was open
    assert (home / "settings.json").parent.is_dir()  # the rest of the home is untouched
    with_catalogue(api, fake.overviews).asked = fake.asked
    await api.json("/api/artist/A1")
    assert fake.asked == ["spotify:artist:A1", "spotify:artist:A1"]  # nothing was left to answer from


async def test_closing_the_app_keeps_the_cache(make_api: Make, home: Path, overview_of: Any) -> None:
    api = await make_api()
    with_catalogue(api, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}})
    await api.json("/api/artist/A1")
    await settled(api.core)
    await api.client.close()
    assert len(files(home)) == 1


async def test_a_corrupt_file_is_ignored_and_spotify_is_asked(make_api: Make, home: Path, overview_of: Any) -> None:
    overviews = {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}}
    first = await make_api()
    with_catalogue(first, overviews)
    page = await first.json("/api/artist/A1")
    await settled(first.core)
    files(home)[0].write_bytes(b'{"v":1,"key":["artist","A1"],"at":17, "value": {"name": "cortado no me')

    again = await make_api()
    fake = with_catalogue(again, overviews)
    assert await again.json("/api/artist/A1") == page
    await settled(again.core)
    assert fake.asked == ["spotify:artist:A1"]
    assert json.loads(files(home)[0].read_bytes())["value"] == page  # and the file is whole again


async def test_a_miss_is_not_kept(make_api: Make, home: Path) -> None:
    api = await make_api()
    with_catalogue(api, {})
    await api.json("/api/artist/NAOEXISTE", status=404)
    await settled(api.core)
    assert files(home) == []


async def test_nothing_of_the_account_or_the_player_is_kept(make_api: Make, home: Path, overview_of: Any) -> None:
    api = await make_api()
    with_catalogue(api, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}})
    await api.json("/api/artist/A1")
    for path in ("/api/session", "/api/player", "/api/liked", "/api/lyric-sources", "/api/recents"):
        await api.json(path)
    await api.json("/api/library/contains", {"uris": ["spotify:track:T1"]})
    await settled(api.core)
    assert [file.name.split("-")[0] for file in files(home)] == ["artist"]
    text = files(home)[0].read_text("utf-8")
    assert "sp_dc" not in text and "cookie" not in text.lower()


async def test_top_tracks_get_their_album_after_the_page_went_out(make_api: Make, home: Path, overview_of: Any) -> None:
    api = await make_api()
    fake = with_catalogue(api, {"spotify:artist:A1": {"data": {"artistUnion": overview_of("A1")}}})
    release = asyncio.Event()
    uris: list[str] = []

    async def get_tracks(asked: list[str]) -> list[Any]:
        uris.extend(asked)
        await release.wait()
        return [
            {
                "uri": uri,
                "name": "Faixa",
                "album_of_track": {
                    "uri": "spotify:album:CHEIO",
                    "name": "Disco Completo",
                    "cover_art": {"sources": [{"url": "https://img.test/cheio-640.jpg", "width": 640, "height": 640}]},
                },
            }
            for uri in asked
        ]

    fake.get_tracks = get_tracks  # type: ignore[method-assign]
    messages = stale_messages(api.core)
    page = await api.json("/api/artist/A1")  # does not wait for the second read
    assert uris == [] or not release.is_set()
    assert messages == []
    # Already known, so playing the artist now does not look each track up on its own.
    assert api.core.tracks.get(page["top_tracks"][0]["uri"])["name"] == page["top_tracks"][0]["name"]
    release.set()
    await settled(api.core)
    assert uris == [track["uri"] for track in page["top_tracks"]]
    assert messages == [{"type": "stale", "path": "/api/artist/A1", "data": {"path": "/api/artist/A1"}}]
    full = await api.json("/api/artist/A1")
    assert [track["album"]["name"] for track in full["top_tracks"]] == ["Disco Completo"] * len(full["top_tracks"])
    assert [track["name"] for track in full["top_tracks"]] == [track["name"] for track in page["top_tracks"]]
    assert json.loads(files(home)[0].read_bytes())["value"] == full  # the finished page is the one kept


# ------------------------------------------------------------------- the home


async def test_home_asks_for_the_charts_and_the_first_chart_at_the_same_time(api: Any) -> None:
    first = CHARTS[0][1]
    running: list[str] = []
    together: list[bool] = []
    both = asyncio.Event()

    async def step(name: str) -> None:
        running.append(name)
        if len(running) == 2:
            both.set()
        try:
            async with asyncio.timeout(2):
                await both.wait()
            together.append(True)
        except TimeoutError:
            together.append(False)

    async def charts() -> list[Json]:
        await step("charts")
        return [{"type": "playlist", "id": first, "uri": f"spotify:playlist:{first}", "name": CHARTS[0][0]}]

    async def playlist(ident: str, offset: int = 0) -> Json:
        await step(f"playlist {ident}")
        return {"tracks": [{"name": f"Faixa {index}"} for index in range(30)]}

    api.core.charts = charts
    api.core.playlist = playlist
    page = await api.json("/api/home")
    assert together == [True, True]
    assert sorted(running) == ["charts", f"playlist {first}"]
    assert [section["id"] for section in page["sections"]] == ["charts", "chart_tracks"]
    tracks = page["sections"][1]
    assert (tracks["title"], tracks["context"], len(tracks["items"])) == (CHARTS[0][0], f"spotify:playlist:{first}", 10)


async def test_home_follows_the_charts_when_the_first_one_is_missing(api: Any) -> None:
    second = CHARTS[1][1]
    asked: list[str] = []

    async def charts() -> list[Json]:
        return [{"type": "playlist", "id": second, "uri": f"spotify:playlist:{second}", "name": CHARTS[1][0]}]

    async def playlist(ident: str, offset: int = 0) -> Json:
        asked.append(ident)
        if ident != second:
            raise SpotAPIError("essa parada sumiu")
        return {"tracks": [{"name": "Faixa da segunda parada"}]}

    api.core.charts = charts
    api.core.playlist = playlist
    page = await api.json("/api/home")
    assert asked == [CHARTS[0][1], second]
    assert page["sections"][1]["title"] == CHARTS[1][0]
    assert page["sections"][1]["items"] == [{"name": "Faixa da segunda parada"}]


async def test_home_without_the_chart_tracks_still_shows_the_charts(api: Any) -> None:
    first = CHARTS[0][1]

    async def charts() -> list[Json]:
        return [{"type": "playlist", "id": first, "uri": f"spotify:playlist:{first}", "name": CHARTS[0][0]}]

    async def playlist(ident: str, offset: int = 0) -> Json:
        raise SpotAPIError("fora do ar")

    api.core.charts = charts
    api.core.playlist = playlist
    page = await api.json("/api/home")
    assert [section["id"] for section in page["sections"]] == ["charts"]
