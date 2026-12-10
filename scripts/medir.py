"""The speed ruler: how long the app takes to start and to answer each page, cold, warm and after a restart.

    .venv\\Scripts\\python.exe scripts\\medir.py            (demo mode, a throwaway data folder)
    .venv\\Scripts\\python.exe scripts\\medir.py --json     (the same numbers as JSON)

It starts its own server in demo mode on port 47871 with LAZULIFY_HOME pointing to a temporary
folder, so it never touches the real settings or the account. The routes use public catalogue
items, so the numbers need the internet. Run it before and after a change and compare.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 47871
BASE = f"http://127.0.0.1:{PORT}"
ROUTES = {
    "Início": "/api/home",
    "Busca": "/api/search?q=anitta",
    "Álbum": "/api/album/4yP0hdKOZPNshxUOjY0cZj",
    "Artista": "/api/artist/1Xyo4u8uXC1ZmMpatF05PJ",
    "Playlist": "/api/playlist/37i9dQZF1DXcBWIGoYBM5M",
    "Letra": "/api/lyrics/0VjIjW4GlUZAMYd2vXMi3b",
}


def start(home: str) -> tuple[subprocess.Popen[bytes], float]:
    env = {**os.environ, "LAZULIFY_HOME": home}
    began = time.perf_counter()
    proc = subprocess.Popen(
        [sys.executable, "-m", "lazulify", "--serve", "--demo", "--port", str(PORT)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    while time.perf_counter() - began < 30:
        try:
            urllib.request.urlopen(BASE + "/api/session", timeout=1).read()
            return proc, time.perf_counter() - began
        except OSError:
            time.sleep(0.02)
    proc.kill()
    raise SystemExit("O servidor não respondeu em 30 s.")


def timed(path: str) -> float:
    began = time.perf_counter()
    try:
        urllib.request.urlopen(BASE + path, timeout=60).read()
    except OSError:
        return float("nan")
    return time.perf_counter() - began


def stop(proc: subprocess.Popen[bytes]) -> None:
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    result: dict[str, dict[str, float]] = {}
    with tempfile.TemporaryDirectory(prefix="lazulify-medir-") as home:
        proc, first_start = start(home)
        try:
            for name, path in ROUTES.items():
                result[name] = {"fria": timed(path), "quente": timed(path)}
        finally:
            stop(proc)
        proc, second_start = start(home)
        try:
            for name, path in ROUTES.items():
                result[name]["depois de reabrir"] = timed(path)
        finally:
            stop(proc)
    result["Servidor pronto"] = {"fria": first_start, "depois de reabrir": second_start}
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print(f"{'O quê':<16}{'fria':>10}{'quente':>10}{'reabrir':>10}")
    for name, row in result.items():
        cells = [row.get(k) for k in ("fria", "quente", "depois de reabrir")]
        print(f"{name:<16}" + "".join(f"{c * 1000:>8.0f}ms" if c is not None else f"{'':>10}" for c in cells))


if __name__ == "__main__":
    main()
