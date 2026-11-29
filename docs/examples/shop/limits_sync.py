# ruff: noqa: ARG001 - partner_id names the key of the limit, not the query
# --8<-- [start:imports]
from datetime import timedelta

from pashe.ratelimit import FixedWindow, SlidingWindow

from examples.shop.data_sync import db
from examples.shop.shop_sync import Product, limiter, locks

# --8<-- [end:imports]

# --8<-- [start:show]
LOGINS = FixedWindow(calls=5, per=900, ban_for=3_600)  # 5 failures in 15 minutes: an hour of ban


def failed_login(email: str) -> None:
    limiter.count(LOGINS, f"login:{email}", fail_open=False)  # raises RateLimitedError


@limiter.limited(SlidingWindow.per_minute(100), key="partner:{partner_id}")
def search_catalogue(partner_id: str, query: str) -> list[Product]:
    rows = db.execute("SELECT * FROM products WHERE name LIKE ?", (f"%{query}%",)).fetchall()
    return [Product(*row) for row in rows]


def nightly_export() -> None:
    lock = locks.try_lock("job:nightly-export", ttl=timedelta(minutes=10))
    if lock is None:
        return  # another process runs it
    with lock:
        ...  # export the orders of the day


# --8<-- [end:show]
def main() -> None:
    # --8<-- [start:calls]
    failed_login("ada@example.com")
    search_catalogue("acme", "coffee")
    nightly_export()
    # --8<-- [end:calls]
