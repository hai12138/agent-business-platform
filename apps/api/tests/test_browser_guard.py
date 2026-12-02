"""Network guard decisions: schemes, names and every spelling of a non-public address."""

from __future__ import annotations

import pytest

from agent_platform_api.browser.guard import check_url

PUBLIC = lambda host: ["93.184.216.34"]  # noqa: E731


def allowed(url: str, **kw: object) -> bool:
    return check_url(url, kw.pop("resolver", PUBLIC), **kw).allowed  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/a?b=1",
        "http://example.org:8080/",
        "https://sub.example.co.uk",
        "https://93.184.216.34/",
        "https://[2606:2800:220:1:248:1893:25c8:1946]/",
    ],
)
def test_public_http_and_https_are_allowed(url: str) -> None:
    assert allowed(url)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com",
        "javascript:alert(1)",
        "data:text/html,hi",
        "chrome://settings",
        "about:blank",
        "blob:https://example.com/x",
        "gopher://example.com",
        "",
    ],
)
def test_other_schemes_are_blocked(url: str) -> None:
    assert not allowed(url)


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1",
        "127.1",
        "127.0.1",
        "0.0.0.0",
        "0",
        "2130706433",
        "0x7f000001",
        "0x7f.0.0.1",
        "0177.0.0.1",
        "0177.0000.0000.0001",
        "017700000001",
        "10.0.0.1",
        "10.255.255.255",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "100.127.255.255",
        "224.0.0.1",
        "239.255.255.255",
        "255.255.255.255",
        "192.0.0.1",
        "198.18.0.1",
        "240.0.0.1",
        "3232235777",
        "0xc0a80101",
        "0300.0250.0.1",
        "[::1]",
        "[::]",
        "[fe80::1]",
        "[fe80::1%25eth0]",
        "[fc00::1]",
        "[fd12:3456::1]",
        "[ff02::1]",
        "[::ffff:127.0.0.1]",
        "[::ffff:7f00:1]",
        "[::ffff:10.0.0.1]",
        "[::ffff:a00:1]",
        "[64:ff9b::7f00:1]",
        "[64:ff9b::a00:1]",
        "[2002:7f00:1::]",
        "[2002:a00:1::1]",
        "[::127.0.0.1]",
        "localhost",
        "LOCALHOST",
        "localhost.",
        "foo.localhost",
        "printer.local",
        "nas.local.",
        "host.docker.internal",
        "gateway.docker.internal",
        "db.internal",
        "router.home.arpa",
        "box.localdomain",
    ],
)
def test_internal_names_and_every_address_spelling_are_blocked(host: str) -> None:
    for scheme in ("http", "https", "ws", "wss"):
        decision = check_url(f"{scheme}://{host}/x", PUBLIC)
        assert not decision.allowed, (scheme, host)
        assert decision.reason in {"address_blocked", "host_blocked", "host_invalid"}


def test_hostnames_resolving_to_internal_addresses_are_blocked_per_request() -> None:
    answers = {
        "evil.example": ["10.0.0.5"],
        "mixed.example": ["93.184.216.34", "127.0.0.1"],
        "mapped.example": ["::ffff:192.168.0.1"],
        "ok.example": ["93.184.216.34", "2606:2800:220:1::1"],
    }
    resolver = lambda host: answers[host]  # noqa: E731
    assert not check_url("https://evil.example/", resolver).allowed
    assert not check_url("https://mixed.example/", resolver).allowed  # one bad answer is enough
    assert not check_url("https://mapped.example/", resolver).allowed
    assert check_url("https://ok.example/", resolver).allowed
    answers["ok.example"] = ["127.0.0.1"]  # the next request resolves again
    assert not check_url("https://ok.example/", resolver).allowed


def test_resolution_failures_and_the_platforms_own_hosts_are_blocked() -> None:
    def failing(host: str) -> list[str]:
        raise OSError("no such host")

    assert check_url("https://nowhere.example/", failing).reason == "dns_unresolved"
    assert check_url("https://nowhere.example/", lambda h: []).reason == "dns_unresolved"
    assert not allowed("https://platform.corp.example/api", own_hosts=["Platform.Corp.Example."])
    assert allowed("https://other.example/", own_hosts=["platform.corp.example"])


@pytest.mark.parametrize(
    "url",
    [
        "http://",
        "https:///path",
        "http://[::1",
        "http://exa mple.com/",
        "https://example.com:0/",
        "https://example.com:99999/",
    ],
)
def test_malformed_urls_are_blocked(url: str) -> None:
    assert not allowed(url)


def test_userinfo_does_not_hide_the_real_host() -> None:
    assert not allowed("https://example.com@127.0.0.1/")
    assert not allowed("https://user:pw@localhost/")
    assert allowed("https://user@example.com/")
