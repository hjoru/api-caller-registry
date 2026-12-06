"""讀取 callers.json 並產生 Lambda 的 ALLOWED_CALLERS（只用標準函式庫，打包前檢查也會用到）。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# repo 根目錄（adapters/aws-lambda/src/caller_registry/allowlist.py 往上四層）；Lambda 裡改用 CALLERS_FILE 環境變數
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CALLERS_FILE = REPO_ROOT / "callers" / "callers.json"

# Lambda 所有環境變數合計上限 4KB，保留空間給其他變數
MAX_ENV_BYTES = 3500

Caller = dict[str, Any]


def load_callers(path: Path | str = DEFAULT_CALLERS_FILE) -> list[Caller]:
    return json.loads(Path(path).read_text())["callers"]


def allowed_callers_env(callers: list[Caller]) -> str:
    """與 infra/app 的 local.allowed_callers 相同。"""
    return ",".join(c["id"] for c in callers)


def check_lambda_limits(callers: list[Caller]) -> list[str]:
    """Lambda 所有環境變數合計上限 4KB；ALLOWED_CALLERS 超過時改用其他存放方式（例如 SSM、DynamoDB）。"""
    size = len(allowed_callers_env(callers).encode())
    if size > MAX_ENV_BYTES:
        return [f"ALLOWED_CALLERS is {size} bytes, exceeds {MAX_ENV_BYTES} (Lambda env limit is 4KB)"]
    return []
