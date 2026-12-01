# Custom codec

- API: [`Codec`][pashe.codecs.Codec]
  { .pashe-api }

Need a format none of these writes? Subclass `Codec`. Its
[`validate`][pashe.codecs.Codec.validate] refuses a type it can't give back, right when you
decorate the function. Without it, you only find a wrong type when a value is read.

=== "Sync"

    ```python hl_lines="49"
    --8<-- "codecs/custom_sync.py"

    --8<-- "codecs/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="52"
    --8<-- "codecs/custom_async.py"

    --8<-- "codecs/custom_async.use"
    ```
