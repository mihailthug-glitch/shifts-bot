"""Real Chromium against local organizer-shaped fixture. No live reservations."""
import asyncio
import os
import tempfile
from datetime import timedelta
from pathlib import Path
from aiohttp import web
from playwright.async_api import async_playwright
from bot.autobook_site import open_employee, book_once, date_heading
from bot.autobook_store import AutoBookStore,today

async def main():
    first=today().isoformat()
    second=(today()+timedelta(days=1)).isoformat()
    third=(today()+timedelta(days=2)).isoformat()
    counts={"wrong":0,"target":0,"rejected":0}
    def card(day,content):
        return f'<div class="date"><h2>{date_heading(day).capitalize()}</h2>{content}</div>'
    def proc(name,content):
        return f'<div class="proc"><div>{name}</div><div class="grid">{content}</div></div>'
    def shift(kind,label,id,slots=10):
        return f'<div class="shift {kind}"><div>{label}</div><button class="take" id="{id}">Взять ({slots} мест)</button></div>'
    body=card(first,proc("HAI",shift("day","☀ День","wrong1"))+proc("GEEK",shift("day","☀ День","wrong2")))
    body+=card(second,proc("HAI",shift("day","☀ День","wrong3"))+proc("GEEK",shift("day","☀ День","target")+shift("night","☾ Ночь","wrong4")))
    body+=card(third,proc("HAI",shift("night","☾ Ночь","wrong5"))+proc("GEEK",shift("night","☾ Ночь","rejected")))
    inner='''<!doctype html><meta charset="utf-8"><input id="name"><button id="go">Показать</button><div id="list" hidden>'''+body+'''</div><div id="notice"></div>
<script>
document.getElementById('go').onclick=()=>document.getElementById('list').hidden=false;
document.querySelectorAll('button.take').forEach(b=>b.onclick=()=>{
if(b.id==='target'){fetch('/count/target');b.parentElement.innerHTML='<div>☀ День 3 / 50 ✓ Ваша смена</div><button>Отменить</button>';}
else if(b.id==='rejected'){fetch('/count/rejected');document.getElementById('notice').textContent='Нет свободных мест';}
else fetch('/count/wrong');
});
</script>'''
    async def root(r):return web.Response(text='<iframe id="sandboxFrame" src="/outer"></iframe>',content_type='text/html')
    async def outer(r):return web.Response(text='<iframe id="userHtmlFrame" src="/inner" width="800" height="600"></iframe>',content_type='text/html')
    async def page(r):return web.Response(text=inner,content_type='text/html')
    async def count(r):counts[r.match_info["kind"]]+=1;return web.Response(text="ok")
    app=web.Application()
    app.router.add_get("/",root);app.router.add_get("/outer",outer);app.router.add_get("/inner",page);app.router.add_get("/count/{kind}",count)
    runner=web.AppRunner(app);await runner.setup()
    site=web.TCPSite(runner,"127.0.0.1",0);await site.start()
    url=f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            store=AutoBookStore(str(Path(tmp)/"queue.sqlite3"));await store.init()
            await store.request_binding(1,"00000001");await store.approve(1,"00000001")
            await store.enqueue(1,[{"date":second,"shift":"day"},{"date":third,"shift":"night"}])
            async with async_playwright() as pw:
                options={"headless":True}
                if os.getenv("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=await pw.chromium.launch(**options)
                context,frame=await open_employee(browser,"00000001",url)
                try:
                    jobs=await store.due()
                    for job in jobs:
                        assert await store.claim(job)
                        await book_once(frame,job,store)
                    rows={j["day"]:j for j in await store.list_jobs(1)}
                    assert rows[second]["status"]=="booked",rows
                    assert rows[third]["status"]=="pending",rows
                    assert counts=={"wrong":0,"target":1,"rejected":1},counts
                    assert await store.due()==[]
                    assert await store.enqueue(1,[{"date":second,"shift":"day"}])==0
                finally:
                    await context.close();await browser.close()
    finally:
        await runner.cleanup()
    print("PASS AutoBook browser: date, GEEK, day/night, exact one click, explicit rejection retry, no HAI clicks")

if __name__=="__main__":asyncio.run(main())
