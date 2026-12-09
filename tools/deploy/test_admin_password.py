import io
from typing import Any

import pytest

from tools.deploy import admin_password


@pytest.mark.parametrize(
    "value",
    ["short", "x" * 129, "bad\x07password", "tab\tpassword1", "del\x7fpassword1"],
)
def test_invalid_passwords_are_refused(value: str) -> None:
    with pytest.raises(ValueError):
        admin_password.validate(value)


def test_valid_passwords_are_accepted() -> None:
    assert admin_password.validate("长密码也可以12345") == "长密码也可以12345"
    assert admin_password.validate("x" * 128)


class FakeClient:
    def __init__(self, actions: list[str]) -> None:
        self.calls: list[tuple[str, str, Any, int]] = []
        self.actions = actions

    def _call(
        self, method: str, path: str, body: Any, auth: bool = True, expected: int = 200
    ) -> Any:
        self.calls.append((method, path, body, expected))
        if path.endswith("exact=true"):
            return [{"id": "u1"}]
        if method == "GET":
            return {"id": "u1", "requiredActions": self.actions}
        return None


def test_password_is_set_non_temporary_and_required_actions_are_cleared() -> None:
    client = FakeClient(["UPDATE_PASSWORD"])
    admin_password.set_password(client, "abp", "new-password-1")
    reset = next(c for c in client.calls if c[1].endswith("reset-password"))
    assert (
        reset[2] == {"type": "password", "value": "new-password-1", "temporary": False}
        and reset[3] == 204
    )
    assert client.calls[-1][0] == "PUT" and client.calls[-1][2]["requiredActions"] == []


def test_main_refuses_an_invalid_password_before_any_network_call(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert admin_password.main({}, io.StringIO("short\n")) == 1
    assert "8–128" in capsys.readouterr().err
