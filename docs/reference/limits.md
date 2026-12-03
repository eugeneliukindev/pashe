# pashe.limits

::: pashe.limits
    options:
      members: false
      show_root_heading: false

::: pashe.limits.SlidingWindow

::: pashe.limits.FixedWindow
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^ban_seconds$"]  # the library calls it, not you

::: pashe.limits.TokenBucket
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^token_seconds$"]  # the library calls it, not you

::: pashe.limits.Limit

::: pashe.limits.RateLimitState
