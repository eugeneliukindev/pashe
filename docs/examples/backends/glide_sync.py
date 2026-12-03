from glide_sync import GlideClientConfiguration, NodeAddress

from pashe.contrib.glide import GlideBackend

backend = GlideBackend(GlideClientConfiguration([NodeAddress("localhost", 6379)]))
