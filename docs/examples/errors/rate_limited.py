from pashe import RateLimiter
from pashe.backends import SQLiteBackend
from pashe.errors import RateLimitedError
from pashe.ratelimit import SlidingWindow

limiter = RateLimiter(SQLiteBackend("limits.db"))
limit = SlidingWindow.per_minute(1)
limiter.count(limit, "ip:203.0.113.7")

try:
    limiter.count(limit, "ip:203.0.113.7")
except RateLimitedError as error:
    assert "retry after" in str(error)
