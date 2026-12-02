from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, final, override

from pashe.hooks import Hook

if TYPE_CHECKING:
    from pashe.hooks import CallEvent, CircuitEvent, ErrorEvent, NearClearEvent, NearReadEvent, RateLimitEvent


@final
class Hooks(Hook):
    __slots__ = ("_hooks", "_key_prefix")

    def __init__(self, hooks: list[Hook] | tuple[Hook, ...], *, key_prefix: str = "") -> None:
        """The hooks argument of a public class, checked here, where every one of them comes in.

        ``key_prefix``: of a cache, put in front of the keys of failures, so the hooks see them as the
        backend keeps them.
        """
        self._hooks = tuple(hooks)
        self._key_prefix = key_prefix

    @property
    def empty(self) -> bool:
        """Whether there is nobody to tell."""
        return not self._hooks

    @override
    def on_call(self, event: CallEvent, /) -> None:
        for hook in self._hooks:
            hook.on_call(event)

    @override
    def on_error(self, event: ErrorEvent, /) -> None:
        if self._key_prefix and event.key:
            event = dataclasses.replace(event, key=self._key_prefix + event.key)
        for hook in self._hooks:
            hook.on_error(event)

    @override
    def on_rate_limit(self, event: RateLimitEvent, /) -> None:
        for hook in self._hooks:
            hook.on_rate_limit(event)

    @override
    def on_near_read(self, event: NearReadEvent, /) -> None:
        for hook in self._hooks:
            hook.on_near_read(event)

    @override
    def on_near_clear(self, event: NearClearEvent, /) -> None:
        for hook in self._hooks:
            hook.on_near_clear(event)

    @override
    def on_circuit(self, event: CircuitEvent, /) -> None:
        for hook in self._hooks:
            hook.on_circuit(event)
