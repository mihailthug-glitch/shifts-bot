import asyncio
import hashlib
import hmac
import json
import sqlite3
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

from aiohttp.test_utils import TestClient,TestServer
from bot.api import create_app
from bot.autobook_store import AutoBookStore,today,validate_requests
from bot.storage import SqliteStorage

class QueueTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=AutoBookStore(str(Path(self.tmp.name)/"auto.sqlite3"))
        await self.store.init()
        self.day=(today()+timedelta(days=1)).isoformat()
        self.data=[{"date":self.day,"shift":"day"}]
        await self.store.request_binding(1,"00000001")
        await self.store.approve(1,"00000001")
    async def asyncTearDown(self):
        self.tmp.cleanup()
    async def job(self):
        await self.store.enqueue(1,self.data)
        return (await self.store.due())[0]
    async def status(self):
        return (await self.store.list_jobs(1))[0]["status"]
    async def test_unverified_cannot_book_and_unique_binding(self):
        await self.store.request_binding(2,"00000001")
        with self.assertRaises(ValueError):await self.store.enqueue(2,self.data)
        with self.assertRaises(ValueError):await self.store.approve(2,"00000001")
        with self.assertRaises(ValueError):await self.store.request_binding(1,"00000002")
    async def test_multiple_dates_dedup_and_no_rebook(self):
        d2=(today()+timedelta(days=2)).isoformat()
        self.assertEqual(await self.store.enqueue(1,self.data+[{"date":d2,"shift":"night"}]),2)
        self.assertEqual(await self.store.enqueue(1,self.data),0)
        first=(await self.store.due())[0]
        self.assertTrue(await self.store.claim(first))
        self.assertTrue(await self.store.arm(first))
        await self.store.finish(first,"booked","Подтверждено")
        self.assertEqual(await self.store.enqueue(1,self.data),0)
        self.assertEqual(len(await self.store.due()),1)
        self.assertFalse(await self.store.cancel(1,first["id"]))
        self.assertEqual(len(await self.store.notifications()),1)
        await self.store.notified(first["id"])
        self.assertEqual(await self.store.notifications(),[])
    async def test_atomic_claim_cancel_and_arm(self):
        j=await self.job();copy=dict(j)
        results=await asyncio.gather(self.store.claim(j),self.store.claim(copy))
        self.assertEqual(sum(results),1)
        winner=j if results[0] else copy
        self.assertFalse(await self.store.cancel(2,j["id"]))
        self.assertTrue(await self.store.cancel(1,j["id"]))
        self.assertFalse(await self.store.arm(winner))
        self.assertEqual(await self.status(),"cancelled")
    async def test_confirmed_error_retries_10min(self):
        j=await self.job();await self.store.claim(j);await self.store.arm(j)
        await self.store.finish(j,"pending","Ошибка: мест нет",explicit_rejection=True)
        self.assertEqual(await self.status(),"pending")
        self.assertEqual(await self.store.due(),[])
        self.assertEqual(len(await self.store.notifications()),1)
        self.assertGreaterEqual((await self.store.list_jobs(1))[0]["next_check"],int(time.time())+598)
    async def test_ambiguous_never_rearms_and_survives_restart(self):
        j=await self.job();await self.store.claim(j);await self.store.arm(j)
        await self.store.finish(j,"verify","Ошибка: проверим без клика")
        await self.store.call(lambda c:c.execute("UPDATE autobook_jobs SET next_check=0"))
        again=(await self.store.due())[0]
        self.assertEqual(again["status"],"verify")
        self.assertTrue(await self.store.claim(again))
        self.assertFalse(await self.store.arm(again))
        await self.store.finish(again,"unknown","Проверь вручную")
        self.assertEqual(await self.store.due(),[])
    async def test_restart_attempting(self):
        j=await self.job();await self.store.claim(j);await self.store.arm(j)
        await self.store.call(lambda c:c.execute("UPDATE autobook_jobs SET lease_until=0"))
        second=AutoBookStore(self.store.path);await second.init();await second.recover()
        self.assertEqual(await self.status(),"verify")
        self.assertFalse(await self.store.arm(j))
    async def test_stale_claim_cannot_click(self):
        j=await self.job();await self.store.claim(j)
        await self.store.call(lambda c:c.execute("UPDATE autobook_jobs SET lease_until=0"))
        await self.store.recover();new=(await self.store.due())[0]
        await self.store.claim(new)
        self.assertFalse(await self.store.arm(j))
        self.assertTrue(await self.store.arm(new))
    async def test_user_data_untouched(self):
        legacy=SqliteStorage(str(Path(self.tmp.name)/"data.db"));await legacy.init()
        old={"days":{"2026-01-01":{"hours":10}},"budgetEntries":[{"amount":30}],"unknown":1}
        await legacy.put(1,old)
        await self.job()
        self.assertEqual(await legacy.get(1),old)
    async def test_validation(self):
        with self.assertRaises(ValueError):validate_requests([{"date":self.day,"shift":"HAI"}])
        with self.assertRaises(ValueError):validate_requests(self.data+[{"date":self.day,"shift":"night"}])
        with self.assertRaises(ValueError):validate_requests([{"date":"2026-02-31","shift":"day"}])
    async def test_api_auth_and_queue_isolation(self):
        token="test-token"
        def headers(uid):
            pairs={"auth_date":str(int(time.time())),"user":json.dumps({"id":uid})}
            secret=hmac.new(b"WebAppData",token.encode(),hashlib.sha256).digest()
            pairs["hash"]=hmac.new(secret,"\n".join(f"{k}={v}" for k,v in sorted(pairs.items())).encode(),hashlib.sha256).hexdigest()
            return {"Authorization":"tma "+urlencode(pairs)}
        legacy=SqliteStorage(str(Path(self.tmp.name)/"data.db"));await legacy.init()
        async with TestClient(TestServer(create_app(token,legacy,self.store))) as client:
            response=await client.get("/api/autobook");self.assertEqual(response.status,401)
            response=await client.put("/api/autobook",headers=headers(1),json={"action":"start","requests":self.data})
            self.assertEqual(response.status,400)
            response=await client.put("/api/autobook",headers=headers(1),json={"action":"start","consent":True,"requests":self.data})
            self.assertEqual(response.status,200);self.assertEqual(len((await response.json())["jobs"]),1)
            response=await client.get("/api/autobook",headers=headers(2));self.assertEqual((await response.json())["jobs"],[])
            response=await client.put("/api/autobook",headers=headers(2),json={"action":"cancel","id":1});self.assertEqual(response.status,400)
            old={"days":{"keep":True}}
            await client.put("/api/data",headers=headers(1),json={"data":old})
            self.assertEqual(await legacy.get(1),old)

if __name__=="__main__":unittest.main()
