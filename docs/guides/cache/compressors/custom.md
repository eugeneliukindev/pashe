# Custom compressor

Need an algorithm none of these has? Subclass [`Compressor`][pashe.compressors.Compressor] and write
[`compress`][pashe.compressors.Compressor.compress] and [`decompress`][pashe.compressors.Compressor.decompress]. Watch
its [`min_bytes`][pashe.compressors.Compressor.min_bytes]: it's `0` unless you set it, so your
compressor compresses every value, small ones too.

!!! abstract "API Reference"

    [`Compressor`][pashe.compressors.Compressor]

=== "Sync"

    ```python hl_lines="40"
    --8<-- "codecs/custom_compressor_sync.py"


    --8<-- "codecs/custom_compressor_sync.use"
    ```

=== "Async"

    ```python hl_lines="43"
    --8<-- "codecs/custom_compressor_async.py"


    --8<-- "codecs/custom_compressor_async.use"
    ```
