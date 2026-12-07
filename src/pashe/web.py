"""What the HTTP middlewares of pashe.asgi and pashe.wsgi share.

Who may keep a response, and the header that names its tags for a CDN.
"""

__all__ = ["Sharing", "TagHeader"]

from pashe._internal.web.headers import Sharing, TagHeader
