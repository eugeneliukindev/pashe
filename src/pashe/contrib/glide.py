"""Redis and Valkey through Valkey GLIDE: backends; the glide extra.

A backend takes the configuration of a GLIDE client, creates the client on its first command and
closes it in ``close``. GLIDE has no build for Python 3.15 nor for a Python without the GIL yet,
so the extra installs nothing there.

Examples:
    A cache over Valkey, of one node:

    >>> from glide_sync import GlideClientConfiguration, NodeAddress
    >>> from pashe import Cache
    >>> from pashe.contrib.glide import GlideBackend
    >>> cache = Cache(GlideBackend(GlideClientConfiguration([NodeAddress("localhost", 6379)])))

    The same for async code, over a cluster:

    >>> from glide import GlideClusterClientConfiguration, NodeAddress
    >>> from pashe import AsyncCache
    >>> from pashe.contrib.glide import AsyncGlideBackend
    >>> async_cache = AsyncCache(AsyncGlideBackend(GlideClusterClientConfiguration([NodeAddress("localhost", 7000)])))
"""

from pashe.errors import MissingExtraError

try:
    import glide  # noqa: F401  # pyright: ignore[reportUnusedImport] - first, so a missing extra fails here
    import glide_sync  # noqa: F401  # pyright: ignore[reportUnusedImport]
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "glide", name=error.name) from error

from pashe._internal.backends.glide.backend_async import AsyncGlideBackend
from pashe._internal.backends.glide.backend_sync import GlideBackend

__all__ = ["AsyncGlideBackend", "GlideBackend"]
