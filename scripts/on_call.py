"""從 docs/ON_CALL.md 查出某天的值班人員（不需要第三方套件）。

  python scripts/on_call.py [--date YYYY-MM-DD]

印出值班人員的 GitHub 帳號（不含 @），並寫入 $GITHUB_OUTPUT 的 login。
找不到值班人員時 login 為空字串，並印出 GitHub Actions warning，不讓流程失敗。
"""
from __future__ import annotations

import argparse
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ON_CALL_FILE = ROOT / "docs" / "ON_CALL.md"
TZ = ZoneInfo("Asia/Taipei")
ROW = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*@?([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)\s*\|\s*$")


def parse(doc: str) -> dict[date, str]:
    """回傳 {週一日期: GitHub 帳號}。不是週一的日期視為錯誤，避免排班表打錯字。"""
    weeks: dict[date, str] = {}
    for line in doc.splitlines():
        m = ROW.match(line.strip())
        if not m:
            continue
        start = date.fromisoformat(m.group(1))
        if start.weekday() != 0:
            raise ValueError(f"{start} 不是週一，請修正 docs/ON_CALL.md")
        weeks[start] = m.group(2)
    return weeks


def on_call(weeks: dict[date, str], day: date) -> str | None:
    return weeks.get(day - timedelta(days=day.weekday()))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--date", type=date.fromisoformat, default=datetime.now(TZ).date())
    args = p.parse_args()

    login = on_call(parse(ON_CALL_FILE.read_text()), args.date) or ""
    if login:
        print(login)
    else:
        print(f"::warning::docs/ON_CALL.md 找不到 {args.date} 那週的值班人員")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"login={login}\n")


if __name__ == "__main__":
    main()
