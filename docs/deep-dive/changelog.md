# Changelog

pashe follows [semantic versioning](https://semver.org). Until 1.0 a minor release may change the API.

## 0.1.0 - 2026-12-04

The first release: caching for Python services, sync and async, over Redis, Postgres, memcached, SQLite or memory.

- One API for sync and async code: `Cache` for `def`, `AsyncCache` for `async def`.
- No stampedes: concurrent calls for one key share one load.
- Stale results while the source is slow or failing, and a fallback that answers while the server is down.
- Tags to invalidate groups of results at once, hard or soft.
- A near cache in the memory of each process, kept in sync over Redis pub/sub, Postgres or NATS.
- Distributed locks with fencing tokens, and rate limits: fixed window, sliding window, token bucket.
- Python 3.12 to 3.15, with and without the GIL, on Linux, macOS and Windows.
