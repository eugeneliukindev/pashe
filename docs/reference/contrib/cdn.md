# pashe.contrib.cdn

::: pashe.contrib.cdn
    options:
      members: false
      show_root_heading: false

::: pashe.contrib.cdn.HttpRequest
    options:
      merge_init_into_class: false

::: pashe.contrib.cdn.HttpResponse
    options:
      merge_init_into_class: false

::: pashe.contrib.cdn.Send

::: pashe.contrib.cdn.AsyncSend

::: pashe.contrib.cdn.PurgeError

## Cloudflare

::: pashe.contrib.cdn.cloudflare.CloudflareZone
    options:
      inherited_members: true

::: pashe.contrib.cdn.cloudflare.AsyncCloudflareZone
    options:
      inherited_members: true

## Fastly

::: pashe.contrib.cdn.fastly.FastlyService
    options:
      inherited_members: true

::: pashe.contrib.cdn.fastly.AsyncFastlyService
    options:
      inherited_members: true
