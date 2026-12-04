# Types

A cached function has the same type as the function it caches. Your type checker sees the same
parameters and the same result. A stored result comes back as its type when the codec can rebuild
it. The default codec, [`JSONCodec`][pashe.codecs.JSONCodec], gives back what JSON holds, so a
`TypedDict` works as it is.

## Basic usage

Annotate what your function returns, and a hit gives it back as that type:

=== "Sync"

    ```python hl_lines="5-6 28 36-37"
    --8<-- "caching_functions/types_sync.py"

    --8<-- "caching_functions/types_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-8 31 39-40"
    --8<-- "caching_functions/types_async.py"

    --8<-- "caching_functions/types_async.use"
    ```

## How it works

Your function's return annotation tells pashe what type to decode a stored result as. For a batch,
it's the type of the values in the `dict` it returns. The codec does the decoding, so the codec
decides which types come back whole. [Codecs](index.md#choosing-a-codec) lists them.

!!! warning "No annotation, no type back"

    If your function has no return annotation, or part of its type is `Any`, a hit gets whatever the codec reads on its
    own: for example, a list instead of a tuple under `JSONCodec`.

## Types a codec refuses

What if the codec would give your type back as something else? pashe tells you in one of two places:

- **When you decorate**, for what the type alone shows. A dataclass under `JSONCodec` raises
  [`InvalidOptionsError`][pashe.errors.InvalidOptionsError], and the error names the codecs that can rebuild it.
- **On the first result it stores**, for what lies inside, such as the tuples of `list[tuple[int, int]]` or the `int`
  keys of `dict[int, str]`. pashe reads the result back, and when it comes back different, it isn't stored: your call
  gets it as without a cache, and `on_error` gets a [`CodecError`][pashe.errors.CodecError].

The first result that comes back as it went in, and isn't empty, settles it: pashe reads back no result of the function
after it. So a miss returns the result your function returned, and a hit returns the same thing.

!!! warning "A result that isn't stored makes no noise"

    Every call loads, and only `on_error` hears of it. Give the cache a [`LoggingHook`](../../hooks/logging.md) to see
    it.

## Conversion table

"yes" is a hit that gives back an equal value of the same type. "refused" is an error when you decorate. "not stored"
decorates, but the first result doesn't come back as it went in, so it isn't stored: every call loads, and `on_error`
gets a `CodecError`. A type inside a list or a dict that a codec can't give back is "not stored" too.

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
| `Path`, `IPv4Address` and the other addresses | refused | refused | not stored | not stored | yes | yes |
| `msgspec.Struct` | refused | refused | yes | yes | refused | yes |
| class of attrs | refused | refused | yes | yes | refused | yes |
| pydantic model | refused | refused | not stored | not stored | yes | yes |
| object of SQLAlchemy or Django | refused | refused | not stored | not stored | refused | yes, without its session: see [ORM objects](#orm-objects) |
| any other class | refused | refused | not stored | not stored | refused | yes |

## ORM objects

An object of SQLAlchemy or Django belongs to the session that loaded it, and a cached result outlives the session. Only
`PickleCodec` stores one, with what was loaded; on a hit, an attribute that loads lazily, such as a relationship, has
no session to load from. Return plain data instead: build it from the row inside the session, as a dataclass, a
pydantic model or a `msgspec.Struct`, and take the codec that rebuilds it.

!!! failure "Don't: cache the object of a session"

    ```python hl_lines="5-7 34 38 43"
    --8<-- "mistakes/orm_object_wrong.py"

    --8<-- "mistakes/orm_object_wrong.use"
    ```

!!! success "Do: return plain data built in the session"

    ```python hl_lines="7-9 38 43 50"
    --8<-- "mistakes/orm_object_right.py"

    --8<-- "mistakes/orm_object_right.use"
    ```

## Imports under TYPE_CHECKING

The cache reads the return annotation when it decorates the function, so the type must exist at run time by then.
With `User` defined or imported above the function, `-> User` and `-> "User"` work, under
`from __future__ import annotations` too. The decorator raises `InvalidOptionsError` when `User` is imported only under
`if TYPE_CHECKING:`, or defined below the function.

!!! warning "Ruff moves the import for you"

    Its [flake8-type-checking rules](https://docs.astral.sh/ruff/rules/#flake8-type-checking-tc) put an import used only
    in annotations under `TYPE_CHECKING`. Keep the import of a cached function's result type at run time.

!!! failure "Don't: import the result type only for the type checker"

    ```python hl_lines="5-7 10 12 14"
    --8<-- "mistakes/type_checking_import_wrong.py"

    --8<-- "mistakes/type_checking_import_wrong.use"
    ```

    It fails as the function is decorated, when your app starts:

    ```text
    InvalidOptionsError: get_birthday is annotated with date, which is not defined yet: define or import it above get_birthday; a method that returns its own class takes the decorator after the class, as Node.load = cache(...)(Node.load)
    ```

!!! success "Do: import it at run time"

    ```python hl_lines="3 5-7 9"
    --8<-- "mistakes/type_checking_import_right.py"

    --8<-- "mistakes/type_checking_import_right.use"
    ```

## Type changes

An entry remembers the shape of its type: its classes, their fields and the fields' types. Say a
deploy adds a field or renames a class. The old entries then become misses, so a process never
decodes an entry into the wrong shape, and you have nothing to invalidate.

!!! note "During a rolling deploy"

    Old and new processes each treat the other's entries as misses and load.
