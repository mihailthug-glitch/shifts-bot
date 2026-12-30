"""HTTP API для Mini App: GET/PUT /api/data (авторизация по Telegram initData)."""
import logging
from aiohttp import web

from bot.auth import validate_init_data

logger = logging.getLogger(__name__)

MAX_BODY = 1_000_000  # 1 МБ на пользователя — с запасом


def _cors_headers() -> dict:
    # Авторизация идёт заголовком с подписью Telegram, не куками, поэтому "*" безопасно.
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, PUT, OPTIONS",
        "Access-Control-Allow-Headers": "Authorization, Content-Type",
        "Access-Control-Max-Age": "86400",
    }


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        return web.Response(status=204, headers=_cors_headers())
    try:
        response = await handler(request)
    except web.HTTPException as exc:
        exc.headers.update(_cors_headers())
        raise
    response.headers.update(_cors_headers())
    return response


def _user_id(request: web.Request) -> int:
    header = request.headers.get("Authorization", "")
    if not header.startswith("tma "):
        raise web.HTTPUnauthorized(text="missing auth")
    user_id = validate_init_data(header[4:], request.app["bot_token"])
    if user_id is None:
        raise web.HTTPUnauthorized(text="bad signature")
    return user_id


async def get_data(request: web.Request) -> web.Response:
    user_id = _user_id(request)
    data = await request.app["storage"].get(user_id)
    return web.json_response({"data": data})


async def put_data(request: web.Request) -> web.Response:
    user_id = _user_id(request)
    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="invalid json")
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="data must be an object")
    await request.app["storage"].put(user_id, data)
    return web.json_response({"ok": True})



async def health(request: web.Request) -> web.Response:
    return web.json_response({"ok": True})


def create_app(bot_token: str, storage, autobook=None) -> web.Application:
    from bot.autobook_api import get_autobook, put_autobook
    app = web.Application(middlewares=[cors_middleware], client_max_size=MAX_BODY)
    app["bot_token"] = bot_token
    app["storage"] = storage
    app["autobook"] = autobook
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/api/data", get_data)
    app.router.add_put("/api/data", put_data)
    app.router.add_get("/api/autobook", get_autobook)
    app.router.add_put("/api/autobook", put_autobook)
    return app
