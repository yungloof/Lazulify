"""The simulated player and the small helpers beside it. The live player needs Spotify and is left out."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from lazulify import players
from lazulify.players import DemoPlayer, PlayerError

Json = dict[str, Any]


def record(ident: str, duration_ms: int = 180_000) -> Json:
    return {
        "type": "track",
        "uri": f"spotify:track:{ident}",
        "id": ident,
        "name": f"Faixa {ident}",
        "artists": [{"name": "Banda Fictícia", "uri": "spotify:artist:A1"}],
        "duration_ms": duration_ms,
    }


ALBUM = "spotify:album:AL1"


class Stage:
    """A demo player with a tiny made-up catalogue behind it, and a record of what it announced."""

    def __init__(self, tracks: list[Json] | None = None) -> None:
        self.tracks = tracks if tracks is not None else [record("T1"), record("T2"), record("T3"), record("T4")]
        self.changes = 0
        self.liked: list[tuple[str, bool]] = []
        self.started: list[str] = []
        self.player = DemoPlayer(
            on_change=self._changed,
            on_liked=lambda uri, saved: self.liked.append((uri, saved)),
            on_track=self.started.append,
            load_context=self._context,
            load_track=self._track,
        )

    def _changed(self) -> None:
        self.changes += 1

    async def _context(self, uri: str) -> list[Json]:
        return [dict(item) for item in self.tracks] if uri == ALBUM else []

    async def _track(self, uri: str) -> Json | None:
        return next((dict(item) for item in self.tracks if item["uri"] == uri), None)

    async def run(self, action: str, **args: Any) -> Json:
        await self.player.run(action, args)
        return self.snapshot()

    def snapshot(self) -> Json:
        return self.player.snapshot(lambda _uri: None)


@pytest.fixture
async def stage() -> Any:
    made = Stage()
    yield made
    await made.player.close()


def names(items: list[Json]) -> list[str]:
    return [item["id"] for item in items]


# -------------------------------------------------------------------- helpers


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (None, None),
        ("", None),
        ("spotify:image:ab67616d0000b273abc", "https://i.scdn.co/image/ab67616d0000b273abc"),
        ("https://img.test/capa.jpg", "https://img.test/capa.jpg"),
        ("http://img.test/capa.jpg", None),
        ("file:///C:/capa.jpg", None),
    ],
)
def test_image_address(url: str | None, expected: str | None) -> None:
    assert players._image(url) == expected


def occurrence(**changes: Any) -> SimpleNamespace:
    """A stand-in for one entry of the Connect queue."""
    base = {
        "uri": "spotify:track:T1",
        "uid": "u1",
        "provider": "context",
        "name": "Faixa T1",
        "artist": "Banda Fictícia",
        "album": "Disco Azul",
        "image_url": "spotify:image:abc",
        "duration_ms": 180_000,
    }
    return SimpleNamespace(**{**base, **changes})


def test_playback_track_uses_what_the_catalogue_already_said() -> None:
    known = {"type": "track", "uri": "spotify:track:T1", "name": "Do Catálogo", "image": "https://img.test/capa.jpg"}
    shown = players.playback_track(occurrence(), lambda uri: known if uri == "spotify:track:T1" else None)
    assert shown == {**known, "uid": "u1", "provider": "context"}
    assert "uid" not in known  # the remembered record is not touched


def test_playback_track_makes_do_with_the_queue_entry() -> None:
    shown = players.playback_track(occurrence(), lambda _uri: None)
    assert shown == {
        "type": "track",
        "uri": "spotify:track:T1",
        "id": "T1",
        "name": "Faixa T1",
        "artists": [{"name": "Banda Fictícia", "uri": None}],
        "album": {"name": "Disco Azul", "uri": None},
        "image": "https://i.scdn.co/image/abc",
        "image_lg": "https://i.scdn.co/image/abc",
        "color": None,
        "duration_ms": 180_000,
        "explicit": False,
        "playable": True,
        "partial": True,
        "uid": "u1",
        "provider": "context",
    }
    bare = players.playback_track(occurrence(artist="", album="", image_url=None), lambda _uri: None)
    assert (bare["artists"], bare["album"], bare["image"]) == ([], None, None)


def test_uris_from_arguments() -> None:
    assert players._uris({"uri": "spotify:track:T1"}) == ["spotify:track:T1"]
    assert players._uris({"uris": ["spotify:track:T1", 7], "uri": "ignorada"}) == ["spotify:track:T1", "7"]
    assert len(players._uris({"uris": [f"spotify:track:{number}" for number in range(250)]})) == 100
    with pytest.raises(KeyError):
        players._uris({})


@pytest.mark.parametrize(
    ("message", "fragment"),
    [
        ("This context does not allow skipping", "não permite"),
        ("No active player found", "Nenhum aparelho ativo"),
        ("Player is NOT CONNECTED", "Nenhum aparelho ativo"),
        ("Track is not in the upcoming queue", "não está mais na fila"),
        ("something else entirely", "recusou o comando"),
        ("", "recusou o comando"),
    ],
)
def test_refusals_are_put_in_portuguese(message: str, fragment: str) -> None:
    assert fragment in players._translate(message)


# ------------------------------------------------------------ the demo player


async def test_demo_starts_idle(stage: Stage) -> None:
    stage.player.start()
    snapshot = stage.snapshot()
    assert stage.changes == 1
    assert snapshot["demo"] is True
    assert snapshot["status"] == "idle"
    assert (snapshot["track"], snapshot["is_playing"], snapshot["queue"], snapshot["history"]) == (None, False, [], [])
    assert [device["id"] for device in snapshot["devices"]] == ["demo-web", "demo-phone"]
    assert snapshot["device"]["id"] == "demo-web"
    assert stage.player.missing_metadata(lambda _uri: None) == []


async def test_demo_plays_one_track(stage: Stage) -> None:
    snapshot = await stage.run("play", uri="spotify:track:T2")
    assert snapshot["status"] == "ready"
    assert snapshot["track"]["id"] == "T2"
    assert snapshot["track"]["uid"].startswith("demo")
    assert snapshot["is_playing"] is True
    assert snapshot["duration_ms"] == 180_000
    assert snapshot["context_uri"] is None
    assert (snapshot["queue"], snapshot["history"]) == ([], [])
    assert all(snapshot["allows"].values())
    assert stage.started == ["spotify:track:T2"]
    assert stage.changes == 1


async def test_demo_plays_a_context_from_the_chosen_track(stage: Stage) -> None:
    snapshot = await stage.run("play", uri="spotify:track:T2", context=ALBUM)
    assert snapshot["track"]["id"] == "T2"
    assert snapshot["context_uri"] == ALBUM
    assert names(snapshot["history"]) == ["T1"]
    assert names(snapshot["queue"]) == ["T3", "T4"]
    assert len({item["uid"] for item in [snapshot["track"], *snapshot["queue"], *snapshot["history"]]}) == 4


async def test_demo_plays_a_context_from_its_start(stage: Stage) -> None:
    snapshot = await stage.run("play", uri=ALBUM)
    assert snapshot["track"]["id"] == "T1"
    assert snapshot["context_uri"] == ALBUM
    assert names(snapshot["queue"]) == ["T2", "T3", "T4"]


@pytest.mark.parametrize("args", [{"uri": "spotify:track:nao-existe"}, {"uri": "spotify:playlist:vazia"}])
async def test_demo_cannot_play_what_it_cannot_load(stage: Stage, args: Json) -> None:
    with pytest.raises(PlayerError, match="Não foi possível carregar"):
        await stage.run("play", **args)
    assert stage.snapshot()["status"] == "idle"


async def test_demo_pause_resume_and_toggle(stage: Stage) -> None:
    await stage.run("play", uri=ALBUM)
    assert (await stage.run("pause"))["is_playing"] is False
    assert (await stage.run("pause"))["is_playing"] is False
    assert (await stage.run("resume"))["is_playing"] is True
    assert (await stage.run("toggle"))["is_playing"] is False
    assert (await stage.run("toggle"))["is_playing"] is True


@pytest.mark.parametrize("action", ["toggle", "pause", "resume"])
async def test_demo_has_nothing_to_pause_when_idle(stage: Stage, action: str) -> None:
    with pytest.raises(PlayerError, match="Nada tocando"):
        await stage.run(action)


async def test_demo_seek_and_position(stage: Stage) -> None:
    await stage.run("play", uri=ALBUM)
    await stage.run("pause")
    assert (await stage.run("seek", position_ms=42_000))["position_ms"] == 42_000
    assert (await stage.run("seek", position_ms=-5))["position_ms"] == 0
    assert (await stage.run("seek", position_ms=999_999_999))["position_ms"] == 180_000  # never past the end
    await stage.run("seek", position_ms=10_000)
    await stage.run("resume")
    await asyncio.sleep(0.05)
    assert 10_000 < stage.snapshot()["position_ms"] < 12_000  # the clock runs while it plays


async def test_demo_next_and_previous(stage: Stage) -> None:
    await stage.run("play", uri=ALBUM)
    assert (await stage.run("next"))["track"]["id"] == "T2"
    assert (await stage.run("next"))["track"]["id"] == "T3"
    assert (await stage.run("previous"))["track"]["id"] == "T2"
    await stage.run("pause")
    await stage.run("seek", position_ms=5000)
    snapshot = await stage.run("previous")  # a few seconds in: back to the start of the same track
    assert (snapshot["track"]["id"], snapshot["position_ms"]) == ("T2", 0)
    assert (await stage.run("previous"))["track"]["id"] == "T1"
    assert (await stage.run("previous"))["track"]["id"] == "T1"  # nothing before the first
    assert stage.started == [f"spotify:track:{ident}" for ident in ("T1", "T2", "T3", "T2", "T1")]


async def test_demo_stops_after_the_last_track(stage: Stage) -> None:
    await stage.run("play", uri="spotify:track:T4", context=ALBUM)
    snapshot = await stage.run("next")
    assert snapshot["track"]["id"] == "T4"
    assert snapshot["is_playing"] is False
    assert snapshot["position_ms"] == 0


async def test_demo_repeat_context_goes_round(stage: Stage) -> None:
    await stage.run("play", uri="spotify:track:T4", context=ALBUM)
    assert (await stage.run("repeat", mode="context"))["repeat"] == "context"
    snapshot = await stage.run("next")
    assert (snapshot["track"]["id"], snapshot["is_playing"]) == ("T1", True)
    assert (await stage.run("repeat"))["repeat"] == "off"


async def test_demo_moves_on_by_itself_when_a_track_ends() -> None:
    stage = Stage([record("T1", duration_ms=60), record("T2", duration_ms=60_000)])
    await stage.run("play", uri=ALBUM)
    await asyncio.sleep(0.4)
    snapshot = stage.snapshot()
    assert (snapshot["track"]["id"], snapshot["is_playing"]) == ("T2", True)
    assert stage.started == ["spotify:track:T1", "spotify:track:T2"]
    await stage.player.close()


async def test_demo_repeat_track_plays_it_again() -> None:
    stage = Stage([record("T1", duration_ms=60), record("T2", duration_ms=60_000)])
    await stage.run("play", uri=ALBUM)
    await stage.run("repeat", mode="track")
    await asyncio.sleep(0.4)
    snapshot = stage.snapshot()
    assert (snapshot["track"]["id"], snapshot["is_playing"]) == ("T1", True)
    await stage.player.close()


async def test_demo_queue(stage: Stage) -> None:
    await stage.run("play", uri="spotify:track:T1", context=ALBUM)
    snapshot = await stage.run("queue_add", uris=["spotify:track:T4", "spotify:track:nao-existe", "spotify:track:T3"])
    assert names(snapshot["queue"]) == ["T4", "T3", "T2", "T3", "T4"]  # the user's picks come first
    assert [item["provider"] for item in snapshot["queue"]] == ["queue", "queue", "context", "context", "context"]

    picked = snapshot["queue"][1]["uid"]
    snapshot = await stage.run("queue_remove", uid=picked)
    assert names(snapshot["queue"]) == ["T4", "T2", "T3", "T4"]

    snapshot = await stage.run("next")
    assert snapshot["track"]["id"] == "T4"
    assert names(snapshot["queue"]) == ["T2", "T3", "T4"]

    await stage.run("queue_add", uri="spotify:track:T1")
    assert names((await stage.run("queue_clear"))["queue"]) == ["T2", "T3", "T4"]  # the context stays

    upcoming = (await stage.run("queue_remove", uid=snapshot["queue"][0]["uid"]))["queue"]
    assert names(upcoming) == ["T3", "T4"]


async def test_demo_queue_jump(stage: Stage) -> None:
    snapshot = await stage.run("play", uri="spotify:track:T1", context=ALBUM)
    await stage.run("pause")
    jumped = await stage.run("queue_jump", uid=snapshot["queue"][2]["uid"])
    assert (jumped["track"]["id"], jumped["is_playing"], jumped["position_ms"] < 1000) == ("T4", True, True)

    added = await stage.run("queue_add", uris=["spotify:track:T2", "spotify:track:T3"])
    jumped = await stage.run("queue_jump", uid=added["queue"][1]["uid"])
    assert jumped["track"]["id"] == "T3"
    assert names(jumped["queue"]) == ["T2"]  # the pick that was skipped over is still waiting

    with pytest.raises(PlayerError, match="não está mais na fila"):
        await stage.run("queue_jump", uid="nunca-existiu")


async def test_demo_shuffle_keeps_the_current_track_and_loses_nothing() -> None:
    many = Stage([record(f"T{number}") for number in range(1, 41)])
    before = await many.run("play", uri="spotify:track:T1", context=ALBUM)
    after = await many.run("shuffle", enabled=True)
    assert after["shuffle"] is True
    assert after["track"]["id"] == "T1"
    assert sorted(names(after["queue"])) == sorted(names(before["queue"]))
    assert names(after["queue"]) != names(before["queue"])  # 39 tracks: the same order again is not going to happen
    assert (await many.run("shuffle", enabled=False))["shuffle"] is False
    await many.player.close()


async def test_demo_likes(stage: Stage) -> None:
    await stage.run("play", uri=ALBUM)
    assert stage.snapshot()["liked"] is False
    assert (await stage.run("like"))["liked"] is True  # no address given: the track that is playing
    await stage.run("like", uri="spotify:track:T3")
    assert stage.player.liked == {"spotify:track:T1", "spotify:track:T3"}
    assert (await stage.run("like", uri="spotify:track:T1", saved=False))["liked"] is False
    assert stage.liked == [("spotify:track:T1", True), ("spotify:track:T3", True), ("spotify:track:T1", False)]


async def test_demo_like_with_nothing_playing_and_no_address_does_nothing(stage: Stage) -> None:
    await stage.run("like")
    assert stage.liked == []
    assert stage.player.liked == set()


async def test_demo_devices(stage: Stage) -> None:
    assert (await stage.run("volume", percent=33))["device"]["volume"] == 33
    assert (await stage.run("volume", percent=250))["device"]["volume"] == 100
    assert (await stage.run("volume", percent=-10))["device"]["volume"] == 0
    snapshot = await stage.run("transfer", device="demo-phone")
    assert snapshot["device"]["id"] == "demo-phone"
    assert [device["active"] for device in snapshot["devices"]] == [False, True]
    assert snapshot["devices"][0]["volume"] == 0  # each device keeps its own volume
    assert snapshot["device"]["volume"] == 55


async def test_demo_sleep_timer(stage: Stage) -> None:
    assert stage.snapshot()["sleep_remaining"] is None
    remaining = (await stage.run("sleep", seconds=600))["sleep_remaining"]
    assert 599 < remaining <= 600
    assert (await stage.run("sleep"))["sleep_remaining"] is None


async def test_demo_unknown_command_and_missing_arguments(stage: Stage) -> None:
    with pytest.raises(PlayerError, match="Comando desconhecido"):
        await stage.run("dançar")
    with pytest.raises(KeyError):
        await stage.run("seek")
    with pytest.raises(KeyError):
        await stage.run("play")


async def test_demo_every_command_announces_a_change(stage: Stage) -> None:
    await stage.run("play", uri=ALBUM)
    before = stage.changes
    await stage.run("volume", percent=10)
    await stage.run("next")
    await stage.run("sleep", seconds=5)
    assert stage.changes == before + 3


async def test_demo_restart_and_close(stage: Stage) -> None:
    await stage.run("play", uri=ALBUM)
    before = stage.changes
    await stage.player.restart()
    assert stage.changes == before + 1
    assert stage.player._timer is not None
    await stage.player.close()
    assert stage.player._timer.cancelled()
