# pashe.contrib.lz4

::: pashe.contrib.lz4
    options:
      members: false
      show_root_heading: false

::: pashe.contrib.lz4.LZ4Compressor
    options:
      filters: ["!^_[^_]", "!^__(?!(call|enter|exit|aenter|aexit)__$)", "!^min_bytes$", "!^compress$", "!^decompress$"]  # its base tells the contract; the library calls the rest
