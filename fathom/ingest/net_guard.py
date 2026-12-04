"""
Network SSRF & Safe Redirect Guard (`fathom/ingest/net_guard.py`).

Blocks outbound HTTP(S) fetches and HTTP 301/302/303/307/308 redirects to:
  - Non-HTTP(S) schemes (`file://`, `ftp://`, `gopher://`, `data:`)
  - Loopback (`127.0.0.0/8`, `::1`), unspecified (`0.0.0.0`, `::`), link-local / cloud metadata (`169.254.0.0/16`, `fe80::/10`),
    RFC1918 private (`10/8`, `172.16/12`, `192.168/16`), Carrier-Grade NAT (`100.64/10`), unique-local (`fc00::/7`), and multicast IPs.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request


class UnsafeTargetError(ValueError):
    """Raised when a URL or redirect target resolves to a disallowed scheme or non-public IP."""


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def assert_safe_public_url(url: str) -> None:
    parts = urllib.parse.urlsplit((url or "").strip())
    if parts.scheme.lower() not in ("http", "https"):
        raise UnsafeTargetError(f"Disallowed URL scheme: {parts.scheme!r}")
    host = (parts.hostname or "").strip().rstrip(".")
    if not host or host.lower() in ("localhost", "localhost.localdomain"):
        raise UnsafeTargetError(f"Disallowed hostname: {host!r}")

    # Direct literal IP check first
    try:
        if _is_disallowed_ip(host):
            raise UnsafeTargetError(f"Blocked non-public literal IP: {host}")
        return
    except ValueError:
        pass

    # Resolve DNS and verify every returned address is globally routable
    port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeTargetError(f"DNS resolution failed for {host}: {exc}") from exc

    if not infos:
        raise UnsafeTargetError(f"No DNS records for {host}")
    for _, _, _, _, sockaddr in infos:
        ip_str = sockaddr[0]
        if _is_disallowed_ip(ip_str):
            raise UnsafeTargetError(f"Blocked non-public resolved IP {ip_str} for {host}")


def is_safe_public_http_url(url: str, resolve_dns: bool = False) -> bool:
    try:
        if resolve_dns:
            assert_safe_public_url(url)
            return True
        parts = urllib.parse.urlsplit((url or "").strip())
        if parts.scheme.lower() not in ("http", "https"):
            return False
        host = (parts.hostname or "").strip().rstrip(".").lower()
        if not host or host in ("localhost", "localhost.localdomain"):
            return False
        try:
            return not _is_disallowed_ip(host)
        except ValueError:
            return True
    except Exception:
        return False


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        assert_safe_public_url(resolved)
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _connect_prefer_ipv4(
    host: str,
    port: int,
    timeout: float | None,
    source_address: tuple[str, int] | None = None,
) -> socket.socket:
    clean_host = (host or "").strip().rstrip(".")
    infos = socket.getaddrinfo(clean_host, port, 0, socket.SOCK_STREAM)
    if not infos:
        raise UnsafeTargetError(f"No DNS records for {clean_host}")
    for _, _, _, _, sockaddr in infos:
        if _is_disallowed_ip(sockaddr[0]):
            raise UnsafeTargetError(f"Blocked non-public resolved IP {sockaddr[0]} for {clean_host}")

    # Prefer IPv4 (`AF_INET`) before IPv6 (`AF_INET6`) so dual-stack hosts never stall on IPv4-only networks
    ordered = sorted(infos, key=lambda info: 0 if info[0] == socket.AF_INET else 1)
    last_err: OSError | None = None
    for af, socktype, proto, _, sa in ordered:
        sock: socket.socket | None = None
        try:
            sock = socket.socket(af, socktype, proto)
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT and timeout is not None:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            return sock
        except OSError as err:
            last_err = err
            if sock is not None:
                sock.close()
    if last_err is not None:
        raise last_err
    raise OSError(f"Unable to connect to {clean_host}:{port}")


class _IPv4PreferredHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        self.sock = _connect_prefer_ipv4(self.host, self.port, self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()


class _IPv4PreferredHTTPSConnection(http.client.HTTPSConnection):
    def connect(self) -> None:
        raw_sock = _connect_prefer_ipv4(self.host, self.port, self.timeout, self.source_address)
        if self._tunnel_host:
            self.sock = raw_sock
            self._tunnel()
            server_hostname = self._tunnel_host
        else:
            server_hostname = self.host
        self.sock = self._context.wrap_socket(raw_sock, server_hostname=server_hostname)


class _IPv4PreferredHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_IPv4PreferredHTTPConnection, req)


class _IPv4PreferredHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_IPv4PreferredHTTPSConnection, req, context=self._context)


def safe_urlopen(req: urllib.request.Request, timeout: int, context: ssl.SSLContext | None = None):
    """Validate initial URL and every redirect target against private/loopback/metadata SSRF before connecting."""
    assert_safe_public_url(req.full_url)
    ctx = context or ssl.create_default_context()
    try:
        ctx.set_alpn_protocols(["http/1.1"])
    except (NotImplementedError, AttributeError):
        pass
    opener = urllib.request.build_opener(
        _IPv4PreferredHTTPHandler(),
        _IPv4PreferredHTTPSHandler(context=ctx),
        _SafeRedirectHandler(),
    )
    return opener.open(req, timeout=timeout)
