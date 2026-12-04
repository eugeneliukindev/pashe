"""The errors of pashe: what they say, and that they cross processes as they are."""

from __future__ import annotations

import pickle

import pytest

from pashe.errors import (
    CircuitOpenError,
    EntryTooLargeError,
    LoadLimitError,
    LoadTimeoutError,
    LockLoss,
    LockLostError,
    LockTimeoutError,
    NotFoundError,
    PasheError,
    RateLimitedError,
)


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(NotFoundError("user:1"), id="not-found"),
        pytest.param(LockLostError("report", LockLoss.EXPIRED), id="lock-lost"),
        pytest.param(LockTimeoutError("report", 5.0), id="lock-timeout"),
        pytest.param(LoadTimeoutError("user:1", 2.0), id="load-timeout"),
        pytest.param(CircuitOpenError(3), id="circuit-open"),
        pytest.param(LoadLimitError(), id="load-limit"),
        pytest.param(EntryTooLargeError(2048, 1024), id="entry-too-large"),
        pytest.param(EntryTooLargeError(None, None), id="entry-too-large-of-unknown-size"),
        pytest.param(RateLimitedError(1.5), id="rate-limited"),
    ],
)
def test_an_error_keeps_its_fields_and_its_message_through_pickle(error: PasheError) -> None:
    copied = pickle.loads(pickle.dumps(error))  # noqa: S301 - our own bytes

    assert type(copied) is type(error)
    assert vars(copied) == vars(error)
    assert str(copied) == str(error)
