"""What the HTTP middlewares of pashe.asgi and pashe.wsgi share.

The hook that records the cached calls of a request, who may keep a response, and the header that names its tags for
a CDN.
"""

from pashe._internal.web.headers import Sharing, TagHeader
from pashe._internal.web.hook import CacheHeadersHook

__all__ = ["CacheHeadersHook", "Sharing", "TagHeader"]
