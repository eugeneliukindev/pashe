# Contributing

## Setup

```sh
just install
uv run prek install
```

The pre-commit hook runs the linters and type checkers on every commit: unasyncd, ruff,
wemake-python-styleguide, mypy, pyright, import-linter, deptry, slotscheck, typos,
codespell and tombi.

## Commands

| Command | What it does |
| --- | --- |
| `just fmt` | regenerates the sync side, then formats the code |
| `just lint` | every linter, plus the check that every test fixture is used; each one is also a recipe of its own, such as `just ruff` |
| `just types` | mypy and pyright; each one is also a recipe of its own, such as `just mypy` |
| `just test` | every test, with Redis, a Redis Cluster and memcached in Docker, then the docstring and docs examples; reports in `coverage/` |
| `just doctest` | the docstring examples |
| `just examples` | the docs examples |
| `just check` | every check that takes no Docker: `lint`, `types` and `deps` |
| `just all` | everything: the checks, the docs and their links, the examples, and every session of `nox` |
| `just nox [session]` | the sessions of `noxfile.py`, as the jobs of CI do, or one of them |
| `just test-flaky` | the race and timing tests, 100 times each over xdist; run it after you change them |
| `just bench` | the benchmarks in `benchmarks/`: the codecs, the compressors and a cache call over each backend, with Redis in Docker |
| `just docs-links` | every link of the docs and the docstrings |
| `just api-changes` | what breaks the public API since the last release |
| `just docs-serve` | the documentation with live reload |

Every check starts from `just`. The hooks in `prek.toml` and the CI jobs call its recipes, so a
check runs the same way everywhere. `just --list` shows them all.

`just test` writes `coverage/html/index.html`, with every line and branch the tests missed. It
also writes `coverage.xml` and `junit.xml`.

## The two sides

