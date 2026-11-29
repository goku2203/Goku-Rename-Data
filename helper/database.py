# Hybrid Async Database Engine: MongoDB (Motor) + Automatic SQLite Fallback + RAM Cache

import asyncio
import json
import logging
import sqlite3
import time
from typing import Any, Dict, List, Optional

from config import Config, DEFAULT_SETTINGS

try:
    from motor.motor_asyncio import AsyncIOMotorClient
    MOTOR_AVAILABLE = True
except ImportError:
    AsyncIOMotorClient = None
    MOTOR_AVAILABLE = False

logger = logging.getLogger("FileStoreBot.DB")


class Database:
    def __init__(self) -> None:
        self.use_mongo: bool = bool(Config.MONGO_URI and MOTOR_AVAILABLE)
        self.mongo_client = None
        self.mongo_db = None
        self.sqlite_conn: Optional[sqlite3.Connection] = None
        self._sqlite_lock = asyncio.Lock()
        self._settings_cache: Dict[str, Any] = dict(DEFAULT_SETTINGS)

    async def connect(self) -> None:
        if self.use_mongo:
            try:
                self.mongo_client = AsyncIOMotorClient(
                    Config.MONGO_URI, serverSelectionTimeoutMS=8000
                )
                await self.mongo_client.admin.command("ping")
                self.mongo_db = self.mongo_client[Config.DB_NAME]
                await self.mongo_db.users.create_index("user_id", unique=True)
                await self.mongo_db.links.create_index("code", unique=True)
                await self.mongo_db.join_requests.create_index(
                    [("chat_id", 1), ("user_id", 1)], unique=True
                )
                logger.info("Connected to MongoDB (%s)", Config.DB_NAME)
            except Exception as exc:
                logger.error("MongoDB failed (%s). Falling back to SQLite.", exc)
                self.use_mongo = False

        if not self.use_mongo:
            self.sqlite_conn = sqlite3.connect(
                Config.SQLITE_PATH, check_same_thread=False
            )
            self.sqlite_conn.row_factory = sqlite3.Row
            await self._init_sqlite_tables()
            logger.info("Connected to Local SQLite (%s)", Config.SQLITE_PATH)

        await self.load_settings()

    async def _init_sqlite_tables(self) -> None:
        def _create():
            cur = self.sqlite_conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    joined_at REAL NOT NULL,
                    verified_until REAL DEFAULT 0,
                    verify_token TEXT DEFAULT '',
                    pending_payload TEXT DEFAULT '',
                    pro_until REAL DEFAULT 0,
                    is_banned INTEGER DEFAULT 0
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS links (
                    code TEXT PRIMARY KEY,
                    link_type TEXT NOT NULL,
                    msg_ids TEXT NOT NULL,
                    created_by INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    downloads INTEGER DEFAULT 0
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS join_requests (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    ts REAL NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
            self.sqlite_conn.commit()

        async with self._sqlite_lock:
            await asyncio.to_thread(_create)

    async def load_settings(self) -> Dict[str, Any]:
        merged = dict(DEFAULT_SETTINGS)
        if self.use_mongo:
            doc = await self.mongo_db.settings.find_one({"_id": "global_config"})
            if doc:
                doc.pop("_id", None)
                merged.update(doc)
        else:
            def _fetch():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT key, value FROM settings")
                return {row["key"]: json.loads(row["value"]) for row in cur.fetchall()}

            async with self._sqlite_lock:
                stored = await asyncio.to_thread(_fetch)
            merged.update(stored)

        self._settings_cache = merged
        return merged

    def get_settings(self) -> Dict[str, Any]:
        return self._settings_cache

    async def update_setting(self, key: str, value: Any) -> None:
        self._settings_cache[key] = value
        if self.use_mongo:
            await self.mongo_db.settings.update_one(
                {"_id": "global_config"}, {"$set": {key: value}}, upsert=True
            )
        else:
            def _upsert():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (key, json.dumps(value)),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upsert)

    async def add_user(self, user_id: int) -> bool:
        now = time.time()
        if self.use_mongo:
            res = await self.mongo_db.users.update_one(
                {"user_id": user_id},
                {
                    "$setOnInsert": {
                        "user_id": user_id,
                        "joined_at": now,
                        "verified_until": 0.0,
                        "verify_token": "",
                        "pending_payload": "",
                        "pro_until": 0.0,
                        "is_banned": False,
                    }
                },
                upsert=True,
            )
            return res.upserted_id is not None
        else:
            def _insert():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "INSERT OR IGNORE INTO users (user_id, joined_at) VALUES (?, ?)",
                    (user_id, now),
                )
                self.sqlite_conn.commit()
                return cur.rowcount > 0

            async with self._sqlite_lock:
                return await asyncio.to_thread(_insert)

    async def get_user(self, user_id: int) -> Dict[str, Any]:
        if self.use_mongo:
            doc = await self.mongo_db.users.find_one({"user_id": user_id})
            return doc or {}
        else:
            def _fetch():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                row = cur.fetchone()
                return dict(row) if row else {}

            async with self._sqlite_lock:
                return await asyncio.to_thread(_fetch)

    async def set_verify_token(
        self, user_id: int, token: str, pending_payload: str
    ) -> None:
        await self.add_user(user_id)
        if self.use_mongo:
            await self.mongo_db.users.update_one(
                {"user_id": user_id},
                {"$set": {"verify_token": token, "pending_payload": pending_payload}},
            )
        else:
            def _upd():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE users SET verify_token = ?, pending_payload = ? WHERE user_id = ?",
                    (token, pending_payload, user_id),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upd)

    async def consume_verify_token(self, user_id: int) -> None:
        if self.use_mongo:
            await self.mongo_db.users.update_one(
                {"user_id": user_id},
                {"$set": {"verify_token": "", "pending_payload": ""}},
            )
        else:
            def _upd():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE users SET verify_token = '', pending_payload = '' WHERE user_id = ?",
                    (user_id,),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upd)

    async def mark_verified(self, user_id: int, expire_seconds: int) -> None:
        until = time.time() + expire_seconds
        if self.use_mongo:
            await self.mongo_db.users.update_one(
                {"user_id": user_id},
                {
                    "$set": {
                        "verified_until": until,
                        "verify_token": "",
                        "pending_payload": "",
                    }
                },
            )
        else:
            def _upd():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE users SET verified_until = ?, verify_token = '', pending_payload = '' WHERE user_id = ?",
                    (until, user_id),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upd)

    async def set_pro(self, user_id: int, duration_seconds: int) -> float:
        await self.add_user(user_id)
        until = time.time() + duration_seconds
        if self.use_mongo:
            await self.mongo_db.users.update_one(
                {"user_id": user_id}, {"$set": {"pro_until": until}}
            )
        else:
            def _upd():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE users SET pro_until = ? WHERE user_id = ?",
                    (until, user_id),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upd)
        return until

    async def remove_pro(self, user_id: int) -> None:
        if self.use_mongo:
            await self.mongo_db.users.update_one(
                {"user_id": user_id}, {"$set": {"pro_until": 0.0}}
            )
        else:
            def _upd():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE users SET pro_until = 0 WHERE user_id = ?", (user_id,)
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upd)

    async def get_pro_users(self) -> List[Dict[str, Any]]:
        now = time.time()
        if self.use_mongo:
            cursor = self.mongo_db.users.find({"pro_until": {"$gt": now}})
            return [doc async for doc in cursor]
        else:
            def _fetch():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT user_id, pro_until FROM users WHERE pro_until > ?", (now,))
                return [dict(r) for r in cur.fetchall()]

            async with self._sqlite_lock:
                return await asyncio.to_thread(_fetch)

    async def set_ban(self, user_id: int, banned: bool) -> None:
        await self.add_user(user_id)
        if self.use_mongo:
            await self.mongo_db.users.update_one(
                {"user_id": user_id}, {"$set": {"is_banned": banned}}
            )
        else:
            def _upd():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE users SET is_banned = ? WHERE user_id = ?",
                    (1 if banned else 0, user_id),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_upd)

    async def get_banned_users(self) -> List[int]:
        if self.use_mongo:
            cursor = self.mongo_db.users.find({"is_banned": True}, {"user_id": 1})
            return [doc["user_id"] async for doc in cursor]
        else:
            def _fetch():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT user_id FROM users WHERE is_banned = 1")
                return [r["user_id"] for r in cur.fetchall()]

            async with self._sqlite_lock:
                return await asyncio.to_thread(_fetch)

    async def get_all_user_ids(self) -> List[int]:
        if self.use_mongo:
            cursor = self.mongo_db.users.find({}, {"user_id": 1})
            return [doc["user_id"] async for doc in cursor]
        else:
            def _fetch():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT user_id FROM users")
                return [row["user_id"] for row in cur.fetchall()]

            async with self._sqlite_lock:
                return await asyncio.to_thread(_fetch)

    async def remove_user(self, user_id: int) -> None:
        if self.use_mongo:
            await self.mongo_db.users.delete_one({"user_id": user_id})
        else:
            def _del():
                cur = self.sqlite_conn.cursor()
                cur.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_del)

    async def add_join_request(self, chat_id: int, user_id: int) -> None:
        now = time.time()
        if self.use_mongo:
            await self.mongo_db.join_requests.update_one(
                {"chat_id": chat_id, "user_id": user_id},
                {"$set": {"ts": now}},
                upsert=True,
            )
        else:
            def _ins():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "INSERT OR REPLACE INTO join_requests (chat_id, user_id, ts) VALUES (?, ?, ?)",
                    (chat_id, user_id, now),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_ins)

    async def has_join_request(self, chat_id: int, user_id: int) -> bool:
        if self.use_mongo:
            doc = await self.mongo_db.join_requests.find_one(
                {"chat_id": chat_id, "user_id": user_id}
            )
            return doc is not None
        else:
            def _chk():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "SELECT 1 FROM join_requests WHERE chat_id = ? AND user_id = ?",
                    (chat_id, user_id),
                )
                return cur.fetchone() is not None

            async with self._sqlite_lock:
                return await asyncio.to_thread(_chk)

    async def save_link(
        self, code: str, link_type: str, msg_ids: List[int], created_by: int
    ) -> None:
        now = time.time()
        if self.use_mongo:
            await self.mongo_db.links.update_one(
                {"code": code},
                {
                    "$set": {
                        "code": code,
                        "link_type": link_type,
                        "msg_ids": msg_ids,
                        "created_by": created_by,
                        "created_at": now,
                    },
                    "$setOnInsert": {"downloads": 0},
                },
                upsert=True,
            )
        else:
            def _ins():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    """
                    INSERT OR REPLACE INTO links
                    (code, link_type, msg_ids, created_by, created_at, downloads)
                    VALUES (?, ?, ?, ?, ?, COALESCE((SELECT downloads FROM links WHERE code = ?), 0))
                    """,
                    (code, link_type, json.dumps(msg_ids), created_by, now, code),
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_ins)

    async def get_link(self, code: str) -> Optional[Dict[str, Any]]:
        if self.use_mongo:
            return await self.mongo_db.links.find_one({"code": code})
        else:
            def _fetch():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT * FROM links WHERE code = ?", (code,))
                row = cur.fetchone()
                if not row:
                    return None
                d = dict(row)
                d["msg_ids"] = json.loads(d["msg_ids"])
                return d

            async with self._sqlite_lock:
                return await asyncio.to_thread(_fetch)

    async def increment_download(self, code: str) -> None:
        if self.use_mongo:
            await self.mongo_db.links.update_one(
                {"code": code}, {"$inc": {"downloads": 1}}
            )
        else:
            def _inc():
                cur = self.sqlite_conn.cursor()
                cur.execute(
                    "UPDATE links SET downloads = downloads + 1 WHERE code = ?", (code,)
                )
                self.sqlite_conn.commit()

            async with self._sqlite_lock:
                await asyncio.to_thread(_inc)

    async def get_stats(self) -> Dict[str, int]:
        now = time.time()
        if self.use_mongo:
            users = await self.mongo_db.users.count_documents({})
            pro = await self.mongo_db.users.count_documents({"pro_until": {"$gt": now}})
            banned = await self.mongo_db.users.count_documents({"is_banned": True})
            links = await self.mongo_db.links.count_documents({})
            pipeline = [{"$group": {"_id": None, "total": {"$sum": "$downloads"}}}]
            agg = await self.mongo_db.links.aggregate(pipeline).to_list(length=1)
            downloads = agg[0]["total"] if agg else 0
            return {
                "users": users,
                "pro": pro,
                "banned": banned,
                "links": links,
                "downloads": downloads,
            }
        else:
            def _stats():
                cur = self.sqlite_conn.cursor()
                cur.execute("SELECT COUNT(*) FROM users")
                users = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM users WHERE pro_until > ?", (now,))
                pro = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
                banned = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*), COALESCE(SUM(downloads), 0) FROM links")
                row = cur.fetchone()
                return {
                    "users": users,
                    "pro": pro,
                    "banned": banned,
                    "links": row[0],
                    "downloads": row[1],
                }

            async with self._sqlite_lock:
                return await asyncio.to_thread(_stats)


db = Database()
