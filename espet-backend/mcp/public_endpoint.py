"""Validate public MCP destinations and pin each request to a checked address."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx


def public_https_url(value: str) -> httpx.URL:
    if any(character.isspace() or ord(character) < 32 for character in value) or "\\" in value:
        raise ValueError("Enter a valid HTTPS MCP endpoint.")
    try:
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.port not in (None, 443)
                or parts.username is not None or parts.password is not None or parts.fragment):
            raise ValueError
        return httpx.URL(value)
    except (ValueError, httpx.InvalidURL) as exc:
        raise ValueError("Enter a public HTTPS MCP endpoint on port 443, without URL credentials or a fragment.") from exc


async def resolve_public_endpoint(value: str) -> tuple[httpx.URL, str, str]:
    """Return the pinned URL, HTTP Host header, and TLS server name."""
    url = public_https_url(value)
    host = url.raw_host.decode("ascii")
    try:
        records = await asyncio.get_running_loop().getaddrinfo(
            host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
        )
    except OSError as exc:
        raise ValueError("The MCP endpoint hostname could not be resolved.") from exc
    if not records:
        raise ValueError("The MCP endpoint hostname has no addresses.")
    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    for address in addresses:
        if (not address.is_global or address.is_multicast or address.is_reserved
                or (isinstance(address, ipaddress.IPv6Address)
                    and (address.ipv4_mapped or address.sixtofour or address.teredo))):
            raise ValueError("Custom MCP endpoints must resolve to public internet addresses.")
    # Prefer an IPv4 record on hosts that also advertise IPv6 because ESPET's
    # LAN backend may have internet access only over IPv4.
    address = min(addresses, key=lambda item: item.version)
    return url.copy_with(host=str(address)), url.netloc.decode("ascii"), host
