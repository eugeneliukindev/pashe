# tags

Give the [`tags`][pashe.Cache.values(tags)] once, when you make the values. Each is a template, and
`{key}` is its only field. So `tags=["users", "user:{key}"]` gives the value of the key `1` the tags
`users` and `user:1`, and you never repeat a tag in `get` and `set`. Then
[`cache.invalidate_tags("user:1")`](../invalidation/tags.md) drops that value, and every cached
result with the tag `user:1` too.

!!! abstract "API Reference"

    [`tags`][pashe.Cache.values(tags)]

=== "Sync"

    ```python hl_lines="5"
    --8<-- "values/tags_sync.py"


    --8<-- "values/tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="5"
    --8<-- "values/tags_async.py"


    --8<-- "values/tags_async.use"
    ```
