# Default key

Without `key=`, the key is the module and the function's qualified name, then each argument as
its name and its `repr`, `name=repr`, joined by `:`. The names tell which part is which when you
look at the keys in Redis. Each call below shows its key.

!!! abstract "API Reference"

    [`key`][pashe.Cache.__call__(key)]

They come from a cache with `prefix="shop:"` and functions in the file `app/users.py`, the module `app.users`.

=== "Sync"

    ```python title="app/users.py" hl_lines="29 32 38 45"
    --8<-- "caching_functions/default_key_sync.py"


    --8<-- "caching_functions/default_key_sync.use"
    ```

=== "Async"

    ```python title="app/users.py" hl_lines="35 41 48"
    --8<-- "caching_functions/default_key_async.py"


    --8<-- "caching_functions/default_key_async.use"
    ```

## Arguments

- pashe binds the arguments to the signature first. So a positional call and a keyword call share
  a key, and a default value goes in the key as if you'd passed it.
- A string is quoted by its `repr`, so `get_page(1, "2")` and `get_page(1, 2)` don't share a key.
- A method's `self` and `cls` are left out, so all instances share an entry for the same
  arguments.
- An argument must be `str`, `int`, `float`, `bool`, `None`, `date`, `time`, `datetime`, `UUID`,
  `Decimal` or an enum of those. Anything else raises `TypeError` when you call the function:
  `argument 'filters' is a dict: pass key= with a template to name it, or to hash it, such as
  "{filters:blake2b}"`.

## Renames

The default key holds the function's name and module. After a deploy that renames or moves
it, its old entries become misses and expire with their TTL. A [template](template.md) survives a
rename, and is shorter in the backend too.
