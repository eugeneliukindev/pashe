"""Breakers: decide whether a call may reach the server of a backend.

A backend or a bus takes one as ``breaker``. CircuitBreaker skips the server for a while after it
failed several times in a row, so a server that is down costs no wait per call. Give one breaker to
everything over one server, so all skip it together. Subclass Breaker for a policy of your own.
"""

from pashe._internal.breakers import Breaker, CircuitBreaker, NoOpBreaker

__all__ = [
    "Breaker",
    "CircuitBreaker",
    "NoOpBreaker",
]
