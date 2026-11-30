# What to choose

Every part of a cache comes with a few options. Find your problem, and follow the link: each page
has a table that tells which option to take.

| Your question | Where the answer is |
| --- | --- |
| cache a function, many items, or values of mine? | [What pashe offers](../concepts.md#what-pashe-offers) |
| delete or invalidate? | [Writing and dropping a result](caching/writing.md#which-one-to-take) |
| where do the entries live? | [Choosing a backend](setup/backends/index.md#which-to-take) |
| memory, near cache, fallback or memo? | [Four things that keep data in memory](setup/backends/index.md#four-things-that-keep-data-in-memory) |
| do I need a near cache, and which bus? | [Near cache](setup/near-cache.md#whether-to-take-one-and-which-bus) |
| what if Redis goes down? | [A failing backend](setup/fallback.md#which-to-take) |
| which codec? | [Codecs](setup/codecs.md#which-to-take) |
| which compressor, if any? | [Compressors](setup/compressors.md#which-to-take) |
| may a result be old, and how old? | [A result that may be old](options/index.md#a-result-that-may-be-old) |
| how do I spare the source? | [A source that must not drown](options/index.md#a-source-that-must-not-drown) |
| which reload is which? | [Stampede](options/stampede.md#which-reload-is-which) |
| which lock? | [Locks](locks.md#which-to-take) |
| which rate limit? | [Rate limits](rate-limits.md#which-to-take) |
| logs, metrics or traces? | [How hooks work](observability/hooks.md#which-to-take) |

For a full setup that covers the common cases, see [Recommended setup](setup/recommended.md).

## Where each feature works

Each cell tells you which processes share a feature, as
[Core concepts](../concepts.md#where-each-feature-works) explains.

| Feature | Lives in | Over Redis or Valkey | Over SQLite | Over memory |
| --- | --- | --- | --- | --- |
| cached results | the backend | all machines | one machine | one process |
| tags and `invalidate_tags`, hard or soft | the backend | all machines | one machine | one process |
| `invalidate_all` and `delete_all` | the backend | all machines | one machine | one process |
| `Locks`: `lock`, `try_lock` and `@locked` | the backend | all machines | one machine | one process |
| `RateLimiter`: `count` and `@limited` | the backend | all machines | one machine | one process |
| `Stampede.lock_for` | the backend | all machines | one machine | one process, `share_loads` is cheaper |
| `Stampede.revalidate_early` | the backend | all machines | one machine | one process |
| `Stampede.jitter` and `Negative` | the backend | all machines | one machine | one process |
| `Stampede.share_loads` | the cache | one process | one process | one process |
| `Load.max_at_once` and `Load.timeout` | the cache | one process | one process | one process |
| `pashe.memo()` | the block | one request | one request | one request |
| the copies of a near cache | the near cache, in each process | one process | one process | one process |
| a `Fallback` | its own backend | one process | one process | one process |

## Recap

- Find your question above: the page it names has the table.
- Next: [Testing](testing.md).
