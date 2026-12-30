"""Public DC1 form adapter; only interacts with visible form controls.

Selectors verified 2026-12-30 on actual GEEK day booking. No hidden API or bypass.
"""
import asyncio
import re
from datetime import date
from urllib.parse import urlparse

SITE = "https://script.google.com/macros/s/AKfycbxOKdlylRGO1TWcUZ-I02kNnI_XuqMdaIl7M1lMZWImzstcUteFLsqi28OF07Me2vn-8Q/exec"
MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
WEEKDAYS = "понедельник вторник среда четверг пятница суббота воскресенье".split()

class LayoutError(Exception):
    pass

class SiteBlocked(LayoutError):
    pass

def date_heading(day):
    d=date.fromisoformat(day)
    return f"{WEEKDAYS[d.weekday()]}, {d.day} {MONTHS[d.month-1]}"

def first_line(text):
    return next((x.strip().casefold() for x in text.splitlines() if x.strip()), "")

async def exact_scope(parent, selector, title):
    matches=[]
    for node in await parent.locator(selector).all():
        if not await node.is_visible():
            continue
        heading=first_line(await node.inner_text())
        wanted=title.casefold()
        if heading==wanted or (selector=="#list > .date" and re.fullmatch(re.escape(wanted)+r"\s+вы записаны:.*",heading)):
            matches.append(node)
    if len(matches)>1:
        raise LayoutError("Неоднозначная дата/отдел")
    return matches[0] if matches else None

async def inspect_shift(frame, day, shift):
    """Return status and exact uniquely scoped button. Never click here."""
    if shift not in ("day","night"):
        raise LayoutError("Unknown shift")
    row=await exact_scope(frame,"#list > .date",date_heading(day))
    if row is None:
        return "absent", None
    proc=await exact_scope(row,".proc","geek")
    if proc is None:
        return "absent", None
    shifts=proc.locator(".shift."+shift)
    if await shifts.count()==0:
        return "absent",None
    if await shifts.count()!=1:
        raise LayoutError("Неоднозначная смена")
    card=shifts.first
    if not await card.is_visible():
        return "absent",None
    text=await card.inner_text()
    expected="день" if shift=="day" else "ночь"
    if not re.search(r"(?<!\w)"+expected+r"(?!\w)", first_line(text)):
        raise LayoutError("Тип смены не совпал")
    if "ваша смена" in text.casefold() and await card.get_by_role("button",name="Отменить",exact=True).count()==1:
        return "booked",None
    if "вы записаны:" in (await row.inner_text()).casefold():
        return "blocked",None
    buttons=card.locator("button.take")
    if await buttons.count()==0:
        return "absent",None
    if await buttons.count()!=1:
        raise LayoutError("Неоднозначная кнопка")
    button=buttons.first
    label=(await button.inner_text()).strip()
    if not await button.is_enabled() or not await button.is_visible():
        return "absent",None
    match=re.fullmatch(r"Взять\s*\(\s*(\d+)\s+мест(?:о|а)?\s*\)",label,re.IGNORECASE)
    if not match or int(match[1])<=0:
        return "absent",None
    return "available",button

async def open_employee(browser, employee_id, url=SITE):
    context=await browser.new_context(viewport={"width":900,"height":700}, service_workers="block")
    try:
        # Fonts/images are irrelevant to semantic controls; no scripts are blocked.
        async def route_request(route):
            if route.request.resource_type in ("image","font","media"):
                await route.abort()
            else:
                await route.continue_()
        await context.route("**/*",route_request)
        page=await context.new_page()
        page.set_default_timeout(12000)
        response=await page.goto(url,wait_until="domcontentloaded",timeout=30000)
        if response and response.status in (403,429):
            raise SiteBlocked("Организатор ограничил запросы")
        if url==SITE and urlparse(page.url).hostname!="script.google.com":
            raise LayoutError("Неожиданный адрес")
        frame=page.frame_locator("iframe#sandboxFrame").frame_locator("iframe#userHtmlFrame")
        field=frame.locator("input#name")
        show=frame.get_by_role("button",name="Показать",exact=True)
        try:
            await field.wait_for(state="visible",timeout=15000)
        except Exception:
            text=(await page.locator("body").inner_text()).casefold()
            if "captcha" in text or "verify you are human" in text or "access denied" in text:
                raise SiteBlocked("Сайт требует ручную проверку") from None
            raise
        if await field.count()!=1 or await show.count()!=1:
            raise LayoutError("Изменилась форма ввода ID")
        await field.fill(employee_id)
        if await field.input_value()!=employee_id:
            raise LayoutError("Не удалось ввести ID")
        await show.click()
        # Apps Script updates asynchronously. Require visible date cards and
        # wait for the public UI to settle after pressing Show. No repeated RPC.
        await frame.locator("#list .date").first.wait_for(state="visible",timeout=20000)
        await asyncio.sleep(2)
        for _ in range(12):
            if not await show.is_enabled():
                await asyncio.sleep(.5)
                continue
            if await field.input_value()!=employee_id:
                raise LayoutError("ID изменился")
            return context,frame
        raise LayoutError("Форма не завершила загрузку")
    except BaseException:
        await context.close()
        raise

async def book_once(frame, job, store):
    status,button=await inspect_shift(frame,job["day"],job["shift"])
    if status=="booked":
        await store.finish(job,"booked","На сайте уже указано «Ваша смена»")
        return
    if job["status"]=="verify":
        # The previous click may have committed; never click again when its
        # outcome was uncertain. This is a new, read-only view of the account.
        await store.finish(job,"unknown","Запись после попытки не подтверждена. Проверь вручную; повторный клик заблокирован.")
        return
    if status=="blocked":
        await store.finish(job,"blocked","На этот день уже имеется другая запись. Ничего не меняли.")
        return
    if status!="available":
        await store.finish(job,"pending","Мест на выбранную смену пока нет")
        return
    # Recheck the relevant employee / section and claim durable one-shot before
    # clicking. Do not retry the click after any external error.
    field=frame.locator("input#name")
    if await field.input_value()!=job["employee_id"]:
        raise LayoutError("ID изменился")
    status,button=await inspect_shift(frame,job["day"],job["shift"])
    if status!="available":
        await store.finish(job,"pending","Наличие места изменилось")
        return
    if not await store.arm(job):
        return
    try:
        await button.click(timeout=5000)
        # Exact confirmation is the specific card with 'Ваша смена' AND
        # 'Отменить'. Generic success toast or count changes alone do not count.
        for _ in range(30):
            await asyncio.sleep(.5)
            if await field.input_value()!=job["employee_id"]:
                break
            result,_=await inspect_shift(frame,job["day"],job["shift"])
            if result=="booked":
                await store.finish(job,"booked","Подтверждено на сайте: DC1 · GEEK · "+("День" if job["shift"]=="day" else "Ночь"))
                return
            # Explicit, visible rejection. A generic timeout, disabled button,
            # changed count or server/network error is NOT definitive.
            if result in ("available","absent"):
                for reason in ("Нет свободных мест","Мест нет","Свободных мест нет","Все места заняты"):
                    notice=frame.get_by_text(reason,exact=True)
                    if await notice.count()==1 and await notice.is_visible():
                        await store.finish(job,"pending","Ошибка: сайт сообщил, что мест уже нет. Повторим проверку через 10 минут.",explicit_rejection=True)
                        return
        await store.finish(job,"verify","Ошибка: ответ на запись не подтверждён. Перепроверим сайт без повторного клика.")
    except BaseException:
        await asyncio.shield(store.finish(job,"verify","Ошибка: ответ после попытки потерян. Перепроверим без повторного клика."))
        raise
