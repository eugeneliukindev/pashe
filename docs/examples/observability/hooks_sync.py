# --8<-- [start:show]
from typing import override

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.hooks import Failure, Hook, Outcome

outcomes: list[Outcome] = []  # your metrics and logs, such as a counter and a logger
failures: list[Failure] = []


class Metrics(Hook):
    @override
    def on_call(self, outcome: Outcome, /) -> None:
        outcomes.append(outcome)  # such as a counter by outcome.name and outcome.status

    @override
    def on_error(self, failure: Failure, /) -> None:
        failures.append(failure)  # failure.operation, failure.key and failure.error


cache = Cache(MemoryBackend(), hooks=[Metrics()])
# --8<-- [end:show]
