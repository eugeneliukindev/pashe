# Integrations

pashe works in any Python service; these pages show what it adds to a web framework, and where each part goes.

| You want | Use | Frameworks |
| --- | --- | --- |
| caching headers, ETag and 304 for the responses made of cached calls | [`CacheHeadersMiddleware`](http-caching/cache-headers.md) | any ASGI or WSGI one |
| a CDN that keeps responses and purges them by tag | [CDN](http-caching/cdn/index.md) | any |
| an endpoint whose result is cached | [Cached endpoints](http-caching/endpoints.md) | any |
| a rate limit of the application or of a route | [`RateLimitMiddleware`](rate-limit.md) | any ASGI or WSGI one |
| a rate limit as a dependency of a route | [`rate_limit`](frameworks/fastapi.md#limit-with-a-dependency) | FastAPI |
| the cache of Django over a pashe cache | [`PasheCache`](frameworks/django.md#give-django-a-pashe-cache) | Django |
| an invalidation after the commit of a transaction | [`after_commit`](frameworks/sqlalchemy.md) | SQLAlchemy |

Each framework page shows where its middlewares go: [FastAPI](frameworks/fastapi.md),
[Starlette](frameworks/starlette.md), [Litestar](frameworks/litestar.md), [Flask](frameworks/flask.md) and
[Django](frameworks/django.md).
