"""TimedCache: lifetimes, least-recently-used eviction, and one loader per key in flight."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from lazulify import cache as cache_module
from lazulify.cache import TimedCache


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """A clock the test moves by hand: ``clock[0] += 10``."""
    now = [1000.0]
    monkeypatch.setattr(cache_module, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return now


def test_put_then_get() -> None:
    cache: TimedCache[str] = TimedCache()
    assert cache.get("a") is None
    cache.put("a", "um")
    assert cache.get("a") == "um"
    cache.put("a", "dois")
    assert cache.get("a") == "dois"


def test_keys_can_be_tuples() -> None:
    cache: TimedCache[int] = TimedCache()
    cache.put(("album", 0, "x"), 1)
    assert cache.get(("album", 0, "x")) == 1
    assert cache.get(("album", 1, "x")) is None


def test_entry_expires_after_its_lifetime(clock: list[float]) -> None:
    cache: TimedCache[str] = TimedCache(ttl=60)
    cache.put("a", "valor")
    clock[0] += 60
    assert cache.get("a") == "valor"  # still good at the very end of its lifetime
    clock[0] += 0.001
    assert cache.get("a") is None
    assert "a" not in cache._items  # the expired entry is thrown away, not kept around


def test_lifetime_can_be_set_per_entry(clock: list[float]) -> None:
    cache: TimedCache[str] = TimedCache(ttl=60)
    cache.put("curto", "a", ttl=5)
    cache.put("longo", "b", ttl=500)
    clock[0] += 61
    assert cache.get("curto") is None
    assert cache.get("longo") == "b"


def test_putting_again_renews_the_lifetime(clock: list[float]) -> None:
    cache: TimedCache[str] = TimedCache(ttl=10)
    cache.put("a", "velho")
    clock[0] += 8
    cache.put("a", "novo")
    clock[0] += 8
    assert cache.get("a") == "novo"


def test_oldest_entry_is_evicted_when_full() -> None:
    cache: TimedCache[int] = TimedCache(size=3)
    for number, key in enumerate("abcd"):
        cache.put(key, number)
    assert cache.get("a") is None
    assert [cache.get(key) for key in "bcd"] == [1, 2, 3]


def test_reading_an_entry_keeps_it_from_eviction() -> None:
    cache: TimedCache[int] = TimedCache(size=2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1  # "a" is now the most recently used
    cache.put("c", 3)
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def test_drop_and_clear() -> None:
    cache: TimedCache[int] = TimedCache()
    cache.put("a", 1)
    cache.put("b", 2)
    cache.drop("a")
    cache.drop("nunca-existiu")  # dropping what is not there is fine
    assert cache.get("a") is None
    assert cache.get("b") == 2
    cache.clear()
    assert cache.get("b") is None


async def test_fetch_loads_once_and_then_answers_from_memory() -> None:
    cache: TimedCache[str] = TimedCache()
    calls = 0

    async def loader() -> str:
        nonlocal calls
        calls += 1
        return "valor"

    assert await cache.fetch("a", loader) == "valor"
    assert await cache.fetch("a", loader) == "valor"
    assert calls == 1
    assert cache.get("a") == "valor"


async def test_fetch_uses_what_was_put() -> None:
    cache: TimedCache[str] = TimedCache()
    cache.put("a", "pronto")

    async def loader() -> str:
        raise AssertionError("the loader must not run for a cached key")

    assert await cache.fetch("a", loader) == "pronto"


async def test_fetch_collapses_identical_requests_in_flight() -> None:
    cache: TimedCache[str] = TimedCache()
    release = asyncio.Event()
    calls = 0

    async def loader() -> str:
        nonlocal calls
        calls += 1
        await release.wait()
        return "valor"

    waiting = [asyncio.create_task(cache.fetch("a", loader)) for _ in range(5)]
    await asyncio.sleep(0.01)
    assert calls == 1
    release.set()
    assert await asyncio.gather(*waiting) == ["valor"] * 5
    assert calls == 1
    assert not cache._pending


async def test_fetch_keeps_different_keys_apart() -> None:
    cache: TimedCache[str] = TimedCache()

    async def load_a() -> str:
        return "a"

    async def load_b() -> str:
        return "b"

    assert await asyncio.gather(cache.fetch("a", load_a), cache.fetch("b", load_b)) == ["a", "b"]


async def test_fetch_failure_reaches_every_waiter_and_is_not_cached() -> None:
    cache: TimedCache[str] = TimedCache()
    release = asyncio.Event()
    calls = 0

    async def failing() -> str:
        nonlocal calls
        calls += 1
        await release.wait()
        raise LookupError("sem resposta")

    waiting = [asyncio.create_task(cache.fetch("a", failing)) for _ in range(3)]
    await asyncio.sleep(0.01)
    release.set()
    results = await asyncio.gather(*waiting, return_exceptions=True)
    assert all(isinstance(result, LookupError) for result in results)
    assert calls == 1
    assert cache.get("a") is None
    assert not cache._pending

    async def working() -> str:
        return "agora sim"

    assert await cache.fetch("a", working) == "agora sim"  # the next request tries again


async def test_fetch_honours_the_given_lifetime(clock: list[float]) -> None:
    cache: TimedCache[str] = TimedCache(ttl=600)
    calls = 0

    async def loader() -> str:
        nonlocal calls
        calls += 1
        return f"valor {calls}"

    assert await cache.fetch("a", loader, ttl=30) == "valor 1"
    clock[0] += 31
    assert await cache.fetch("a", loader, ttl=30) == "valor 2"


async def test_a_cancelled_waiter_does_not_stop_the_load() -> None:
    cache: TimedCache[str] = TimedCache()
    release = asyncio.Event()

    async def loader() -> str:
        await release.wait()
        return "valor"

    first = asyncio.create_task(cache.fetch("a", loader))
    await asyncio.sleep(0)
    second = asyncio.create_task(cache.fetch("a", loader))
    await asyncio.sleep(0)
    second.cancel()
    await asyncio.sleep(0)
    release.set()
    assert await first == "valor"
    assert second.cancelled()


@pytest.mark.xfail(reason="cache.py:63 hands the first caller's CancelledError to everyone waiting on the key")
async def test_cancelling_the_first_caller_does_not_cancel_the_others() -> None:
    cache: TimedCache[str] = TimedCache()
    release = asyncio.Event()

    async def loader() -> str:
        await release.wait()
        return "valor"

    first = asyncio.create_task(cache.fetch("a", loader))
    await asyncio.sleep(0)
    second = asyncio.create_task(cache.fetch("a", loader))
    await asyncio.sleep(0)
    first.cancel()
    await asyncio.sleep(0.01)
    release.set()
    results = await asyncio.gather(first, second, return_exceptions=True)
    assert isinstance(results[0], asyncio.CancelledError)
    assert results[1] == "valor"  # nobody cancelled the second caller
