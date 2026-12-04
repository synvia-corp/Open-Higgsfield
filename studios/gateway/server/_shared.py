"""Helpers the studios use on replies and on links a user pastes."""

from __future__ import annotations

import ipaddress
import socket
from typing import Any
from urllib.parse import urlparse


class _UnsafeURLError(ValueError):
    pass


def _assert_public_http_url(url: str) -> None:
    """Only http(s) to a public address: a pasted link must not reach this computer or your network."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise _UnsafeURLError(f"unsupported URL scheme {parsed.scheme!r} (only http/https)")
    host = parsed.hostname
    if not host:
        raise _UnsafeURLError("URL has no host")
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise _UnsafeURLError(f"could not resolve host {host!r}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise _UnsafeURLError(f"host {host!r} resolves to non-public address {ip}")


def _extract_media_urls(data: Any) -> list[str]:
    items = data.get("data") if isinstance(data, dict) else None
    return [i["url"] for i in items or [] if isinstance(i, dict)
            and str(i.get("url") or "").startswith(("http://", "https://", "/files/"))]
