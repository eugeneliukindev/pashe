# ASGI and WSGI

The middlewares of HTTP caching and of rate limits; they need no extra.

::: pashe.asgi
    options:
      members: false
      show_root_heading: false

::: pashe.asgi.CacheHeadersMiddleware

::: pashe.asgi.SharedCache

::: pashe.asgi.TagHeader

::: pashe.asgi.RateLimitMiddleware

::: pashe.asgi.CacheHeadersHook
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^on_call$", "!^recording$"]  # its base tells the contract; the library calls the rest

::: pashe.wsgi
    options:
      members: false
      show_root_heading: false

::: pashe.wsgi.CacheHeadersMiddleware
