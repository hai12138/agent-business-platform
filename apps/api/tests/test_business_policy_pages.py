from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.business.policy_pages import Page, PolicyDetail, Window, visible_page


@pytest.mark.parametrize("values", [dict(limit=v) for v in (0, 101, True, 1.0, "1")] +
                         [dict(offset=v) for v in (-1, True, 1.0, "0")] + [dict(total=5)])
def test_closed_strict_window(values):
    with pytest.raises(ValidationError):
        Window(**values)


@pytest.mark.parametrize("size,offset,expected,next_offset", [
    (0, 0, (), None), (5, 0, (0, 2), 2), (5, 2, (4,), None),
    (5, 3, (), None), (4, 0, (0, 2), None), (100, 10**30, (), None)])
def test_only_visible_rows_count_and_continuation_is_truthful(size, offset, expected, next_offset):
    page = visible_page((i for i in range(size) if i % 2 == 0), Window(limit=2, offset=offset))
    assert page.items == expected and page.next_offset == next_offset
    assert set(page.model_dump()) == {"items", "limit", "offset", "next_offset"}


@pytest.mark.parametrize("values", [dict(items=(1,), limit=2, offset=0, next_offset=1),
    dict(items=(), limit=1, offset=0, next_offset=0),
    dict(items=(1, 2), limit=1, offset=0, next_offset=None),
    dict(items=(1,), limit=1, offset=0, next_offset=2)])
def test_invalid_continuation_rejected(values):
    with pytest.raises(ValidationError):
        Page[int](**values)


def test_required_fields_and_closed_detail():
    with pytest.raises(ValidationError):
        Page[int](items=(), limit=20, offset=0)
    with pytest.raises(ValidationError):
        PolicyDetail(head={}, selected={}, actor=uuid4())
