# Benchmarks

This page shows what a codec, a compressor and a cache call cost, and how a call compares with cashews and aiocache,
as measured by the repository's `benchmarks/`. Run them with `just bench`: it starts Redis in Docker, runs every
benchmark with pyperf, and prints these tables.

Your numbers will differ, but the ratios hold.

## The machine

| Part | This run |
| --- | --- |
| CPU | Intel Core i9-9900KF, 3.6 GHz, 8 cores, 16 threads |
| OS | Linux 7.3 (CachyOS) |
| Python | 3.15.1 |
| Redis | Redis 8.10, in Docker on the same machine |
| Libraries | msgspec 0.22, orjson 3.13, pydantic 2.14, cramjam 2.14, redis-py 8.1, cashews 7.6, aiocache 0.12 |
| How | the median of pyperf, over 6 processes each |

Times are in microseconds (us, a millionth of a second), and sizes are in bytes. In each column
the <span class="pashe-best">best</span> is green, the <span class="pashe-second">second</span> is
yellow and the <span class="pashe-worst">worst</span> is red. Lower is better in every table.

## What is stored

The codecs and compressors store a shop's products, in three sizes. One product is a small
entry. 100 products are a page or a list. 10 000 products are a big report, about the most you'd
want to cache.

```python
--8<-- "benchmarks/products.py"
```

## Codecs

Each codec encodes the products and decodes them back as the cached function's type. A codec
that rebuilds your types returns `list[Product]`; a plain JSON codec returns a list of `dict`s.

### Bytes

| Codec | 1 product | 100 products | 10 000 products |
| --- | ---: | ---: | ---: |
| `JSONCodec`, the default | <span class="pashe-second">117</span> | <span class="pashe-worst">11 715</span> | <span class="pashe-worst">1 212 405</span> |
| `OrjsonCodec` | <span class="pashe-second">117</span> | <span class="pashe-worst">11 715</span> | <span class="pashe-worst">1 212 405</span> |
| `MsgspecJSONCodec` | <span class="pashe-second">117</span> | <span class="pashe-worst">11 715</span> | <span class="pashe-worst">1 212 405</span> |
| `MsgspecMsgpackCodec` | <span class="pashe-best">87</span> | <span class="pashe-second">8 693</span> | <span class="pashe-second">908 509</span> |
| `PydanticCodec` | <span class="pashe-second">117</span> | <span class="pashe-worst">11 715</span> | <span class="pashe-worst">1 212 405</span> |
| `PickleCodec` | <span class="pashe-worst">198</span> | <span class="pashe-best">5 734</span> | <span class="pashe-best">588 868</span> |

### Encode, us

| Codec | 1 product | 100 products | 10 000 products |
| --- | ---: | ---: | ---: |
| `JSONCodec`, the default | 1.7 | 70 | 7 277 |
| `OrjsonCodec` | <span class="pashe-best">0.24</span> | <span class="pashe-best">10</span> | <span class="pashe-best">954</span> |
| `MsgspecJSONCodec` | <span class="pashe-second">0.32</span> | <span class="pashe-second">17</span> | 1 760 |
| `MsgspecMsgpackCodec` | 0.33 | 18 | <span class="pashe-second">1 684</span> |
| `PydanticCodec` | 0.81 | 61 | 6 403 |
| `PickleCodec` | <span class="pashe-worst">4.4</span> | <span class="pashe-worst">75</span> | <span class="pashe-worst">7 328</span> |

### Decode, us

| Codec | 1 product | 100 products | 10 000 products |
| --- | ---: | ---: | ---: |
| `JSONCodec`, the default | 1.6 | 87 | 10 116 |
| `OrjsonCodec` | <span class="pashe-best">0.56</span> | <span class="pashe-best">37</span> | <span class="pashe-best">5 034</span> |
| `MsgspecJSONCodec` | 0.62 | 44 | 6 025 |
| `MsgspecMsgpackCodec` | <span class="pashe-second">0.59</span> | <span class="pashe-second">40</span> | <span class="pashe-second">5 706</span> |
| `PydanticCodec` | 1.4 | <span class="pashe-worst">96</span> | <span class="pashe-worst">13 827</span> |
| `PickleCodec` | <span class="pashe-worst">5</span> | 78 | 9 723 |

## Compressors

Each compressor shrinks the products, encoded as MessagePack, and restores them. One product
actually grows: the format's header outweighs what it saves. That's why a compressor leaves a
value under its `min_bytes` as it is.

