"""由 GitHub Action 呼叫，把新的 caller 加進 callers/callers.json。

Public key 不在這裡處理：PR merge、部署完成後，管理員與 caller 另外溝通，
再用 scripts/set_caller_key.py 寫進 SSM。

輸入一律從環境變數讀，避免 workflow 中的 script injection：
  ISSUE_BODY                         issue form 內容（issue 觸發）
  CALLER_ID / CALLER_DESCRIPTION     workflow_dispatch 觸發
  REQUESTER                          申請人 GitHub 帳號
輸出到 $GITHUB_OUTPUT：caller_id、error
"""
from __future__ import annotations

import os
import re
import sys
from datetime import date

import _path  # noqa: F401
from caller_registry.registry import CALLER_ID_PATTERN, load_callers, save_callers, validate_callers


def parse_issue_form(body: str) -> dict[str, str]:
    """issue form 產出的格式為「### 標題\\n\\n值」；textarea 設了 render 時值會包在 ``` 裡。"""
    fields: dict[str, str] = {}
    for section in re.split(r"^###\s+", body, flags=re.M)[1:]:
        title, _, value = section.partition("\n")
        value = value.strip()
        value = re.sub(r"^```[a-zA-Z]*\n|\n?```$", "", value).strip()
        fields[title.strip()] = "" if value == "_No response_" else value
    return fields


def set_output(key: str, value: str) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"{key}<<__EOF__\n{value}\n__EOF__\n")


def fail(msg: str) -> None:
    print(msg, file=sys.stderr)
    set_output("error", msg)
    sys.exit(1)


def main() -> None:
    caller_id = os.environ.get("CALLER_ID", "")
    description = os.environ.get("CALLER_DESCRIPTION", "")
    if os.environ.get("ISSUE_BODY"):
        fields = parse_issue_form(os.environ["ISSUE_BODY"])
        caller_id = fields.get("Caller ID", "")
        description = fields.get("Description", "")

    caller_id = caller_id.strip().lower()
    description = " ".join(description.split())[:200]
    owner = os.environ.get("REQUESTER", "")

    if not owner:
        fail("REQUESTER is required")
    if not CALLER_ID_PATTERN.match(caller_id):
        fail(f'Caller ID "{caller_id}" 格式不正確：只能用小寫英數與 "-"，長度 3~40，且不能以 "-" 開頭或結尾。')

    callers = load_callers()
    existing = next((c for c in callers if c["id"] == caller_id), None)
    if existing:
        fail(f'Caller ID "{caller_id}" 已經被 @{existing["owner"]} 註冊。')

    callers.append({
        "id": caller_id,
        "owner": owner,
        "description": description,
        "registeredAt": date.today().isoformat(),
    })
    errors = validate_callers(callers)
    if errors:
        fail("\n".join(errors))

    save_callers(callers)
    set_output("caller_id", caller_id)
    print(f"registered {caller_id} for {owner}")


if __name__ == "__main__":
    main()
