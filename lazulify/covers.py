"""Saving a cover as a file: where the picture may come from, what it is called, where it lands."""

from __future__ import annotations

import ctypes
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

HOSTS = (".scdn.co", ".spotifycdn.com")
LIMIT = 24 * 1024 * 1024
KINDS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}
_DOWNLOADS = "374DE290-123F-4565-9164-39C4925E467B"


class CoverError(Exception):
    """The cover could not be saved. The text is written for the listener."""


def allowed(url: object) -> bool:
    """Only Spotify's own picture servers, and only over https."""
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host.endswith(tail) for tail in HOSTS)


def file_name(name: object, kind: str) -> str:
    """A name Windows accepts, from whatever the album or playlist is called."""
    text = _UNSAFE.sub(" ", name if isinstance(name, str) else "")
    text = " ".join(text.split())[:120].strip(" .")
    if not text or text.lower() in _RESERVED:
        text = "capa"
    return text + KINDS.get(kind, ".jpg")


def _known_downloads() -> Path | None:
    """Where Windows says the Downloads folder is; people do move it to another drive."""
    if os.name != "nt":
        return None

    class Guid(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

    try:
        ident = Guid.from_buffer_copy(uuid.UUID(_DOWNLOADS).bytes_le)
        found = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(ident), 0, None, ctypes.byref(found)) != 0:
            return None
        try:
            return Path(found.value) if found.value else None
        finally:
            free = ctypes.windll.ole32.CoTaskMemFree
            free.argtypes = [ctypes.c_void_p]
            free(ctypes.cast(found, ctypes.c_void_p))
    except (OSError, AttributeError, ValueError):
        return None


def folder() -> Path:
    """The Downloads folder. LAZULIFY_DOWNLOADS names another one, which is how tests stay out of the real one."""
    named = os.environ.get("LAZULIFY_DOWNLOADS")
    if named:
        return Path(named)
    known = _known_downloads()
    if known is not None and known.is_dir():
        return known
    home = Path.home()
    return home / "Downloads" if (home / "Downloads").is_dir() else home


def write(data: bytes, name: object, kind: str) -> Path:
    """Write the picture under a name that is free: a file already there is never replaced."""
    where = folder()
    where.mkdir(parents=True, exist_ok=True)
    base = file_name(name, kind)
    stem, _, ending = base.rpartition(".")
    for count in range(1, 1000):
        target = where / (base if count == 1 else f"{stem} ({count}).{ending}")
        try:
            with open(target, "xb") as out:
                out.write(data)
        except FileExistsError:
            continue
        return target
    raise CoverError("Já existem arquivos demais com esse nome na pasta de downloads.")
