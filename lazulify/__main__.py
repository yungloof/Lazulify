"""Start Lazulify: the desktop window by default, or just the local server."""

from __future__ import annotations

import argparse
import asyncio
import logging
import socket
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .config import DEFAULT_PORT


def _free_port(preferred: int) -> int:
    """Use the preferred port when it is free, otherwise let the system choose one."""
    for candidate in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", candidate))
            except OSError:
                continue
            return probe.getsockname()[1]
    raise RuntimeError("Nenhuma porta local disponível")


async def _serve_forever(port: int, *, demo: bool, dev: bool, open_browser: bool) -> None:
    from .server import serve
    from .service import Core

    runner = await serve(Core(demo=demo), port=port, dev=dev)
    print(f"Lazulify {__version__} em http://127.0.0.1:{port}  (Ctrl+C para sair)", flush=True)
    if open_browser:
        webbrowser.open(f"http://127.0.0.1:{port}")
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lazulify", description="Um cliente desktop do Spotify.")
    parser.add_argument("--serve", action="store_true", help="só o servidor local, sem janela")
    parser.add_argument("--open", action="store_true", help="com --serve, abre o navegador")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="porta local preferida")
    parser.add_argument("--demo", action="store_true", help="reprodução simulada, sem conta e sem áudio")
    parser.add_argument("--dev", action="store_true", help="aceita a interface servida pelo Vite")
    parser.add_argument("--verbose", action="store_true", help="mais detalhes no terminal")
    parser.add_argument("--version", action="version", version=f"Lazulify {__version__}")
    args = parser.parse_args(argv)

    handlers: list[logging.Handler] | None = None
    if sys.stderr is None:
        # Started without a console (pythonw, a shortcut): keep the last run's log on disk.
        from .config import data_dir

        handlers = [logging.FileHandler(data_dir() / "lazulify.log", "w", "utf-8")]
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        handlers=handlers,
    )
    try:
        from dotenv import load_dotenv

        load_dotenv(Path.cwd() / ".env")
    except ImportError:
        pass

    port = args.port if args.dev else _free_port(args.port)
    if not args.serve:
        try:
            from .desktop import run as run_desktop
        except ImportError:
            print(
                "A janela do aplicativo precisa do pywebview: pip install \"lazulify[desktop]\".\n"
                "Abrindo no navegador por enquanto.",
                file=sys.stderr,
            )
            args.serve = args.open = True
        else:
            run_desktop(port=port, demo=args.demo, dev=args.dev)
            return
    try:
        asyncio.run(_serve_forever(port, demo=args.demo, dev=args.dev, open_browser=args.open))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
