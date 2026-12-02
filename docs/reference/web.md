# pashe.web

::: pashe.web
    options:
      members: false
      show_root_heading: false

::: pashe.web.Sharing

::: pashe.web.TagHeader

::: pashe.web.CacheHeadersHook
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^on_call$", "!^recording$"]  # its base tells the contract; the library calls the rest
