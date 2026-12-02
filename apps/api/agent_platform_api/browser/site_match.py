"""Which page hosts a site account may be used on.

A site is a domain; the account applies to that domain and its subdomains, matched on a label
boundary after IDNA normalisation (`example.com` matches `mail.example.com`, never
`example.com.evil.net` or `badexample.com`). A site that is a public suffix, a bare label or an
IP address is refused when the account is saved."""

from __future__ import annotations

import ipaddress
import re

_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_PUBLIC_SUFFIXES = frozenset(
    {
        "co.uk",
        "org.uk",
        "ac.uk",
        "gov.uk",
        "com.cn",
        "net.cn",
        "org.cn",
        "gov.cn",
        "edu.cn",
        "com.hk",
        "com.tw",
        "com.au",
        "net.au",
        "org.au",
        "co.jp",
        "or.jp",
        "ne.jp",
        "co.kr",
        "com.br",
        "com.mx",
        "com.sg",
        "co.in",
        "co.nz",
        "co.za",
        "github.io",
        "herokuapp.com",
        "blogspot.com",
        "appspot.com",
        "vercel.app",
        "netlify.app",
        "pages.dev",
        "workers.dev",
    }
)


def normalise_host(value: str) -> str | None:
    """Lowercase ASCII (punycode) host without port, brackets or trailing dot; None if invalid."""
    text = value.strip().lower().rstrip(".")
    if not text or len(text) > 253 or any(c in text for c in "/@?#\\ "):
        return None
    if text.startswith("[") or text.count(":") > 1:
        return None
    text = text.split(":", 1)[0]
    try:
        ascii_host = text.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    labels = ascii_host.split(".")
    if not all(
        _LABEL.match(label) or label.startswith("xn--") and _LABEL.match(label) for label in labels
    ):
        return None
    return ascii_host


def normalise_site(value: str) -> str | None:
    """A saveable site domain, or None (IP, single label, public suffix, malformed)."""
    host = normalise_host(value)
    if host is None or "." not in host:
        return None
    try:
        ipaddress.ip_address(host)
        return None
    except ValueError:
        pass
    if host in _PUBLIC_SUFFIXES or host.rsplit(".", 1)[-1].isdigit():
        return None
    return host


def host_matches_site(host: str, site: str) -> bool:
    page, domain = normalise_host(host), normalise_site(site)
    if page is None or domain is None:
        return False
    return page == domain or page.endswith("." + domain)
