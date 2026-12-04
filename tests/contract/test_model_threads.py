"""Random runs of calls on a sync backend agree with the model of the contract."""

from __future__ import annotations

from typing import TYPE_CHECKING

from hypothesis.stateful import run_state_machine_as_test

from tests.contract.model import CHECKS, model_of

if TYPE_CHECKING:
    from pashe.backends import Backend


def test_a_backend_keeps_its_contract_in_any_order_of_calls(backend: Backend) -> None:
    run_state_machine_as_test(model_of(backend), settings=CHECKS)
