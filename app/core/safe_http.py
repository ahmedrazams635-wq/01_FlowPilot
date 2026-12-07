"""Outbound HTTP with SSRF protections.

Only http/https, no URL credentials, every resolved address must be public (unless the exact
host:port is allow-listed), the socket connects to the validated address (no DNS rebinding),
redirects are never followed, environment proxies are ignored, and responses are size-capped.
"""

import http.client
import ipaddress
import socket
import ssl
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

ALLOWED_PORTS = {80, 443, 8080, 8443}
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}
FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "upgrade", "te"}
_BLOCKED_NETWORKS = [ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16")]


class UnsafeRequest(Exception):
    pass


class TransportError(Exception):
    pass


@dataclass
class HttpResponse:
    status: int
    headers: dict
    body: bytes


def is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if any(ip.version == net.version and ip in net for net in _BLOCKED_NETWORKS):
        return False
    return ip.is_global and not ip.is_multicast


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout):
        self._ctx = ssl.create_default_context()
        super().__init__(host, port, timeout=timeout, context=self._ctx)
        self._ip = ip

    def connect(self):
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._ctx.wrap_socket(raw, server_hostname=self.host)


class SafeHttpClient:
    def __init__(self, allowed_private_hosts=(), max_response_bytes=1_000_000, resolver=socket.getaddrinfo):
        self.allowed = {h.lower() for h in allowed_private_hosts}
        self.max_response_bytes = max_response_bytes
        self.resolver = resolver

    def check_url(self, url: str) -> tuple[str, str, int, str, str]:
        """Return (scheme, host, port, path, ip) or raise UnsafeRequest."""
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:
            raise UnsafeRequest("Malformed URL") from exc
        if parts.scheme not in ("http", "https"):
            raise UnsafeRequest("Only http and https URLs are allowed")
        if parts.username or parts.password:
            raise UnsafeRequest("Credentials in URLs are not allowed")
        host = (parts.hostname or "").lower()
        if not host or any(c.isspace() or ord(c) < 32 for c in url):
            raise UnsafeRequest("Malformed URL")
        port = port or (443 if parts.scheme == "https" else 80)
        allow_listed = f"{host}:{port}" in self.allowed
        if not allow_listed and port not in ALLOWED_PORTS:
            raise UnsafeRequest(f"Port {port} is not allowed")
        try:
            infos = self.resolver(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise TransportError(f"DNS lookup failed for {host}") from exc
        addresses = [info[4][0] for info in infos]
        if not addresses:
            raise TransportError(f"DNS lookup returned nothing for {host}")
        if not allow_listed and not all(is_public_ip(a) for a in addresses):
            raise UnsafeRequest(f"Host {host} resolves to a non-public address")
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        return parts.scheme, host, port, path, addresses[0]

    def request(
        self, method: str, url: str, headers: dict | None = None, body: bytes | None = None, timeout: float = 10.0
    ) -> HttpResponse:
        method = method.upper()
        if method not in METHODS:
            raise UnsafeRequest(f"Method {method} is not allowed")
        headers = {str(k): str(v) for k, v in (headers or {}).items()}
        for key, value in headers.items():
            if key.lower() in FORBIDDEN_HEADERS or any(c in key + value for c in "\r\n\0"):
                raise UnsafeRequest(f"Header {key!r} is not allowed")
        scheme, host, port, path, ip = self.check_url(url)
        cls = _PinnedHTTPS if scheme == "https" else _PinnedHTTP
        conn = cls(host, port, ip, timeout)
        deadline = time.monotonic() + timeout
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            chunks, size = [], 0
            while True:
                if time.monotonic() > deadline:
                    raise TransportError("Request timed out")
                chunk = response.read1(65536)
                if not chunk:
                    break
                size += len(chunk)
                if size > self.max_response_bytes:
                    raise UnsafeRequest("Response exceeds the size limit")
                chunks.append(chunk)
            return HttpResponse(response.status, {k.lower(): v for k, v in response.getheaders()}, b"".join(chunks))
        except TimeoutError as exc:
            raise TransportError("Request timed out") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise TransportError(f"Request to {host} failed: {type(exc).__name__}") from exc
        except ValueError as exc:
            raise UnsafeRequest("Invalid request headers or URL") from exc
        finally:
            conn.close()
