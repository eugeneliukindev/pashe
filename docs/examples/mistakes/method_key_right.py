from pashe import Cache
from pashe.backends import MemoryBackend

PRICES = {"Paris": {"kettle": 40}, "Tokyo": {"kettle": 55}}
cache = Cache(MemoryBackend())


class Shop:
    def __init__(self, city: str) -> None:
        self.city = city

    @cache(ttl=60, key="price:{self.city}:{product}")  # each shop its own entry
    def price(self, product: str) -> int:
        return PRICES[self.city][product]
