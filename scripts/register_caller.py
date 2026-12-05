"""由 GitHub Action 呼叫，新增 caller 或替既有 caller 換 public key。

輸入一律從環境變數讀，避免 workflow 中的 script injection：
  ISSUE_BODY                              issue form 內容（issue 觸發）
  CALLER_ID / CALLER_DESCRIPTION / CALLER_PUBLIC_KEY   workflow_dispatch 觸發
  REQUESTER                               申請人 GitHub 帳號
輸出到 $GITHUB_OUTPUT：caller_id、action（registered / rotated）、error
"""
from __future__ import annotations

import os
import re
import sys
from datetime import date

import _path  # noqa: F401
from caller_registry.registry import (
    CALLER_ID_PATTERN,
    InvalidPublicKey,
    load_callers,
    normalize_public_key,
    save_callers,
    validate_callers,
)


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
    public_key = os.environ.get("CALLER_PUBLIC_KEY", "")
    if os.environ.get("ISSUE_BODY"):
        fields = parse_issue_form(os.environ["ISSUE_BODY"])
        caller_id = fields.get("Caller ID", "")
        description = fields.get("Description", "")
        public_key = fields.get("Public Key", "")

    caller_id = caller_id.strip().lower()
    description = " ".join(description.split())[:200]
    owner = os.environ.get("REQUESTER", "")

    if not owner:
        fail("REQUESTER is required")
    if not CALLER_ID_PATTERN.match(caller_id):
        fail(f'Caller ID "{caller_id}" 格式不正確：只能用小寫英數與 "-"，長度 3~40，且不能以 "-" 開頭或結尾。')
    try:
        public_key = normalize_public_key(public_key)
    except InvalidPublicKey as e:
        fail(str(e))

    callers = load_callers()
    existing = next((c for c in callers if c["id"] == caller_id), None)
    if existing and existing["owner"] != owner:
        fail(f'Caller ID "{caller_id}" 已經被 @{existing["owner"]} 註冊。')

    today = date.today().isoformat()
    if existing:
        if existing["public_key"] == public_key:
            fail("public key 與目前註冊的相同，沒有需要變更的內容。")
        existing.update(public_key=public_key, rotatedAt=today)
        if description:
            existing["description"] = description
        action = "rotated"
    else:
        callers.append({
            "id": caller_id,
            "owner": owner,
            "description": description,
            "public_key": public_key,
            "registeredAt": today,
        })
        action = "registered"

    errors = validate_callers(callers)
    if errors:
        fail("\n".join(errors))

    save_callers(callers)
    set_output("caller_id", caller_id)
    set_output("action", action)
    print(f"{action} {caller_id} for {owner}")


if __name__ == "__main__":
    main()
