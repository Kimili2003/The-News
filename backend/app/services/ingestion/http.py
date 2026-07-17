import ssl
from urllib.request import Request, urlopen

import certifi

_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())


def open_url(url_or_request: str | Request, *, timeout: int = 20, headers: dict | None = None):
    if isinstance(url_or_request, str) and headers:
        url_or_request = Request(url_or_request, headers=headers)
    return urlopen(url_or_request, timeout=timeout, context=_SSL_CONTEXT)
