from datetime import date

import pytest

import on_call

DOC = """# 每週值班人員

| 週一日期 | 值班人員 |
|---|---|
| 2026-11-30 | @alice |
| 2026-12-07 | bob |
"""


def test_parse():
    assert on_call.parse(DOC) == {date(2026, 11, 30): "alice", date(2026, 12, 7): "bob"}


@pytest.mark.parametrize(
    "day,login",
    [
        (date(2026, 11, 30), "alice"),  # 週一
        (date(2026, 12, 6), "alice"),   # 週日仍是同一週
        (date(2026, 12, 7), "bob"),
        (date(2026, 12, 13), "bob"),
        (date(2026, 12, 14), None),     # 沒排班
        (date(2026, 11, 29), None),
    ],
)
def test_on_call(day, login):
    assert on_call.on_call(on_call.parse(DOC), day) == login


def test_non_monday_is_rejected():
    with pytest.raises(ValueError):
        on_call.parse("| 2026-12-01 | @alice |")


def test_repo_doc_is_valid():
    assert on_call.parse(on_call.ON_CALL_FILE.read_text())
