from glide import GlideClientConfiguration, NodeAddress

from pashe.contrib.glide import AsyncGlideBackend

backend = AsyncGlideBackend(GlideClientConfiguration([NodeAddress("localhost", 6379)]))
