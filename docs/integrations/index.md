# Integrations

pashe works in any Python service; these pages show what it adds to a web framework, and where each part goes.

- [Cache headers](http-caching/cache-headers.md): `Cache-Control`, ETag and 304 for responses made of cached calls,
  in any ASGI or WSGI framework.
- [CDN](http-caching/cdn/index.md): a CDN keeps the responses, and pashe purges them by tag.
- [Cached endpoints](http-caching/endpoints.md): an endpoint whose result is cached, in any framework.
- [Rate limits](rate-limit.md): `RateLimitMiddleware` limits the application or a route, in any ASGI or WSGI
  framework.
- [FastAPI](frameworks/fastapi.md), [Starlette](frameworks/starlette.md), [Litestar](frameworks/litestar.md) and
  [Flask](frameworks/flask.md): where the middlewares go; FastAPI adds a rate limit as a dependency of a route.
- [Django](frameworks/django.md): the middlewares, and the cache of Django over a pashe cache.
- [SQLAlchemy](frameworks/sqlalchemy.md): invalidate after the commit of a transaction.
