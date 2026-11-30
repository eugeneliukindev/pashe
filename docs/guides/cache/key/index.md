# key

A call's key names its entry in the backend. It's the cache's `prefix`, followed by the
function's key: either the default key, or the [`key`][pashe.Cache.__call__(key)] template filled
in with the arguments.

!!! abstract "API Reference"

    [`Cache.__call__`][pashe.Cache.__call__] -
    [`Cache.fill`][pashe.Cache.fill]

## Which key to take

- [Default key](default.md): the name of the function and its arguments.
- [Template](template.md): a name you give, which survives a rename.
- [Digests](digests.md): an argument too long or too private for a key.
- [`fill`](fill.md): the key of a call, for your own use.
