# pashe.contrib.django

::: pashe.contrib.django
    options:
      members: false
      show_root_heading: false

::: pashe.contrib.django.PasheCache
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^add$", "!^get$", "!^set$", "!^touch$", "!^delete$", "!^get_many$", "!^set_many$", "!^clear$"]  # Django's BaseCache tells their contract

::: pashe.contrib.django.invalidate_on_commit