### Bytes

| Compressor | 1 product | 100 products | 10 000 products |
| --- | ---: | ---: | ---: |
| none, as MessagePack | <span class="pashe-best">87</span> | <span class="pashe-worst">8 693</span> | <span class="pashe-worst">908 509</span> |
| `ZstdCompressor(level=3)` | 96 | <span class="pashe-best">631</span> | <span class="pashe-best">54 034</span> |
| `LZ4Compressor()` | <span class="pashe-second">92</span> | 1 707 | 161 146 |
| `GzipCompressor(level=1)` | <span class="pashe-worst">105</span> | 958 | <span class="pashe-second">83 574</span> |
| `GzipCompressor(level=6)` | <span class="pashe-worst">105</span> | <span class="pashe-second">844</span> | 91 126 |

### Compress, us

| Compressor | 1 product | 100 products | 10 000 products |
| --- | ---: | ---: | ---: |
| `ZstdCompressor(level=3)` | <span class="pashe-second">4</span> | <span class="pashe-second">16</span> | <span class="pashe-second">878</span> |
| `LZ4Compressor()` | <span class="pashe-best">0.59</span> | <span class="pashe-best">3.8</span> | <span class="pashe-best">503</span> |
| `GzipCompressor(level=1)` | 4.7 | 21 | 1 826 |
| `GzipCompressor(level=6)` | <span class="pashe-worst">4.7</span> | <span class="pashe-worst">56</span> | <span class="pashe-worst">4 805</span> |

### Decompress, us

| Compressor | 1 product | 100 products | 10 000 products |
| --- | ---: | ---: | ---: |
| `ZstdCompressor(level=3)` | <span class="pashe-worst">0.71</span> | <span class="pashe-second">6.5</span> | <span class="pashe-second">412</span> |
| `LZ4Compressor()` | <span class="pashe-best">0.32</span> | <span class="pashe-best">1.9</span> | <span class="pashe-best">177</span> |
| `GzipCompressor(level=1)` | 0.65 | <span class="pashe-worst">9</span> | <span class="pashe-worst">797</span> |
| `GzipCompressor(level=6)` | <span class="pashe-second">0.63</span> | 8.6 | 730 |

## A cached call

A cached function with one argument returns a small `TypedDict`, over each `Cache` backend. A
hit is answered from the cache; a miss runs the function and stores what it returned.

### One call, us

| Backend | Hit | Miss |
| --- | ---: | ---: |
| `MemoryBackend` | <span class="pashe-best">16</span> | <span class="pashe-best">27</span> |
| `SQLiteBackend` | <span class="pashe-second">32</span> | <span class="pashe-second">72</span> |
| `RedisBackend` | <span class="pashe-worst">110</span> | <span class="pashe-worst">216</span> |

Over Redis, most of a call's time goes to its round trips: one for a hit and two for a miss.
See [What a call costs](cost.md). A near cache answers a hit from memory; see
[NearCacheBackend](../concepts/backends/near-cache-backend/index.md).

### Tags, a hook and a batch

The hit of a function with two tags and a hook takes 21 us over `MemoryBackend`, 5 us more than one without. A batch of
100 keys takes 641 us for a hit, 6.4 us a key, and 1 160 us for a miss.

## Against other libraries

The same async function, cached with a TTL by each library in its plain way, over memory and over Redis.

### Over memory, us

| Library | Hit | Miss |
| --- | ---: | ---: |
| `pashe` | <span class="pashe-second">16</span> | <span class="pashe-second">31</span> |
| `cashews` | <span class="pashe-worst">36</span> | <span class="pashe-worst">46</span> |
| `aiocache` | <span class="pashe-best">6.2</span> | <span class="pashe-best">15</span> |

aiocache keeps the object itself in memory; pashe encodes it to bytes and checks the versions of its tags, as it does
over Redis, so a cache in memory behaves as the one it stands in for in tests.

### Over Redis, us

| Library | Hit | Miss |
| --- | ---: | ---: |
| `pashe` | <span class="pashe-second">140</span> | <span class="pashe-second">259</span> |
| `cashews` | <span class="pashe-worst">170</span> | <span class="pashe-worst">307</span> |
| `aiocache` | <span class="pashe-best">102</span> | <span class="pashe-best">210</span> |

pashe asks Redis once for a hit and twice for a miss; the rest of its time is work in the process: the codec, the
versions of the tags and the hooks.
