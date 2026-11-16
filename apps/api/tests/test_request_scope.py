import pytest

from agent_platform_api.request_scope import memoized, request_read_memo


def test_inputs_are_remembered_only_inside_a_scope_and_never_across_scopes() -> None:
    calls: list[int] = []

    def read() -> int:
        calls.append(1)
        return len(calls)

    assert memoized("k", read) == 1 and memoized("k", read) == 2
    with request_read_memo():
        assert memoized("k", read) == 3
        assert memoized("k", read) == 3
        with request_read_memo():
            assert memoized("k", read) == 3
        assert memoized("other", read) == 4
    assert memoized("k", read) == 5
    with request_read_memo():
        assert memoized("k", read) == 6


def test_a_failed_read_is_never_remembered() -> None:
    attempts: list[int] = []

    def read() -> int:
        attempts.append(1)
        if len(attempts) < 3:
            raise ValueError("unavailable")
        return 7

    with request_read_memo():
        for _ in range(2):
            with pytest.raises(ValueError):
                memoized("k", read)
        assert memoized("k", read) == 7
        assert memoized("k", read) == 7
    assert len(attempts) == 3


def test_equal_keys_of_different_owners_do_not_collide() -> None:
    with request_read_memo():
        assert memoized(("principal", 1, "a"), lambda: "one") == "one"
        assert memoized(("principal", 2, "a"), lambda: "two") == "two"
