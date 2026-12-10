"""The local HTTP and WebSocket server the interface talks to.

It listens on the loopback interface only. Because it can command the user's
Spotify account, every request is checked: the Host must be local (so a DNS
rebinding page cannot reach it), a browser Origin must be the app's own, and
writes must be JSON (which a cross-site form cannot send without a preflight).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import WSMsgType, web
from spotapi.types import HTTPError, LoginExpired, SpotAPIError

from . import __version__, tags
from .config import WEB_DIR
from .covers import CoverError
from .lyrics import LyricsUnavailable
from .players import PlayerError
from .service import ASKED, Core, NotFound, NotSignedIn
from .sources import LocalFileMissing

Json = dict[str, Any]
log = logging.getLogger("lazulify.server")
CORE = web.AppKey("core", Core)

_CSP = (
    "default-src 'self'; img-src 'self' https: data: blob:; media-src 'self' https: blob:; "
    "style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
    "connect-src 'self' ws://127.0.0.1:* ws://localhost:*; frame-ancestors 'none'; base-uri 'none'"
)
_MISSING_BUILD = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Lazulify</title>
<body style="font:16px system-ui;background:#0A0F2C;color:#E8ECF7;padding:48px;max-width:60ch">
<h1>Lazulify</h1><p>A interface ainda não foi compilada. Na pasta <code>frontend</code>, rode
<code>npm install</code> e <code>npm run build</code>, depois abra o Lazulify de novo.</p></body></html>"""


def _fail(status: int, code: str, message: str) -> web.Response:
    return web.json_response({"error": code, "message": message}, status=status)


