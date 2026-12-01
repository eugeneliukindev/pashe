# pashe.ciphers

::: pashe.ciphers
    options:
      members: false
      show_root_heading: false

::: pashe.ciphers.Cipher

::: pashe.ciphers.NoOpCipher
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^encrypt$", "!^decrypt$"]  # its base tells the contract; the library calls the rest
