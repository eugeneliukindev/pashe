# pashe.contrib.nats

::: pashe.contrib.nats
    options:
      members: false
      show_root_heading: false

::: pashe.contrib.nats.AsyncNATSBus
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^subscribe$"]  # its base tells the contract; the library calls the rest
