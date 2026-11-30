# region imports and a database
import sqlite3

from pashe import Cache
from pashe.backends import MemoryBackend

db = sqlite3.connect("shop.db", autocommit=True, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, team INTEGER);
    INSERT OR REPLACE INTO users VALUES (1, 'Ada', 'ada@example.com', 7), (2, 'Bob', 'bob@example.com', 7);
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER);
    INSERT OR REPLACE INTO products VALUES (1, 'Kettle', 'kitchen', 40), (2, 'Teapot', 'kitchen', 25), (3, 'Lamp', 'home', 60);
""")


def fetch(sql, *args):
    rows = db.execute(sql, args)
    return [dict(row) for row in rows]


def fetch_one(sql, *args):
    rows = fetch(sql, *args)
    return rows[0] if rows else None


# endregion

cache = Cache(MemoryBackend(), prefix="shop:")  # every key starts with the prefix


@cache(ttl=60)
def get_user(user_id: int) -> dict:
    user = fetch_one("SELECT name FROM users WHERE id = ?", user_id)
    return {"name": user["name"]}


@cache(ttl=60)
def list_users(team_id: int, order: str = "name") -> list[str]:
    users = fetch("SELECT * FROM users WHERE team = ?", team_id)
    return sorted(user[order] for user in users)


class Products:
    @cache(ttl=60)
    def get(self, name: str) -> int:
        product = fetch_one("SELECT price FROM products WHERE name = ?", name)
        return product["price"]
