"""Low-resource background queue: one browser, one context at a time."""
import asyncio
import logging
import os
from collections import defaultdict
from bot.autobook_site import open_employee, book_once, SiteBlocked

log=logging.getLogger(__name__)

async def send_notifications(bot,store):
    for job in await store.notifications():
        shift="дневная" if job["shift"]=="day" else "ночная"
        if job["status"]=="booked":
            message=f"✅ Авто-доп. смена подтверждена!\n{job['day']} · GEEK · {shift}\nПоиск на эту дату завершён."
        elif job["status"]=="unknown":
            message=f"⚠️ Авто-доп. смена: {job['day']} · GEEK · {shift}\nНе удалось подтвердить ответ. Проверь страницу вручную. Повторных попыток записи не будет."
        elif job["status"]=="blocked":
            message=f"⏸ {job['day']} · GEEK · {shift}: {job['detail']} Поиск остановлен."
        elif job["status"] in ("pending","verify"):
            message=f"⚠️ {job['day']} · GEEK · {shift}\n{job['detail']}"
        else:
            message=f"⌛ {job['day']} · GEEK · {shift}: дата прошла, поиск завершён."
        try:
            await bot.send_message(job["user_id"],message)
            await store.notified(job["id"])
        except Exception as exc:
            # Do not log IDs / employer data or raw exception messages.
            log.warning("AutoBook notification failed (%s)",type(exc).__name__)

async def check_batch(store,jobs):
    from playwright.async_api import async_playwright
    groups=defaultdict(list)
    for job in jobs:
        groups[(job["user_id"],job["employee_id"])].append(job)
    async with async_playwright() as pw:
        kwargs={"headless":True,"args":["--disable-dev-shm-usage","--disable-background-networking"]}
        if os.getenv("AUTOBOOK_CHROMIUM_PATH"):
            kwargs["executable_path"]=os.environ["AUTOBOOK_CHROMIUM_PATH"]
        browser=await pw.chromium.launch(**kwargs)
        try:
            for (_,employee_id), group in groups.items():
                context=None
                # One employee form load for all due dates.
                for job in group:
                    if not await store.claim(job):
                        continue
                    try:
                        if context is None:
                            context,frame=await open_employee(browser,employee_id)
                        await book_once(frame,job,store)
                    except asyncio.CancelledError:
                        raise
                    except SiteBlocked:
                        await store.finish(job,"unknown" if job["status"]=="verify" else "blocked",
                            "Организатор ограничил автоматические запросы или требует ручную проверку. Проверь сайт.")
                        if context is not None:
                            await context.close()
                            context=None
                        # Stop this batch; do not make further requests when
                        # the provider explicitly denies or rate-limits access.
                        await store.defer_batch(jobs,"Ошибка: организатор ограничил запросы. Автоматическая проверка отложена.")
                        return
                    except Exception as exc:
                        log.warning("AutoBook check failed (%s)",type(exc).__name__)
                        # Only checking jobs can revert to pending. A clicked
                        # job is left unknown by book_once; never re-arm it.
                        await store.finish(job,"verify" if job["status"]=="verify" else "pending",
                            "Ошибка: не удалось проверить страницу (сеть или разметка). Повторим проверку через 10 минут.")
                        if context is not None:
                            await context.close()
                            context=None
                if context is not None:
                    await context.close()
                await asyncio.sleep(1)
        finally:
            await browser.close()

async def scheduler(bot,store):
    while True:
        try:
            await store.recover()
            await send_notifications(bot,store)
            jobs=await store.due(20)
            if jobs:
                try:
                    await check_batch(store,jobs)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    log.warning("AutoBook browser unavailable (%s)",type(exc).__name__)
                    await store.defer_batch(jobs,"Ошибка: браузер недоступен. Повторим проверку через 10 минут.")
                await send_notifications(bot,store)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("AutoBook worker delayed (%s)",type(exc).__name__)
            await asyncio.sleep(60)
        # Only database check every 15s; external site is visited no more often
        # than every 600s for each request. When queue empty no Chromium process.
        await asyncio.sleep(15)
