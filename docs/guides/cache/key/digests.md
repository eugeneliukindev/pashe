# Digests

Some arguments shouldn't go in a key as they are: they're too long, they have no plain form, or
they must not be readable in the backend. Put a digest of them in the key instead.

!!! abstract "API Reference"

    [`key`][pashe.Cache.__call__(key)] -
    [`key_secret`][pashe.Cache(key_secret)]

| Template | Puts in the key | For |
| --- | --- | --- |
| `{query:blake2b}` | 128 bits of BLAKE2b | an argument too long for a key, or with no plain form, such as a dict of filters |
| `{query:sha256}` | 128 bits of SHA-256 | the same, where only FIPS algorithms are allowed |
| `{email:hmac}` | 128 bits of HMAC-SHA256 under `key_secret` | data that must not be readable in the backend |

=== "Sync"

    ```python title="app/users.py" hl_lines="23 32"
    --8<-- "caching_functions/digest_keys_sync.py"


    --8<-- "caching_functions/digest_keys_sync.use"
    ```

=== "Async"

    ```python title="app/users.py" hl_lines="35"
    --8<-- "caching_functions/digest_keys_async.py"


    --8<-- "caching_functions/digest_keys_async.use"
    ```

## `key_secret`

`hmac` needs the cache's [`key_secret`][pashe.Cache(key_secret)], 16 bytes or more.

!!! warning "A plain digest doesn't hide data"

    Someone can find an email from its digest by hashing a list of emails. For personal data, use
    `hmac`: without the secret, the digest tells nothing.

## Canonical JSON

A digest hashes the value as canonical JSON, so equal values give one key in every process. The
second call passes the set in another order and still gets the same key, because a set is sorted
before hashing.

Canonical JSON holds:

- `str`, `int`, `float`, `bool`, `None`, lists and tuples, as JSON does;
- a dict with its keys sorted, and a set or a frozenset with its items sorted;
- a dataclass, as the dict of its fields;
- an enum as its value, `date`, `time` and `datetime` as ISO 8601, `UUID` and `Decimal` as text.

Any other value raises `TypeError`, and so does a dataclass whose fields point back to it:
`cannot hash a User into a key`. The template's other parts stay readable, and `delete` and
`set` find the entry the way calls do.

!!! warning "An ORM object doesn't go in a key"

    A SQLAlchemy model, or one from another ORM, has no plain form: its relationships are queries
    to the database, and they may point back to it. Put its id in the key, `key="orders:{user.id}"`.
    Better yet, pass the id itself to the cached function: `get_orders(user_id: int)`.
