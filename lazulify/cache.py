"""A small time-bounded cache that also collapses identical requests already in flight."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class TimedCache(Generic[T]):
    """Least-recently-used entries with a per-entry lifetime.

    ``fetch`` runs the loader once per key even when several callers ask at the
    same moment, which is what makes hover-prefetch followed by a click free.
    """

    def __init__(self, *, size: int = 256, ttl: float = 300.0) -> None:
        self._size = size
        self._ttl = ttl
        self._items: OrderedDict[Hashable, tuple[float, T]] = OrderedDict()
        self._pending: dict[Hashable, asyncio.Future[T]] = {}

    def get(self, key: Hashable) -> T | None:
        entry = self._items.get(key)
        if entry is None:
            return None
        expires, value = entry
        if expires < time.monotonic():
            del self._items[key]
            return None
        self._items.move_to_end(key)
        return value

    def put(self, key: Hashable, value: T, *, ttl: float | None = None) -> None:
        self._items[key] = (time.monotonic() + (self._ttl if ttl is None else ttl), value)
        self._items.move_to_end(key)
        while len(self._items) > self._size:
            self._items.popitem(last=False)

    def drop(self, key: Hashable) -> None:
        self._items.pop(key, None)

    def clear(self) -> None:
        self._items.clear()

    async def fetch(
        self, key: Hashable, loader: Callable[[], Awaitable[T]], *, ttl: float | None = None
    ) -> T:
        cached = self.get(key)
        if cached is not None:
            return cached
        pending = self._pending.get(key)
        if pending is not None:
            return await asyncio.shield(pending)
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._pending[key] = future
        try:
            value = await loader()
        except BaseException as error:
            if not future.done():
                future.set_exception(error)
                future.exception()  # mark retrieved so an unawaited failure does not warn
            raise
        else:
            if not future.done():
                future.set_result(value)
            self.put(key, value, ttl=ttl)
            return value
        finally:
            self._pending.pop(key, None)
