# region imports and a database
import sqlite3

import aiosqlite

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

db = sqlite3.connect("shop.db", autocommit=True)
db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
""")


async def fetch(sql, *args):
    async with aiosqlite.connect("shop.db", autocommit=True) as db:
        db.row_factory = sqlite3.Row
        rows = await db.execute_fetchall(sql, args)
    return [dict(row) for row in rows]


async def fetch_one(sql, *args):
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


# endregion

cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:")  # every key starts with the prefix


class Products:
    @cache(ttl=60)
    async def get(self, name: str) -> int:
        product = await fetch_one("SELECT price FROM products WHERE name = ?", name)
        return product["price"]


@cache(ttl=60)
async def get_user(user_id: int) -> dict:
    user = await fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return {"name": user["name"]}


@cache(ttl=60)
async def list_users(team_id: int, order: str = "name") -> list[str]:
    users = await fetch("SELECT * FROM users WHERE team = ?", team_id)
    return sorted(user[order] for user in users)
