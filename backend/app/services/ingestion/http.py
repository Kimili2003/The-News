import ipaddress
import os
import socket
import ssl
import time
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urljoin, urlsplit
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

import certifi

_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
MAX_INGESTION_RESPONSE_BYTES = 8 * 1024 * 1024
DEFAULT_INGESTION_USER_AGENT = "THENEWS/0.1 (+https://github.com/Kimili2003/The-News)"


class UnsafeOutboundURLError(ValueError):
    """Raised before a connector can access a non-public network target."""


class IngestionResponseTooLargeError(ValueError):
    """Raised when a remote source exceeds the connector memory budget."""


class _BoundedResponse:
    def __init__(
        self,
        response,
        *,
        max_bytes: int = MAX_INGESTION_RESPONSE_BYTES,
        timeout_seconds: float = 20,
        deadline: float | None = None,
    ):
        self._response = response
        self._max_bytes = max_bytes
        self._bytes_read = 0
        self._deadline = deadline if deadline is not None else time.monotonic() + max(0.1, timeout_seconds)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        exit_handler = getattr(self._response, "__exit__", None)
        if exit_handler is not None:
            return exit_handler(exc_type, exc, traceback)
        self._response.close()
        return None

    def __getattr__(self, name):
        return getattr(self._response, name)

    def read(self, amount: int | None = None):
        remaining = self._max_bytes - self._bytes_read
        if remaining <= 0:
            if not self._read_chunk(1):
                return b""
            raise IngestionResponseTooLargeError(f"Ingestion response exceeded {self._max_bytes} bytes.")
        requested = remaining + 1 if amount is None else min(amount, remaining + 1)
        chunks: list[bytes] = []
        outstanding = requested
        while outstanding > 0:
            chunk = self._read_chunk(min(64 * 1024, outstanding))
            if not chunk:
                break
            chunks.append(chunk)
            outstanding -= len(chunk)
        chunk = b"".join(chunks)
        self._bytes_read += len(chunk)
        if self._bytes_read > self._max_bytes:
            raise IngestionResponseTooLargeError(f"Ingestion response exceeded {self._max_bytes} bytes.")
        return chunk

    def readline(self, size: int = -1):
        remaining = self._max_bytes - self._bytes_read
        if remaining <= 0:
            if not self._readline_chunk(1):
                return b""
            raise IngestionResponseTooLargeError(f"Ingestion response exceeded {self._max_bytes} bytes.")
        requested = remaining + 1 if size is None or size < 0 else min(size, remaining + 1)
        chunk = self._readline_chunk(requested)
        self._bytes_read += len(chunk)
        if self._bytes_read > self._max_bytes:
            raise IngestionResponseTooLargeError(f"Ingestion response exceeded {self._max_bytes} bytes.")
        return chunk

    def readlines(self, hint: int = -1):
        lines: list[bytes] = []
        total = 0
        while hint < 0 or total < hint:
            line = self.readline()
            if not line:
                break
            lines.append(line)
            total += len(line)
        return lines

    def read1(self, amount: int | None = None):
        return self.read(amount)

    def readinto(self, buffer) -> int:
        chunk = self.read(len(buffer))
        buffer[: len(chunk)] = chunk
        return len(chunk)

    def __iter__(self):
        return self

    def __next__(self):
        line = self.readline()
        if not line:
            raise StopIteration
        return line

    def _set_socket_deadline(self) -> None:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Ingestion response read deadline exceeded.")
        fp = getattr(self._response, "fp", None)
        raw = getattr(fp, "raw", None)
        sock = getattr(raw, "_sock", None)
        if sock is not None:
            sock.settimeout(remaining)

    def _read_chunk(self, amount: int) -> bytes:
        self._set_socket_deadline()
        reader = getattr(self._response, "read1", None)
        if reader is None:
            reader = self._response.read
        chunk = reader(amount)
        if time.monotonic() >= self._deadline:
            raise TimeoutError("Ingestion response read deadline exceeded.")
        return chunk

    def _readline_chunk(self, amount: int) -> bytes:
        self._set_socket_deadline()
        chunk = self._response.readline(amount)
        if time.monotonic() >= self._deadline:
            raise TimeoutError("Ingestion response read deadline exceeded.")
        return chunk


def ingestion_user_agent() -> str:
    """Return the operator-configurable identity sent to public data APIs."""
    return os.getenv("INGESTION_USER_AGENT", DEFAULT_INGESTION_USER_AGENT).strip() or DEFAULT_INGESTION_USER_AGENT


def _allowed_outbound_ports() -> set[int]:
    configured = os.getenv("INGESTION_ALLOWED_PORTS", "80,443")
    ports: set[int] = set()
    for value in configured.split(","):
        try:
            port = int(value.strip())
        except ValueError:
            continue
        if 1 <= port <= 65535:
            ports.add(port)
    return ports or {80, 443}


