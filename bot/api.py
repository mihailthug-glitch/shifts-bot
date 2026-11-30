"""HTTP API для Mini App: GET/PUT /api/data (авторизация по Telegram initData)."""
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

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



def _period_start(period: str) -> str:
    today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    if period == "all":
        return "0000-01"
    months = {"month": 1, "3m": 3, "6m": 6, "12m": 12}[period]
    index = today.year * 12 + today.month - 1 - (months - 1)
    year, month0 = divmod(index, 12)
    return f"{year:04d}-{month0 + 1:02d}"


def _earned_in_period(data: dict, start_month: str) -> float:
    days = data.get("days") or {}
    if not isinstance(days, dict):
        return 0.0
    try:
        main_rate = max(0.0, float(data.get("rate") or 0))
    except (TypeError, ValueError):
        main_rate = 0.0
    today = datetime.now(ZoneInfo("Europe/Warsaw")).date().isoformat()
    total = 0.0
    for key, day in days.items():
        if (
            not isinstance(key, str)
            or len(key) < 10
            or key[:7] < start_month
            or key[:10] > today
            or not isinstance(day, dict)
        ):
            continue
        try:
            hours = max(0.0, float(day.get("hours") or 0))
            raw_rate = day.get("rate")
            rate = max(0.0, float(raw_rate)) if raw_rate not in (None, "") else main_rate
            bonus = max(0.0, float(day.get("bonus") or 0))
            total += hours * rate + bonus
        except (TypeError, ValueError):
            continue
    return round(total, 2)


async def leaderboard(request: web.Request) -> web.Response:
    _user_id(request)  # Только Telegram Mini App с действительной подписью.
    period = request.query.get("period", "month")
    if period not in {"month", "3m", "6m", "12m", "all"}:
        raise web.HTTPBadRequest(text="invalid period")
    try:
        offset = max(0, min(100000, int(request.query.get("offset", "0"))))
    except ValueError:
        raise web.HTTPBadRequest(text="invalid offset")

    users = await request.app["storage"].get_all_user_data()
    start_month = _period_start(period)
    ranked = []
    for data in users:
        profile = data.get("leaderboardProfile") or {}
        if not isinstance(profile, dict) or profile.get("enabled") is not True:
            continue
        nickname = str(profile.get("nickname") or "").strip()[:24]
        if not nickname:
            continue
        earned = _earned_in_period(data, start_month)
        goal = data.get("savingsGoal") or {}
        public_goal = None
        if profile.get("showGoal") is True and isinstance(goal, dict):
            try:
                target = max(0.0, float(goal.get("target") or 0))
                saved = max(0.0, float(goal.get("saved") or 0))
                if target > 0 and str(goal.get("title") or "").strip():
                    public_goal = {
                        "title": str(goal.get("title"))[:48],
                        "target": round(target, 2),
                        "saved": round(saved, 2),
                        "currency": "EUR" if goal.get("currency") == "EUR" else "PLN",
                        "percent": round(min(100.0, saved / target * 100), 1),
                    }
            except (TypeError, ValueError):
                public_goal = None
        ranked.append({
            "nickname": nickname,
            "earned": earned,
            "goal": public_goal,
        })

    ranked.sort(key=lambda item: (-item["earned"], item["nickname"].casefold()))
    page = ranked[offset:offset + 30]
    return web.json_response({
        "items": page,
        "offset": offset,
        "limit": 30,
        "total": len(ranked),
        "has_more": offset + len(page) < len(ranked),
    })


async def health(request: web.Request) -> web.Response:
    return web.json_response({"ok": True})


def create_app(bot_token: str, storage) -> web.Application:
    app = web.Application(middlewares=[cors_middleware], client_max_size=MAX_BODY)
    app["bot_token"] = bot_token
    app["storage"] = storage
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/api/data", get_data)
    app.router.add_put("/api/data", put_data)
    app.router.add_get("/api/leaderboard", leaderboard)
    return app
