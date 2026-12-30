from aiohttp import web
from bot.api import _user_id

async def get_autobook(request):
    uid=_user_id(request)
    store=request.app.get("autobook")
    if store is None:
        return web.json_response({"enabled":False})
    binding=await store.get_binding(uid)
    return web.json_response({"enabled":True,"binding":binding,"jobs":await store.list_jobs(uid)})

async def put_autobook(request):
    uid=_user_id(request)
    store=request.app.get("autobook")
    if store is None:
        raise web.HTTPServiceUnavailable(text="Авто-доп. смена пока не включена")
    try:
        body=await request.json()
        if not isinstance(body,dict):
            raise ValueError("Неверный запрос")
        action=body.get("action")
        if action=="bind":
            if body.get("own_id") is not True:
                raise ValueError("Подтверди, что это твой рабочий ID")
            await store.request_binding(uid,body.get("employee_id"))
        elif action=="start":
            if body.get("consent") is not True:
                raise ValueError("Подтверди поручение на автоматическую запись")
            await store.enqueue(uid,body.get("requests"))
        elif action=="cancel":
            job_id=body.get("id")
            if type(job_id) is not int or job_id<=0 or not await store.cancel(uid,job_id):
                raise ValueError("Заявка не найдена или запись уже началась. Проверь сайт.")
        else:
            raise ValueError("Неизвестное действие")
    except (ValueError,TypeError) as exc:
        return web.json_response({"error":str(exc)},status=400)
    return await get_autobook(request)
