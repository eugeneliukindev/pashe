# pashe.hooks

::: pashe.hooks
    options:
      members: false
      show_root_heading: false

::: pashe.hooks.Hook

::: pashe.hooks.LoggingHook
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^on_error$", "!^on_circuit$"]  # its base tells the contract; the library calls the rest

::: pashe.hooks.StatsHook
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^on_call$"]  # its base tells the contract; the library calls the rest

::: pashe.hooks.CallStats

::: pashe.hooks.Outcome

::: pashe.hooks.CacheStatus

::: pashe.hooks.Failure

::: pashe.hooks.Operation

::: pashe.hooks.RateLimitDecision

::: pashe.hooks.NearRead

::: pashe.hooks.CircuitChange
