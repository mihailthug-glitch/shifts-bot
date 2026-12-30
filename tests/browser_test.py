"""Browser integration: all external endpoints mocked, no real account data."""
import copy
import functools
import http.server
import json
import os
import threading
from datetime import date
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1] / "webapp"
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=root))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/?api=https://api.example.test"
today = date.today().isoformat()
prefix = today[:7]
key = "shifts_v1_123"
old = {"name":"Legacy User", "rate":40, "days":{today:{"type":"day","hours":11,"rate":70,"bonus":10,"legacy":"keep"}}, "deductions":{prefix:100}, "selectedMonth":{"y":date.today().year,"m":date.today().month-1}, "budgetEntries":[{"id":1,"date":today,"type":"expense","amount":42,"category":"Еда"}], "budgetLimits":{prefix:1500}, "savingsGoal":{"title":"Ноутбук","target":6000,"saved":750,"currency":"PLN"}, "unknown":{"keep":True}}
telegram = """window.Telegram={WebApp:{initData:'synthetic',initDataUnsafe:{user:{id:123}},ready(){},expand(){},setHeaderColor(){},setBackgroundColor(){},enableClosingConfirmation(){},openLink(url){window.lastLink=url},HapticFeedback:{notificationOccurred(){},impactOccurred(){}}}}"""
cors = {"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"Authorization, Content-Type","Access-Control-Allow-Methods":"GET, PUT, OPTIONS"}
def setup(browser,initial,local=None,dirty=False,baseline=None,offline=False):
    ctx=browser.new_context(viewport={"width":360,"height":800},accept_downloads=True)
    data={"remote":copy.deepcopy(initial),"puts":[],"offline":offline,"ab_jobs":[],"ab_binding":{"employee_id":"00000001","approved":1}}
    def route(r):
        if r.request.method=="OPTIONS": r.fulfill(status=204,headers=cors);return
        if data["offline"]: r.abort();return
        if r.request.url.endswith("/api/autobook"):
            if r.request.method=="PUT":
                payload=r.request.post_data_json
                if payload["action"]=="start":
                    assert payload["consent"] is True
                    data["ab_jobs"]=[{"id":i+1,**job,"status":"pending","detail":"","next_check":0} for i,job in enumerate(payload["requests"])]
                elif payload["action"]=="cancel":
                    for job in data["ab_jobs"]:
                        if job["id"]==payload["id"]:job["status"]="cancelled"
            r.fulfill(json={"enabled":True,"binding":data["ab_binding"],"jobs":data["ab_jobs"]},headers=cors)
            return
        if r.request.method=="PUT":
            payload=r.request.post_data_json["data"];data["puts"].append(payload);data["remote"]=payload
            r.fulfill(json={"ok":True},headers=cors)
        else:r.fulfill(json={"data":data["remote"]},headers=cors)
    ctx.route("https://telegram.org/**",lambda r:r.fulfill(body=telegram,content_type="application/javascript"))
    ctx.route("https://api.example.test/**",route)
    ctx.route("https://open.er-api.com/**",lambda r:r.fulfill(json={"result":"success","rates":{"EUR":.23,"MDL":4.3}}))
    ctx.route("https://www.fatesight.com/**",lambda r:r.fulfill(json={"phase":"full_moon","moon":{"sign":"aries"}}))
    if local is not None:
        entries={key:json.dumps(local)}
        if dirty:entries[key+"_dirty"]="1"
        if baseline is not None:entries[key+"_sync_base_v2"]=json.dumps(baseline)
        ctx.add_init_script("for(const [k,v] of Object.entries("+json.dumps(entries)+"))localStorage.setItem(k,v)")
    page=ctx.new_page(); errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("dialog",lambda d:d.accept())
    page.goto(url);page.locator("#dataCenterBtn").wait_for();page.wait_for_function("!document.getElementById('dataCenterBtn').disabled")
    return ctx,page,data,errors
def click(p,id):p.locator("#"+id).click()
def wait_saved(p):p.wait_for_function("document.getElementById('syncLabel').textContent==='Сохранено в облаке'")
def stored(p):return json.loads(p.evaluate("localStorage.getItem("+json.dumps(key)+")"))
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"), args=["--no-sandbox"])
    ctx,p,d,errors=setup(browser,old)
    assert p.locator("#mainGreeting").inner_text()=="Привет, Legacy User"
    assert p.locator("#actualNet").inner_text()=="680 PLN"
    assert stored(p)["unknown"]==old["unknown"]
    assert d["puts"]==[]
    click(p,"quickToday")
    assert p.locator("#customHours").input_value()=="11"
    assert p.locator("#dayRateInput").input_value()=="70"
    assert p.locator("#editType").input_value()=="day"
    p.locator("#customHours").fill("12")
    click(p,"saveDayBtn");wait_saved(p)
    assert d["remote"]["days"][today]["legacy"]=="keep"
    assert d["remote"]["days"][today]["hours"]==12
    assert d["remote"]["savingsGoal"]==old["savingsGoal"]
    p.locator("#planStart").fill(today)
    p.locator("#planCount").select_option("14")
    click(p,"applyPlan");wait_saved(p)
    assert len(d["remote"]["days"])==14 and d["remote"]["days"][today]["rate"]==70
    p.locator('[data-screen="budget"]').click()
    assert p.locator("#goalTitle").input_value()=="Ноутбук"
    assert p.locator("#budgetHistory").inner_text().find("42")>=0
    p.locator("#budgetAmount").fill("12.5")
    click(p,"addBudgetEntry");wait_saved(p)
    assert len(d["remote"]["budgetEntries"])==2
    p.locator('[data-screen="analytics"]').click()
    assert p.locator("#analyticsIncome").is_visible()
    click(p,"dataCenterBtn")
    with p.expect_download() as file:click(p,"exportJson")
    exported=json.loads(Path(file.value.path()).read_text())
    assert exported["data"]["unknown"]==old["unknown"]
    with p.expect_download() as file:click(p,"exportCsv")
    assert "Дата" in Path(file.value.path()).read_text(encoding="utf-8-sig")
    click(p,"openExtras");assert "google.com" in p.evaluate("window.lastLink")
    click(p,"openUrlop");assert "google.com" in p.evaluate("window.lastLink")
    click(p,"openAutoBook");p.locator("#abForm").wait_for(state="visible")
    p.locator("#abDate").fill(today);click(p,"abAddDate")
    from datetime import timedelta
    tomorrow=(date.today()+timedelta(days=1)).isoformat()
    p.locator("#abDate").fill(tomorrow);p.locator("#abShift").select_option("night");click(p,"abAddDate")
    p.locator("#abConsent").check();click(p,"abStart")
    p.wait_for_function("document.getElementById('abJobs').textContent.includes('Ищем')")
    assert len(d["ab_jobs"])==2 and d["ab_jobs"][1]["shift"]=="night"
    p.locator("#abJobs button").first.click()
    p.wait_for_function("document.getElementById('abJobs').textContent.includes('Поиск отменён')")
    assert d["ab_jobs"][0]["status"]=="cancelled"
    click(p,"dataCenterBtn");click(p,"openLeague");assert p.locator("#leagueName").is_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    ctx.close()
    # Legacy dirty data on a different remote must never overwrite either version.
    local=copy.deepcopy(old);local["rate"]=55
    ctx,p,d,errors=setup(browser,old,local,True)
    assert "остановлена" in p.locator("#syncLabel").inner_text()
    assert d["puts"]==[] and stored(p)["rate"]==55
    click(p,"dataCenterBtn")
    with p.expect_download() as file:click(p,"exportConflict")
    versions=json.loads(Path(file.value.path()).read_text())
    assert versions["local"]["rate"]==55 and versions["server"]["rate"]==40
    assert not errors,errors;ctx.close()
    # Known baseline: concurrent disjoint changes merge with unknown data intact.
    local=copy.deepcopy(old);local["rate"]=55
    remote=copy.deepcopy(old);remote["budgetLimits"][prefix]=2000
    ctx,p,d,errors=setup(browser,remote,local,True,old)
    wait_saved(p);assert d["remote"]["rate"]==55 and d["remote"]["budgetLimits"][prefix]==2000
    assert d["remote"]["unknown"]==old["unknown"] and not errors,errors
    ctx.close()
    # Initial connection failure, then network return: no blind overwrite.
    ctx,p,d,errors=setup(browser,old,old,offline=True)
    p.locator("#rateInput").fill("88");click(p,"saveRateBtn");p.wait_for_timeout(800)
    assert d["puts"]==[] and stored(p)["rate"]==88
    d["offline"]=False
    click(p,"dataCenterBtn");click(p,"retrySync")
    p.wait_for_function("document.getElementById('syncLabel').textContent.includes('остановлена')")
    assert d["puts"]==[] and not errors,errors
    ctx.close()
    browser.close()
server.shutdown()
print("PASS: real Chromium, legacy history, calendar, planner, budget, analytics, exports, links, conflict, offline recovery")
