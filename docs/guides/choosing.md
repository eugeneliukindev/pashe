# What to choose

Every part of a cache comes with a few options. Find your problem, and follow the link: each page
has a table that tells which option to take.

## Questions

| Your question | Where the answer is |
| --- | --- |
| cache a function, many items, or values of mine? | [What pashe offers](../concepts.md#what-pashe-offers) |
| delete or invalidate? | [Writing and dropping a result](caching/writing.md#choosing) |
| where do the entries live? | [Choosing a backend](setup/backends/index.md#choosing) |
| memory, near cache, fallback or memo? | [Memory](setup/backends/index.md#memory) |
| do I need a near cache, and which bus? | [Near cache](setup/near-cache.md#choosing) |
| what if Redis goes down? | [Fallback and breaker](setup/fallback.md#choosing) |
| which codec? | [Codecs](setup/codecs.md#choosing) |
| which compressor, if any? | [Compressors](setup/compressors.md#choosing) |
| may a result be old, and how old? | [Old results](options/index.md#old-results) |
| how do I spare the source? | [Source load](options/index.md#source-load) |
| which refresh is which? | [Stampede](options/stampede.md#choosing-a-refresh) |
| which lock? | [Locks](locks.md#choosing) |
| which rate limit? | [Rate limits](rate-limits.md#choosing) |
| logs, metrics or traces? | [How hooks work](observability/hooks.md#choosing) |

## Full setup

For a full setup that covers the common cases, see [Recommended setup](setup/recommended.md).

## Where each feature works

Each cell tells you which processes share a feature, as
[Core concepts](../concepts.md#where-each-feature-works) explains.

| Feature | Lives in | Over Redis or Valkey | Over SQLite | Over memory |
| --- | --- | --- | --- | --- |
| cached results | the backend | all machines | one machine | one process |
| tags and `invalidate_tags` | the backend | all machines | one machine | one process |
| `invalidate_all` and `delete_all` | the backend | all machines | one machine | one process |
| `Locks`: `lock`, `try_lock` and `@locked` | the backend | all machines | one machine | one process |
| `RateLimiter`: `count` and `@limited` | the backend | all machines | one machine | one process |
| `Stampede.lock_for` | the backend | all machines | one machine | one process, `share_loads` is cheaper |
| `Stampede.refresh_early` | the backend | all machines | one machine | one process |
| `Stampede.jitter` and `Negative` | the backend | all machines | one machine | one process |
| `Stampede.share_loads` | the cache | one process | one process | one process |
| `Load.max_at_once` and `Load.timeout` | the cache | one process | one process | one process |
| `pashe.memo()` | the block | one request | one request | one request |
| the copies of a near cache | the near cache, in each process | one process | one process | one process |
| a `Fallback` | its own backend | one process | one process | one process |

Next: [Testing](testing.md).
