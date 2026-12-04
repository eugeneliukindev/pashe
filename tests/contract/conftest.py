"""The contract runs over every store, and a near cache over memory, on each side."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.harness.stores import STORE_PARAMS

if TYPE_CHECKING:
    from pashe.backends import AsyncBackend, Backend
    from tests.harness.helpers import NewAsyncBackend, NewBackend


@pytest.fixture(params=[*STORE_PARAMS, pytest.param("near", id="near-over-memory")])
def store(request: pytest.FixtureRequest) -> str:
    """Every store, and a near cache over memory."""
    return str(request.param)


@pytest.fixture
def async_backend(new_async_backend: NewAsyncBackend) -> AsyncBackend:
    """An empty async backend of the store of the test."""
    return new_async_backend()


@pytest.fixture
def backend(new_backend: NewBackend) -> Backend:
    """An empty backend of the store of the test."""
    return new_backend()
