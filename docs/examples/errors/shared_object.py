import threading
import time

from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())
results = []


threads = [threading.Thread(target=lambda: results.append(get_cart())) for _ in range(2)]


@cache(ttl=60, key="cart")
def get_cart() -> list[str]:
    time.sleep(0.1)  # both calls miss meanwhile
    return ["Kettle"]


for thread in threads:
    thread.start()
for thread in threads:
    thread.join()

assert results[0] is results[1]  # one object for both: copy it before you change it
