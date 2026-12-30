"""Independent, durable AutoBook queue. Never opens or migrates user_data."""
import asyncio
import re
import sqlite3
import time
import uuid
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

WARSAW = ZoneInfo("Europe/Warsaw")
INTERVAL = 600
LEASE = 180
MAX_DATES = 20
MAX_QUEUE = 300

def today():
    return datetime.now(WARSAW).date()

def validate_employee(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{8}", raw):
        raise ValueError("Рабочий ID должен состоять из восьми цифр")
    return raw

def validate_requests(items, now=None):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_DATES:
        raise ValueError("Выбери от 1 до 20 дат")
    result = {}
    now = now or today()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Неверная дата или смена")
        day, shift = item.get("date"), item.get("shift")
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError("Неверный формат даты")
        try:
            d = date.fromisoformat(day)
        except ValueError:
            raise ValueError("Неверная дата") from None
        if not now <= d <= now + timedelta(days=90) or shift not in ("day", "night"):
            raise ValueError("Выбери дату в пределах 90 дней и день или ночь")
        if day in result and result[day] != shift:
            raise ValueError("Одна смена на одну дату")
        result[day] = shift
    return list(result.items())

class AutoBookStore:
    def __init__(self, path):
        p = Path(path)
        if not p.is_absolute() or p.name in ("data.db", ""):
            raise ValueError("AUTOBOOK_DB_PATH должен указывать на отдельный абсолютный путь")
        self.path = str(p)

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    async def call(self, operation):
        def run():
            with self.connect() as conn:
                return operation(conn)
        return await asyncio.to_thread(run)

    async def init(self):
        def run(conn):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS autobook_bindings (
                user_id INTEGER PRIMARY KEY, employee_id TEXT NOT NULL,
                approved INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS autobook_verified_employee
                ON autobook_bindings(employee_id) WHERE approved=1;
            CREATE TABLE IF NOT EXISTS autobook_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, employee_id TEXT NOT NULL,
                day TEXT NOT NULL, shift TEXT NOT NULL CHECK(shift IN ('day','night')),
                status TEXT NOT NULL, created_at INTEGER NOT NULL, next_check INTEGER NOT NULL,
                lease_until INTEGER NOT NULL DEFAULT 0, claim_token TEXT NOT NULL DEFAULT '', last_check INTEGER, detail TEXT NOT NULL DEFAULT '',
                notified INTEGER NOT NULL DEFAULT 0, UNIQUE(user_id,day)
            );
            CREATE INDEX IF NOT EXISTS autobook_due ON autobook_jobs(status,next_check);
            """)
        await self.call(run)

    async def get_binding(self, user_id):
        return await self.call(lambda c: self._row(c.execute(
            "SELECT employee_id,approved FROM autobook_bindings WHERE user_id=?", (user_id,)).fetchone()))

    @staticmethod
    def _row(row):
        return dict(row) if row else None

    async def request_binding(self, user_id, employee_id):
        employee_id = validate_employee(employee_id)
        def run(c):
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM autobook_bindings WHERE user_id=?", (user_id,)).fetchone()
            if row and row["approved"] and row["employee_id"] != employee_id:
                raise ValueError("ID уже подтверждён. Для замены обратись к администратору.")
            if row and row["employee_id"] == employee_id:
                return bool(row["approved"])
            c.execute("""INSERT INTO autobook_bindings(user_id,employee_id,approved,created_at)
                VALUES(?,?,0,?) ON CONFLICT(user_id) DO UPDATE SET employee_id=excluded.employee_id, approved=0, created_at=excluded.created_at""",
                (user_id,employee_id,int(time.time())))
            return False
        return await self.call(run)

    async def approve(self, user_id, employee_id):
        employee_id = validate_employee(employee_id)
        def run(c):
            c.execute("BEGIN IMMEDIATE")
            result = c.execute("UPDATE autobook_bindings SET approved=1 WHERE user_id=? AND employee_id=?",
                               (user_id,employee_id))
            if result.rowcount != 1:
                raise ValueError("Запрос привязки не найден")
        try:
            await self.call(run)
        except sqlite3.IntegrityError:
            raise ValueError("Этот ID уже привязан к другому аккаунту") from None

    async def list_jobs(self, user_id):
        def run(c):
            rows=c.execute("""SELECT id,day,shift,status,next_check,last_check,detail
                FROM autobook_jobs WHERE user_id=? ORDER BY day DESC LIMIT 100""",(user_id,)).fetchall()
            return [dict(r) for r in rows]
        return await self.call(run)

    async def enqueue(self, user_id, items):
        pairs=validate_requests(items)
        now=int(time.time())
        def run(c):
            c.execute("BEGIN IMMEDIATE")
            binding=c.execute("SELECT employee_id FROM autobook_bindings WHERE user_id=? AND approved=1",(user_id,)).fetchone()
            if not binding:
                raise ValueError("Сначала подтверди рабочий ID у администратора")
            active=c.execute("SELECT count(*) FROM autobook_jobs WHERE user_id=? AND status IN ('pending','checking','attempting','verify','verifying')",(user_id,)).fetchone()[0]
            total=c.execute("SELECT count(*) FROM autobook_jobs WHERE status IN ('pending','checking','attempting','verify','verifying')").fetchone()[0]
            added=0
            for day,shift in pairs:
                row=c.execute("SELECT status,shift FROM autobook_jobs WHERE user_id=? AND day=?",(user_id,day)).fetchone()
                if row and row["status"] not in ("cancelled","expired"):
                    if row["shift"]!=shift:
                        raise ValueError("На эту дату уже есть заявка или запись. Отмени поиск прежде чем поменять смену.")
                    continue
                if active+added>=MAX_DATES or total+added>=MAX_QUEUE:
                    raise ValueError("Лимит активных заявок достигнут")
                c.execute("""INSERT INTO autobook_jobs(user_id,employee_id,day,shift,status,created_at,next_check)
                    VALUES(?,?,?,?,'pending',?,?) ON CONFLICT(user_id,day) DO UPDATE SET
                    employee_id=excluded.employee_id,shift=excluded.shift,status='pending',
                    created_at=excluded.created_at,next_check=excluded.next_check,lease_until=0,last_check=NULL,detail='',notified=0""",
                    (user_id,binding["employee_id"],day,shift,now,now))
                added+=1
            return added
        return await self.call(run)

    async def cancel(self,user_id, job_id):
        def run(c):
            # Cancellation never cancels a real work shift. Once click is armed,
            # the user must inspect the organizer's site.
            n=c.execute("""UPDATE autobook_jobs SET status='cancelled',detail='Поиск остановлен',lease_until=0
                WHERE id=? AND user_id=? AND status IN ('pending','checking')""",(job_id,user_id)).rowcount
            return bool(n)
        return await self.call(run)

    async def recover(self):
        now=int(time.time())
        expired=today().isoformat()
        def run(c):
            c.execute("""UPDATE autobook_jobs SET status='verify',detail='Ошибка: сервер перезапустился во время записи. Проверяем без повторного клика.',lease_until=0,notified=0
                WHERE status='attempting' AND lease_until<?""",(now,))
            c.execute("UPDATE autobook_jobs SET status='pending',lease_until=0 WHERE status='checking' AND lease_until<?",(now,))
            c.execute("UPDATE autobook_jobs SET status='verify',lease_until=0 WHERE status='verifying' AND lease_until<?",(now,))
            c.execute("""UPDATE autobook_jobs SET status='expired',detail='Дата прошла',lease_until=0,notified=0
                WHERE status='pending' AND day<?""",(expired,))
            c.execute("UPDATE autobook_jobs SET status='unknown',detail='Дата прошла после непроверенной попытки. Проверь сайт.',notified=0 WHERE status='verify' AND day<?",(expired,))
        await self.call(run)

    async def defer_batch(self,jobs,detail):
        now=int(time.time())
        def run(c):
            for job in jobs:
                c.execute("UPDATE autobook_jobs SET next_check=?,notified=CASE WHEN detail=? THEN notified ELSE 0 END,detail=? WHERE id=? AND status IN ('pending','verify')",
                          (now+INTERVAL,detail,detail,job['id']))
        await self.call(run)

    async def due(self,limit=20):
        now=int(time.time())
        def run(c):
            # Select pending only, atomic claim happens per job before reading.
            return [dict(r) for r in c.execute("""SELECT j.* FROM autobook_jobs j
                JOIN autobook_bindings b ON b.user_id=j.user_id AND b.employee_id=j.employee_id AND b.approved=1
                WHERE j.status IN ('pending','verify') AND j.next_check<=? AND j.day>=?
                ORDER BY j.next_check,j.created_at,j.id LIMIT ?""",(now,today().isoformat(),limit)).fetchall()]
        return await self.call(run)

    async def claim(self,job):
        now=int(time.time())
        token=uuid.uuid4().hex
        def run(c):
            return bool(c.execute("""UPDATE autobook_jobs SET status=CASE WHEN status='verify' THEN 'verifying' ELSE 'checking' END,lease_until=?,last_check=?,claim_token=?
                WHERE id=? AND user_id=? AND status=? AND next_check<=? AND day>=?
                AND EXISTS (SELECT 1 FROM autobook_bindings b WHERE b.user_id=autobook_jobs.user_id AND b.employee_id=autobook_jobs.employee_id AND b.approved=1)""",
                (now+LEASE,now,token,job["id"],job["user_id"],job["status"],now,today().isoformat())).rowcount)
        claimed=await self.call(run)
        if claimed: job["claim_token"]=token
        return claimed

    async def arm(self,job):
        # Must durably set attempting BEFORE the external click. Any uncertain
        # response is terminal and never re-clicked automatically.
        now=int(time.time())
        def run(c):
            return bool(c.execute("""UPDATE autobook_jobs SET status='attempting',lease_until=?
                WHERE id=? AND claim_token=? AND status='checking' AND lease_until>=? AND day>=?
                AND EXISTS (SELECT 1 FROM autobook_bindings b WHERE b.user_id=autobook_jobs.user_id AND b.employee_id=autobook_jobs.employee_id AND b.approved=1)""",
                (now+LEASE,job["id"],job["claim_token"],now,today().isoformat())).rowcount)
        return await self.call(run)

    async def finish(self,job,status,detail,*,explicit_rejection=False):
        if status not in ("pending","booked","unknown","blocked","verify"):
            raise ValueError("Invalid status")
        now=int(time.time())
        def run(c):
            allowed = ("attempting","verifying") if status in ("unknown","verify") else ("attempting",) if (status=="pending" and explicit_rejection) else ("checking","attempting","verifying") if status=="booked" else ("checking",)
            placeholders=",".join("?" for _ in allowed)
            c.execute(f"""UPDATE autobook_jobs SET status=?,notified=CASE WHEN detail=? THEN notified ELSE 0 END,detail=?,next_check=?,lease_until=0
                WHERE id=? AND claim_token=? AND status IN ({placeholders})""",
                (status,detail,detail,now+INTERVAL,job["id"],job["claim_token"],*allowed))
        await self.call(run)

    async def notifications(self,limit=20):
        return await self.call(lambda c:[dict(r) for r in c.execute("""SELECT id,user_id,day,shift,status,detail FROM autobook_jobs
            WHERE (status IN ('booked','unknown','blocked','expired') OR (status IN ('pending','verify') AND detail LIKE 'Ошибка:%')) AND notified=0 ORDER BY id LIMIT ?""",(limit,)).fetchall()])

    async def notified(self,job_id):
        await self.call(lambda c:c.execute("UPDATE autobook_jobs SET notified=1 WHERE id=?",(job_id,)))
