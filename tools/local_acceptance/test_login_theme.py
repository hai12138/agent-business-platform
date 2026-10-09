"""Static theme safety checks; no service, browser, credential or deployment operation."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
THEME = ROOT / "infra/keycloak/themes/agent-business-platform/login"
RUNTIME_FILES = {
    "theme.properties",
    "footer.ftl",
    "messages/messages_en.properties",
    "messages/messages_zh_CN.properties",
    "resources/css/platform.css",
    "resources/img/logo.jpg",
}


def properties(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for row in text.splitlines():
        if not row.strip() or row.lstrip().startswith("#"):
            continue
        key, value = row.split("=", 1)
        assert key not in result, "duplicate property"
        assert "\\" not in row, (
            "escaped or continued properties require separate review"
        )
        result[key] = value
    return result


class BrandMarkup(HTMLParser):
    """Allow only the inert subset supported by the pinned Keycloak sanitizer."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        assert tag in {"div", "span", "h2", "p", "br"}, "active or unexpected markup"
        for key, value in attrs:
            assert key in {"class", "lang"}, "active or external attribute"
            if key == "class":
                assert value and all(
                    re.fullmatch(r"abp-[a-z-]+", name) for name in value.split()
                ), "unexpected brand class"
            else:
                assert value == "zh", "unexpected language override"
        if tag != "br":
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        assert self.stack and self.stack.pop() == tag, "unbalanced brand markup"

    def handle_comment(self, data: str) -> None:
        raise AssertionError("comments are not part of brand markup")


def validate_brand(markup: str) -> None:
    assert not re.search(r"[{}]|https?:|javascript:|data:", markup, re.IGNORECASE)
    parser = BrandMarkup()
    parser.feed(markup)
    parser.close()
    assert not parser.stack


def validate_css(text: str) -> None:
    css = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL).lower()
    assert not re.search(r"@import|https?:|data:|javascript:|expression\s*\(|\\", css)
    urls = re.findall(r"url\(([^)]+)\)", css)
    assert urls == ['"../img/logo.jpg"'], "only the reviewed local logo is loaded"
    assert not re.search(
        r"display\s*:\s*none|visibility\s*:\s*hidden|pointer-events\s*:\s*none"
        r"|opacity\s*:\s*0(?:[;\s}]|$)",
        css,
    ), "do not suppress fields, errors or keyboard controls"


def validate_footer(text: str) -> None:
    assert text.count("<#macro content>") == 1
    assert text.count("</#macro>") == 1
    body = text.replace("<#macro content>", "").replace("</#macro>", "")
    for key in ("abpLoginHelp", "abpAccountHelp"):
        expression = '${msg("' + key + '")}'
        assert body.count(expression) == 1
        body = body.replace(expression, "localized help")
    assert "<#" not in body and "<@" not in body and "${" not in body
    validate_brand(body)


def test_theme_inherits_locked_native_forms_and_scripts() -> None:
    lock = json.loads((ROOT / "infra/images.arm64-dev.lock.json").read_text())
    assert lock["images"]["keycloak"]["version"] == "26.7.4"
    actual = {
        str(path.relative_to(THEME)) for path in THEME.rglob("*") if path.is_file()
    }
    assert actual == RUNTIME_FILES | {"README.md"}
    assert not any(path.is_symlink() for path in THEME.rglob("*"))
    configuration = properties((THEME / "theme.properties").read_text())
    assert configuration == {
        "parent": "keycloak.v2",
        "import": "common/keycloak",
        "styles": "css/styles.css css/platform.css",
        "darkMode": "false",
        "locales": "en,zh-CN",
    }
    # Native login.ftl/template.ftl/fields/buttons remain in the installed parent.
    assert not any(THEME.rglob("*.js"))
    assert {path.name for path in THEME.rglob("*.ftl")} == {"footer.ftl"}


def test_theme_only_reuses_the_existing_product_logo() -> None:
    assert (THEME / "resources/img/logo.jpg").read_bytes() == (
        ROOT / "apps/web/public/assets/logo.png"
    ).read_bytes()
    validate_css((THEME / "resources/css/platform.css").read_text())


@pytest.mark.parametrize("language", ["en", "zh_CN"])
def test_locale_keeps_brand_generic_errors_and_safe_help(language: str) -> None:
    messages = properties(
        (THEME / f"messages/messages_{language}.properties").read_text()
    )
    counterpart = "zh_CN" if language == "en" else "en"
    assert (
        messages.keys()
        == properties(
            (THEME / f"messages/messages_{counterpart}.properties").read_text()
        ).keys()
    )
    for key, value in messages.items():
        assert value and "local-acceptance-manual" not in value
        assert not re.search(
            r"\$\{|https?:|javascript:|data:|/protocol/", value, re.IGNORECASE
        )
        if key == "loginTitleHtml":
            validate_brand(value)
        else:
            assert not re.search(r"[<>{}]", value), "other messages stay plain text"
    assert "Agent业务产出平台" in messages["loginTitle"]
    assert "Agent业务产出平台" in messages["loginTitleHtml"]
    for key in (
        "invalidUsernameMessage",
        "invalidUsernameOrEmailMessage",
        "invalidPasswordMessage",
        "accountTemporarilyDisabledMessage",
        "accountPermanentlyDisabledMessage",
    ):
        assert messages[key] == messages["invalidUserMessage"], (
            "do not reveal account state"
        )
    assert messages["missingUsernameMessage"] != messages["missingPasswordMessage"]
    validate_footer((THEME / "footer.ftl").read_text())


@pytest.mark.parametrize(
    "markup",
    [
        '<iframe src="/login"></iframe>',
        '<form action="/login"></form>',
        '<input name="password">',
        "<script>alert(1)</script>",
        '<p onclick="alert(1)">Sign in</p>',
        '<img src="https://outside.invalid/logo.png">',
        '<span style="display:none">Error</span>',
        "<div>${realm.name}</div>",
        '<div class="abp-brand">{0}</div>',
        "<div><p>Unclosed brand</div>",
    ],
)
def test_brand_guard_rejects_active_external_or_identity_markup(markup: str) -> None:
    with pytest.raises(AssertionError):
        validate_brand(markup)


@pytest.mark.parametrize(
    "addition",
    [
        '@import "https://outside.invalid/style.css";',
        ".brand {background:url(https://outside.invalid/pixel)}",
        ".brand {background:url(data:image/png;base64,AA)}",
        ".brand {background:url(//outside.invalid/pixel)}",
        "#password {display:none}",
        ".kc-feedback-text {visibility:hidden}",
        "#kc-login {pointer-events:none}",
        "#username {opacity:0}",
        ".brand {background:u\\72l(//outside.invalid/pixel)}",
    ],
)
def test_css_guard_rejects_remote_resources_and_hidden_controls(addition: str) -> None:
    original = (THEME / "resources/css/platform.css").read_text()
    with pytest.raises(AssertionError):
        validate_css(original + addition)


@pytest.mark.parametrize(
    "addition",
    [
        '<#include "login.ftl">',
        "<#assign target=url.loginAction>",
        "${url.loginAction}",
        '<script>fetch("/login")</script>',
        '<form method="post"></form>',
    ],
)
def test_footer_guard_rejects_custom_authentication_or_code(addition: str) -> None:
    original = (THEME / "footer.ftl").read_text()
    with pytest.raises(AssertionError):
        validate_footer(original + addition)