[unasyncd](https://github.com/provinzkraut/unasyncd) generates the sync side from the async
one. Edit `src/pashe/_internal/async_` and run `just fmt`. When you add a module to `async_`, add
it to `[tool.unasyncd.files]` in `pyproject.toml`.

Six modules do things that asyncio and threads each do their own way, so each side has its own
hand-written copy:

- `side.py`: what a side is, such as which functions its decorators take;
- `cache/loads.py`: the shared loads, the load limit and the background tasks;
- `backends/near/follower.py`: the follower of a near cache's bus;
- `locks/lock.py`: the lock of `with` blocks;
- `backends/redis/listeners.py`: the streams of changes the Redis buses hear;
- `backends/memcached/connections.py`: the connections to memcached.

When you change one side, change the other too.

In `async_`:

- every import is absolute and names the object, such as
  `from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend`;
- an async name differs from its sync twin, the way the public `AsyncCache` and `Cache` do:
  `AsyncPrefixedBackend` and `PrefixedBackend`, `ashield` and `shield`, `AsyncSharedLoads`
  and `SharedLoads`. List it in `[tool.unasyncd.add_replacements]` in `pyproject.toml`, both bare
  and by its full name.

## Layout

| Path | What it is |
| --- | --- |
| `pashe/*.py` | the public modules, by topic, and the ASGI and WSGI middlewares |
| `pashe/contrib` | one module per extra |
| `pashe/_internal` | everything private; since the package is private, its modules need no underscore |

A module opens with what it's for, its main class or function. The helpers it needs come after.

A call takes what it works on by position, before `/`, such as `Cache(backend)` or
`locks.lock("job")`. It takes its options by name, after `*`, such as `GzipCompressor(level=9)`.

The methods of a contract, such as `Backend.get` or `Codec.encode`, take everything by position.
That's how pashe calls them, so an implementation can name its parameters as it likes.

A public call checks what it takes once, where it comes in, with the `validate_*` and `parse_*`
of `_internal/checks.py`; pashe trusts what it passes to itself. A module takes no name of another
that starts with `_`: `just ruff` checks it.

Docstrings and examples cover what pashe users can reach: the public modules, the names in their
`__all__` and the methods of those classes. Inside `_internal`, a reason the code can't show goes
into a comment.

## How the engine works

A call of a cached function goes through four files, each with one thing to know:

```text
CachedFunction.__call__      the key and the tags, from the arguments
  FunctionCache.get_or_load  the moment -> memo -> shared load -> find -> [lock] -> load -> keep -> report
    Entries.find             Storage.read -> Entry -> ResultFormat -> Policy -> Found
      Storage.read           one get_many: the entry and the counters of its tags; the fallback on an outage
        Backend.get_many
```

`FunctionCache` sees no entry, no generation of a tag and no fallback. `Entries` knows nothing of locks,
of `memo` and of shared loads. `Storage` knows no type of a result and no policy. `Policy` and
`ResultFormat` know nothing of each other, of the clock, of hooks or of a backend. import-linter holds
the layers.

Each layer has verbs of its own:

| Layer | Reads | Writes after a load | Writes by hand | Works with |
| --- | --- | --- | --- | --- |
| public: `CachedFunction`, `CachedBatchFunction`, `Values` | `get` | | `set` | the values of a user |
| `Entries` | `find` | `keep` | `put` | results |
| `Storage` | `read` | `write` | `put` | entries with the generations of their tags |
| `Backend` | `get` | `set` | `set` | bytes under a key |

The clock is read by whoever starts an operation, and once more after a load or a wait for a lock. The
moment goes down as `now`, so one call is answered and reported by one moment.

| File of `_internal` | What it alone knows |
| --- | --- |
| `layout.py` | what the keys and tags of pashe itself start with |
| `keys/template.py` | the language of templates, the digests and the stable text of a value |
| `keys/function.py` | how the arguments of a call fill the templates of a decorator |
| `cache/context.py` | `no_cache` and `memo`, and how a memo finds an answer |
| `cache/answer.py` | what a call is answered with, and how the hooks hear of it |
| `cache/loads.py` | what a load does at a full limit, and how long it ran |
| `cache/policy.py` | what the options decide |
| `cache/entry.py` | what lies under a key, and its bytes |
| `cache/result_format.py` | how a result becomes the payload of an entry |
| `cache/generations.py` | what the number of a tag says of an entry |
| `async_/side.py` | what a side is: the functions its decorators take |
| `async_/cache/cache.py` | the options of a cache, checked, and the parts made of them |
| `async_/cache/cached.py`, `cached_batch.py`, `values.py` | what a user calls |
| `async_/cache/function_cache.py`, `batch_cache.py` | the order of what one call does, or one batch |
| `async_/cache/entries.py` | how a stored entry answers a call, and which results are stored |
| `async_/cache/storage.py` | where entries lie: the backend, under the generations of their tags, or the fallback |
| `async_/cache/tag_counters.py` | how a counter of a tag starts, lives and ends |
| `async_/cache/fallback_store.py` | how long the fallback keeps an entry |
| `async_/cache/revalidation.py` | the loads apart from the call they answer, and who hears of their errors |
| `async_/cache/loads.py` | shared loads, the limit of loads and the background tasks |
| `async_/locks/leases.py` | how a lock is taken, extended and given back |

The engine has words the [glossary](../glossary.md) does not need, one for each thing:

| Word | What it is |
| --- | --- |
| payload | the bytes of the codec inside an entry |
| generation | the number of a tag; an entry answers while the numbers it was stored under are those of now |
| place | where an entry was read, the backend or the fallback, and so where a result after it goes |
| lookup | an entry with its place and the generations of its tags, as `Storage` reads it |
| found | what `Entries` makes of a lookup: an answer, an expired result, or nothing |
| expired | a result past every window that answers on its own, kept for `Stale.if_error` and `Stale.if_slow` |
| missed | a call with no result: nothing answered a `get`, or the load failed |
| slot | one of the keys a lock of `max_holders` is made of |
| lease | a slot taken, with the token that extends and gives it back |

## Type parameters

One letter means one thing everywhere, so you can read a signature without looking up what its
letters stand for. Pick the letter for what the type means, not for where it appears:

| Letter | What it is | Such as |
| --- | --- | --- |
| `**P` | the parameters of the decorated function | `CachedFunction[**P, R]` |
| `R` | what the function returns, a result; in a batch, the result of one item | `CachedFunction[**P, R]`, `CachedBatchFunction[K, R]` |
| `K` | an item of a batch, a key of the dict it returns; always `K: Hashable` | `CachedBatchFunction[K, R]` |
| `B` | a backend, bound by `Backend` or `AsyncBackend` | `Fallback[B]` |
| `S`, `**Q` | only in `__get__`: the instance a method binds to, and the parameters left after it, as `P` is the class's | `__get__[S, **Q]` |
| `T` | any type the code passes along and knows nothing of | `Codec.decode[T]` |

There's no `V`: "value" is what `cache.values` keeps, as the [glossary](../glossary.md) says. A new
type parameter takes a letter from this table, or adds a row to it first.

## Tests

The tests drive the public API and check what a user sees, not how pashe does it. Each test is
Arrange, Act and Assert, with a blank line between the three.

| Where | What |
| --- | --- |
| `tests/test_cached.py`, `tests/test_cache_api.py` | most tests: the caches of both sides over every store of `stores.py`, through the fixture `new_process_cache`; a test of a failing or a closed backend, or of decoration alone, over memory |
| `tests/backends` | the contract every backend keeps, over every store of `stores.py` and both sides |
| `tests/test_processes.py` | the core scenarios of caches that stand for processes, over every store of `stores.py` |
| `tests/examples` | every example of the docs runs |
| `tests/contrib`, `test_asgi.py`, `test_wsgi.py` | the web integrations, end to end |
| `tests/harness/helpers.py` | `Side`, the classes of each side, which the fixture `side` gives a test; fakes of a clock, a backend and a function, and calls of either side |
| `tests/harness/stores.py` | the stores the tests run over, memory, SQLite, Redis and the cluster: a new store is one entry there |
| `tests/harness/catalog.py` | the servers the tests run against, one row per container: a new server or version is one row |
| `tests/harness/containers.py` | how a server starts in Docker, and how three make a cluster |
| `tests/harness/servers.py` | the pytest plugin of the servers: the options that pick the servers of a run, and the fixtures that start them, when the first test of a process asks for one |
| `tests/test_servers.py` | holds each server to its row, so a test is skipped only over a server that lacks what it needs |

The tests are the package `tests`, and they import their harness as `tests.harness`, which any
IDE finds from the project root.

A test that takes the `redis_url`, `redis_cluster` or `memcached_address` fixture, or runs over a
store with a server, is marked `redis`, `cluster` or `memcached`. `pytest --redis valkey-9 -m redis`
runs the tests of Redis over another server of `catalog.py`; `--cluster` and `--memcached` pick the
others. Without Docker, run `pytest -m "not redis and not cluster and not memcached"`.

The sessions of `noxfile.py`, in their order:

| Session | What it runs |
| --- | --- |
| `tests` | the tests on each Python, with `uv.lock` and the coverage |
| `dependencies` | `lowest`: the floors of `pyproject.toml` over the oldest servers; `highest`: the newest versions, past `uv.lock` |
| `servers` | the tests that take a server, over each one of `catalog.py` that the others leave out |
| `free_threaded` | the tests on each Python without the GIL |

`just nox "servers(valkey-9)"` runs one, such as a job of CI that failed.

## Documentation

```sh
just docs-serve
```

A guide is a page in `docs/guides/`, in the navigation order of `zensical.toml`. It builds on
the pages before it, and it links the API reference where it first names an object.

A docs example is a file in `docs/examples/<topic>/`, one of a pair for the Sync and Async tabs.
A page shows the whole file with `--8<-- "topic/name_sync.py"`, so the reader sees where every name
comes from, and highlights the lines it talks about with `hl_lines`:

```python hl_lines="15"
from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Stale

cache = Cache(MemoryBackend())


@dataclass
class Prices:
    eur: float


@cache(ttl=60, stale=Stale(while_revalidate=30))
def get_prices() -> Prices:
    return Prices(eur=0.92)  # your call to the source


def main() -> None:
    get_prices()
```

The examples are code. ruff, mypy and pyright check them, and `just examples` runs each file: it is
imported, and its `main()` is called. The examples vary their backends, so a reader sees each: one over
a server reads its address from the environment, `REDIS_URL`, or `MEMCACHED_HOST` and
`MEMCACHED_PORT`, and the test gives it the Redis and the memcached of the tests in Docker.
A missing file fails the build.

## CI

Every push to `main` and every pull request runs the jobs in `.github/workflows/test.yml` at
once:

- the linters, the type checkers, the dependency check and the examples, once each;
- the tests, once per Python and server;
- the lowest and the newest dependency versions, on every Python.

The job "All checks passed" gathers them all. That's the job a branch protection rule asks for.

## Releasing

pashe reaches PyPI only through a GitHub release, run by `.github/workflows/release.yml`:

1. Set the version and commit it: `uv version 1.2.3`.
2. Publish a release on GitHub with the tag `v1.2.3`.

The workflow refuses a tag that differs from the version. Then it runs every CI check, builds
the sdist and the wheel, and checks them the way PyPI reads them. It imports the wheel in an
environment of its own, and publishes both by trusted publishing, so no token is stored. PyPI
trusts this repository's `release.yml` workflow in the `pypi` environment.
