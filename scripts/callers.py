"""callers/callers.json 的讀寫與驗證（不需要第三方套件）。

callers.json 是註冊流程與 adapter 之間唯一的介面：註冊流程只負責維護這份檔案，
adapter（例如 adapters/aws-lambda）讀它並部署到實際的 infra。
adapter 自己的限制（例如 Lambda 環境變數大小）由 adapter 檢查。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CALLERS_FILE = ROOT / "callers" / "callers.json"

# 小寫英數與 -，3~40 字元，不能以 - 開頭或結尾
CALLER_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
# key 一律不放在 repo
FORBIDDEN_KEYS = {"public_key", "publicKey", "key", "secret"}

Caller = dict[str, Any]


def load_callers(path: Path | str = CALLERS_FILE) -> list[Caller]:
    return json.loads(Path(path).read_text())["callers"]


def save_callers(callers: list[Caller], path: Path | str = CALLERS_FILE) -> None:
    ordered = sorted(callers, key=lambda c: c["id"])
    Path(path).write_text(json.dumps({"callers": ordered}, indent=2, ensure_ascii=False) + "\n")


def validate_callers(callers: list[Caller]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for c in callers:
        cid = c.get("id", "")
        if not isinstance(cid, str) or not CALLER_ID_PATTERN.match(cid):
            errors.append(f'invalid caller id: "{cid}"')
        if cid in seen:
            errors.append(f'duplicate caller id: "{cid}"')
        seen.add(cid)
        if not c.get("owner"):
            errors.append(f'caller "{cid}" has no owner')
        if FORBIDDEN_KEYS & set(c):
            errors.append(f'caller "{cid}": key 不放在 callers.json，請依 adapter 的說明另外設定')
    return errors
