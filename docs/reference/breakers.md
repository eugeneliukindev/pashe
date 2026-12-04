# pashe.breakers

::: pashe.breakers
    options:
      members: false
      show_root_heading: false

::: pashe.breakers.Breaker
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^guarding$"]  # the library calls it, not you

::: pashe.breakers.CircuitBreaker
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^before_call$", "!^on_success$", "!^on_cancel$", "!^on_failure$", "!^guarding$"]  # its base tells the contract; the library calls the rest

::: pashe.breakers.NoOpBreaker
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^before_call$", "!^on_success$", "!^on_failure$", "!^on_cancel$", "!^guarding$"]  # its base tells the contract; the library calls the rest
