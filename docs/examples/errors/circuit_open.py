from pashe.breakers import CircuitBreaker
from pashe.errors import CircuitOpenError

breaker = CircuitBreaker(failure_threshold=1)
breaker.on_failure()

try:
    breaker.before_call()  # as a backend does before each call
except CircuitOpenError as error:
    assert "it failed 1 times in a row" in str(error)
