# Security

What pashe protects in a cache, and what it leaves to you.

## Pickle

Unpickling runs code that the bytes choose. So anyone who can write to Redis could run code in
every process that reads from it.

That's why `PickleCodec` signs every value with HMAC-SHA256 under its secret. If a value's
signature doesn't match, you get a `CodecError`, and the value is never unpickled. To change the secret, see
[`old_secrets`](../concepts/cache/codecs/pickle.md#change-the-secret).

!!! danger "Keep the secret out of Redis"

    Whoever reads the secret can sign a value that runs code in your processes. Use the same secret in every process.

### Decompression

The signature is checked after the compressor has decompressed the value, and decompression has
no limit. So anyone who can write to Redis can still make a reader decompress a few kilobytes
into gigabytes.

!!! warning "Let only your own services write to Redis"

    Or give the cache a [cipher](../concepts/cache/ciphers/index.md): it refuses such a value before it is
    decompressed.

## Personal data

Anyone who can run `SCAN` or `MONITOR` on Redis sees your keys, and keys end up in Redis logs.

!!! danger "An email in a key is stored in the clear"

    An email, a phone number or a token in a key is personal data anyone with Redis can read. Put it in a template as
    `{email:hmac}`: see [Keep personal data unreadable](../concepts/cache/key.md#keep-personal-data-unreadable).

Keep the `hmac_key` out of Redis, and use the same one in every process. If you change it, every such key becomes a
miss, which is safe.

## Encryption

A [cipher](../concepts/cache/ciphers/index.md) encrypts the values. `AESCipher` uses AES-256-GCM-SIV of the
`cryptography` package, with a key made from your secret by HMAC-SHA256 and 12 random bytes for each value. AES-GCM-SIV
stays safe if two of them are ever the same, which plain AES-GCM does not.

The key of the entry, with the prefix of the cache, is authenticated with the value: one moved to another key is a miss.
The header of an entry is neither hidden nor authenticated, so whoever can write to Redis can still delete an entry, put
back an older one of the same key, change its TTL, or store that there's "no such data".

## HTTP caching

`CacheHeadersMiddleware` sends `Cache-Control: private` by default.

!!! danger "Share only responses that are the same for everyone"

    Cached data can belong to one user, and `Sharing.PUBLIC` or a CDN would let shared caches and proxies hand it to
    someone else.

The ETag is a hash of the response body, so a `304` is correct whatever else the response holds.
It never mixes up two users on its own, since each user's body differs.

## Rate limits

By default, a failing backend lets a rate-limited call through, so a Redis outage doesn't take
your service down.

!!! warning "Guard logins with `fail_open=False`"

    For limits that guard against abuse, such as logins, an outage would lift the limit. With `fail_open=False` the
    call raises `BackendError` instead.

!!! warning "Behind a proxy, every client has the proxy's address"

    You choose the key of a limit. Take the client from a header your proxy sets, not from the connection.

## Shared Redis

Services that share a Redis don't see each other's entries when each cache has a
[prefix of its own](../concepts/cache/index.md#share-one-redis-between-services).

## Reporting a vulnerability

Report it privately, through [a security advisory](https://github.com/eugeneliukindev/pashe/security/advisories/new) of
the repository, not in an issue.
