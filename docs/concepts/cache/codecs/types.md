# Types

A cached function has the same type as the function it caches. Your type checker sees the same
parameters and the same result. A stored result comes back as its type when the codec can rebuild
it. The default codec, [`JSONCodec`][pashe.codecs.JSONCodec], gives back what JSON holds, so a
`TypedDict` works as it is.

Needs: a [codec](index.md), which a `Cache` has by default.

## Return annotation

=== "Sync"

    ```python hl_lines="36"
    --8<-- "caching_functions/types_sync.py"

    --8<-- "caching_functions/types_sync.use"
    ```

=== "Async"

    ```python hl_lines="39"
    --8<-- "caching_functions/types_async.py"

    --8<-- "caching_functions/types_async.use"
    ```

## Decoding

Your function's return annotation tells pashe what type to decode a stored result as. For a batch,
it's the type of the values in the `dict` it returns. The codec does the decoding, so the codec
decides which types come back whole. [Codecs](index.md#which-codec-to-take) lists them.

## Types a codec refuses

What if the codec would give your type back as something else? Then pashe refuses it when you
decorate the function, not when it first reads a result. For example, a dataclass under
`JSONCodec` raises [`InvalidOptionsError`][pashe.errors.InvalidOptionsError], and the error names
the codecs that can rebuild it.

A type the codec accepts comes back as it went in. So a miss returns the result your function
returned, and a hit returns the same thing.

## Conversion table

"yes" is a hit that gives back an equal value of the same type. "refused" is an error when you decorate.

| Return type | `JSONCodec` | `OrjsonCodec` | `MsgspecMsgpackCodec` | `MsgspecJSONCodec` | `PydanticCodec` | `PickleCodec` |
| --- | --- | --- | --- | --- | --- | --- |
| `str`, `int`, `float`, `bool`, `None` | yes | yes | yes | yes | yes | yes |
| `list`, `dict` with `str` keys, `TypedDict` | yes | yes | yes | yes | yes | yes |
| `dict` with other keys | refused | refused | yes | yes | yes | yes |
| `tuple`, `set` | refused | refused | yes | yes | yes | yes |
| `bytes` | refused | refused | yes | yes | yes | yes |
| `datetime`, `date`, `timedelta` | refused | refused | yes | yes | yes | yes |
| `Decimal`, `UUID`, `Enum` | refused | refused | yes | yes | yes | yes |
| dataclass, `NamedTuple` | refused | refused | yes | yes | yes | yes |
| `User \| None`, of a dataclass | refused | refused | yes | yes | yes | yes |
| `msgspec.Struct` | refused | refused | yes | yes | refused | yes |
| pydantic model | refused | refused | refused | refused | yes | yes |
| any other class | refused | refused | refused | refused | refused | yes |

## Missing annotations

If your function has no return annotation, or part of
its type is `Any`, a hit gets whatever the codec reads on its own: for example, a list instead of a
tuple under `JSONCodec`.

## Type changes

An entry remembers the shape of its type: its classes, their fields and the fields' types. Say a
deploy adds a field or renames a class. The old entries then become misses, so a process never
decodes an entry into the wrong shape. During a rolling deploy, old and new processes each treat
the other's entries as misses and load. See
[Core concepts](../../../concepts.md#types).
