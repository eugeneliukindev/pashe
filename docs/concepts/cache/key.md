# Keys

```python
from pashe import AsyncCache, Cache
```

[`key`][pashe.Cache.__call__(key)] names the entry of a call in the backend.

## Basic usage

Give a template over the arguments:

=== "Sync"

    ```python hl_lines="1"
    @cache(ttl=300, key="user:{user_id}")
    def get_user(user_id: int) -> dict:
        return fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

=== "Async"

    ```python hl_lines="1"
    @cache(ttl=300, key="user:{user_id}")
    async def get_user(user_id: int) -> dict:
        return await fetch_one("SELECT id, name FROM users WHERE id = ?", user_id)
    ```

## How it works

Each call fills the template: `get_user(1)` and `get_user(user_id=1)` are both under `user:1`, and `get_user(2)` under
`user:2`. A cache with a `prefix` puts it before the key. Without `key=`, pashe makes one of the function's name and its
arguments: see [Default key](#default-key).

## Template

`key=` is a `str.format` template over the arguments by name. A field can reach into an argument and take a format
spec. Use one when a key has to survive a rename, or another service reads it.

=== "Sync"

    ```python title="app/users.py" hl_lines="4-5 29 35 41 47 53"
    --8<-- "caching_functions/template_key_sync.py"

    --8<-- "caching_functions/template_key_sync.use"
    ```

=== "Async"

    ```python title="app/users.py" hl_lines="6-7 32 38 44 50 56"
    --8<-- "caching_functions/template_key_async.py"

    --8<-- "caching_functions/template_key_async.use"
    ```

### Fields

A field puts in the value's text, the way `str.format` does: no quotes, so `{lang}` is `ru`. It
only takes values whose text is the same in every process: `str`, `int`, `float`, `bool`, `None`,
`date`, `time`, `datetime`, `UUID`, `Decimal` and enums of those.

Any other value raises `TypeError` when you call the function. Why? An object's text may be its
memory address, and a set's order differs between processes. Each call or each process would then
store its own entry. Name a plain part of the value, such as `{user.id}`, or
[hash it](#digests).

!!! warning "A template names everything the result depends on"

    With `key="orders"` on `get_orders(user_id)`, all users share one entry, and the second user
    gets the first user's orders. A key holds what the template names and nothing else.

### Separators

A template puts a value in the key as it is.

!!! warning "A value that holds the separator meets another key"

    With `key="doc:{owner}:{name}"`, the calls `("a:b", "c")` and `("a", "b:c")` share one entry. If a part comes from
    users and may hold the separator, hash it, such as `{name:blake2b}`, so each call gets its own key.

### Checks

pashe checks a template when you decorate the function. Each of these raises
`InvalidOptionsError` right away:

1. A field that isn't a parameter, such as `{usr_id}` for `user_id`.
2. An unknown digest, such as `{query:hsah}`.
3. `hmac` on a cache without `hmac_key`.

!!! failure "Don't: name a field that is no parameter"

    ```python hl_lines="1-2 4 6"
    --8<-- "mistakes/key_unknown_field_wrong.py"

    --8<-- "mistakes/key_unknown_field_wrong.use"
    ```

    ```text
    InvalidOptionsError: 'user:{id}' names {id}: app.get_user has no such parameter
    ```

!!! success "Do: name the parameter"

    ```python hl_lines="1-2 4 7"
    --8<-- "mistakes/key_unknown_field_right.py"

    --8<-- "mistakes/key_unknown_field_right.use"
    ```

## Default key

Without `key=`, the key is the module and the function's qualified name, then each argument as
its name and its `repr`, `name=repr`, joined by `:`. The names tell which part is which when you
look at the keys in Redis. Each call below shows its key.

They come from a cache with `prefix="shop:"` and functions in the file `app/users.py`, the module `app.users`.

=== "Sync"

    ```python title="app/users.py" hl_lines="4-5 29 33 39 45"
    --8<-- "caching_functions/default_key_sync.py"

    --8<-- "caching_functions/default_key_sync.use"
    ```

=== "Async"

    ```python title="app/users.py" hl_lines="6-7 32 36 42 48"
    --8<-- "caching_functions/default_key_async.py"

    --8<-- "caching_functions/default_key_async.use"
    ```

!!! failure "Don't: cache a lambda with no key"

    ```python hl_lines="1-2 4 6"
    --8<-- "mistakes/lambda_without_key_wrong.py"

    --8<-- "mistakes/lambda_without_key_wrong.use"
    ```

    ```text
    InvalidOptionsError: app.<lambda> is a lambda, and every lambda of its module would share its keys: pass key=
    ```

!!! success "Do: give it a key of its own"

    ```python hl_lines="1-2 4-5"
    --8<-- "mistakes/lambda_without_key_right.py"

    --8<-- "mistakes/lambda_without_key_right.use"
    ```

### Arguments

- pashe binds the arguments to the signature first. So a positional call and a keyword call share
  a key, and a default value goes in the key as if you'd passed it.
- A string is quoted by its `repr`, so `get_page(1, "2")` and `get_page(1, 2)` don't share a key.
- A method's `self` and `cls` are left out, so all instances share an entry for the same
  arguments, as [Caching methods](cached.md#caching-methods) shows.
- An argument must be `str`, `int`, `float`, `bool`, `None`, `date`, `time`, `datetime`, `UUID`,
  `Decimal` or an enum of those. Anything else raises `TypeError` when you call the function:
  `argument 'filters' is a dict: pass key= with a template to name it, or to hash it, such as
  "{filters:blake2b}"`.

### Renames

!!! tip "A template survives a rename"

    The default key holds the function's name and module. After a deploy that renames or moves it, its old entries
    become misses and expire with their TTL. A [template](#template) keeps them, and is shorter in the backend too.

## Digests

Some arguments shouldn't go in a key as they are: they're too long, they have no plain form, or
they must not be readable in the backend. Put a digest of them in the key instead.

| Template | Puts in the key | For |
| --- | --- | --- |
| `{query:blake2b}` | 128 bits of BLAKE2b | an argument too long for a key, or with no plain form, such as a dict of filters |
| `{query:sha256}` | 128 bits of SHA-256 | an argument too long for a key, or with no plain form, where only FIPS algorithms are allowed |
| `{email:hmac}` | 128 bits of HMAC-SHA256 under `hmac_key` | data that must not be readable in the backend |

=== "Sync"

    ```python title="app/users.py" hl_lines="5-6 23 32"
    --8<-- "caching_functions/digest_keys_sync.py"

    --8<-- "caching_functions/digest_keys_sync.use"
    ```

=== "Async"

    ```python title="app/users.py" hl_lines="7-8 26 35"
    --8<-- "caching_functions/digest_keys_async.py"

    --8<-- "caching_functions/digest_keys_async.use"
    ```

### Keep personal data unreadable

`hmac` needs the cache's [`hmac_key`][pashe.Cache(hmac_key)], 16 bytes or more.

!!! warning "A plain digest doesn't hide data"

    Someone can find an email from its digest by hashing a list of emails. For personal data, use
    `hmac`: without the secret, the digest tells nothing.

### Canonical JSON

A digest hashes the value as canonical JSON, so equal values give one key in every process: in the example above, a set
in another order gets the same key.

??? info "What canonical JSON holds"

    - `str`, `int`, `float`, `bool`, `None`, lists and tuples, as JSON does;
    - a dict with its keys sorted, and a set or a frozenset with its items sorted;
    - a dataclass, as the dict of its fields;
    - an enum as its value, `date`, `time` and `datetime` as ISO 8601, `UUID` and `Decimal` as text.

    Any other value raises `TypeError`, and so does a dataclass whose fields point back to it:
    `cannot hash a User into a key`.

The template's other parts stay readable, and `delete` and `set` find the entry the way calls do.

!!! warning "An ORM object doesn't go in a key"

    A SQLAlchemy model, or one from another ORM, has no plain form: its relationships are queries
    to the database, and they may point back to it. Put its id in the key, `key="orders:{user.id}"`.
    Better yet, pass the id itself to the cached function: `get_orders(user_id: int)`.

## Find the key of a call

[`cache.format`][pashe.Cache.format] fills in a template the way the cache does, digests too.
Use it to find an entry yourself, such as with `redis-cli`.

=== "Sync"

    ```python hl_lines="4-5 22 25 31"
    --8<-- "caching_functions/digests_sync.py"

    --8<-- "caching_functions/digests_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-7 25 28 34"
    --8<-- "caching_functions/digests_async.py"

    --8<-- "caching_functions/digests_async.use"
    ```
