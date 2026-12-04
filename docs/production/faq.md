# FAQ

Short answers, each with the page that has the long one.

## How is it different from `functools.lru_cache`?

`lru_cache` keeps results in the memory of one process, forever or until it's full. pashe shares them between processes
through a backend, gives them a TTL and tags, and keeps your service up when the source or the backend fails. See
[pashe and other libraries](../deep-dive/comparison.md).

## Do I need Redis?

No. A [`MemoryBackend`](../concepts/backends/memory-backend.md) works in one process, and a
[`SQLiteBackend`](../concepts/backends/sqlite-backend.md) shares entries between the processes of one machine with no
server. Postgres and memcached work too: see [Choosing a backend](../concepts/backends/index.md#choosing-a-backend).

## Is a `None` cached?

Yes: a call that returned `None` gets `None` from the cache too. `get` returns `None` for a miss as well, so
[`values.get`](../concepts/cache/values.md#read-and-write-values) takes a `default` that tells the two apart. To keep "not found" as an
error instead, see [`NotFound`](../concepts/cache/options/not-found.md).

## Can I cache a method?

Yes: see [Caching methods](../concepts/cache/cached.md#caching-methods).

!!! warning "Every instance shares the results"

    `self` and `cls` are left out of the default key. When the result depends on the instance, name it in the key, such
    as `key="user:{self.id}"`.

## Do `Cache` and `AsyncCache` share entries?

Yes, over the same backend and `prefix`, for functions with the same `key` template: both sides store the same format.
A sync worker and an async web app read what the other stored. Without a template, the key starts with the module and
the name of the function, so two functions of two modules share nothing.

## How do I invalidate everything?

[`invalidate_all`](../concepts/cache/tags.md#invalidate-everything) makes every result a miss at once, with no scan.
[`delete_all`](../concepts/cache/tags.md#free-the-space) frees the space too, by a scan.

## Can each result have its own TTL?

Yes: give `ttl` a function of the result, such as `ttl=lambda token: token.expires_in - 60`. See
[TTL from the result](../concepts/cache/options/index.md#take-the-ttl-from-the-result).

## How do I give every function the same options?

Give them to the cache: `Cache(backend, ttl=300, stale=Stale(while_revalidate=60))`. A function that gives its own
wins. See [`Cache`](../concepts/cache/options/index.md#set-how-long-a-result-lives).

## Is it safe with threads?

Yes. A `Cache` shares one load of a key between the threads that call it, and every backend of the sync side takes
calls from many threads.

## Can I store objects of my own classes?

Yes, with a codec that rebuilds them: msgspec for dataclasses, classes of attrs and `msgspec.Struct`s, pydantic for its
models, or [`PickleCodec`](../concepts/cache/codecs/pickle.md) for anything pickle holds. Each type and codec is in the
[conversion table](../concepts/cache/codecs/types.md#conversion-table). An object of SQLAlchemy or Django is better
returned as plain data: see [ORM objects](../concepts/cache/codecs/types.md#orm-objects).
