# pashe.contrib.psycopg

::: pashe.contrib.psycopg
    options:
      members: false
      show_root_heading: false

::: pashe.contrib.psycopg.PostgresBackend
    options:
      inherited_members: true
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^delete_many$", "!^delete_starting_with$", "!^shared_by_processes$", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^ping$", "!^close$"]  # its base tells the contract; the library calls the rest

::: pashe.contrib.psycopg.AsyncPostgresBackend
    options:
      inherited_members: true
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^delete_many$", "!^delete_starting_with$", "!^shared_by_processes$", "!^get$", "!^get_many$", "!^set$", "!^set_many$", "!^add$", "!^delete$", "!^incr$", "!^expire$", "!^ttl$", "!^delete_if_equals$", "!^expire_if_equals$", "!^ping$", "!^aclose$"]  # its base tells the contract; the library calls the rest

::: pashe.contrib.psycopg.PostgresBus
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^subscribe$"]  # its base tells the contract; the library calls the rest

::: pashe.contrib.psycopg.AsyncPostgresBus
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^subscribe$"]  # its base tells the contract; the library calls the rest
