# Invalidation buses

::: pashe.buses
    options:
      members: false
      show_root_heading: false

::: pashe.buses.InvalidationBus

::: pashe.buses.AsyncInvalidationBus

::: pashe.buses.NoOpBus
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^publish$", "!^subscribe$"]  # its base tells the contract; the library calls the rest

::: pashe.buses.AsyncNoOpBus
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^publish$", "!^subscribe$"]  # its base tells the contract; the library calls the rest

::: pashe.buses.Backoff
