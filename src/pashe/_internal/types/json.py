"""Which return types a codec of JSON reads back as they were written, as far as the type alone tells."""

from __future__ import annotations

import inspect
import types
from typing import Annotated, Any, Final, Literal, NewType, TypeAliasType, Union, get_args, get_origin, is_typeddict

from pashe.errors import InvalidOptionsError

# Any and object promise no type, so whatever JSON gives back is it.
_JSON_TYPES: Final = frozenset((dict, list, str, int, float, bool, types.NoneType, Any, object))
_JSON_VALUES: Final = (dict, list, str, int, float, bool, types.NoneType)
_UNIONS: Final = (types.UnionType, Union)  # the origins of X | Y and of Optional[X] before 3.14


def validate_json_type(codec_name: str, form: object) -> None:
    """Refuse a return type JSON reads back as another one, such as a dataclass as a dict.

    Only the type itself, and each member of a union: what lies inside a list or a dict is not checked here.
    """
    if isinstance(form, TypeAliasType):
        validate_json_type(codec_name, form.__value__)
        return
    if isinstance(form, NewType):
        validate_json_type(codec_name, form.__supertype__)
        return

    origin = get_origin(form)
    if origin is Annotated:
        validate_json_type(codec_name, get_args(form)[0])
        return
    if origin in _UNIONS:
        for member in get_args(form):
            validate_json_type(codec_name, member)
        return

    kind = form if origin is None else origin
    if origin is Literal or not inspect.isclass(kind) or is_typeddict(kind) or kind in _JSON_TYPES:
        return
    # a class one of them is, such as Sequence, which a list is
    if not any(issubclass(read, kind) for read in _JSON_VALUES):  # pyrefly: ignore[implicit-any-type-argument]  # the classes issubclass takes, not a type to parameterize
        msg = (
            f"{codec_name} reads {kind.__name__} back as another type: return dict, list, str, numbers,"
            " bool or None, or give the cache MsgspecJSONCodec or PydanticCodec, which rebuild it"
        )
        raise InvalidOptionsError(msg)