def make_guard(hosts: set[str], origins: set[str]) -> Any:
    @web.middleware
    async def guard(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
        if request.host.lower() not in hosts:
            return _fail(403, "forbidden", "Host não permitido.")
        origin = request.headers.get("Origin")
        if origin is not None and origin.rstrip("/").lower() not in origins:
            return _fail(403, "forbidden", "Origem não permitida.")
        if request.method not in {"GET", "HEAD"}:
            if request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
                return _fail(403, "forbidden", "Origem não permitida.")
            if not request.content_type.startswith("application/json"):
                return _fail(415, "unsupported", "Envie JSON.")
        return await handler(request)

    return guard


@web.middleware
async def errors(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except CoverError as error:
        return _fail(422, "cover", str(error))
    except NotFound:
        return _fail(404, "not_found", "O Spotify não encontrou esse item.")
    except NotSignedIn:
        return _fail(401, "signed_out", "Entre com sua conta do Spotify para usar isso.")
    except LoginExpired:
        return _fail(401, "session_expired", "Sua sessão do Spotify expirou. Entre de novo.")
    except PlayerError as error:
        return _fail(409, "player", str(error))
    except LocalFileMissing:
        return _fail(404, "file_missing", "Esse arquivo não está mais na pasta de música.")
    except LyricsUnavailable:
        return _fail(404, "no_lyrics", "Não achamos a letra dessa faixa.")
    except HTTPError as error:
        status = error.status_code or 502
        if status == 404:
            return _fail(404, "not_found", "O Spotify não encontrou esse item.")
        if status == 429:
            return _fail(429, "rate_limited", "O Spotify pediu para ir mais devagar. Tente de novo em instantes.")
        return _fail(502, "spotify", f"O Spotify recusou o pedido (HTTP {status}).")
    except SpotAPIError as error:
        log.warning("SpotAPI error on %s: %s", request.path, type(error).__name__)
        return _fail(502, "spotify", "O Spotify respondeu de um jeito inesperado. Tente de novo.")
    except (ValueError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, ValueError) and str(error) else "Pedido inválido."
        return _fail(400, "bad_request", message)
    except TimeoutError:
        return _fail(504, "timeout", "O Spotify demorou demais para responder.")
    except Exception:
        log.exception("Unhandled error on %s", request.path)
        return _fail(500, "internal", "Algo deu errado no Lazulify.")


def _core(request: web.Request) -> Core:
    return request.app[CORE]


async def _body(request: web.Request) -> Json:
    if not request.can_read_body:
        return {}
    try:
        data = await request.json()
    except ValueError:
        raise ValueError("Pedido inválido.") from None
    if not isinstance(data, dict):
        raise ValueError("Pedido inválido.")
    return data


def _ok(data: Any) -> web.Response:
    return web.json_response(data, dumps=lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def _int(request: web.Request, name: str, default: int = 0) -> int:
    value = request.query.get(name, "")
    return int(value) if value.isdigit() else default


routes = web.RouteTableDef()


@routes.get("/api/session")
async def session(request: web.Request) -> web.Response:
    return _ok(_core(request).session_info())


@routes.post("/api/session/cookie")
async def session_cookie(request: web.Request) -> web.Response:
    body = await _body(request)
    try:
        return _ok(await _core(request).authenticate(str(body.get("cookie") or "")))
    except LoginExpired:
        return _fail(401, "rejected", "O Spotify não aceitou essa sessão. Entre de novo e copie o cookie atual.")


@routes.post("/api/session/logout")
async def session_logout(request: web.Request) -> web.Response:
    core = _core(request)
    await core.logout()
    hook = core.desktop.get("on_logout")
    if callable(hook):
        hook()
    return _ok(core.session_info())


@routes.post("/api/desktop/{action}")
async def desktop(request: web.Request) -> web.Response:
    core = _core(request)
    hook = core.desktop.get("command")
    if not callable(hook):
        return _fail(409, "no_desktop", "Disponível só na janela do aplicativo.")
    result = await asyncio.to_thread(hook, request.match_info["action"], await _body(request))
    return _ok(result or {"ok": True})


@routes.get("/api/home")
async def home(request: web.Request) -> web.Response:
    return _ok(await _core(request).home())


@routes.get("/api/search")
async def search(request: web.Request) -> web.Response:
    return _ok(await _core(request).search(request.query.get("q", "")))


@routes.get("/api/album/{id}")
async def album(request: web.Request) -> web.Response:
    return _ok(await _core(request).album(request.match_info["id"]))


@routes.get("/api/artist/{id}")
async def artist(request: web.Request) -> web.Response:
    return _ok(await _core(request).artist(request.match_info["id"]))


@routes.get("/api/artist/{id}/related")
async def artist_related(request: web.Request) -> web.Response:
    return _ok(await _core(request).artist_related(request.match_info["id"]))


@routes.get("/api/playlist/{id}")
async def playlist(request: web.Request) -> web.Response:
    return _ok(await _core(request).playlist(request.match_info["id"], _int(request, "offset")))


@routes.get("/api/library")
async def library(request: web.Request) -> web.Response:
    filters = tuple(item for item in request.query.get("filter", "").split(",") if item)
    return _ok(
        await _core(request).library(
            query=request.query.get("q", ""), filters=filters, offset=_int(request, "offset")
        )
    )


@routes.get("/api/recents")
async def recents(request: web.Request) -> web.Response:
    return _ok(await _core(request).recents())


@routes.get("/api/liked")
async def liked(request: web.Request) -> web.Response:
    return _ok(await _core(request).liked(_int(request, "offset")))


@routes.get("/api/stats")
async def stats(request: web.Request) -> web.Response:
    return _ok(await _core(request).stats(request.query.get("range", "short_term")))


@routes.post("/api/library/contains")
async def contains(request: web.Request) -> web.Response:
    body = await _body(request)
    return _ok(await _core(request).contains([str(uri) for uri in body.get("uris") or []]))


@routes.post("/api/library/save")
async def save(request: web.Request) -> web.Response:
    body = await _body(request)
    await _core(request).save([str(uri) for uri in body.get("uris") or []], body.get("saved") is not False)
    return _ok({"ok": True})


@routes.get("/api/lyric-sources")
async def lyric_sources(request: web.Request) -> web.Response:
    return _ok(_core(request).lyric_sources_state())


@routes.post("/api/lyric-sources")
async def set_lyric_source(request: web.Request) -> web.Response:
    body = await _body(request)
    return _ok(_core(request).set_lyric_source(body.get("id"), body.get("on") is not False))


@routes.get("/api/lyrics/{id}")
async def lyrics(request: web.Request) -> web.Response:
    return _ok(await _core(request).lyrics(request.match_info["id"]))


@routes.get("/api/canvas/{id}")
async def canvas(request: web.Request) -> web.Response:
    return _ok(await _core(request).canvas(request.match_info["id"]))


@routes.post("/api/source")
async def source(request: web.Request) -> web.Response:
    body = await _body(request)
    track = body.get("track")
    if not isinstance(track, dict):
        raise ValueError("Informe a faixa.")
    return _ok((await _core(request).resolve_source(track)).json())


@routes.get("/api/local")
async def local(request: web.Request) -> web.Response:
    return _ok(await _core(request).local.listing(fresh=request.query.get("fresh") == "1"))


@routes.post("/api/local/folder")
async def local_folder(request: web.Request) -> web.Response:
    body = await _body(request)
    return _ok(await _core(request).local_folder(body.get("path")))


@routes.post("/api/local/reveal")
async def local_reveal(request: web.Request) -> web.Response:
    try:
        await asyncio.to_thread(_core(request).local.reveal)
    except OSError:
        return _fail(500, "no_folder", "Não deu para abrir a pasta neste computador.")
    return _ok({"ok": True})


@routes.get("/media/{path:.+}")
async def media(request: web.Request) -> web.StreamResponse:
    """Serve one audio file from the music folder. Byte ranges make seeking work."""
    target = await asyncio.to_thread(_core(request).local.file_for, request.match_info["path"])
    if target is None:
        return _fail(404, "not_found", "Esse arquivo não está na pasta de música.")
    headers = {
        "Content-Type": tags.MIME.get(target.suffix.lower(), "application/octet-stream"),
        "Cache-Control": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    return web.FileResponse(target, headers=headers)


@routes.post("/api/cover/save")
async def cover_save(request: web.Request) -> web.Response:
    body = await _body(request)
    return _ok(await _core(request).save_cover(body.get("url"), body.get("name")))


@routes.get("/art/{id}")
async def art(request: web.Request) -> web.Response:
    found = await _core(request).local.art(request.match_info["id"])
    if found is None:
        return _fail(404, "not_found", "Esse arquivo não tem capa.")
    data, mime = found
    kind = mime if mime in {"image/jpeg", "image/png", "image/webp", "image/gif"} else "image/jpeg"
    headers = {"Cache-Control": "private, max-age=604800", "X-Content-Type-Options": "nosniff"}
    return web.Response(body=data, content_type=kind, headers=headers)


@routes.get("/api/player")
async def player(request: web.Request) -> web.Response:
    return _ok(_core(request).player_snapshot())


@routes.post("/api/player/{action}")
async def player_command(request: web.Request) -> web.Response:
    return _ok(await _core(request).player_command(request.match_info["action"], await _body(request)))


@routes.get("/ws")
async def socket(request: web.Request) -> web.WebSocketResponse:
    core = _core(request)
    ws = web.WebSocketResponse(heartbeat=25)
    await ws.prepare(request)
    queue: asyncio.Queue[Json] = asyncio.Queue(maxsize=64)

    def deliver(message: Json) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(message)

    async def writer() -> None:
        while True:
            message = await queue.get()
            await ws.send_json(message, dumps=lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":")))

    deliver({"type": "session", "data": core.session_info()})
    deliver({"type": "player", "data": core.player_snapshot()})
    core.subscribe(deliver)
    sender = asyncio.create_task(writer())
    try:
        async for message in ws:
            if message.type == WSMsgType.TEXT and message.data == "sync":
                deliver({"type": "player", "data": core.player_snapshot()})
            elif message.type in {WSMsgType.ERROR, WSMsgType.CLOSE}:
                break
    finally:
        core.unsubscribe(deliver)
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)
    return ws


async def index(request: web.Request) -> web.StreamResponse:
    page = WEB_DIR / "index.html"
    headers = {"Cache-Control": "no-cache", "Content-Security-Policy": _CSP, "X-Content-Type-Options": "nosniff"}
    if not page.is_file():
        return web.Response(text=_MISSING_BUILD, content_type="text/html", headers=headers)
    return web.FileResponse(page, headers=headers)


@web.middleware
async def static_cache(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
    if request.method == "GET" and request.path.startswith("/api/"):
        # Exactly as the interface wrote it, so a "stale" message names a path it knows.
        ASKED.set(request.path_qs)
    response = await handler(request)
    if request.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def create_app(core: Core, *, port: int, dev: bool = False) -> web.Application:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if dev:
        for dev_port in (5173, 5174):
            hosts |= {f"127.0.0.1:{dev_port}", f"localhost:{dev_port}"}
            origins |= {f"http://127.0.0.1:{dev_port}", f"http://localhost:{dev_port}"}
    app = web.Application(middlewares=[make_guard(hosts, origins), static_cache, errors], client_max_size=256 * 1024)
    app[CORE] = core
    app.add_routes(routes)
    app.router.add_get("/", index)
    assets = WEB_DIR / "assets"
    if assets.is_dir():
        app.router.add_static("/assets", assets)
    for name in ("favicon.svg", "icon.png"):
        if (WEB_DIR / name).is_file():
            app.router.add_get(f"/{name}", lambda _request, path=WEB_DIR / name: web.FileResponse(path))

    async def on_startup(_app: web.Application) -> None:
        await core.start()

    async def on_cleanup(_app: web.Application) -> None:
        await core.close()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


async def serve(core: Core, *, port: int, dev: bool = False) -> web.AppRunner:
    """Start listening on loopback and return the runner so the caller can stop it."""
    runner = web.AppRunner(create_app(core, port=port, dev=dev), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    log.info("Lazulify %s em http://127.0.0.1:%s", __version__, port)
    return runner
