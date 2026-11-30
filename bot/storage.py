"""Хранилище данных пользователей: одна JSON-запись на Telegram id.

Postgres (DATABASE_URL, на Railway) или SQLite-файл для локального запуска.
"""
import asyncio
import json
import logging
import sqlite3
from typing import Optional

logger = logging.getLogger(__name__)


class PostgresStorage:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.pool = None

    async def init(self) -> None:
        import asyncpg  # импорт здесь, чтобы локально без Postgres не требовался

        self.pool = await asyncpg.create_pool(self.dsn, min_size=1, max_size=5)
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_data (
                    user_id BIGINT PRIMARY KEY,
                    data TEXT NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS motivation_subscribers (
                    chat_id BIGINT PRIMARY KEY,
                    enabled BOOLEAN NOT NULL DEFAULT TRUE,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )

    async def get(self, user_id: int) -> Optional[dict]:
        async with self.pool.acquire() as conn:
            raw = await conn.fetchval("SELECT data FROM user_data WHERE user_id = $1", user_id)
        return json.loads(raw) if raw else None

    async def put(self, user_id: int, data: dict) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO user_data (user_id, data, updated_at)
                VALUES ($1, $2, now())
                ON CONFLICT (user_id) DO UPDATE SET data = EXCLUDED.data, updated_at = now()
                """,
                user_id,
                json.dumps(data, ensure_ascii=False),
            )

    async def set_motivation_subscription(self, chat_id: int, enabled: bool) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO motivation_subscribers (chat_id, enabled, updated_at)
                VALUES ($1, $2, now())
                ON CONFLICT (chat_id) DO UPDATE
                SET enabled = EXCLUDED.enabled, updated_at = now()
                """,
                chat_id,
                enabled,
            )

    async def get_motivation_subscribers(self) -> list[int]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT chat_id FROM motivation_subscribers WHERE enabled = TRUE"
            )
        return [int(row["chat_id"]) for row in rows]


    async def get_all_user_data(self) -> list[dict]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT data FROM user_data")
        result = []
        for row in rows:
            try:
                value = json.loads(row["data"])
                if isinstance(value, dict):
                    result.append(value)
            except (TypeError, ValueError):
                logger.warning("Пропущена повреждённая запись user_data")
        return result

    async def close(self) -> None:
        if self.pool:
            await self.pool.close()


class SqliteStorage:
    def __init__(self, path: str) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    async def init(self) -> None:
        def _init() -> None:
            with self._connect() as conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS user_data ("
                    "user_id INTEGER PRIMARY KEY, data TEXT NOT NULL, "
                    "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS motivation_subscribers ("
                    "chat_id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1, "
                    "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )

        await asyncio.to_thread(_init)

    async def get(self, user_id: int) -> Optional[dict]:
        def _get() -> Optional[str]:
            with self._connect() as conn:
                row = conn.execute("SELECT data FROM user_data WHERE user_id = ?", (user_id,)).fetchone()
            return row[0] if row else None

        raw = await asyncio.to_thread(_get)
        return json.loads(raw) if raw else None

    async def put(self, user_id: int, data: dict) -> None:
        payload = json.dumps(data, ensure_ascii=False)

        def _put() -> None:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO user_data (user_id, data, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP) "
                    "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, updated_at = CURRENT_TIMESTAMP",
                    (user_id, payload),
                )

        await asyncio.to_thread(_put)

    async def set_motivation_subscription(self, chat_id: int, enabled: bool) -> None:
        def _set() -> None:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO motivation_subscribers (chat_id, enabled, updated_at) "
                    "VALUES (?, ?, CURRENT_TIMESTAMP) "
                    "ON CONFLICT(chat_id) DO UPDATE SET "
                    "enabled = excluded.enabled, updated_at = CURRENT_TIMESTAMP",
                    (chat_id, 1 if enabled else 0),
                )

        await asyncio.to_thread(_set)

    async def get_motivation_subscribers(self) -> list[int]:
        def _get() -> list[int]:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT chat_id FROM motivation_subscribers WHERE enabled = 1"
                ).fetchall()
            return [int(row[0]) for row in rows]

        return await asyncio.to_thread(_get)


    async def get_all_user_data(self) -> list[dict]:
        def _get() -> list[dict]:
            with self._connect() as conn:
                rows = conn.execute("SELECT data FROM user_data").fetchall()
            result = []
            for row in rows:
                try:
                    value = json.loads(row[0])
                    if isinstance(value, dict):
                        result.append(value)
                except (TypeError, ValueError):
                    logger.warning("Пропущена повреждённая запись user_data")
            return result

        return await asyncio.to_thread(_get)

    async def close(self) -> None:
        pass


def make_storage(database_url: str, sqlite_path: str = "data.db"):
    if database_url:
        if "${{" in database_url or not database_url.startswith(("postgres://", "postgresql://")):
            logger.error(
                "DATABASE_URL задан, но выглядит неверно (начало: %r). "
                "Нужна строка вида postgresql://... — скопируй её из Postgres → Variables.",
                database_url[:12],
            )
        host = database_url.split("@")[-1].split("/")[0] if "@" in database_url else "?"
        logger.info("Использую Postgres: %s", host)
        return PostgresStorage(database_url)
    logger.warning(
        "DATABASE_URL не задан — использую локальный SQLite (%s). "
        "На Railway такие данные пропадут при деплое, подключи Postgres.",
        sqlite_path,
    )
    return SqliteStorage(sqlite_path)
