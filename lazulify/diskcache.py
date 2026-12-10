"""Catalogue answers kept on disk, so a page already seen opens at once after a restart.

Plain JSON files, one per answer, grouped in one folder per account so two accounts never
mix. Nothing secret is written here: only what the catalogue answered. A file that cannot
be read is treated as absent, writes are atomic, and the oldest files go first when the
folder grows past its cap.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

log = logging.getLogger("lazulify.diskcache")

CAP = 50 * 1024 * 1024
_VERSION = 1


def scope_for(username: str | None) -> str:
    """The folder of one account. The name is hashed: the folder says nothing about who it is."""
    if not username:
        return "public"
    return "u-" + hashlib.sha256(username.encode("utf-8")).hexdigest()[:20]


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class DiskCache:
    def __init__(self, root: Path, *, cap: int = CAP) -> None:
        self.root = root
        self.cap = cap
        self.generation = 0
        self._lock = threading.Lock()
        self._sizes: dict[Path, tuple[float, int]] | None = None
        self._total = 0

    # ----------------------------------------------------------------- paths
    def _path(self, scope: str, key: tuple[Any, ...]) -> Path:
        kind = "".join(char for char in str(key[0]) if char.isalnum() or char == "_") or "x"
        digest = hashlib.sha1(dumps(list(key)).encode("utf-8")).hexdigest()[:24]
        return self.root / scope / f"{kind}-{digest}.json"

    # ------------------------------------------------------------------ read
    def load(self, scope: str, key: tuple[Any, ...]) -> tuple[float, Any] | None:
        """``(when it was saved, the answer)``, or None when there is nothing usable."""
        path = self._path(scope, key)
        try:
            record = json.loads(path.read_bytes())
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            self._forget(path)
            return None
        if (
            not isinstance(record, dict)
            or record.get("v") != _VERSION
            or record.get("key") != json.loads(dumps(list(key)))
            or not isinstance(record.get("at"), (int, float))
            or "value" not in record
        ):
            self._forget(path)
            return None
        return float(record["at"]), record["value"]

    # ----------------------------------------------------------------- write
    def encode(self, key: tuple[Any, ...], value: Any) -> bytes | None:
        """The bytes of one answer's file, or None when it cannot or should not be kept."""
        try:
            data = dumps({"v": _VERSION, "key": list(key), "at": time.time(), "value": value}).encode("utf-8")
        except (TypeError, ValueError):
            return None
        return data if len(data) <= self.cap else None

    def save(self, scope: str, key: tuple[Any, ...], value: Any, *, generation: int | None = None) -> None:
        """Write one answer. ``generation`` makes a write that lost a race with ``clear`` a no-op."""
        data = self.encode(key, value)
        if data is not None:
            self.write(scope, key, data, generation=generation)

    def write(self, scope: str, key: tuple[Any, ...], data: bytes, *, generation: int | None = None) -> None:
        path = self._path(scope, key)
        with self._lock:
            if generation is not None and generation != self.generation:
                return
            temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                temp.write_bytes(data)
                os.replace(temp, path)
            except OSError as error:
                log.debug("cache write skipped (%s)", type(error).__name__)
                try:
                    temp.unlink()
                except OSError:
                    pass
                return
            sizes = self._scan()
            self._total += len(data) - sizes.get(path, (0.0, 0))[1]
            sizes[path] = (time.time(), len(data))
            self._evict(keep=path)

    def _scan(self) -> dict[Path, tuple[float, int]]:
        if self._sizes is None:
            self._sizes = {}
            self._total = 0
            try:
                for path in self.root.glob("*/*"):
                    try:
                        if path.suffix != ".json":
                            path.unlink()  # a temporary file left by a write that never finished
                            continue
                        stat = path.stat()
                    except OSError:
                        continue
                    self._sizes[path] = (stat.st_mtime, stat.st_size)
                    self._total += stat.st_size
            except OSError:
                pass
        return self._sizes

    def _evict(self, *, keep: Path) -> None:
        sizes = self._scan()
        if self._total <= self.cap:
            return
        for path, (_, size) in sorted(sizes.items(), key=lambda item: item[1][0]):
            if self._total <= self.cap:
                break
            if path == keep:
                continue
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                continue
            del sizes[path]
            self._total -= size

    def _forget(self, path: Path) -> None:
        with self._lock:
            try:
                path.unlink()
            except OSError:
                pass
            if self._sizes is not None and path in self._sizes:
                self._total -= self._sizes.pop(path)[1]

    # ---------------------------------------------------------------- remove
    def drop(self, scope: str, kinds: Iterable[str]) -> None:
        """Forget every answer of these kinds for one account (after the person changed something)."""
        wanted = tuple(f"{kind}-" for kind in kinds)
        with self._lock:
            self.generation += 1
            try:
                found = [path for path in (self.root / scope).iterdir() if path.name.startswith(wanted)]
            except OSError:
                return
            for path in found:
                try:
                    path.unlink()
                except OSError:
                    continue
                if self._sizes is not None and path in self._sizes:
                    self._total -= self._sizes.pop(path)[1]

    def clear(self) -> None:
        """Forget everything, for every account."""
        with self._lock:
            self.generation += 1
            shutil.rmtree(self.root, ignore_errors=True)
            self._sizes = None
            self._total = 0
