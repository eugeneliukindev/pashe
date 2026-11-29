from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, final, override

from pashe._internal.checks import validate_item_types, validate_type
from pashe.hooks import Hook

if TYPE_CHECKING:
    from pashe.hooks import Circuit, Failure, NearRead, Outcome, RateLimitDecision


@final
class Hooks(Hook):
    __slots__ = ("_hooks", "_key_prefix")

    def __init__(self, hooks: list[Hook] | tuple[Hook, ...], *, key_prefix: str = "") -> None:
        """The hooks argument of a public class, checked here, where every one of them comes in.

        ``key_prefix``: of a cache, put in front of the keys of outcomes and failures, so the hooks see
        them as the backend keeps them.
        """
        validate_type("hooks", hooks, list | tuple)  # pyrefly: ignore[implicit-any-type-argument] - isinstance takes it bare
        validate_item_types("hooks", hooks, Hook)

        self._hooks = tuple(hooks)
        self._key_prefix = key_prefix

    @override
    def on_call(self, outcome: Outcome, /) -> None:
        if self._key_prefix:
            outcome = dataclasses.replace(outcome, key=self._key_prefix + outcome.key)
        for hook in self._hooks:
            hook.on_call(outcome)

    @override
    def on_error(self, failure: Failure, /) -> None:
        if self._key_prefix and failure.key:
            failure = dataclasses.replace(failure, key=self._key_prefix + failure.key)
        for hook in self._hooks:
            hook.on_error(failure)

    @override
    def on_rate_limit(self, decision: RateLimitDecision, /) -> None:
        for hook in self._hooks:
            hook.on_rate_limit(decision)

    @override
    def on_near_read(self, read: NearRead, /) -> None:
        for hook in self._hooks:
            hook.on_near_read(read)

    @override
    def on_near_flush(self) -> None:
        for hook in self._hooks:
            hook.on_near_flush()

    @override
    def on_circuit(self, circuit: Circuit, /) -> None:
        for hook in self._hooks:
            hook.on_circuit(circuit)
