"""The unit tests: over memory alone, with no I/O; what each backend does is the contract tests' to tell."""

from __future__ import annotations

import pytest


@pytest.fixture(params=[pytest.param("memory", id="memory")])
def store(request: pytest.FixtureRequest) -> str:
    """Memory, which every backend keeps to by the contract tests: a behavior of the cache holds over each one."""
    return str(request.param)
