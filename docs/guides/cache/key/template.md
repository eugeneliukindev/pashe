# Template

When a key has to survive a rename, or another service reads it, use a template. `key=` is a
`str.format` template over the arguments by name. A field can reach into an argument and take a
format spec.

!!! abstract "API Reference"

    [`key`][pashe.Cache.__call__(key)]

=== "Sync"

    ```python title="app/users.py" hl_lines="29 32 38 47 53"
    --8<-- "caching_functions/template_key_sync.py"


    --8<-- "caching_functions/template_key_sync.use"
    ```

=== "Async"

    ```python title="app/users.py" hl_lines="35 41 50 56"
    --8<-- "caching_functions/template_key_async.py"


    --8<-- "caching_functions/template_key_async.use"
    ```

## Fields

A field puts in the value's text, the way `str.format` does: no quotes, so `{lang}` is `ru`. It
only takes values whose text is the same in every process: `str`, `int`, `float`, `bool`, `None`,
`date`, `time`, `datetime`, `UUID`, `Decimal` and enums of those.

Any other value raises `TypeError` when you call the function. Why? An object's text may be its
memory address, and a set's order differs between processes. Each call or each process would then
store its own entry. Name a plain part of the value, such as `{user.id}`, or
[hash it](digests.md).

!!! warning "A template names everything the result depends on"

    With `key="orders"` on `get_orders(user_id)`, all users share one entry, and the second user
    gets the first user's orders. A key holds what the template names and nothing else.

## Separators

A template puts a value in the key as it is. With `key="doc:{owner}:{name}"`, the calls
`("a:b", "c")` and `("a", "b:c")` share one entry. If a part comes from users and may hold the
separator, hash it, such as `{name:blake2b}`, so each call gets its own key.

## Checks

pashe checks a template when you decorate the function. Each of these raises
`InvalidOptionsError` right away:

1. A field that isn't a parameter, such as `{usr_id}` for `user_id`.
2. An unknown digest, such as `{query:hsah}`.
3. `hmac` on a cache without `key_secret`.
