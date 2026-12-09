"""The parts of the core that need neither an account nor the network.

``Core`` is only ever built here with the temporary home from ``conftest.py``. Nothing in
this file signs in, and the catalogue is never opened (``conftest.py`` fails a test that tries).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from lazulify import lyrics
from lazulify.service import Core, Gate, TrackIndex

Json = dict[str, Any]


def record(ident: str, **changes: Any) -> Json:
    return {"type": "track", "uri": f"spotify:track:{ident}", "id": ident, "name": f"Faixa {ident}", "image": None, **changes}


# ----------------------------------------------------------------- TrackIndex


def test_track_index_remembers_what_passed_through() -> None:
    index = TrackIndex()
    assert index.get("spotify:track:T1") is None
    index.put(record("T1"))
    assert index.get("spotify:track:T1") == record("T1")
    index.put_many([record("T2"), record("T3")])
    assert index.get("spotify:track:T3") == record("T3")


@pytest.mark.parametrize(
    "junk",
    [
        None,
        {},
        {"type": "album", "uri": "spotify:album:AL1", "name": "Disco"},
        {"type": "track", "uri": "spotify:track:T1", "name": ""},
        {"type": "track", "uri": "spotify:track:T1"},
    ],
)
def test_track_index_ignores_what_is_not_a_named_track(junk: Any) -> None:
    index = TrackIndex()
    index.put(junk)
    assert index.get("spotify:track:T1") is None
    assert index.get("spotify:album:AL1") is None


def test_track_index_keeps_the_richer_record() -> None:
    index = TrackIndex()
    index.put(record("T1", image="https://img.test/capa.jpg", name="Com Capa"))
    index.put(record("T1", name="Sem Capa"))  # an artist's top track: no cover
    assert index.get("spotify:track:T1")["name"] == "Com Capa"
    index.put(record("T1", image="https://img.test/outra.jpg", name="Capa Nova"))
    assert index.get("spotify:track:T1")["name"] == "Capa Nova"
    index.put(record("T2", name="Pobre"))
    index.put(record("T2", name="Pobre de Novo"))
    assert index.get("spotify:track:T2")["name"] == "Pobre de Novo"


def test_track_index_drops_what_belongs_to_one_occurrence() -> None:
    index = TrackIndex()
    given = record("T1", uid="linha1", provider="context", added_at="2024-05-01T12:00:00Z", saved=True)
    index.put(given)
    assert index.get("spotify:track:T1") == record("T1", saved=True)
    assert "uid" in given  # the caller's own record is left as it was


def test_track_index_forgets_the_least_recently_used() -> None:
    index = TrackIndex(size=3)
    index.put_many([record("T1"), record("T2"), record("T3")])
    assert index.get("spotify:track:T1") is not None  # T1 was just used
    index.put(record("T4"))
    assert index.get("spotify:track:T2") is None
    assert all(index.get(f"spotify:track:{ident}") for ident in ("T1", "T3", "T4"))


# ----------------------------------------------------------------------- Gate


async def test_gate_lets_many_borrow_at_once() -> None:
    gate = Gate()
    inside = 0
    most = 0

    async def reader() -> None:
        nonlocal inside, most
        async with gate.borrow():
            inside += 1
            most = max(most, inside)
            await asyncio.sleep(0.01)
            inside -= 1

    await asyncio.gather(*(reader() for _ in range(5)))
    assert most == 5


async def test_gate_swap_waits_for_those_inside_and_holds_the_rest_out() -> None:
    gate = Gate()
    order: list[str] = []
    leave = asyncio.Event()
    finish = asyncio.Event()

    async def reader(name: str, wait: asyncio.Event | None = None) -> None:
        async with gate.borrow():
            order.append(f"{name} entra")
            if wait is not None:
                await wait.wait()
            order.append(f"{name} sai")

    async def swap() -> None:
        async with gate.exclusive():
            order.append("troca começa")
            await finish.wait()
            order.append("troca termina")

    first = asyncio.create_task(reader("primeiro", leave))
    await asyncio.sleep(0.01)
    swapping = asyncio.create_task(swap())
    await asyncio.sleep(0.01)
    late = asyncio.create_task(reader("atrasado"))
    await asyncio.sleep(0.01)
    assert order == ["primeiro entra"]  # the swap waits; the newcomer waits behind it

    leave.set()
    await asyncio.sleep(0.01)
    assert order == ["primeiro entra", "primeiro sai", "troca começa"]

    finish.set()
    await asyncio.gather(first, swapping, late)
    assert order == ["primeiro entra", "primeiro sai", "troca começa", "troca termina", "atrasado entra", "atrasado sai"]


async def test_gate_borrowing_again_inside_a_borrow_never_waits_for_a_swap() -> None:
    gate = Gate()
    order: list[str] = []
    swap_is_waiting = asyncio.Event()

    async def reader() -> None:
        async with gate.borrow():
            await swap_is_waiting.wait()
            async with gate.borrow():  # a request that fans out into further reads
                async with gate.borrow():
                    order.append("dentro")

    async def swap() -> None:
        async with gate.exclusive():
            order.append("troca")

    reading = asyncio.create_task(reader())
    await asyncio.sleep(0.01)
    swapping = asyncio.create_task(swap())
    await asyncio.sleep(0.01)
    swap_is_waiting.set()
    await asyncio.wait_for(asyncio.gather(reading, swapping), timeout=2)  # no deadlock
    assert order == ["dentro", "troca"]


async def test_gate_is_released_when_the_borrower_fails() -> None:
    gate = Gate()
    with pytest.raises(LookupError):
        async with gate.borrow():
            raise LookupError("falhou")
    async with asyncio.timeout(2):
        async with gate.exclusive():
            pass
    with pytest.raises(LookupError):
        async with gate.exclusive():
            raise LookupError("falhou")
    async with asyncio.timeout(2):
        async with gate.borrow():
            pass


async def test_gate_swaps_take_turns() -> None:
    gate = Gate()
    order: list[str] = []

    async def swap(name: str) -> None:
        async with gate.exclusive():
            order.append(f"{name} começa")
            await asyncio.sleep(0.01)
            order.append(f"{name} termina")

    await asyncio.gather(swap("a"), swap("b"))
    assert order == ["a começa", "a termina", "b começa", "b termina"]


# ------------------------------------------------------------- a core at rest


def test_core_keeps_its_files_in_the_temporary_home(home: Path) -> None:
    core = Core(demo=True)
    assert core.settings.path == home / "settings.json"
    assert core.lyrics_store.folder == home / "lyrics"
    assert core.client is None and core.account is None and core.user is None


def test_every_lyric_source_starts_on() -> None:
    core = Core(demo=True)
    assert core.lyric_sources() == list(lyrics.SOURCES)
    assert core.lyric_sources_state() == {
        "sources": [{"id": key, "name": name, "on": True} for key, name in lyrics.SOURCES.items()]
    }


def test_turning_lyric_sources_off_and_on() -> None:
    core = Core(demo=True)
    state = core.set_lyric_source("lrclib", False)
    assert {item["id"]: item["on"] for item in state["sources"]} == {key: key != "lrclib" for key in lyrics.SOURCES}
    assert [item["id"] for item in state["sources"]] == list(lyrics.SOURCES)  # the list shown keeps its order
    assert core.lyric_sources() == [key for key in lyrics.SOURCES if key != "lrclib"]

    core.set_lyric_source("lyricsovh", False)
    assert core.lyric_sources() == [key for key in lyrics.SOURCES if key not in {"lrclib", "lyricsovh"}]
    core.set_lyric_source("lyricsovh", False)  # twice is the same as once
    assert core.lyric_sources() == [key for key in lyrics.SOURCES if key not in {"lrclib", "lyricsovh"}]

    core.set_lyric_source("lrclib", True)
    assert core.lyric_sources() == [key for key in lyrics.SOURCES if key != "lyricsovh"]
    assert core.lyric_sources()[0] == "lrclib"  # back in its own place, not at the end


def test_every_lyric_source_can_be_off() -> None:
    core = Core(demo=True)
    for key in lyrics.SOURCES:
        core.set_lyric_source(key, False)
    assert core.lyric_sources() == []
    assert not any(item["on"] for item in core.lyric_sources_state()["sources"])


def test_the_lyric_source_choice_survives_a_restart() -> None:
    Core(demo=True).set_lyric_source("lrclib", False)
    again = Core(demo=True)
    assert again.lyric_sources() == [key for key in lyrics.SOURCES if key != "lrclib"]


def test_a_lyric_source_added_later_starts_on(monkeypatch: pytest.MonkeyPatch) -> None:
    Core(demo=True).set_lyric_source("lrclib", False)
    monkeypatch.setitem(lyrics.SOURCES, "fonte-nova", "Fonte Nova")
    state = Core(demo=True).lyric_sources_state()["sources"]
    assert {item["id"]: item["on"] for item in state}["fonte-nova"] is True
    assert {item["id"]: item["on"] for item in state}["lrclib"] is False


@pytest.mark.parametrize("ident", ["genius", "", None, 7, "LRCLIB"])
def test_an_unknown_lyric_source_is_refused(ident: object) -> None:
    core = Core(demo=True)
    with pytest.raises(ValueError, match="Fonte de letra desconhecida"):
        core.set_lyric_source(ident, False)
    assert core.lyric_sources() == list(lyrics.SOURCES)


async def test_questions_that_need_no_account_and_no_network() -> None:
    core = Core(demo=False)  # never started: no session, no player
    assert await core.recents() == {"items": [], "account": False}
    assert await core.search("   ") == {"query": "", "tracks": [], "artists": [], "albums": [], "playlists": []}
    assert await core.contains([]) == {}
    assert await core.contains(["spotify:album:AL1", "lixo"]) == {}  # only tracks can be liked
    await core.save([], True)
    snapshot = core.player_snapshot()
    assert (snapshot["status"], snapshot["track"], snapshot["devices"]) == ("signed_out", None, [])
    with pytest.raises(ValueError, match="Período inválido"):
        await core.stats("sempre")
