# pashe.contrib.asyncpg

::: pashe.contrib.asyncpg
    options:
      members: false
      show_root_heading: false

::: pashe.contrib.asyncpg.AsyncpgBackend
    options:
      inherited_members: true
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^delete_many$", "!^delete_starting_with$", "!^shared_by_processes$", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^ping$", "!^aclose$"]  # its base tells the contract; the library calls the rest

::: pashe.contrib.asyncpg.AsyncpgBus
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^subscribe$"]  # its base tells the contract; the library calls the rest
