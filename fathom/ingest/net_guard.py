"""
Network SSRF & Safe Redirect Guard (`fathom/ingest/net_guard.py`).

Blocks outbound HTTP(S) fetches and HTTP 301/302/303/307/308 redirects to:
  - Non-HTTP(S) schemes (`file://`, `ftp://`, `gopher://`, `data:`)
  - Loopback (`127.0.0.0/8`, `::1`), unspecified (`0.0.0.0`, `::`), link-local / cloud metadata (`169.254.0.0/16`, `fe80::/10`),
    RFC1918 private (`10/8`, `172.16/12`, `192.168/16`), Carrier-Grade NAT (`100.64/10`), unique-local (`fc00::/7`), and multicast IPs.
"""

from __future__ import annotations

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


def safe_urlopen(req: urllib.request.Request, timeout: int, context: ssl.SSLContext | None = None):
    """Validate initial URL and every redirect target against private/loopback/metadata SSRF before connecting."""
    assert_safe_public_url(req.full_url)
    ctx = context or ssl.create_default_context()
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx), _SafeRedirectHandler())
    return opener.open(req, timeout=timeout)