def validate_outbound_url(url: str) -> str:
    """Allow only public HTTP(S) destinations.

    Hostnames are resolved before the request and every returned address must
    be globally routable. Rejecting the entire result set avoids a hostname
    that mixes a public address with a loopback/private fallback.
    """
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeOutboundURLError("Outbound ingestion URLs must use http or https.")
    if not parsed.hostname:
        raise UnsafeOutboundURLError("Outbound ingestion URL must include a hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeOutboundURLError("Credentials in outbound ingestion URLs are not allowed.")

    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise UnsafeOutboundURLError("Localhost ingestion targets are not allowed.")

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    if port not in _allowed_outbound_ports():
        raise UnsafeOutboundURLError("Outbound ingestion port is not allowed by INGESTION_ALLOWED_PORTS.")
    try:
        literal = ipaddress.ip_address(hostname)
        addresses = {literal}
    except ValueError:
        try:
            addresses = {
                ipaddress.ip_address(sockaddr[0])
                for _, _, _, _, sockaddr in socket.getaddrinfo(
                    hostname,
                    port,
                    type=socket.SOCK_STREAM,
                )
            }
        except (OSError, ValueError) as exc:
            raise UnsafeOutboundURLError(f"Outbound ingestion hostname could not be resolved: {hostname}") from exc

    if not addresses:
        raise UnsafeOutboundURLError(f"Outbound ingestion hostname did not resolve: {hostname}")
    blocked = [str(address) for address in addresses if not address.is_global]
    if blocked:
        raise UnsafeOutboundURLError("Outbound ingestion target resolved to a non-public address.")
    return url


class _SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        absolute_url = urljoin(req.full_url, newurl)
        validate_outbound_url(absolute_url)
        source = urlsplit(req.full_url)
        destination = urlsplit(absolute_url)
        if source.scheme.lower() == "https" and destination.scheme.lower() == "http":
            raise UnsafeOutboundURLError("HTTPS ingestion requests may not redirect to HTTP.")
        source_origin = (
            source.scheme.lower(),
            source.hostname,
            source.port or (443 if source.scheme.lower() == "https" else 80),
        )
        destination_origin = (
            destination.scheme.lower(),
            destination.hostname,
            destination.port or (443 if destination.scheme.lower() == "https" else 80),
        )
        cross_origin = source_origin != destination_origin
        if cross_origin and req.get_method().upper() not in {"GET", "HEAD"}:
            raise UnsafeOutboundURLError("Credential-bearing or state-changing ingestion requests may not redirect across origins.")
        redirected = super().redirect_request(req, fp, code, msg, headers, absolute_url)
        if redirected is None:
            return None
        if cross_origin:
            safe_headers = {
                "accept",
                "accept-language",
                "user-agent",
            }
            for collection in (
                redirected.headers,
                redirected.unredirected_hdrs,
            ):
                for header in list(collection):
                    if header.lower() not in safe_headers:
                        del collection[header]
        return redirected


def _validate_connected_peer(sock) -> None:
    """Re-check the actual peer before http.client sends request headers."""
    try:
        peer = ipaddress.ip_address(sock.getpeername()[0])
    except (OSError, ValueError) as exc:
        try:
            sock.close()
        finally:
            raise UnsafeOutboundURLError("Could not verify the connected ingestion peer.") from exc
    if not peer.is_global:
        try:
            sock.close()
        finally:
            raise UnsafeOutboundURLError("Connected ingestion peer is not a public address.")


class _PeerValidatingHTTPConnection(HTTPConnection):
    def connect(self) -> None:
        super().connect()
        _validate_connected_peer(self.sock)


class _PeerValidatingHTTPSConnection(HTTPSConnection):
    def connect(self) -> None:
        super().connect()
        _validate_connected_peer(self.sock)


class _PeerValidatingHTTPHandler(HTTPHandler):
    def http_open(self, req):
        return self.do_open(_PeerValidatingHTTPConnection, req)


class _PeerValidatingHTTPSHandler(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(
            _PeerValidatingHTTPSConnection,
            req,
            context=self._context,
        )


_OPENER = build_opener(
    ProxyHandler({}),
    _PeerValidatingHTTPHandler(),
    _PeerValidatingHTTPSHandler(context=_SSL_CONTEXT),
    _SafeRedirectHandler(),
)


def open_url(
    url_or_request: str | Request,
    *,
    timeout: float = 20,
    headers: dict | None = None,
):
    deadline = time.monotonic() + max(0.1, timeout)
    request_headers = {"User-Agent": ingestion_user_agent(), **(headers or {})}
    if isinstance(url_or_request, str):
        validate_outbound_url(url_or_request)
        request = Request(url_or_request, headers=request_headers)
    else:
        validate_outbound_url(url_or_request.full_url)
        request = url_or_request
        if not request.has_header("User-agent"):
            request.add_header("User-Agent", ingestion_user_agent())
        for key, value in request_headers.items():
            if key.lower() != "user-agent" or not request.has_header("User-agent"):
                request.add_header(key, value)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Ingestion request deadline exceeded before connection.")
    response = _OPENER.open(request, timeout=remaining)
    if time.monotonic() >= deadline:
        response.close()
        raise TimeoutError("Ingestion request deadline exceeded while connecting.")
    return _BoundedResponse(response, deadline=deadline)
