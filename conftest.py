"""The plugins of every run of pytest: the tests, the examples of the docs and the benchmarks."""

pytest_plugins = ["tests.harness.servers"]  # Redis, its cluster and memcached in Docker, started when a test asks
