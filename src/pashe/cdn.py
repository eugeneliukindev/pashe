"""CDNs: the copies of responses they keep, purged by their tags; no extra is needed.

A Purger takes the API of a CDN, such as Cloudflare or Fastly, which makes the requests and reads
their answers. How a request is sent is a function you give it, over httpx, aiohttp, requests or
any other client.
"""

__all__ = [
    "AsyncPurger",
    "AsyncSend",
    "Cloudflare",
    "Fastly",
    "HTTPRequest",
    "HTTPResponse",
    "PurgeAPI",
    "Purger",
    "Send",
]

from pashe._internal.cdn.cloudflare import Cloudflare
from pashe._internal.cdn.fastly import Fastly
from pashe._internal.cdn.http import AsyncSend, HTTPRequest, HTTPResponse, PurgeAPI, Send
from pashe._internal.cdn.purger_async import AsyncPurger
from pashe._internal.cdn.purger_sync import Purger
