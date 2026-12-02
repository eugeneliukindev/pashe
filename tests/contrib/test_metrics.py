"""The metrics of OpenTelemetry and of Prometheus, the same scenario read from each, and the events of spans."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import HistogramDataPoint, InMemoryMetricReader, NumberDataPoint
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry

from pashe import Cache, RateLimiter
from pashe.backends import MemoryBackend, NearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.buses import Invalidation
from pashe.contrib.opentelemetry import OpenTelemetryMetricsHook, OpenTelemetrySpanEventsHook
from pashe.contrib.prometheus import PrometheusMetricsHook
from pashe.errors import RateLimitedError
from pashe.limits import FixedWindow
from tests.harness.helpers import Clock, FailingMemoryBackend, MemoryBus, wait_subscribed

if TYPE_CHECKING:
    from pashe.hooks import Hook

_ERROR_TYPE = "pashe.errors.BackendError"


def test_opentelemetry_metrics_count_calls_loads_and_errors() -> None:
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")

    _scenario(OpenTelemetryMetricsHook(meter=meter))

    data = reader.get_metrics_data()
    assert data is not None
    points: dict[tuple[str, frozenset[tuple[str, object]]], float] = {}
    for metric in data.resource_metrics[0].scope_metrics[0].metrics:
        for point in metric.data.data_points:
            assert isinstance(point, HistogramDataPoint | NumberDataPoint)
            value = point.count if isinstance(point, HistogramDataPoint) else point.value
            points[metric.name, frozenset((point.attributes or {}).items())] = value
    assert points == {
        ("pashe.calls", frozenset({("pashe.function", _FUNCTION), ("pashe.status", "miss")})): 2,
        ("pashe.calls", frozenset({("pashe.function", _FUNCTION), ("pashe.status", "hit")})): 1,
        ("pashe.load.duration", frozenset({("pashe.function", _FUNCTION)})): 2,
        ("pashe.errors", frozenset({("pashe.operation", "get"), ("error.type", _ERROR_TYPE)})): 1,
        ("pashe.rate_limit.calls", frozenset({("pashe.rate_limit.result", "allowed")})): 1,
        ("pashe.rate_limit.calls", frozenset({("pashe.rate_limit.result", "refused")})): 1,
        ("pashe.near.reads", frozenset({("pashe.near.source", "shared")})): 2,
        ("pashe.near.reads", frozenset({("pashe.near.source", "local")})): 1,
        ("pashe.near.clears", frozenset()): 2,
        ("pashe.circuit.changes", frozenset({("pashe.circuit.state", "open")})): 1,
        ("pashe.circuit.changes", frozenset({("pashe.circuit.state", "closed")})): 1,
    }


def test_prometheus_metrics_count_calls_loads_and_errors() -> None:
    registry = CollectorRegistry()

    _scenario(PrometheusMetricsHook(registry=registry))

    def sample(name: str, **labels: str) -> float | None:
        return registry.get_sample_value(name, labels)

    assert sample("pashe_calls_total", pashe_function=_FUNCTION, pashe_status="miss") == 2
    assert sample("pashe_calls_total", pashe_function=_FUNCTION, pashe_status="hit") == 1
    assert sample("pashe_load_duration_seconds_count", pashe_function=_FUNCTION) == 2
    assert sample("pashe_errors_total", pashe_operation="get", error_type=_ERROR_TYPE) == 1
    assert sample("pashe_rate_limit_calls_total", pashe_rate_limit_result="allowed") == 1
    assert sample("pashe_rate_limit_calls_total", pashe_rate_limit_result="refused") == 1
    assert sample("pashe_near_reads_total", pashe_near_source="shared") == 2
    assert sample("pashe_near_reads_total", pashe_near_source="local") == 1
    assert sample("pashe_near_clears_total") == 2
    assert sample("pashe_circuit_changes_total", pashe_circuit_state="open") == 1
    assert sample("pashe_circuit_changes_total", pashe_circuit_state="closed") == 1


def test_opentelemetry_span_events_tell_the_span_of_calls_and_errors(clock: Clock) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    backend = FailingMemoryBackend()
    get_rate = Cache(backend, hooks=[OpenTelemetrySpanEventsHook()], clock=clock)(ttl=60, key="rate")(_rate)

    with provider.get_tracer("test").start_as_current_span("request"):
        get_rate()
        backend.down = True
        get_rate()

    (span,) = exporter.get_finished_spans()
    events = [(event.name, dict(event.attributes or {})) for event in span.events]
    call = {"pashe.function": _FUNCTION, "pashe.key": "rate", "pashe.status": "miss"}
    assert events[0] == ("pashe.call", call | {"pashe.fresh_seconds_left": 60.0})
    assert events[1][0] == "exception"
    assert events[1][1]["exception.type"] == _ERROR_TYPE
    assert (events[1][1]["pashe.operation"], events[1][1]["pashe.key"]) == ("get", "rate")
    assert events[2] == ("pashe.call", call)


def _rate() -> float:
    return 0.92


_FUNCTION = f"{_rate.__module__}.{_rate.__qualname__}"


def _scenario(hook: Hook) -> None:
    backend = FailingMemoryBackend()
    cache = Cache(backend, hooks=[hook])
    get_rate = cache(ttl=60)(_rate)
    get_rate()
    get_rate()
    limiter = RateLimiter(backend, hooks=[hook])
    limit = FixedWindow(calls=1, per=60, ban_for=60)
    limiter.count(limit, "ip")
    with contextlib.suppress(RateLimitedError):
        limiter.count(limit, "ip")
    backend.down = True
    get_rate()

    wire = MemoryBus()
    near = NearCacheBackend(MemoryBackend(), MemoryBackend(), invalidation=Invalidation(wire), hooks=[hook])
    wait_subscribed(near)
    near.set("k", b"v")
    near.get_many(["k", "missing"])
    near.get("k")
    wire.publish(None)

    clock = Clock()
    breaker = CircuitBreaker(max_failures=1, open_for=10, hooks=[hook], clock=clock)
    breaker.on_failure()
    clock.now += 10
    breaker.before_call()
    breaker.on_success()
