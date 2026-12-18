"""Open a web page for Luice without letting a user aim the server at its own network.

Addresses typed by users are untrusted. For every request, including each redirect:
- only http and https, only ports 80 and 443, no user name or password in the address
- the host is looked up once, every address it gives must be a public one, and the connection is then
  made to that checked address (the host name is kept for the Host header and the TLS certificate),
  so a DNS answer that changes between the check and the connection can't redirect it
- the page is cut off at a size limit, and only HTML is accepted
"""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 400_000
MAX_REDIRECTS = 3


@dataclass(frozen=True)
class Fetched:
    url: str    # the address finally read, after redirects
    html: str


def _resolve(host: str) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, None)]


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


class SafeFetcher:
    def __init__(self, resolve: Callable[[str], list[str]] | None = None,
                 transport: httpx.AsyncBaseTransport | None = None, timeout: float = 12):
        self._resolve = resolve or _resolve
        self._http = httpx.AsyncClient(timeout=timeout, transport=transport, follow_redirects=False,
                                       headers={"User-Agent": "LuiceBot/0.1 (reads company sites for cover emails)"})

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _checked_address(self, url: str) -> str | None:
        """The public IP address to connect to for this URL, or None if the URL is not allowed."""
        parts = urlsplit(url)
        try:
            port = parts.port
        except ValueError:
            return None
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            return None
        if port not in (None, 80, 443):
            return None
        try:
            try:
                ipaddress.ip_address(parts.hostname)
                addresses = [parts.hostname]  # an address written in the URL is checked as it is
            except ValueError:
                addresses = await asyncio.to_thread(self._resolve, parts.hostname)
            if not addresses or not all(is_public(a) for a in addresses):
                return None
        except (OSError, ValueError):
            return None
        return addresses[0]

    async def get(self, url: str) -> Fetched | None:
        """The page at `url` (following a few redirects), or None when it is not allowed or not readable."""
        for _ in range(MAX_REDIRECTS + 1):
            address = await self._checked_address(url)
            if address is None:
                return None
            target = httpx.URL(url)
            try:
                async with self._http.stream(
                        "GET", target.copy_with(host=address), headers={"Host": target.netloc.decode()},
                        extensions={"sni_hostname": target.host}) as r:
                    if r.is_redirect and r.headers.get("location"):
                        url = urljoin(url, r.headers["location"])
                        continue
                    if r.status_code != 200 or "html" not in r.headers.get("content-type", "html").lower():
                        return None
                    body = b""
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            body = body[:MAX_BYTES]
                            break
                    return Fetched(url, body.decode(r.encoding or "utf-8", errors="replace"))
            except httpx.HTTPError:
                return None
        return None
