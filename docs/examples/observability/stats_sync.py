# --8<-- [start:show]
from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.hooks import StatsHook

stats = StatsHook()
cache = Cache(MemoryBackend(), hooks=[stats])


@cache(ttl=60)
def get_rate(currency: str) -> float:
    return {"EUR": 1.08, "GBP": 1.27}[currency]  # your API


def main() -> list[str]:
    for _ in range(4):
        get_rate("EUR")
    return [f"{function}: {calls.calls} calls, {calls.hit_ratio:.0%} hits" for function, calls in stats.stats().items()]


# --8<-- [end:show]
