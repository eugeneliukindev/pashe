# pashe.backends

::: pashe.backends
    options:
      members: false
      show_root_heading: false

::: pashe.backends.Backend

::: pashe.backends.AsyncBackend

::: pashe.backends.MemoryBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$", "!^clear$", "!^delete_many$", "!^delete_all$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.AsyncMemoryBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$", "!^clear$", "!^delete_many$", "!^delete_all$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.SQLiteBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get_many$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$", "!^delete_all$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.AsyncSQLiteBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get_many$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$", "!^delete_all$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.MemcachedBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get_many$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.AsyncMemcachedBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get_many$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.NearCacheBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$"]  # its base tells the contract; the library calls the rest

::: pashe.backends.AsyncNearCacheBackend
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^set_if_equals$", "!^ping$", "!^close$"]  # its base tells the contract; the library calls the rest
