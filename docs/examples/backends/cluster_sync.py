from redis.cluster import RedisCluster

from pashe.contrib.redis import RedisBackend


def connect() -> RedisBackend:  # a cluster client meets its nodes when it is made
    backend = RedisBackend(RedisCluster.from_url("redis://node-1:7000"))
    return backend
