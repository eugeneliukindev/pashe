# Contributing

## Setup

```sh
just install
uv run prek install
```

The pre-commit hook runs the linters and type checkers on every commit: unasyncd, ruff, ordnung,
wemake-python-styleguide, mypy, basedpyright, pyrefly, import-linter, deptry, slotscheck, typos, rumdl,
tombi, actionlint and zizmor.

## Commands

| Command | What it does |
| --- | --- |
| `just fmt` | orders the members, regenerates the sync side, then formats the code |
| `just lint` | every linter, plus the check that every test fixture is used; each one is also a recipe of its own, such as `just ruff` |
| `just types` | mypy, basedpyright and pyrefly, also available separately with commands like `just basedpyright` |
| `just test` | every test, with Redis, a Redis Cluster, memcached, Postgres and NATS in Docker, then the docstring and docs examples; reports in `coverage/` |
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

[unasyncd](https://github.com/provinzkraut/unasyncd) generates the sync side from the async one: each module of
the async side, named with `_async`, has its twin beside it, named with `_sync`, such as `cache/cache_async.py` and
`cache/cache_sync.py`. Edit the async one and run `just fmt`. When you add a module of the async side, add it to
`[tool.unasyncd.files]` in `pyproject.toml`.

Seven modules do things that asyncio and threads each do their own way, so each side has its own
hand-written copy, `_async` and `_sync`:

- `side`: what a side is, such as which functions its decorators take;
- `cache/loads`: the shared loads and the load limit;
- `cache/background_tasks`: the tasks of a cache apart from the calls that start them;
- `backends/near/subscription`: the subscription of a near cache's bus;
- `locks/lock`: the lock of `with` blocks;
- `backends/redis/pubsub`: the streams of messages the Redis buses receive;
- `backends/memcached/connections`: the connections to memcached.

When you change one side, change the other too.

In a module of the async side:

- every import is absolute and names the object, such as
  `from pashe._internal.backends.keyspace_async import AsyncKeyspaceBackend`;
- an async name differs from its sync twin, the way the public `AsyncCache` and `Cache` do:
  `AsyncKeyspaceBackend` and `KeyspaceBackend`, `ashield` and `shield`, `AsyncSharedLoads`
  and `SharedLoads`. List it in `[tool.unasyncd.add_replacements]` in `pyproject.toml`, both bare
  and by its full name.

## Layout

| Path | What it is |
| --- | --- |
| `pashe/*.py` | the public modules, by topic, and the ASGI and WSGI middlewares |
| `pashe/contrib` | one module per extra |
| `pashe/_internal` | everything private; since the package is private, its modules need no underscore |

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

A wrapper, such as `CachedFunction`, has two things under it: the calls, which load, and the results by
hand, which do not.

```text
CachedFunction.__call__            the key and the tags, from the arguments
  FunctionCalls.get_or_load        memo -> shared load -> get -> [lock] -> load -> set -> report
    CallResults.get, set         what the cache has before a load, and what it stores after one
      Storage.get, set_loaded      the entry and the versions of its tags in one call; the fallback on an error
        Backend.get_many, set

CachedFunction.get, set, delete    the key and the tags, from the arguments
  ManualResults.get, set, delete   with no load
    Storage                        under the versions of the tags of now
      Backend
```

`FunctionCalls` and `ManualResults` do not know each other. `LocalWrites`, one of a cache, joins them: it knows the
last write of each key by hand and what a memo block remembers, so a load that started before a write of its
key stores nothing over it, whichever function or values of the cache wrote.
`Storage` knows no type of a result and no policy. `Policy` is pure: it takes the moment as `now`. `PayloadCodec`
turns a result into bytes and back, and `EntryCodec` reads the moment from the clock it is given; none of the three
reaches a backend, and `Storage` knows no time. import-linter holds the layers.

| File of `_internal` | What it alone knows |
| --- | --- |
| `keys/layout.py` | what the keys and tags of pashe itself start with |
| `keys/template.py` | the language of templates, the digests and the stable text of a value |
| `keys/templates.py` | how the arguments of a call fill the templates of a decorator |
| `keys/entry_key.py` | what a call is stored under: the key of its entry and its tags |
| `types/json.py`, `types/results.py` | which types JSON gives back, and the type of a result with its fingerprint |
| `cache/context.py` | `no_cache` and `memo`, and under what a memo stores an answer |
| `cache/answer.py` | what a call is answered with, and how the hooks hear of it |
| `cache/loads_base.py` | what a load does at a full limit, and how long it ran |
| `cache/policy.py` | what the options decide |
| `cache/entry.py` | what lies under a key, and its bytes |
| `cache/entry_codec.py` | how a result becomes an entry, and what an entry answers a call with now |
| `cache/payload_codec.py` | the codec, the compressor and the cipher of a cache or a function, and how a result becomes the payload of an entry and back, as one type |
| `side_async.py` | what a side is: the functions its decorators take |
| `cache/cache_async.py` | the options of a cache, checked, and the parts made of them |
| `cache/cached_async.py`, `cached_batch_async.py`, `values_async.py` | what a user calls |
| `cache/function_calls_async.py`, `batch_calls_async.py` | the order of what one call does, or one batch |
| `cache/manual_results_async.py` | what is done with results by hand |
| `cache/call_results_async.py` | what the cache has before a load, and what it stores after one |
| `cache/local_writes_async.py` | the writes by hand and the invalidations since a call started, and what a memo block remembers |
| `cache/storage_async.py` | where entries lie: the backend, under the versions of their tags, or the fallback |
| `cache/tag_versions_async.py` | how the version of a tag starts, lives and ends |
| `cache/fallback_storage_async.py` | how long the fallback stores an entry |
| `cache/background_refresh_async.py` | the loads apart from the call they answer, and who hears of their errors |
| `cache/loads_async.py` | shared loads and the limit of loads |
| `cache/background_tasks_async.py` | the tasks a cache runs apart from the calls that start them |
| `backends/near/backend_async.py` | how a read and a write go through the copies to the shared backend |
| `backends/near/copies_async.py` | the copies of one process, and which read is too old to be one |
| `backends/near/peers_async.py` | whether this process hears of every change, and how it tells of its own |
| `locks/leases_async.py` | how a lock is acquired, extended and released |
| `buses/bus_async.py`, `buses/messages.py`, `buses/invalidation.py` | the contract of a bus, what it carries, and how a near cache comes back to one it lost |
| `backoff.py` | how long to wait before trying again: the option `Backoff` and the waits it gives |
| `backends/sqlite.py`, `backends/counters.py` | the backend of SQLite, both sides by hand, and the integers `incr` stores in every backend |
| `web/headers.py`, `web/tags.py` | the headers of caching, and what a tag must be for a CDN |
| `cdn/` | the APIs of the CDNs a `Purger` sends to |

## Adding a backend, a bus or a codec

Each step names the file it touches; skip the ones a part of that kind doesn't have.

1. The code. A backend or a bus of both sides goes in `src/pashe/_internal/`, and its `_sync` twin is generated:
   add the file to `[tool.unasyncd.files]`, and its class names to `[tool.unasyncd.add_replacements]` of
   `pyproject.toml`. A codec, a compressor or a cipher is one class, in `src/pashe/contrib/<library>.py` when it needs
   a library, raising `MissingExtraError` without it.
2. The errors. Translate the errors of the library once, where it is called: an outage is `BackendError`, an answer
   that shows a bug of pashe goes up as it is.
3. The public name. Export it from its facade, such as `pashe.backends` or `pashe.contrib.<library>`, and add the
   library as an extra in `pyproject.toml`, with a floor no older than two years.
4. The layers. A new extra goes in the contract "Each extra stands alone" of import-linter, and its library in
   "The core needs no extra".
5. The tests. A backend joins `tests/harness/stores.py`, `stores_async.py` and `stores_sync.py`, so every scenario
   and `tests/contract` run over it; a server it needs goes in `tests/harness/catalog.py`. A bus gets the test that a
   write drops the copy of another near cache, after both are subscribed.
6. The docs. A page by its class name under its parent in `zensical.toml`, its reference in `docs/reference/`, and a
   row in the table "what to take" of the parent.

## Names

**A verb names an action, a class names its layer.** One action has one verb on every layer: what
`Values.set` does goes on as `ManualResults.set`, `Storage.set` and `Backend.set`. A difference is a word
after the verb, such as `set_loaded`, and not another verb.

| Verb | What it means on every layer | Not |
| --- | --- | --- |
| `get`, `get_many` | read what is stored | find, read, fetch, lookup |
| `set`, `set_many` | store | put, write, store, keep, save |
| `set_loaded`, `set_refreshed` | store what a load returned, under the versions of the tags before it | |
| `add` | store unless there is one | |
| `delete`, `delete_many` | remove by the key | drop, forget, remove |
| `clear` | remove everything in memory | |
| `touch` | make a value fresh again | |
| `invalidate` | declare old by a tag | |
| `set_if_equals` | store only over the value the caller read | swap, replace, compare_and_set |
| `load` | call the function of the user, and nothing else | |
| `refresh` | load and store, whatever is stored | reload, revalidate |
| `acquire`, `extend`, `release` | a lock | take |
| `encode`, `decode` | a result to what is stored, and back | |
| `to_bytes`, `from_bytes` | an object to its own bytes, and back | pack, unpack |
| `parse_*`, `validate_*` | return what was checked, or check alone | check |
| `publish`, `subscribe`, `receive` | the keys that changed, over a bus | listen, follow, hear |
| `drop` | remove the copy of one key from a near cache; `clear` removes every one | flush, evict |
| `open`, `close` | of a client, such as a cache or a backend: begin what it holds or runs in the background, and release it | start, connect, init, shutdown |
| `start`, `stop` | of a service inside, such as the task or the thread of a subscription | |
| `purge` | the copies of a CDN, as Cloudflare and Fastly name it | |

`while_revalidate` keeps the word of HTTP, `stale-while-revalidate`. memcached names its own commands.

To store is to put somewhere: a backend stores entries. To keep is to store for a time: `Stale` keeps a result past its
TTL, and a CDN keeps a response. Where no time is meant, the word is store.

A word of the core, as the glossary and the nouns above name it, means one thing in the whole package. A name inside
the glue, such as a backend, a bus or a protocol, lives in its module alone and may be another one's there, but not a
word of the core. Where a standard (RFC 9111, 9211, 5861) or caches at large have a word, such as entry, key, fresh,
stale, load, refresh or tag, take it; where none has, the name tells what is inside, as `KeyTemplates` does.

What stands where a part may be and does nothing is `NoOp` and the name of that part: `NoOpBreaker`, `NoOpCipher`. Not
Null, Dummy, Disabled or No. A parameter of such a part is None by default, and the object takes the `NoOp` one in its
place.

A method of the async side has the name of its sync twin, `close` too.

A word of the docs is a row of the [glossary](../glossary.md) first: a new one comes with its row, and an old one
keeps its one meaning there, such as "drop" for copies alone and "stale window" always in two words.

The nouns, besides those of the [glossary](../glossary.md):

| Noun | What it is |
| --- | --- |
| entry key | the key of an entry and its tags |
| payload | the bytes of the codec inside an entry |
| version | the number of a tag; an entry answers while the versions it was stored under are those of now |
| new entry, stored entry | an entry to store; what is stored under a key, with the versions of its tags |
| cached result | what the cache has for a call: an answer, a stale result, or nothing |
| stale result | a result past every window that answers on its own, for `Stale.if_error` and `Stale.if_slow` |
| miss | a call with no result: nothing answered a `get`, or the load failed |
| slot, lease | one key of a lock of `max_holders`; a slot acquired, with the token that extends and releases it |
| hard, soft | how an invalidation leaves a result: a miss, or stale from the moment of the invalidation |
| fence | the number of one hold of a lock, greater than that of every holder before; the storage refuses a lower one |

What is stored takes another word at each step from the function to the backend and back, and keeps it along its path:

| Word | What it is | Where |
| --- | --- | --- |
| result | what the function returned | `@cache` |
| value | what code of the user wrote | `cache.values` |
| item | one element of a batch | `@cache.batch` |
| payload | a result after the codec, the compressor and the cipher | `PayloadCodec` |
| entry | a payload with its header: fresh until when, what kind, under which versions | `Entry` |
| raw | the bytes of an entry, as the backend gave them | `Storage` |
| answer | what a call was answered with, and its status | `FunctionCalls` |
| event | what a hook hears of: a call, an error, a rate limit, a read or a clear of a near cache, a breaker | `CallEvent` of `Hook.on_call` |
| copy | an entry a near cache keeps in the memory of its process | `Copies` |

`data` is the word of the public contracts alone, such as `Codec.decode(data, ...)`: the core says one of the above.

Time takes four words, and the unit is a rule of its own:

| Word | Means | Such as |
| --- | --- | --- |
| `ttl` | how long what is stored lives or is held | `ttl`, `Fallback.ttl`, `NotFound.ttl`, `local_ttl`, `lock(ttl=)`, `Stampede.lock_ttl` |
| `timeout` | how long a caller waits, then raises or gives up | `Load.timeout`, `lock(timeout=)`, `Stale.refresh_timeout` |
| `..._for` | how long a state lasts | `IfError.stale_for`, `FixedWindow.ban_for`, `CircuitBreaker.open_for` |
| `..._after` | a moment after which something changes | `IfSlow.after`, `RateLimitedError.retry_after_seconds` |

The windows of `Stale` keep the names of RFC 5861 instead: `while_revalidate` and `if_error` are
`stale-while-revalidate` and `stale-if-error` of HTTP, and take a `Duration` as they do.

The duration of a group goes first and may go without its name, as `IfError(600, on=...)`, `IfSlow(300, after=1)`
and `NotFound(300, on=...)`; what qualifies it is named.

A public option takes a `Duration` and has no unit in its name, such as `per` or `first`; inside, a number of seconds
says so, as `lifetime_seconds` and `retry_after_seconds` do.

A key takes three forms: the template of a decorator, `key="user:{user_id}"`; the key of a call, with no prefix, as
`invalidate_tags` and `format` take it; and the key in the backend, with the prefix. What reaches the user, an error
or a hook, names the key as the backend stores it.

`tests/docs/test_words.py` reads every function of `src/pashe` but the glue and fails on a verb of the column "Not" above.

A class that only holds what its subclasses share starts with `Base`, as `BaseLock` and `_BaseMsgspecCodec`; a
contract, such as `Codec`, does not. The word is Postgres, not PostgreSQL or PG.

A public name has one or two words, as `get`, `set_many` or `Store`; a private helper is a verb and what it acts on,
as `_load_and_set` or `_stored_entry`, not a bare `_run` or `_get`. A class is `[Async][what it speaks][role]`: the
server, the format, the algorithm or the library, then `Backend`, `Bus`, `Codec`, `Compressor`, `Cipher`, `Hook` or
`Error`. Where one server has two drivers, each of its classes names its driver: `PsycopgBackend`, `AsyncpgBackend`.
The async twin is `Async` and the whole sync name: `AsyncBasePostgresBackend`. An error names its subject and its
problem, as `EntryTooLargeError` and `LoadLimitError`, and an acronym is in capitals: `HTTPRequest`, `JSONCodec`. One
technology has one word everywhere, constants and tests too: Postgres, OpenTelemetry, memcached.

A word the system of the glue has keeps its meaning there: `incr`, `ttl` as the seconds left, `expire`, `px`. A local
name or a private helper of the glue may take a common word in the sense of its system, such as `response` or
`message`; a class of the glue that repeats a word of the core is private or carries its system in its name.

What a user gives is checked where it comes in, in `_internal/checks.py`: a range or a relation of options, a form to
parse, such as a `Duration`, and a type that would fail late or quietly, such as a backend of the other side or a str
where a list of them goes. A type that fails at once on its first use is left to the annotations and the type
checkers, as httpx, redis-py and uvicorn leave it.

An option takes one of three forms:

| What is set | Form | Such as |
| --- | --- | --- |
| one value of the component | a parameter of its own | `local_ttl`, `bus`, `resubscribe`, `max_failures` |
| values that make sense only together, in a class with several such groups | a group | `Stale`, `Stampede`, `Load`, `IfError`, `IfSlow` |
| a group with one value for the common case | that value, or the group | `if_error=600` or `IfError(...)`, `refresh_early=10` or `XFetch(...)` |

Two values of one component are two parameters of it, not a class around them, as `bus` and `resubscribe` of
`NearCacheBackend`.

The default of a parameter stands in the signature as it is, such as `local_ttl: Duration = 5`, and not as a constant,
unless nobody reads the number, such as the seconds of a month.

Read the state of another object where you use it, as `if self._hooks.empty`: a copy of it in a field of
your own is a second name for one thing, which a reader has to look up.

## Order

A file says first the words it speaks, then what it does, then the details.

| In a file | Such as |
| --- | --- |
| the docstring, the imports with the `try` of an optional one, `if TYPE_CHECKING`, `__all__` | |
| constants, public and then private | `OWN`, `_ADD_TRIES` |
| type aliases, public and then private | `Duration`, `_Loaded` |
| public enums | `OnError` |
| public errors | `PurgeError` |
| public protocols, then abstract classes | `PurgeAPI`, `Codec` |
| public data: `TypedDict`, dataclasses | `Answer` |
| public classes, the main one first | `AsyncStorage` |
| public functions | `no_cache` |
| private enums, errors, protocols, data and classes, in the same order | `_Call` |
| private functions, as they are first used | `_fresh` |

Python may need another place: a constant made of what the file defines
comes after it, and what a class or a function needs to be defined comes before it.

| In a class |
| --- |
| the docstring or the comment, `__slots__` |
| `ClassVar`s, then the fields or the members |
| `__init__`, `__post_init__` |
| class methods that make one, such as `of` and `from_bytes` |
| properties |
| `__call__` |
| public methods: `get`, `set`, `add`, `touch`, `refresh`, `delete`, `clear`, `invalidate`, `acquire`, `extend`, `release`, `start`, `wait`, `stop`, `ping`, `close`; a variant comes after its verb, and a method with another verb stays after the one before it |
| `__enter__` and `__exit__`, `__iter__` and `__next__`, `__get__`; then `__str__` and `__repr__` |
| private properties, then private methods, as they are first used |

Data is a frozen dataclass with `slots=True` and `kw_only=True`, made and read by name. One made on every
read, such as `Entry`, is not frozen: a frozen one takes twice as long to make, and a hit shows it. A `NamedTuple` is
equal to any tuple of the same values, and unpacks in an order nothing checks.

A choice between kinds is an enum, such as `Place` or `EntryKind`, so a third kind is one more member. A bool
stays where the answer is yes or no, such as `fail_open`.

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

There's no `V`: "value" is what `cache.values` stores, as the [glossary](../glossary.md) says. A new
type parameter takes a letter from this table, or adds a row to it first.

## Tests

The tests drive the public API and check what a user sees, not how pashe does it. Each test is
Arrange, Act and Assert, with a blank line between the three.

A test is written once, async, in `name_async.py`, as a user writes code: `await cache.get(...)`. unasyncd writes its
sync twin `name_sync.py`, as it does for `src`; never edit a `_sync.py` of the tests either. A test that holds on one side
alone, such as one of tasks or of threads, stands in `name_asyncio.py` or `name_threads.py`. A test that drives no side,
such as one of a key or a codec, stands in `name.py`.

| Where | What | Runs over |
| --- | --- | --- |
| `tests/unit` | what the cache, its functions, values, locks, limits, codecs and web parts do, by component: `unit/cache`, `unit/locks`, `unit/limits`, `unit/codecs`, `unit/web`, `unit/hooks` | memory alone, in seconds: what a backend does is the contract's |
| `tests/contract` | the contract every backend and bus keeps, method by method, and a model that random runs of calls agree with | every store of `stores.py`, and a near cache |
| `tests/integration/backends` | what each backend does past the contract: Redis, Postgres, memcached, SQLite, a near cache, GLIDE, NATS | its servers |
| `tests/integration/scenarios` | the core scenarios of caches that stand for processes, and a network that fails through Toxiproxy | every store of `stores.py` |
| `tests/integration/frameworks` | Django, FastAPI, Litestar, SQLAlchemy, Sentry and the metrics, end to end | the libraries |
| `tests/stress` | many threads at once, as a Python without the GIL runs them | memory |
| `tests/docs` | every example of the docs runs, and the words of the core | as each example says |
| `tests/harness/helpers.py` | fakes of a clock, a backend and a function, the types of the fixtures of each side, a hook that records what a cache tells it | |
| `tests/harness/stores.py` | the names of the stores the tests run over, with the marks of their servers: a new store is one entry there, and one in `stores_async.py` and `stores_sync.py`, which make its backends | |
| `tests/harness/catalog.py` | the servers the tests run against, one row per container: a new server or version is one row | |
| `tests/harness/containers.py` | how a server starts in Docker, and how three make a cluster | |
| `tests/harness/servers.py` | the pytest plugin of the servers: the options that pick the servers of a run, and the fixtures that start them, when the first test of a process asks for one | |
| `tests/integration/test_servers.py` | holds each server to its row, so a test is skipped only over a server that lacks what it needs | |

The fixture `new_async_backend` makes backends of the store of the test, each as a process of its own, the keys of a
server under a prefix of the test, and closes them after it; `new_async_cache`, `new_async_locks` and
`new_async_limiter` make objects over it, and the contract takes one of its backends as `async_backend`. unasyncd makes
them `new_backend`, `new_cache`, `new_locks`, `new_limiter` and `backend` in the sync twin. The fixture `store` picks
the stores: every one, memory alone under `tests/unit`, and a near cache besides under `tests/contract`.

| Command | Runs | Docker |
| --- | --- | --- |
| `just test-unit` | `tests/unit`, marked `unit` by its folder | no |
| `just test-integration` | `tests/contract` and `tests/integration` | yes |
| `just test-changed` | the tests the changes since the last run touch, by pytest-testmon | as they need |
| `just test` | every test, with the coverage and the tests that ran each line in `coverage/html` | yes |
| `just nox <session>` | a run of CI | as the session needs |

The tests are the package `tests`, and they import their harness as `tests.harness`, which any
IDE finds from the project root.

A test that takes a fixture of a server, such as `redis_url`, or runs over a store with one, is marked `redis`,
`cluster`, `memcached`, `postgres` or `nats`. `pytest --redis valkey-9 -m redis` runs the tests of Redis over another
server of `catalog.py`; `--cluster`, `--memcached` and `--postgres` pick the others. Each of them is marked `server`
too: without Docker, run `pytest -m "not server"`.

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

A page of a concept is in `docs/concepts/`, of another library in `docs/integrations/`, in the navigation order of
`zensical.toml`. It builds on the pages before it, and it links the API reference where it first names an object.

### Pages

The site has eight tabs: the **Tutorial** takes a reader by the hand, from installing to a cache in production, the
**User guide** tells how to do each thing, **Production** how to run it, **Integrations** how to put pashe into a
framework, **Recipes** solve one problem with a program to copy, **Errors** tell what went wrong, the **API reference**
looks a name up, and **About** tells the rest. A parent of the menu is a page.

- The User guide goes by what a reader does, the API reference by name. A name, such as a parameter or a method, has a
  heading in the API reference alone, made of its docstring. A page of the User guide names it as a link, such as
  [`stale`][pashe.Cache(stale)], which the build checks, and lists the parameters of no object: the reference does.
- The User guide is in groups named by a noun, such as Caching functions, Freshness or Backends. A page of a group is
  a noun too, such as Keys, Stale results or Redis, not the name of a class, and its title is its line of the menu.
- A page leads from simple to hard: the problem it solves in a sentence, if it has one, what it is in a sentence that
  links the API reference, a note if any, `## Basic usage`, which is one line and the example, its setup folded,
  `## How it works`, then an h2 for each thing a reader does with it, named by that task, such as "Give a result its
  own TTL" or "Answer while the source is down", and `## Choosing ...` at the end. A part of a task is an h3, and the
  contents on the right list both.
- A heading is never a name alone, nor says only "see": what another page tells is a link in the text.
- Each thing is explained on one page, its own. Another page that needs it says it in a sentence and links it, and
  retells neither its example, nor its table, nor its diagram.
- A table is for a grid: rows a reader compares across three columns or more, such as the statuses of a call. Pairs,
  such as a question and its link or a name and its page, are a list; a single thought is a sentence.
- The first line says what the thing is. A pitfall stands in a box next to what it spoils.
- What the reader takes from pashe is the first line of the first example: docs/javascripts/fold.js keeps an import of
  pashe in sight above the folded region it stands in. What differs from the rest, an extra to install, a framework,
  one side alone, is a note under the first sentence; what holds for most, both sides and no extra, is said nowhere.
- An example stands on one page, Why pashe and the recipes aside, and the arguments go in the order of the code.
- Recipes and the tutorial are named by what a reader wants: an action begins with a verb.
- What happens step by step is a numbered list.
- What happens in time is a Mermaid `sequenceDiagram`, with `mirrorActors: false` in its config, so the participants
  stand once, at the top. A participant is who asks, the cache and the source, four at most: the cache is `cache@{
  "type": "collections" }`, a store `@{ "type": "database" }` and a bus `@{ "type": "queue" }`; each process of several
  stands in a `box`. A moment is a `Note`, only where something changes, such as `60 s, ttl=60 ends`; the time of a
  plain call starts its message. A span of time is a `rect`, gray, and its first `Note` names it, such as "stale window"
  or "lock held": the theme paints every band alike, so the words carry the meaning. Calls at the same time are a `par`.
  The calls and the values are those of the example, in its order. What an option changes stands in two diagrams,
  "without" and "with" the option, in two tabs, with no title inside. What the comments of an example already tell has
  no diagram. The build does not check a diagram: look at the page in `just docs-serve`.
- A mistake readers often make stands where they make it, as two admonitions: `failure` titled "Don't: ..." with the
  code and the error it raises, or what then happens, in its comments, then `success` titled "Do: ..." with the fix.
  Each shows a whole example of `docs/examples/mistakes/`, `name_wrong` and `name_right`, with its `.use`: the line of
  the wrong one that raises says `# raises`, on its decorator if it is one, and the test of the examples runs both.
- A diagram that joins several parts lives on the page of what joins them, and the pages of the parts link to it, as
  the codec, the compressor and the cipher link to the How it works of `Cache`.
- A guide has no recap and no link to the next page: the footer has it. A page of Learn ends with `## Recap`, three
  or four points of what the reader can do now. A recipe ends with the guides that explain it.
- An error is a heading by its text, so a search finds it, with code that raises it and what works.

### Voice

The docs talk to the reader, as FastAPI's do: "you", short sentences, and what the reader gets before how it works.

1. One thought, one sentence.
2. Before an example, a line that says where it goes: "Let's make it survive an outage."
3. After an example a reader runs, a `!!! check` block: what they should see.
4. A pitfall stands in `!!! warning`, a hint in `!!! tip`, and what only the curious need in a folded `??? info`.
5. "The hook's error" and "backend errors", not "the error of the hook" and "errors of backends".
6. Use, choose and need, not take: "Choosing a backend", "Do you need one?".
7. A heading says what the reader wants or meets, never only what the code is called, unless it is the name of the
   object of the page.

### Examples

A docs example is a file in `docs/examples/<topic>/`, one of a pair for the Sync and Async tabs.
A page shows the whole file with `--8<-- "topic/name_sync.py"`, so the reader sees where every name
comes from, and highlights with `hl_lines` every step to the object of pashe, its imports and where it is made, and
the lines it talks about:

```python hl_lines="3-5 7 15"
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

`just examples` runs each file: it is
imported, and its `main()` is called. The examples vary their backends, so a reader sees each: one over
a server reads its address from the environment, `REDIS_URL`, or `MEMCACHED_HOST` and
`MEMCACHED_PORT`, and the test gives it the Redis and the memcached of the tests in Docker.
A missing file fails the build.

An example is for a reader first: short, plain and whole, so one block is copied and runs. It's formatted and
`just examples` imports it, and no linter and no type checker reads it. It asks a real source, such as the
database in `shop.db`. What isn't its point, the imports and the database, stands between `# region title` and
`# endregion`, and the page folds it.

At its end stand the calls, in `topic/name_sync.use`, which the page shows in the same block: each with what it
returns in an `assert`, its status, and what happened, such as `# HIT: from the cache`; a call that fails says
`# raises NotFoundError`. `# process 2` and `# 70 seconds later` tell where and when. `tests/docs/examples` runs the calls
in the module of the example, and checks each `raises`, up to the first `# process 2`, `# ... later` or
`# ... at once`: the rest it cannot reach in one process, so read it again when you change the example. An example
speaks of another process only over a backend that processes share.

## CI

Every push to `main`, every pull request and a weekly run take the jobs in `.github/workflows/test.yml` at
once:

- the linters, the type checkers, the dependency check and the examples of the docstrings, once each;
- the tests and the examples of the docs, once per Python, with Redis, memcached, Postgres and NATS in Docker;
- the lowest dependency versions on the oldest Python, and the newest on the newest, which only informs: a new
  release of one dependency may break another, which no change here can fix;
- the tests that need no server, on macOS and Windows.

A pull request stops there. `main` and the weekly run add every other server, the Pythons without the GIL, and, weekly
alone, the tests of races many times each. The job "All checks passed" gathers them all. That's the job a branch
protection rule asks for.

## Releasing

pashe reaches PyPI only through a GitHub release, run by `.github/workflows/release.yml`:

1. Set the version and commit it: `uv version 1.2.3`.
2. Publish a release on GitHub with the tag `v1.2.3`.

The workflow refuses a tag that differs from the version. Then it runs every CI check, builds
the sdist and the wheel, and checks them the way PyPI reads them. It imports the wheel in an
environment of its own, and publishes both by trusted publishing, so no token is stored. PyPI
trusts this repository's `release.yml` workflow in the `pypi` environment.
