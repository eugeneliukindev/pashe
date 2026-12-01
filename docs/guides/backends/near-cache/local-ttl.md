# local_ttl

- API: [`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)]
  { .pashe-api }

When another process writes a key and no bus tells you, your copy can still be returned for
`local_ttl`, 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.
