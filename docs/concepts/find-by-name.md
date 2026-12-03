# Find by name

A name from your code, and the part of the guide that tells what it does. Each name links its entry in the API
reference; an error is on [Errors](../errors/handling.md).

## Caching functions

| Name | In the guide | What it does |
| --- | --- | --- |
| [`@cache`][pashe.Cache.__call__] | [Functions](cache/cached.md) | Cache the results of a function, as `@cache(ttl=60)`. |
| [`@cache(cipher=)`][pashe.Cache.__call__(cipher)] | [Options -> Encrypt the results of one function](cache/options/index.md#encrypt-the-results-of-one-function) | Encrypts its results, in place of the cache's. |
| [`@cache(codec=)`][pashe.Cache.__call__(codec)] | [Options -> Store a function in its own format](cache/options/index.md#store-a-function-in-its-own-format) | The format of its results, in place of the cache's. |
| [`@cache(compressor=)`][pashe.Cache.__call__(compressor)] | [Options -> Shrink the results of one function](cache/options/index.md#shrink-the-results-of-one-function) | Shrinks its results, in place of the cache's. |
| [`@cache(key=)`][pashe.Cache.__call__(key)] | [Functions -> Name the entry](cache/cached.md#name-the-entry) | A str.format template over the arguments by name, such as `"user:{user_id}"`. |
| [`@cache(stale=)`][pashe.Cache.__call__(stale)] | [Functions -> How it works](cache/cached.md#how-it-works) | How long after the TTL a stale result still answers, and in which cases. |
| [`@cache(tags=)`][pashe.Cache.__call__(tags)] | [Functions -> Tag the result](cache/cached.md#tag-the-result) | Templates like key. |
| [`@cache(ttl=)`][pashe.Cache.__call__(ttl)] | [Options -> Set how long a result lives](cache/options/index.md#set-how-long-a-result-lives) | How long a result is fresh. |
| [`@cache.batch`][pashe.Cache.batch] | [Batches](cache/batch.md) | Cache the results of a batch function `f(items. |
| [`@cache.batch(key=)`][pashe.Cache.batch(key)] | [Batches -> Name the entry of an item](cache/batch.md#name-the-entry-of-an-item) | A str.format template over the item, such as `"user:{}"`. |
| [`@cache.batch(stale=)`][pashe.Cache.batch(stale)] | [Batches -> Answer with stale items](cache/batch.md#answer-with-stale-items) | As in `@cache(...)`, per item. |
| [`@cache.batch(stampede=)`][pashe.Cache.batch(stampede)] | [Batches -> Load each item once](cache/batch.md#load-each-item-once) | As in `@cache(...)`, per item. |
| [`@cache.batch(tags=)`][pashe.Cache.batch(tags)] | [Batches -> Tag the items](cache/batch.md#tag-the-items) | Templates over the item like key, such as `["user:{}"]`. |
| [`Cache`][pashe.Cache] | [The cache](cache/index.md) | Caches the results of functions in a backend. |
| [`Cache(backend=)`][pashe.Cache(backend)] | [The cache -> Make a cache](cache/index.md#make-a-cache) | Where entries live. |
| [`Cache(cipher=)`][pashe.Cache(cipher)] | [Options -> Encrypt the results of one function](cache/options/index.md#encrypt-the-results-of-one-function) | Encrypts stored values, each for its key, after they are compressed. |
| [`Cache(clock=)`][pashe.Cache(clock)] | [The cache -> Fake the time in tests](cache/index.md#fake-the-time-in-tests) | Wall-clock seconds, for tests. |
| [`Cache(fallback=)`][pashe.Cache(fallback)] | [The cache -> When the backend fails](cache/index.md#when-the-backend-fails) | Where cached functions store their results while the backend fails, and for how long. |
| [`Cache(hmac_key=)`][pashe.Cache(hmac_key)] | [The cache -> Hide personal data in keys and tags](cache/index.md#hide-personal-data-in-keys-and-tags) | The secret of `{name:hmac}` in the templates of keys and tags. |
| [`Cache(hooks=)`][pashe.Cache(hooks)] | [The cache -> Log what the cache does](cache/index.md#log-what-the-cache-does) | What the cache tells about itself, for metrics and logs. |
| [`Cache(prefix=)`][pashe.Cache(prefix)] | [The cache -> Share one Redis between services](cache/index.md#share-one-redis-between-services) | Put in front of every key, the cache's own included, so services can share a backend. |
| [`Cache(stale=)`][pashe.Cache(stale)] | [The cache -> Make a cache](cache/index.md#make-a-cache) | The Stale of every cached function and values that give none. |
| [`Cache(ttl=)`][pashe.Cache(ttl)] | [Options -> Give every function one TTL](cache/options/index.md#give-every-function-one-ttl) | The ttl of every cached function and values that give none. |
| [`cache.format()`][pashe.Cache.format] | [Keys -> Find the key of a call](cache/key.md#find-the-key-of-a-call) | Return template filled as the cache fills its keys and tags, with the same digests. |
| [`cache.open()`][pashe.Cache.open] | [The cache -> Open it where the application starts](cache/index.md#open-it-where-the-application-starts) | Open the backend and the fallback, such as the client of GLIDE or the subscription of a near cache. |
| [`cache.ping()`][pashe.Cache.ping] | [The cache -> Check that the backend answers](cache/index.md#check-that-the-backend-answers) | Check that the backend is reachable. |
| [`cache.values()`][pashe.Cache.values] | [Values](cache/values.md) | Keep values found by keys of yours, as `users = cache.values("users", User, ttl=60)`. |
| [`cache.values(name=)`][pashe.Cache.values(name)] | [Values -> Name the values](cache/values.md#name-the-values) | What the key of each value starts with in the backend, as `name:key`, and what the hooks name the values by. |
| [`cache.values(tags=)`][pashe.Cache.values(tags)] | [Values -> Tag the values](cache/values.md#tag-the-values) | Templates over `{key}` alone, such as `["users", "user:{key}"]`. |
| [`cache.values(ttl=)`][pashe.Cache.values(ttl)] | [Values -> Set how long a value lives](cache/values.md#set-how-long-a-value-lives) | How long a value is fresh, as in `@cache(...)`. |
| [`cache.values(value_type=)`][pashe.Cache.values(value_type)] | [Values -> How it works](cache/values.md#how-it-works) | What a value decodes as, such as `User` or `dict[str, int]`. |
| [`CachedBatchFunction`][pashe.CachedBatchFunction] | [Batches -> Read and write items yourself](cache/batch.md#read-and-write-items-yourself) | A function of a batch, `f(items) -> {item. |
| [`CachedFunction`][pashe.CachedFunction] | [Functions -> How it works](cache/cached.md#how-it-works) | A function whose results are cached. |
| [`get_user.delete()`][pashe.CachedFunction.delete] | [Functions -> Remove a wrong result](cache/cached.md#remove-a-wrong-result) | Delete the stored result of the call from the backend. |
| [`get_user.get()`][pashe.CachedFunction.get] | [Functions -> Read a result without loading it](cache/cached.md#read-a-result-without-loading-it) | Return the fresh result of the call, loading nothing. |
| [`get_user.invalidate_all()`][pashe.CachedFunction.invalidate_all] | [Functions -> Remove a wrong result](cache/cached.md#remove-a-wrong-result) | Make every result stored for the function a miss at once, whatever its arguments. |
| [`get_user.refresh()`][pashe.CachedFunction.refresh] | [Functions -> Load a result now](cache/cached.md#load-a-result-now) | Call the function and cache its result whatever is cached, as after the data changed. |
| [`get_user.set()`][pashe.CachedFunction.set] | [Functions -> Store a result you know](cache/cached.md#store-a-result-you-know) | Store value as the result of the call, with the TTL and the tags of the decorator. |
| [`get_users.delete()`][pashe.CachedBatchFunction.delete] | [Batches -> Read and write items yourself](cache/batch.md#read-and-write-items-yourself) | Delete the cached results of items from the backend, in one call where it has one, as Redis does. |
| [`get_users.get()`][pashe.CachedBatchFunction.get] | [Batches -> Read and write items yourself](cache/batch.md#read-and-write-items-yourself) | Return the fresh results of items, loading nothing, in one read of the backend. |
| [`get_users.invalidate_all()`][pashe.CachedBatchFunction.invalidate_all] | [Batches -> Read and write items yourself](cache/batch.md#read-and-write-items-yourself) | Make the cached result of every item a miss at once. |
| [`get_users.refresh()`][pashe.CachedBatchFunction.refresh] | [Batches -> Read and write items yourself](cache/batch.md#read-and-write-items-yourself) | Call the function with items and cache what it returns, whatever is cached. |
| [`get_users.set()`][pashe.CachedBatchFunction.set] | [Batches -> Read and write items yourself](cache/batch.md#read-and-write-items-yourself) | Store each value as the result of its item, with the TTL and the tags of the decorator, in one write. |
| [`memo()`][pashe.memo] | [Memo -> Read each key once per request](memo.md#read-each-key-once-per-request) | Answer the calls of one key in the block from the first one, with no second read of the backend. |
| [`no_cache()`][pashe.no_cache] | [Memo -> Make every call load](memo.md#make-every-call-load) | Answer no call from a stored result in the block. |
| [`values.add()`][pashe.Values.add] | [Values -> Store only the first value](cache/values.md#store-only-the-first-value) | Store value under key unless a value is there already. |
| [`values.delete()`][pashe.Values.delete] | [Values -> Remove values](cache/values.md#remove-values) | Delete the value of key from the backend. |
| [`values.delete_many()`][pashe.Values.delete_many] | [Values -> Remove values](cache/values.md#remove-values) | Delete the values of keys from the backend, in one call where it has one, as Redis does. |
| [`values.get()`][pashe.Values.get] | [Values -> Read and write values](cache/values.md#read-and-write-values) | Return the fresh value of key, loading nothing. |
| [`values.get_many()`][pashe.Values.get_many] | [Values -> Read and write values](cache/values.md#read-and-write-values) | Return the fresh values of keys, loading nothing, in one read of the backend. |
| [`values.get_or_load()`][pashe.Values.get_or_load] | [Values -> Load a value on a miss](cache/values.md#load-a-value-on-a-miss) | Return the cached value of key, or call load and cache what it returns, as a cached function does. |
| [`values.set()`][pashe.Values.set] | [Values -> Read and write values](cache/values.md#read-and-write-values) | Store value under key. |
| [`values.set_many()`][pashe.Values.set_many] | [Values -> Read and write values](cache/values.md#read-and-write-values) | Store each value under its key, in one write of the backend. |
| [`values.touch()`][pashe.Values.touch] | [Values -> Keep a value alive](cache/values.md#keep-a-value-alive) | Make the fresh value of key fresh for ttl from now. |

## Freshness

| Name | In the guide | What it does |
| --- | --- | --- |
| [`IfError`][pashe.options.IfError] | [Stale results -> Answer while the source is down](cache/options/stale.md#answer-while-the-source-is-down) | A stale result answers an error of the function (RFC 5861). |
| [`IfError(on=)`][pashe.options.IfError(on)] | [Stale results -> Answer while the source is down](cache/options/stale.md#answer-while-the-source-is-down) | The errors of the function it answers. |
| [`IfError(stale_for=)`][pashe.options.IfError(stale_for)] | [Stale results -> Answer while the source is down](cache/options/stale.md#answer-while-the-source-is-down) | Seconds past its TTL a result answers. |
| [`IfSlow`][pashe.options.IfSlow] | [Stale results -> Answer while the source is slow](cache/options/stale.md#answer-while-the-source-is-slow) | A stale result answers when the function is slow, while the load goes on in the background. |
| [`IfSlow(after=)`][pashe.options.IfSlow(after)] | [Stale results -> Answer while the source is slow](cache/options/stale.md#answer-while-the-source-is-slow) | How long a call waits for the function before the stale result answers it, in seconds. |
| [`IfSlow(stale_for=)`][pashe.options.IfSlow(stale_for)] | [Stale results -> Answer while the source is slow](cache/options/stale.md#answer-while-the-source-is-slow) | Seconds past its TTL a result answers. |
| [`Load`][pashe.options.Load] | [Load limits](cache/options/load.md) | How much a load may cost the source. |
| [`Load(max_at_once=)`][pashe.options.Load(max_at_once)] | [Load limits -> Bound the loads at once](cache/options/load.md#bound-the-loads-at-once) | How many loads of the function may run at once in this process, for every key. |
| [`Load(timeout=)`][pashe.options.Load(timeout)] | [Load limits -> Stop a load that hangs](cache/options/load.md#stop-a-load-that-hangs) | The longest a call waits for its load, in seconds, its wait for a place under max_at_once counted. |
| [`Stale`][pashe.options.Stale] | [Stale results](cache/options/stale.md) | How long after its TTL a stale result still answers, and in which cases. |
| [`Stale(if_error=)`][pashe.options.Stale(if_error)] | [Stale results -> Answer while the source is down](cache/options/stale.md#answer-while-the-source-is-down) | When a stale result answers an error of the function. |
| [`Stale(if_slow=)`][pashe.options.Stale(if_slow)] | [Stale results -> Answer while the source is slow](cache/options/stale.md#answer-while-the-source-is-slow) | When a stale result answers a slow function. |
| [`Stale(refresh_timeout=)`][pashe.options.Stale(refresh_timeout)] | [Stale results -> Give a slow refresh more time](cache/options/stale.md#give-a-slow-refresh-more-time) | The longest a refresh in the background runs, in seconds. |
| [`Stale(while_revalidate=)`][pashe.options.Stale(while_revalidate)] | [Stale results -> Answer at once while it refreshes](cache/options/stale.md#answer-at-once-while-it-refreshes) | Seconds a stale result answers at once while one caller refreshes it in the background (RFC 5861). |
| [`Stampede`][pashe.options.Stampede] | [Stampedes](cache/options/stampede.md) | How the callers of a key share its loads, and when its loads come, so they do not all ask the source at once. |
| [`Stampede(jitter=)`][pashe.options.Stampede(jitter)] | [Stampedes -> Spread the expiries](cache/options/stampede.md#spread-the-expiries) | Spreads TTLs randomly by up to this share, from 0 to less than 1, so entries stored together do not expire together. |
| [`Stampede(lock_ttl=)`][pashe.options.Stampede(lock_ttl)] | [Stampedes -> Share one load across processes](cache/options/stampede.md#share-one-load-across-processes) | When positive, a missing key loads under a lock in the backend. |
| [`Stampede(refresh_early=)`][pashe.options.Stampede(refresh_early)] | [Stampedes -> Refresh before the TTL ends](cache/options/stampede.md#refresh-before-the-ttl-ends) | When a fresh result refreshes in the background, so a key read often never goes stale. |
| [`Stampede(share_loads=)`][pashe.options.Stampede(share_loads)] | [Stampedes -> Share one load in a process](cache/options/stampede.md#share-one-load-in-a-process) | Concurrent calls of one key in this process share one read and one load. |
| [`XFetch`][pashe.options.XFetch] | [Stampedes -> Let pashe pick the moment](cache/options/stampede.md#let-pashe-pick-the-moment) | Probabilistic early expiration (Vattani et al., VLDB 2015). |
| [`XFetch(beta=)`][pashe.options.XFetch(beta)] | [Stampedes -> Let pashe pick the moment](cache/options/stampede.md#let-pashe-pick-the-moment) | How early. |

## Invalidation

| Name | In the guide | What it does |
| --- | --- | --- |
| [`@cache.invalidates`][pashe.Cache.invalidates] | [Invalidation -> Invalidate after a write](cache/tags.md#invalidate-after-a-write) | Invalidate tags after every call of a function that writes, as invalidate_tags would. |
| [`@cache.invalidates(tags=)`][pashe.Cache.invalidates(tags)] | [Invalidation -> Invalidate after a write](cache/tags.md#invalidate-after-a-write) | Templates like those of `tags=`, such as `["user:{user_id}"]`. |
| [`cache.delete_all()`][pashe.Cache.delete_all] | [Invalidation -> Free the space](cache/tags.md#free-the-space) | Delete every entry of the cache from the backend now, to free its space. |
| [`cache.invalidate_all()`][pashe.Cache.invalidate_all] | [Invalidation -> Invalidate everything](cache/tags.md#invalidate-everything) | Make every result and value of the cache a miss at once, or stale for SOFT. |
| [`cache.invalidate_tags()`][pashe.Cache.invalidate_tags] | [Invalidation -> Invalidate by tag](cache/tags.md#invalidate-by-tag) | Make every result stored with one of tags a miss, or stale for SOFT. |
| [`Invalidation.SOFT`][pashe.options.Invalidation.SOFT] | [Invalidation -> Leave results stale instead of missing](cache/tags.md#leave-results-stale-instead-of-missing) | Every result is stale from now. |

## Stored data

| Name | In the guide | What it does |
| --- | --- | --- |
| [`AESCipher`][pashe.contrib.cryptography.AESCipher] | [AES](cache/ciphers/aes.md) | AES-256-GCM-SIV. |
| [`AESCipher(old_secrets=)`][pashe.contrib.cryptography.AESCipher(old_secrets)] | [AES -> Change the secret](cache/ciphers/aes.md#change-the-secret) | The ones before it. |
| [`AESCipher(secret=)`][pashe.contrib.cryptography.AESCipher(secret)] | [AES -> Make a secret](cache/ciphers/aes.md#make-a-secret) | What values are encrypted with, the same for every cache that reads the backend and kept out of it. |
| [`BytesCodec`][pashe.codecs.BytesCodec] | [Bytes](cache/codecs/bytes.md) | Bytes and str as they are, such as an image or a rendered page. |
| [`Cache(codec=)`][pashe.Cache(codec)] | [Codecs](cache/codecs/index.md) | The format of stored values. |
| [`Cache(compressor=)`][pashe.Cache(compressor)] | [Compression](cache/compressors/index.md) | Shrinks stored values from its min_bytes. |
| [`Cipher`][pashe.ciphers.Cipher] | [Custom cipher](cache/ciphers/cipher.md) | Encrypts the bytes of a value, after the codec and the compressor, and decrypts them. |
| [`Cipher.decrypt()`][pashe.ciphers.Cipher.decrypt] | [Custom cipher -> Implement the methods](cache/ciphers/cipher.md#implement-the-methods) | Return the bytes encrypt was given. |
| [`Cipher.encrypt()`][pashe.ciphers.Cipher.encrypt] | [Custom cipher -> Implement the methods](cache/ciphers/cipher.md#implement-the-methods) | Return payload unreadable without the secret. |
| [`Codec`][pashe.codecs.Codec] | [Custom codec](cache/codecs/codec.md) | Turns a value into bytes and back. |
| [`Codec.validate()`][pashe.codecs.Codec.validate] | [Custom codec -> Basic usage](cache/codecs/codec.md#basic-usage) | Refuse a type the codec cannot give back, as far as the type alone tells. |
| [`Compressor`][pashe.compressors.Compressor] | [Custom compressor](cache/compressors/compressor.md) | Shrinks the bytes a codec produced and restores them. |
| [`Compressor.compress()`][pashe.compressors.Compressor.compress] | [Custom compressor -> Basic usage](cache/compressors/compressor.md#basic-usage) | Return data shrunk. |
| [`Compressor.decompress()`][pashe.compressors.Compressor.decompress] | [Custom compressor -> Basic usage](cache/compressors/compressor.md#basic-usage) | Return the bytes compress was given. |
| [`Compressor.min_bytes()`][pashe.compressors.Compressor.min_bytes] | [Custom compressor -> Basic usage](cache/compressors/compressor.md#basic-usage) | Bytes of the codec from which a value is compressed. |
| [`GzipCompressor`][pashe.compressors.GzipCompressor] | [Gzip](cache/compressors/gzip.md) | Gzip at a level from 1, the fastest, to 9, the smallest. |
| [`GzipCompressor(level=)`][pashe.compressors.GzipCompressor(level)] | [Gzip -> Shrink large results](cache/compressors/gzip.md#shrink-large-results) | From 1, the fastest, to 9, the smallest. |
| [`GzipCompressor(min_bytes=)`][pashe.compressors.GzipCompressor(min_bytes)] | [Gzip -> Shrink large results](cache/compressors/gzip.md#shrink-large-results) | Bytes of the codec from which a value is compressed. |
| [`JSONCodec`][pashe.codecs.JSONCodec] | [JSON](cache/codecs/json.md) | JSON through the json module, for values JSON holds as they are. |
| [`LZ4Compressor`][pashe.contrib.lz4.LZ4Compressor] | [LZ4](cache/compressors/lz4.md) | LZ4. |
| [`LZ4Compressor(min_bytes=)`][pashe.contrib.lz4.LZ4Compressor(min_bytes)] | [LZ4 -> Shrink large results](cache/compressors/lz4.md#shrink-large-results) | Bytes of the codec from which a value is compressed. |
| [`MsgspecJSONCodec`][pashe.contrib.msgspec.MsgspecJSONCodec] | [msgspec JSON](cache/codecs/msgspec-json.md) | Msgspec as JSON. |
| [`MsgspecJSONCodec(dec_hook=)`][pashe.contrib.msgspec.MsgspecJSONCodec(dec_hook)] | [msgspec JSON -> Store types msgspec doesn't know](cache/codecs/msgspec-json.md#store-types-msgspec-doesnt-know) | Rebuilds such a value as the type the result names, `dec_hook(type_, value)`. |
| [`MsgspecJSONCodec(enc_hook=)`][pashe.contrib.msgspec.MsgspecJSONCodec(enc_hook)] | [msgspec JSON -> Store types msgspec doesn't know](cache/codecs/msgspec-json.md#store-types-msgspec-doesnt-know) | Turns a value msgspec cannot write into one it can, such as a Decimal into a str. |
| [`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] | [msgspec MessagePack](cache/codecs/msgspec-msgpack.md) | Msgspec as MessagePack, smaller and faster than JSON. |
| [`MsgspecMsgpackCodec(dec_hook=)`][pashe.contrib.msgspec.MsgspecMsgpackCodec(dec_hook)] | [msgspec MessagePack -> Store types msgspec doesn't know](cache/codecs/msgspec-msgpack.md#store-types-msgspec-doesnt-know) | Rebuilds such a value as the type the result names, `dec_hook(type_, value)`. |
| [`MsgspecMsgpackCodec(enc_hook=)`][pashe.contrib.msgspec.MsgspecMsgpackCodec(enc_hook)] | [msgspec MessagePack -> Store types msgspec doesn't know](cache/codecs/msgspec-msgpack.md#store-types-msgspec-doesnt-know) | Turns a value msgspec cannot write into one it can, such as a Decimal into a str. |
| [`NoOpCipher`][pashe.ciphers.NoOpCipher] | [Encryption -> No encryption](cache/ciphers/index.md#no-encryption) | Stores the bytes as they are. |
| [`NoOpCompressor`][pashe.compressors.NoOpCompressor] | [Compression -> No compression](cache/compressors/index.md#no-compression) | Stores the bytes of the codec as they are. |
| [`NotFound`][pashe.options.NotFound] | [Not found](cache/options/not-found.md) | NotFound caching. |
| [`NotFound(on=)`][pashe.options.NotFound(on)] | [Not found -> Name the error that means not found](cache/options/not-found.md#name-the-error-that-means-not-found) | The errors of the function that mean "not found". |
| [`NotFound(ttl=)`][pashe.options.NotFound(ttl)] | [Not found -> Set how long it is kept](cache/options/not-found.md#set-how-long-it-is-kept) | How long a "not found" is kept, in seconds. |
| [`OrjsonCodec`][pashe.contrib.orjson.OrjsonCodec] | [orjson](cache/codecs/orjson.md) | JSON through orjson. |
| [`PickleCodec`][pashe.codecs.PickleCodec] | [Pickle](cache/codecs/pickle.md) | Pickle. |
| [`PickleCodec(old_secrets=)`][pashe.codecs.PickleCodec(old_secrets)] | [Pickle -> Change the secret](cache/codecs/pickle.md#change-the-secret) | The ones before it. |
| [`PickleCodec(secret=)`][pashe.codecs.PickleCodec(secret)] | [Pickle -> Sign the values](cache/codecs/pickle.md#sign-the-values) | The key of the signatures, the same for every cache that reads the backend and kept out of it. |
| [`PydanticCodec`][pashe.contrib.pydantic.PydanticCodec] | [Pydantic](cache/codecs/pydantic.md) | JSON through pydantic. |
| [`Store`][pashe.options.Store] | [What to store](cache/options/store.md) | Which loaded results are stored. |
| [`Store(max_bytes=)`][pashe.options.Store(max_bytes)] | [What to store -> Leave out large results](cache/options/store.md#leave-out-large-results) | Stores only results whose payload, encoded and compressed, takes at most this many bytes, so one huge result evicts no others. |
| [`Store(slower_than=)`][pashe.options.Store(slower_than)] | [What to store -> Store only slow loads](cache/options/store.md#store-only-slow-loads) | Stores only results whose load took at least this many seconds. |
| [`Store(when=)`][pashe.options.Store(when)] | [What to store -> Pick the results to store](cache/options/store.md#pick-the-results-to-store) | Stores a result only if it returns true, such as `lambda user. |
| [`ZstdCompressor`][pashe.contrib.zstd.ZstdCompressor] | [Zstandard](cache/compressors/zstd.md) | Zstandard at a level from 1, the fastest, to 22, the smallest. |
| [`ZstdCompressor(level=)`][pashe.contrib.zstd.ZstdCompressor(level)] | [Zstandard -> Shrink large results](cache/compressors/zstd.md#shrink-large-results) | From 1, the fastest, to 22, the smallest. |
| [`ZstdCompressor(min_bytes=)`][pashe.contrib.zstd.ZstdCompressor(min_bytes)] | [Zstandard -> Shrink large results](cache/compressors/zstd.md#shrink-large-results) | Bytes of the codec from which a value is compressed. |

## Backends

| Name | In the guide | What it does |
| --- | --- | --- |
| [`AsyncBackend`][pashe.backends.AsyncBackend] | [Custom backend](backends/backend.md) | A place where entries live, such as memory or Redis. |
| [`AsyncGlideBackend`][pashe.contrib.glide.AsyncGlideBackend] | [Redis -> Use Valkey GLIDE](backends/redis-backend.md#use-valkey-glide) | A backend over Redis or Valkey through a client of Valkey GLIDE of its side, of one node or of a cluster. |
| [`AsyncInvalidationBus`][pashe.buses.AsyncInvalidationBus] | [Custom bus -> Basic usage](backends/near-cache-backend/invalidation/invalidation-bus.md#basic-usage) | Carries "these keys changed" between near caches. |
| [`AsyncNATSBus`][pashe.contrib.nats.AsyncNATSBus] | [NATS bus](backends/near-cache-backend/invalidation/nats-bus.md) | A near cache bus over core NATS. |
| [`AsyncNATSBus(breaker=)`][pashe.contrib.nats.AsyncNATSBus(breaker)] | [NATS bus -> Skip a dead server](backends/near-cache-backend/invalidation/nats-bus.md#skip-a-dead-server) | Decides whether a message may be sent. |
| [`AsyncNATSBus(client=)`][pashe.contrib.nats.AsyncNATSBus(client)] | [NATS bus -> Give it a client](backends/near-cache-backend/invalidation/nats-bus.md#give-it-a-client) | A connected client of nats-py. |
| [`AsyncNATSBus(subject=)`][pashe.contrib.nats.AsyncNATSBus(subject)] | [NATS bus -> Name the subject](backends/near-cache-backend/invalidation/nats-bus.md#name-the-subject) | The subject of the messages. |
| [`AsyncNATSBus.publish()`][pashe.contrib.nats.AsyncNATSBus.publish] | [NATS bus -> Publish writes that skip pashe](backends/near-cache-backend/invalidation/nats-bus.md#publish-writes-that-skip-pashe) |  |
| [`AsyncNearCacheBackend(bus=)`][pashe.backends.AsyncNearCacheBackend(bus)] | [NATS bus -> Basic usage](backends/near-cache-backend/invalidation/nats-bus.md#basic-usage) | Tells the other near caches which keys this one changed, and brings theirs. |
| [`AsyncpgBackend`][pashe.contrib.asyncpg.AsyncpgBackend] | [Postgres -> Give it a pool](backends/postgres-backend.md#give-it-a-pool) | A backend in a table of Postgres, through a pool of asyncpg. |
| [`AsyncpgBackend(timeout=)`][pashe.contrib.asyncpg.AsyncpgBackend(timeout)] | [Postgres -> Timeouts](backends/postgres-backend.md#timeouts) | The most a call waits for a connection of the pool, which asyncpg does not limit, and for Postgres. |
| [`AsyncpgBus`][pashe.contrib.asyncpg.AsyncpgBus] | [Postgres bus -> Name the channel](backends/near-cache-backend/invalidation/postgres-bus.md#name-the-channel) | A near cache bus over NOTIFY of Postgres. |
| [`AsyncpgBus(timeout=)`][pashe.contrib.asyncpg.AsyncpgBus(timeout)] | [Postgres bus -> Bound the wait](backends/near-cache-backend/invalidation/postgres-bus.md#bound-the-wait) | The most a publish waits for a connection of the pool and for Postgres, and a near cache until it is subscribed. |
| [`AsyncPsycopgBackend`][pashe.contrib.psycopg.AsyncPsycopgBackend] | [Postgres -> Give it a pool](backends/postgres-backend.md#give-it-a-pool) | A backend in a table of Postgres, through a pool of psycopg 3. |
| [`AsyncPsycopgBus`][pashe.contrib.psycopg.AsyncPsycopgBus] | [Postgres bus -> Name the channel](backends/near-cache-backend/invalidation/postgres-bus.md#name-the-channel) | A near cache bus over NOTIFY of Postgres. |
| [`AsyncRedisBackend`][pashe.contrib.redis.AsyncRedisBackend] | [Redis -> Give it a client](backends/redis-backend.md#give-it-a-client) | A backend over Redis or Valkey through a redis-py client of its side, of one node or of a cluster. |
| [`AsyncSQLiteBackend`][pashe.backends.AsyncSQLiteBackend] | [SQLite -> Wait for other processes](backends/sqlite-backend.md#wait-for-other-processes) | SQLiteBackend for async code. |
| [`Backend`][pashe.backends.Backend] | [Custom backend](backends/backend.md) | A place where entries live, such as memory or Redis. |
| [`Backend.delete_all()`][pashe.backends.Backend.delete_all] | [Custom backend -> Delete by the start of a key](backends/backend.md#delete-by-the-start-of-a-key) | Remove every key that starts with start, but those that start with but. |
| [`Backend.without_copies()`][pashe.backends.Backend.without_copies] | [Custom backend -> Keep copies of another backend](backends/backend.md#keep-copies-of-another-backend) | Where a lock or a count lives. |
| [`Backoff`][pashe.options.Backoff] | [Near cache -> Resubscribe after a loss](backends/near-cache-backend/index.md#resubscribe-after-a-loss) | How long to wait before trying again after a failure. |
| [`Backoff(first=)`][pashe.options.Backoff(first)] | [Near cache -> The first wait](backends/near-cache-backend/index.md#the-first-wait) | The first wait, in seconds. |
| [`Backoff(longest=)`][pashe.options.Backoff(longest)] | [Near cache -> The longest wait](backends/near-cache-backend/index.md#the-longest-wait) | The longest wait, in seconds. |
| [`Breaker`][pashe.breakers.Breaker] | [Custom breaker](breakers/breaker.md) | Decides whether a call may reach a backend, from how the backend answered the calls before it. |
| [`Breaker.before_call()`][pashe.breakers.Breaker.before_call] | [Custom breaker -> Implement the methods](breakers/breaker.md#implement-the-methods) | Let a call reach the backend, or refuse it. |
| [`Breaker.on_cancel()`][pashe.breakers.Breaker.on_cancel] | [Custom breaker -> Implement the methods](breakers/breaker.md#implement-the-methods) | Take that the call ended before the backend told anything, such as a cancelled task. |
| [`Breaker.on_failure()`][pashe.breakers.Breaker.on_failure] | [Custom breaker -> Implement the methods](breakers/breaker.md#implement-the-methods) | Take that the backend could not be reached, as a BackendError tells. |
| [`Breaker.on_success()`][pashe.breakers.Breaker.on_success] | [Custom breaker -> Implement the methods](breakers/breaker.md#implement-the-methods) | Take that the backend answered the call, with a result or an error of its own. |
| [`CircuitBreaker`][pashe.breakers.CircuitBreaker] | [Circuit breaker](breakers/circuit-breaker.md) | Skips a backend for a while after it failed several times in a row, instead of waiting on it for every call. |
| [`CircuitBreaker(clock=)`][pashe.breakers.CircuitBreaker(clock)] | [Circuit breaker -> Set the time in tests](breakers/circuit-breaker.md#set-the-time-in-tests) | Monotonic seconds, for tests. |
| [`CircuitBreaker(hooks=)`][pashe.breakers.CircuitBreaker(hooks)] | [Circuit breaker -> Alert when it opens](breakers/circuit-breaker.md#alert-when-it-opens) | What it tells when it opens and closes, through on_circuit. |
| [`CircuitBreaker(max_failures=)`][pashe.breakers.CircuitBreaker(max_failures)] | [Circuit breaker -> Tune when it opens](breakers/circuit-breaker.md#tune-when-it-opens) | The failures in a row that open it. |
| [`CircuitBreaker(open_for=)`][pashe.breakers.CircuitBreaker(open_for)] | [Circuit breaker -> Tune when it opens](breakers/circuit-breaker.md#tune-when-it-opens) | How long it skips the backend once open. |
| [`Fallback`][pashe.options.Fallback] | [Fallback](cache/fallback.md) | Where a cache keeps the results it loads while its backend fails, and for how long. |
| [`Fallback(backend=)`][pashe.options.Fallback(backend)] | [Fallback -> Choose where results go](cache/fallback.md#choose-where-results-go) | Where the results are stored, usually a memory backend of the side of the cache. |
| [`Fallback(ttl=)`][pashe.options.Fallback(ttl)] | [Fallback -> Bound how old a result gets](cache/fallback.md#bound-how-old-a-result-gets) | The longest a result stays there, in seconds. |
| [`GlideBackend`][pashe.contrib.glide.GlideBackend] | [Redis -> Use Valkey GLIDE](backends/redis-backend.md#use-valkey-glide) | A backend over Redis or Valkey through a client of Valkey GLIDE of its side, of one node or of a cluster. |
| [`GlideBackend(configuration=)`][pashe.contrib.glide.GlideBackend(configuration)] | [Redis -> Use Valkey GLIDE](backends/redis-backend.md#use-valkey-glide) | Of one node or of a cluster. |
| [`Hook.on_near_clear()`][pashe.hooks.Hook.on_near_clear] | [Near cache -> When every copy goes](backends/near-cache-backend/index.md#when-every-copy-goes) | Take that a near cache given the hook dropped every copy. |
| [`InvalidationBus`][pashe.buses.InvalidationBus] | [Custom bus](backends/near-cache-backend/invalidation/invalidation-bus.md) | Carries "these keys changed" between near caches. |
| [`InvalidationBus.publish()`][pashe.buses.InvalidationBus.publish] | [Custom bus -> Send the keys that changed](backends/near-cache-backend/invalidation/invalidation-bus.md#send-the-keys-that-changed) | Tell the near caches that keys changed, the near caches of other processes too. |
| [`InvalidationBus.subscribe()`][pashe.buses.InvalidationBus.subscribe] | [Custom bus -> Hear the keys others changed](backends/near-cache-backend/invalidation/invalidation-bus.md#hear-the-keys-others-changed) | The keys others changed, as they come, until the near cache closes the generator. |
| [`MemcachedBackend`][pashe.backends.MemcachedBackend] | [Memcached](backends/memcached-backend.md) | A backend over one memcached of version 1.6.13 or later, through its meta commands. |
| [`MemcachedBackend(breaker=)`][pashe.backends.MemcachedBackend(breaker)] | [Memcached -> Skip a dead server](backends/memcached-backend.md#skip-a-dead-server) | Decides whether a call may reach memcached, such as a CircuitBreaker that skips it for a while after it failed several times in a row. |
| [`MemcachedBackend(host=)`][pashe.backends.MemcachedBackend(host)] | [Memcached -> Connect to the server](backends/memcached-backend.md#connect-to-the-server) | The name or the address of the server. |
| [`MemcachedBackend(port=)`][pashe.backends.MemcachedBackend(port)] | [Memcached -> Connect to the server](backends/memcached-backend.md#connect-to-the-server) | Its port. |
| [`MemcachedBackend(timeout=)`][pashe.backends.MemcachedBackend(timeout)] | [Memcached -> Bound the wait](backends/memcached-backend.md#bound-the-wait) | How long to wait for memcached to connect and to answer a call, in seconds or as a timedelta, before the call raises BackendError. |
| [`MemcachedBackend.delete_all()`][pashe.backends.MemcachedBackend.delete_all] | [Memcached -> Delete all entries](backends/memcached-backend.md#delete-all-entries) | As the contract says, over a dump of every key the server holds, which it walks whole. |
| [`MemoryBackend`][pashe.backends.MemoryBackend] | [Memory](backends/memory-backend.md) | A backend in memory, with a TTL per entry, safe for threads. |
| [`MemoryBackend(clock=)`][pashe.backends.MemoryBackend(clock)] | [Memory -> Set the time in tests](backends/memory-backend.md#set-the-time-in-tests) | Seconds of a monotonic clock, for tests. |
| [`MemoryBackend(max_bytes=)`][pashe.backends.MemoryBackend(max_bytes)] | [Memory -> A value too large](backends/memory-backend.md#a-value-too-large) | The most bytes keys and values may take together, Python overhead not counted. |
| [`MemoryBackend(max_entries=)`][pashe.backends.MemoryBackend(max_entries)] | [Memory -> Bound the memory](backends/memory-backend.md#bound-the-memory) | The most entries it stores. |
| [`NearCacheBackend`][pashe.backends.NearCacheBackend] | [Near cache](backends/near-cache-backend/index.md) | Reads through local, then shared. |
| [`NearCacheBackend(bus=)`][pashe.backends.NearCacheBackend(bus)] | [Near cache -> Keep copies coherent](backends/near-cache-backend/index.md#keep-copies-coherent) | Tells the other near caches which keys this one changed, and brings theirs. |
| [`NearCacheBackend(hooks=)`][pashe.backends.NearCacheBackend(hooks)] | [Near cache -> Count the reads from memory](backends/near-cache-backend/index.md#count-the-reads-from-memory) | What the near cache tells of its reads and of its copies dropped at once, for metrics. |
| [`NearCacheBackend(local=)`][pashe.backends.NearCacheBackend(local)] | [Near cache -> Reads and writes](backends/near-cache-backend/index.md#reads-and-writes) | Where copies live. |
| [`NearCacheBackend(local_ttl=)`][pashe.backends.NearCacheBackend(local_ttl)] | [Near cache -> Bound how stale a copy gets](backends/near-cache-backend/index.md#bound-how-stale-a-copy-gets) | How long a copy read from shared is kept in local. |
| [`NearCacheBackend(resubscribe=)`][pashe.backends.NearCacheBackend(resubscribe)] | [Near cache -> Resubscribe after a loss](backends/near-cache-backend/index.md#resubscribe-after-a-loss) | How long it waits before it subscribes again after it lost the bus. |
| [`Operation`][pashe.hooks.Operation] | [Near cache -> When the subscription fails](backends/near-cache-backend/index.md#when-the-subscription-fails) | What a cache was doing when an error it worked around came. |
| [`PsycopgBackend`][pashe.contrib.psycopg.PsycopgBackend] | [Postgres](backends/postgres-backend.md) | A backend in a table of Postgres, through a pool of psycopg 3. |
| [`PsycopgBackend(breaker=)`][pashe.contrib.psycopg.PsycopgBackend(breaker)] | [Postgres -> Skip a dead server](backends/postgres-backend.md#skip-a-dead-server) | Decides whether a call may reach Postgres, such as a CircuitBreaker that skips it for a while after failures. |
| [`PsycopgBackend(pool=)`][pashe.contrib.psycopg.PsycopgBackend(pool)] | [Postgres -> Give it a pool](backends/postgres-backend.md#give-it-a-pool) | A pool of psycopg_pool of the side of the backend. |
| [`PsycopgBackend(table=)`][pashe.contrib.psycopg.PsycopgBackend(table)] | [Postgres -> Name the table](backends/postgres-backend.md#name-the-table) | Where the entries are, with a schema or without. |
| [`PsycopgBackend.create_table()`][pashe.contrib.psycopg.PsycopgBackend.create_table] | [Postgres -> Create the table](backends/postgres-backend.md#create-the-table) | Create the table of the backend, unless there is one. |
| [`PsycopgBackend.delete_expired()`][pashe.contrib.psycopg.PsycopgBackend.delete_expired] | [Postgres -> Remove expired rows](backends/postgres-backend.md#remove-expired-rows) | Delete every entry past its TTL, which no read returns. |
| [`PsycopgBus`][pashe.contrib.psycopg.PsycopgBus] | [Postgres bus](backends/near-cache-backend/invalidation/postgres-bus.md) | A near cache bus over NOTIFY of Postgres. |
| [`PsycopgBus(breaker=)`][pashe.contrib.psycopg.PsycopgBus(breaker)] | [Postgres bus -> Skip a dead server](backends/near-cache-backend/invalidation/postgres-bus.md#skip-a-dead-server) | Decides whether a call may reach Postgres. |
| [`PsycopgBus(channel=)`][pashe.contrib.psycopg.PsycopgBus(channel)] | [Postgres bus -> Name the channel](backends/near-cache-backend/invalidation/postgres-bus.md#name-the-channel) | The channel of NOTIFY. |
| [`PsycopgBus(pool=)`][pashe.contrib.psycopg.PsycopgBus(pool)] | [Postgres bus -> Give it a pool](backends/near-cache-backend/invalidation/postgres-bus.md#give-it-a-pool) | The pool of the backend, or another one of the same database. |
| [`PsycopgBus.publish()`][pashe.contrib.psycopg.PsycopgBus.publish] | [Postgres bus -> Publish writes that skip pashe](backends/near-cache-backend/invalidation/postgres-bus.md#publish-writes-that-skip-pashe) |  |
| [`RedisBackend`][pashe.contrib.redis.RedisBackend] | [Redis](backends/redis-backend.md) | A backend over Redis or Valkey through a redis-py client of its side, of one node or of a cluster. |
| [`RedisBackend(breaker=)`][pashe.contrib.redis.RedisBackend(breaker)] | [Redis -> Skip a dead server](backends/redis-backend.md#skip-a-dead-server) | Decides whether a call may reach Redis, such as a CircuitBreaker that skips it for a while after it failed several times in a row. |
| [`RedisBackend(client=)`][pashe.contrib.redis.RedisBackend(client)] | [Redis -> Give it a client](backends/redis-backend.md#give-it-a-client) | A redis-py client of the side of the backend, of one node or of a cluster, without decode_responses, as a backend stores bytes, and with socket_timeout, so a Redis that hangs fails a call instead of holding it. |
| [`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] | [Redis pub/sub](backends/near-cache-backend/invalidation/redis-pubsub-bus.md) | A near cache bus over Redis pub/sub. |
| [`RedisPubSubBus(breaker=)`][pashe.contrib.redis.RedisPubSubBus(breaker)] | [Redis pub/sub -> Skip a dead server](backends/near-cache-backend/invalidation/redis-pubsub-bus.md#skip-a-dead-server) | Decides whether a call may reach Redis. |
| [`RedisPubSubBus(channel=)`][pashe.contrib.redis.RedisPubSubBus(channel)] | [Redis pub/sub -> Give it a client and a channel](backends/near-cache-backend/invalidation/redis-pubsub-bus.md#give-it-a-client-and-a-channel) | The pub/sub channel. |
| [`RedisPubSubBus(client=)`][pashe.contrib.redis.RedisPubSubBus(client)] | [Redis pub/sub -> Give it a client and a channel](backends/near-cache-backend/invalidation/redis-pubsub-bus.md#give-it-a-client-and-a-channel) | The client of the backend, or another one of the same Redis. |
| [`RedisPubSubBus(delivery=)`][pashe.contrib.redis.RedisPubSubBus(delivery)] | [Redis pub/sub -> Spare the nodes of a cluster](backends/near-cache-backend/invalidation/redis-pubsub-bus.md#spare-the-nodes-of-a-cluster) | How messages travel. |
| [`SQLiteBackend`][pashe.backends.SQLiteBackend] | [SQLite](backends/sqlite-backend.md) | A backend in a file of SQLite. |
| [`SQLiteBackend(clock=)`][pashe.backends.SQLiteBackend(clock)] | [SQLite -> Set the time in tests](backends/sqlite-backend.md#set-the-time-in-tests) | Seconds of the Unix time, which every process reads alike. |
| [`SQLiteBackend(max_entries=)`][pashe.backends.SQLiteBackend(max_entries)] | [SQLite -> Bound the file](backends/sqlite-backend.md#bound-the-file) | The most entries the file stores, 1 or more. |
| [`SQLiteBackend(path=)`][pashe.backends.SQLiteBackend(path)] | [SQLite -> Choose the file](backends/sqlite-backend.md#choose-the-file) | The file, such as `"/var/cache/app.db"`. |
| [`SQLiteBackend(timeout=)`][pashe.backends.SQLiteBackend(timeout)] | [SQLite -> Wait for other processes](backends/sqlite-backend.md#wait-for-other-processes) | How long a call waits while another process writes the file, seconds or a timedelta, 0 or more. |

## Locks

| Name | In the guide | What it does |
| --- | --- | --- |
| [`@locks.locked(key=)`][pashe.Locks.locked(key)] | [Locks -> Lock a whole function](locks.md#lock-a-whole-function) | A str.format template over the arguments, such as `"report:{report_id}"`. |
| [`Lock`][pashe.locks.Lock] | [Locks -> How it works](locks.md#how-it-works) | A lock for a `with` block, held in the backend for every process over it. |
| [`lock.fence()`][pashe.locks.Lock.fence] | [Locks -> Refuse a late write](locks.md#refuse-a-late-write) | Return the fence of this hold. |
| [`Locks`][pashe.Locks] | [Locks](locks.md) | Locks in a backend, held for every process over it. |
| [`Locks(backend=)`][pashe.Locks(backend)] | [Locks -> Set up the locks](locks.md#set-up-the-locks) | Where the locks live. |
| [`Locks(hmac_key=)`][pashe.Locks(hmac_key)] | [Locks -> Set up the locks](locks.md#set-up-the-locks) | The secret of `{name:hmac}` in the key templates of locked. |
| [`Locks(hooks=)`][pashe.Locks(hooks)] | [Locks -> Set up the locks](locks.md#set-up-the-locks) | What the locks tell about themselves. |
| [`Locks(prefix=)`][pashe.Locks(prefix)] | [Locks -> Set up the locks](locks.md#set-up-the-locks) | Put in front of every lock, as a cache puts its own in front of its keys. |
| [`locks.lock()`][pashe.Locks.lock] | [Locks -> How it works](locks.md#how-it-works) | Return the lock key for a `with` block, held in the backend for every process over it. |
| [`locks.lock(key=)`][pashe.Locks.lock(key)] | [Locks -> How it works](locks.md#how-it-works) | The name of the lock. |

## Rate limits

| Name | In the guide | What it does |
| --- | --- | --- |
| [`@limiter.limited`][pashe.RateLimiter.limited] | [Rate limits -> Limit a whole function](rate-limiter/index.md#limit-a-whole-function) | Count every call of a function with count before it runs. |
| [`@limiter.limited(cost=)`][pashe.RateLimiter.limited(cost)] | [Rate limits -> Cost more for a heavy call](rate-limiter/index.md#cost-more-for-a-heavy-call) | How many calls each one counts as, such as 5 for a heavy function. |
| [`@limiter.limited(fail_open=)`][pashe.RateLimiter.limited(fail_open)] | [Rate limits -> Let calls through while the backend is down](rate-limiter/index.md#let-calls-through-while-the-backend-is-down) | Let a call through when the backend fails. |
| [`@limiter.limited(key=)`][pashe.RateLimiter.limited(key)] | [Rate limits -> Limit a whole function](rate-limiter/index.md#limit-a-whole-function) | A str.format template over the arguments, such as `"export:{user_id}"`. |
| [`FixedWindow`][pashe.limits.FixedWindow] | [Fixed window](rate-limiter/fixed-window.md) | Allows `calls` calls per window of `per` seconds that starts with the first call. |
| [`FixedWindow(ban_for=)`][pashe.limits.FixedWindow(ban_for)] | [Fixed window -> Set how long a ban lasts](rate-limiter/fixed-window.md#set-how-long-a-ban-lasts) | How long the first call over the limit blocks the key. |
| [`FixedWindow(calls=)`][pashe.limits.FixedWindow(calls)] | [Fixed window -> Set the limit](rate-limiter/fixed-window.md#set-the-limit) | How many calls the window allows. |
| [`FixedWindow(per=)`][pashe.limits.FixedWindow(per)] | [Fixed window -> Set the limit](rate-limiter/fixed-window.md#set-the-limit) | The length of the window in seconds. |
| [`limiter.count()`][pashe.RateLimiter.count] | [Rate limits -> Count a call](rate-limiter/index.md#count-a-call) | Count a call for key, and return what is left of the limit. |
| [`limiter.count(cost=)`][pashe.RateLimiter.count(cost)] | [Rate limits -> Cost more for a heavy call](rate-limiter/index.md#cost-more-for-a-heavy-call) | How many calls this one counts as, such as 5 for a heavy request. |
| [`limiter.count(fail_open=)`][pashe.RateLimiter.count(fail_open)] | [Rate limits -> Let calls through while the backend is down](rate-limiter/index.md#let-calls-through-while-the-backend-is-down) | Let a call through when the backend fails. |
| [`limiter.count(key=)`][pashe.RateLimiter.count(key)] | [Rate limits -> Count a call](rate-limiter/index.md#count-a-call) | What the limit counts, such as `f"ip:{ip}"`. |
| [`limiter.peek()`][pashe.RateLimiter.peek] | [Rate limits -> Read what is left](rate-limiter/index.md#read-what-is-left) | Return what is left of the limit for key, counting nothing. |
| [`limiter.reset()`][pashe.RateLimiter.reset] | [Rate limits -> Forget a client's calls](rate-limiter/index.md#forget-a-clients-calls) | Forget every call counted for key, a ban of FixedWindow included. |
| [`RateLimiter`][pashe.RateLimiter] | [Rate limits](rate-limiter/index.md) | Counts calls per key in a backend, for every process over it, and refuses those over a limit. |
| [`RateLimiter(backend=)`][pashe.RateLimiter(backend)] | [Rate limits -> Set up the limiter](rate-limiter/index.md#set-up-the-limiter) | Where the counters live. |
| [`RateLimiter(clock=)`][pashe.RateLimiter(clock)] | [Rate limits -> Set up the limiter](rate-limiter/index.md#set-up-the-limiter) | Wall-clock seconds, for tests. |
| [`RateLimiter(hmac_key=)`][pashe.RateLimiter(hmac_key)] | [Rate limits -> Set up the limiter](rate-limiter/index.md#set-up-the-limiter) | The secret of `{name:hmac}` in the key templates of limited. |
| [`RateLimiter(hooks=)`][pashe.RateLimiter(hooks)] | [Rate limits -> Set up the limiter](rate-limiter/index.md#set-up-the-limiter) | What the limiter tells about itself. |
| [`RateLimiter(prefix=)`][pashe.RateLimiter(prefix)] | [Rate limits -> Set up the limiter](rate-limiter/index.md#set-up-the-limiter) | Put in front of every counter, as a cache puts its own in front of its keys. |
| [`RateLimitState`][pashe.limits.RateLimitState] | [Rate limits -> Count a call](rate-limiter/index.md#count-a-call) | What is left of a limit after a counted call, for headers such as `RateLimit`. |
| [`SlidingWindow`][pashe.limits.SlidingWindow] | [Sliding window](rate-limiter/sliding-window.md) | Allows about `calls` calls in any span of `per` seconds, counted in the backend. |
| [`SlidingWindow(calls=)`][pashe.limits.SlidingWindow(calls)] | [Sliding window -> Set the limit](rate-limiter/sliding-window.md#set-the-limit) | How many calls the window allows. |
| [`SlidingWindow(per=)`][pashe.limits.SlidingWindow(per)] | [Sliding window -> Set the limit](rate-limiter/sliding-window.md#set-the-limit) | The span of the window in seconds. |
| [`TokenBucket`][pashe.limits.TokenBucket] | [Token bucket](rate-limiter/token-bucket.md) | Allows `calls` calls per `per` seconds at an even pace, and a burst of up to `burst` at once. |
| [`TokenBucket(burst=)`][pashe.limits.TokenBucket(burst)] | [Token bucket -> Let a burst through](rate-limiter/token-bucket.md#let-a-burst-through) | How many calls pass at once with a full bucket. |
| [`TokenBucket(calls=)`][pashe.limits.TokenBucket(calls)] | [Token bucket -> Set the pace](rate-limiter/token-bucket.md#set-the-pace) | How many calls pass per `per` seconds, over time. |
| [`TokenBucket(per=)`][pashe.limits.TokenBucket(per)] | [Token bucket -> Set the pace](rate-limiter/token-bucket.md#set-the-pace) | The seconds calls are counted over. |

## Observability

| Name | In the guide | What it does |
| --- | --- | --- |
| [`CacheStatus`][pashe.hooks.CacheStatus] | [Observability -> Hear of each call](hooks/index.md#hear-of-each-call) | How a call of a cached function was answered. |
| [`CallEvent`][pashe.hooks.CallEvent] | [Observability -> Hear of each call](hooks/index.md#hear-of-each-call) | How one call of a cached function, or one key of a batch, was answered. |
| [`CallStats`][pashe.hooks.CallStats] | [Stats -> Read the counts](hooks/stats.md#read-the-counts) | How the calls of one cached function were answered, as StatsHook counted them. |
| [`CircuitEvent`][pashe.hooks.CircuitEvent] | [Observability -> Hear of a breaker](hooks/index.md#hear-of-a-breaker) | The Breaker of a backend opened or closed. |
| [`ErrorEvent`][pashe.hooks.ErrorEvent] | [Observability -> Labels](hooks/index.md#labels) | An error the cache worked around instead of raising it, and where. |
| [`Hook`][pashe.hooks.Hook] | [Observability](hooks/index.md) | What a cache, a near cache, locks and a rate limiter tell about themselves, for metrics and logs. |
| [`LoggingHook`][pashe.hooks.LoggingHook] | [Logging](hooks/logging.md) | A hook that logs every error a cache works around, as a warning with its traceback. |
| [`LoggingHook(logger=)`][pashe.hooks.LoggingHook(logger)] | [Logging -> Records](hooks/logging.md#records) | Where to log. |
| [`NearClearEvent`][pashe.hooks.NearClearEvent] | [Observability -> Hear of a near cache](hooks/index.md#hear-of-a-near-cache) | A near cache dropped every copy. |
| [`NearReadEvent`][pashe.hooks.NearReadEvent] | [Observability -> Labels](hooks/index.md#labels) | One read of a near cache. |
| [`OpenTelemetryMetricsHook`][pashe.contrib.opentelemetry.OpenTelemetryMetricsHook] | [OpenTelemetry metrics](hooks/opentelemetry-metrics.md) | A hook that records how cached calls are answered, how long loads take and the errors worked around. |
| [`OpenTelemetryMetricsHook(meter=)`][pashe.contrib.opentelemetry.OpenTelemetryMetricsHook(meter)] | [OpenTelemetry metrics -> Use a meter of your own](hooks/opentelemetry-metrics.md#use-a-meter-of-your-own) | Where to create them. |
| [`OpenTelemetrySpanEventsHook`][pashe.contrib.opentelemetry.OpenTelemetrySpanEventsHook] | [OpenTelemetry spans](hooks/opentelemetry-span-events.md) | A hook that adds every cached call, and every error worked around, to the current span. |
| [`PrometheusMetricsHook`][pashe.contrib.prometheus.PrometheusMetricsHook] | [Prometheus](hooks/prometheus.md) | A hook that counts how cached calls are answered, how long loads take and the errors worked around. |
| [`PrometheusMetricsHook(registry=)`][pashe.contrib.prometheus.PrometheusMetricsHook(registry)] | [Prometheus -> Use one hook per registry](hooks/prometheus.md#use-one-hook-per-registry) | Where to register them. |
| [`RateLimitEvent`][pashe.hooks.RateLimitEvent] | [Observability -> Labels](hooks/index.md#labels) | What a rate limit decided of a call it counted. |
| [`SentryHook`][pashe.contrib.sentry.SentryHook] | [Sentry](hooks/sentry.md) | A hook that leaves every error a cache works around as a breadcrumb in Sentry. |
| [`SentryHook(capture_errors=)`][pashe.contrib.sentry.SentryHook(capture_errors)] | [Sentry -> Send each error as an event](hooks/sentry.md#send-each-error-as-an-event) | Send every such error as an event of its own too, with the tag `pashe.operation` and the text of the error. |
| [`stats.clear()`][pashe.hooks.StatsHook.clear] | [Stats -> Start the counts over](hooks/stats.md#start-the-counts-over) | Forget every count, as between two tests. |
| [`stats.stats()`][pashe.hooks.StatsHook.stats] | [Stats -> Read the counts](hooks/stats.md#read-the-counts) | Return what was counted so far, by the name of each function, as CallEvent.name names it. |
| [`StatsHook`][pashe.hooks.StatsHook] | [Stats](hooks/stats.md) | A hook that counts how the calls of each cached function were answered, in this process. |

## Integrations

| Name | In the guide | What it does |
| --- | --- | --- |
| [`@purger.purges`][pashe.cdn.Purger.purges] | [Purging -> Purge after a write](../integrations/http-caching/cdn/purger.md#purge-after-a-write) | Purge tags after every call of a function that writes, as purge_tags would. |
| [`after_commit()`][pashe.contrib.sqlalchemy.after_commit] | [SQLAlchemy](../integrations/frameworks/sqlalchemy.md) | Run callback(*args) after the commit of the transaction session runs in now. |
| [`after_commit(callback=)`][pashe.contrib.sqlalchemy.after_commit(callback)] | [SQLAlchemy -> Invalidate after the commit](../integrations/frameworks/sqlalchemy.md#invalidate-after-the-commit) | What to run, such as `cache.invalidate_tags`. |
| [`after_commit(session=)`][pashe.contrib.sqlalchemy.after_commit(session)] | [SQLAlchemy -> Invalidate after the commit](../integrations/frameworks/sqlalchemy.md#invalidate-after-the-commit) | A Session or an AsyncSession, within its transaction. |
| [`AsyncPurger`][pashe.cdn.AsyncPurger] | [Purging -> Basic usage](../integrations/http-caching/cdn/purger.md#basic-usage) | Purges the copies a CDN keeps, by their tags. |
| [`CacheHeadersMiddleware`][pashe.asgi.CacheHeadersMiddleware] | [Cached endpoints -> Basic usage](../integrations/http-caching/endpoints.md#basic-usage) | Tells clients how long a GET response stays valid, and answers 304 when it did not change. |
| [`CacheHeadersMiddleware(bypass_when=)`][pashe.asgi.CacheHeadersMiddleware(bypass_when)] | [Cache headers -> Let staff skip the cache](../integrations/http-caching/cache-headers.md#let-staff-skip-the-cache) | Given the scope of a request with `Cache-Control. |
| [`CacheHeadersMiddleware(sharing=)`][pashe.asgi.CacheHeadersMiddleware(sharing)] | [Cached endpoints -> Basic usage](../integrations/http-caching/endpoints.md#basic-usage) | Who may keep a response. |
| [`CacheHeadersMiddleware(tag_header=)`][pashe.asgi.CacheHeadersMiddleware(tag_header)] | [Cache headers -> Tag responses for a CDN](../integrations/http-caching/cache-headers.md#tag-responses-for-a-cdn) | The header that names the tags of the cached calls, so a CDN purges the responses of a tag. |
| [`CacheHeadersMiddleware(vary=)`][pashe.asgi.CacheHeadersMiddleware(vary)] | [Cache headers -> Vary by a header](../integrations/http-caching/cache-headers.md#vary-by-a-header) | The request headers a response of the application differs by, such as `["Accept-Language"]`, named in its Vary, so a shared cache keeps one copy of each. |
| [`Cloudflare`][pashe.cdn.Cloudflare] | [Cloudflare](../integrations/http-caching/cdn/cloudflare.md) | A zone of Cloudflare, whose copies of responses are purged by their tags. |
| [`Cloudflare(token=)`][pashe.cdn.Cloudflare(token)] | [Cloudflare -> Basic usage](../integrations/http-caching/cdn/cloudflare.md#basic-usage) | An API token with the permission Cache Purge. |
| [`Cloudflare(zone_id=)`][pashe.cdn.Cloudflare(zone_id)] | [Cloudflare -> Basic usage](../integrations/http-caching/cdn/cloudflare.md#basic-usage) | The id of the zone, from its overview in the dashboard. |
| [`Fastly`][pashe.cdn.Fastly] | [Fastly](../integrations/http-caching/cdn/fastly.md) | A service of Fastly, whose copies of responses are purged by their surrogate keys. |
| [`Fastly(service_id=)`][pashe.cdn.Fastly(service_id)] | [Fastly -> Basic usage](../integrations/http-caching/cdn/fastly.md#basic-usage) | The id of the service. |
| [`Fastly(token=)`][pashe.cdn.Fastly(token)] | [Fastly -> Basic usage](../integrations/http-caching/cdn/fastly.md#basic-usage) | An API token that may purge by key. |
| [`HTTPRequest`][pashe.cdn.HTTPRequest] | [CDN -> Send with your client](../integrations/http-caching/cdn/index.md#send-with-your-client) | A request the API of a CDN wants sent. |
| [`HTTPResponse`][pashe.cdn.HTTPResponse] | [CDN -> Send with your client](../integrations/http-caching/cdn/index.md#send-with-your-client) | The response to a request of the API of a CDN. |
| [`PasheCache`][pashe.contrib.django.PasheCache] | [Django](../integrations/frameworks/django.md) | The cache of Django over a pashe Cache. |
| [`PurgeAPI`][pashe.cdn.PurgeAPI] | [CDN -> Purge](../integrations/http-caching/cdn/index.md#purge) | What one CDN asks of a purge, with no input or output of its own. |
| [`Purger`][pashe.cdn.Purger] | [Purging](../integrations/http-caching/cdn/purger.md) | Purges the copies a CDN keeps, by their tags. |
| [`Purger(api=)`][pashe.cdn.Purger(api)] | [Purging -> Basic usage](../integrations/http-caching/cdn/purger.md#basic-usage) | The CDN, such as Cloudflare or Fastly. |
| [`Purger(hmac_key=)`][pashe.cdn.Purger(hmac_key)] | [Purging -> Purge tags with an HMAC](../integrations/http-caching/cdn/purger.md#purge-tags-with-an-hmac) | The secret of `{name:hmac}` in the templates of purges, the one of the cache. |
| [`Purger(send=)`][pashe.cdn.Purger(send)] | [Purging -> Basic usage](../integrations/http-caching/cdn/purger.md#basic-usage) | How to send a request. |
| [`purger.purge_tags()`][pashe.cdn.Purger.purge_tags] | [Purging -> Purge by hand](../integrations/http-caching/cdn/purger.md#purge-by-hand) | Ask the CDN to drop every copy that carries one of tags. |
| [`rate_limit()`][pashe.contrib.fastapi.rate_limit] | [FastAPI -> Limit with a dependency](../integrations/frameworks/fastapi.md#limit-with-a-dependency) | A dependency that counts a request under the key key gives it, and tells what is left in RateLimit headers. |
| [`rate_limit(key=)`][pashe.contrib.fastapi.rate_limit(key)] | [FastAPI -> Limit with a dependency](../integrations/frameworks/fastapi.md#limit-with-a-dependency) | What to count a request under, such as the address of its client. |
| [`rate_limited()`][pashe.contrib.fastapi.rate_limited] | [FastAPI -> Answer over the limit](../integrations/frameworks/fastapi.md#answer-over-the-limit) | Answer a RateLimitedError of rate_limit with 429 Too Many Requests, as RateLimitMiddleware answers. |
| [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware] | [FastAPI -> Limit with a dependency](../integrations/frameworks/fastapi.md#limit-with-a-dependency) | Counts every HTTP request under the key key gives it, and answers 429 to one over limit. |
| [`RateLimitMiddleware(cost=)`][pashe.asgi.RateLimitMiddleware(cost)] | [Rate limiting -> Make a request count more](../integrations/rate-limit.md#make-a-request-count-more) | How many calls a request counts as. |
| [`RateLimitMiddleware(fail_open=)`][pashe.asgi.RateLimitMiddleware(fail_open)] | [Rate limiting -> Let requests through a failing backend](../integrations/rate-limit.md#let-requests-through-a-failing-backend) | Let a request through when the backend fails. |
| [`RateLimitMiddleware(key=)`][pashe.asgi.RateLimitMiddleware(key)] | [Rate limiting -> Tell whose the request is](../integrations/rate-limit.md#tell-whose-the-request-is) | What a request counts under, from its scope, such as the address of its client. |
| [`RateLimitMiddleware(limit=)`][pashe.asgi.RateLimitMiddleware(limit)] | [Rate limiting -> Set how many requests pass](../integrations/rate-limit.md#set-how-many-requests-pass) | The limit, such as `SlidingWindow.per_minute(100)`. |
| [`RateLimitMiddleware(limiter=)`][pashe.asgi.RateLimitMiddleware(limiter)] | [Rate limiting -> Set how many requests pass](../integrations/rate-limit.md#set-how-many-requests-pass) | Counts the requests in its backend. |
| [`recorded_calls()`][pashe.recorded_calls] | [Cache headers -> Which calls count](../integrations/http-caching/cache-headers.md#which-calls-count) | Collect the CallEvent of every cached call in the block, of every cache. |
| [`Send`][pashe.cdn.Send] | [CDN -> Send with your client](../integrations/http-caching/cdn/index.md#send-with-your-client) | Sends a request and gives its response, whatever its status. |
| [`TagHeader`][pashe.web.TagHeader] | [Cache headers -> Tag responses for a CDN](../integrations/http-caching/cache-headers.md#tag-responses-for-a-cdn) | The header that names the tags of a response for a CDN, which purges a tag by it. |
| [`Values`][pashe.Values] | [Django -> What each method of Django does](../integrations/frameworks/django.md#what-each-method-of-django-does) | Values of one type and one policy, found by keys of yours. |
| [`wsgi()`][pashe.wsgi] | [Flask](../integrations/frameworks/flask.md) | WSGI. |
