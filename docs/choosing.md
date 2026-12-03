# Choosing

Every part of a cache comes with a few options. Find your problem, and follow the link: each page
has a table that tells which option to take.

## Find your question

| Your question | Where the answer is |
| --- | --- |
| cache a function, many items, or values of mine? | [Functions and values](concepts.md#functions-and-values) |
| delete or invalidate? | [Writing and invalidating a result](concepts/cache/cached.md#choosing-a-method) |
| where do the entries live? | [Choosing a backend](concepts/backends/index.md#choosing-a-backend) |
| memory, near cache, fallback or memo? | [Four kinds of memory](concepts/backends/index.md#four-kinds-of-memory) |
| do I need a near cache, and which bus? | [NearCacheBackend](concepts/backends/near-cache-backend/index.md#do-you-need-one), [Invalidation](concepts/backends/near-cache-backend/invalidation/index.md#choosing-a-bus) |
| what if Redis goes down? | [Fallback and breaker](concepts/cache/fallback.md#choosing-one) |
| which codec? | [Codecs](concepts/cache/codecs/index.md#choosing-a-codec) |
| which compressor, if any? | [Compressors](concepts/cache/compressors/index.md#choosing-a-compressor) |
| do I need to encrypt? | [Ciphers](concepts/cache/ciphers/index.md#what-it-hides) |
| may a result be old, and how old? | [Allow old results](concepts/cache/options/index.md#allow-old-results) |
| how do I spare the source? | [Protect the source](concepts/cache/options/index.md#protect-the-source) |
| which refresh is which? | [Stampede](concepts/cache/options/index.md#choosing-a-refresh) |
| which lock? | [Locks](concepts/locks.md#choosing-a-lock) |
| which rate limit? | [RateLimiter](concepts/rate-limiter/index.md#choosing-a-limit) |
| logs, metrics or traces? | [How hooks work](concepts/hooks/index.md#choosing-a-hook) |

## A whole setup

For a full setup that covers the common cases, see [Recommended setup](concepts/recommended.md).

## Where each feature works

Each cell tells you which processes share a feature, as
[How it works](concepts.md#who-shares-what) explains.

| Feature | Lives in | Over Redis, Valkey or Postgres | Over SQLite | Over memory |
| --- | --- | --- | --- | --- |
| cached results | the backend | all machines | one machine | one process |
| tags and `invalidate_tags` | the backend | all machines | one machine | one process |
| `invalidate_all` and `delete_all` | the backend | all machines | one machine | one process |
| `Locks`: `lock`, `try_lock` and `@locked` | the backend | all machines | one machine | one process |
| `RateLimiter`: `count` and `@limited` | the backend | all machines | one machine | one process |
| `Stampede.lock_ttl` | the backend | all machines | one machine | one process, `share_loads` is cheaper |
| `Stampede.refresh_early` | the backend | all machines | one machine | one process |
| `Stampede.jitter` and `NotFound` | the backend | all machines | one machine | one process |
| `Stampede.share_loads` | the cache | one process | one process | one process |
| `Load.max_at_once` and `Load.timeout` | the cache | one process | one process | one process |
| `pashe.memo()` | the block | one request | one request | one request |
| the copies of a near cache | the near cache, in each process | one process | one process | one process |
| a `Fallback` | its own backend | one process | one process | one process |
