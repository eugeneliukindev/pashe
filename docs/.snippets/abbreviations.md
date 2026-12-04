*[TTL]: Time to live: how long an entry is fresh
*[SWR]: Stale-while-revalidate: you get the stale result while one caller refreshes it
*[ASGI]: Asynchronous Server Gateway Interface, the interface of async Python web servers
*[WSGI]: Web Server Gateway Interface, the interface of sync Python web servers
*[ETag]: An entity tag: a fingerprint of a response, for conditional requests
*[LRU]: Least recently used: an eviction that removes the entry read longest ago first, as memcached does
*[RFC]: Request for Comments: an Internet standard
*[HMAC]: Hash-based message authentication code: a signature under a secret
*[CAS]: Compare and set: a write that applies only if the value didn't change
*[CDN]: Content delivery network: servers near your users that keep copies of your responses
*[XFetch]: Probabilistic early expiration: a key read often refreshes before its TTL, at a moment no two processes share
*[SIEVE]: The eviction of MemoryBackend: an entry read since the hand last passed it stays
*[AAD]: Additional authenticated data: what a cipher binds a value to without storing it, here its key
*[RESP3]: The third version of the protocol of Redis
*[NATS]: A message broker; pashe takes it as a bus of a near cache
