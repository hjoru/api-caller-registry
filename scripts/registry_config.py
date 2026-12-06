"""讀取 registry.config.json：註冊流程中會因部署環境而不同的設定（不需要第三方套件）。

  timezone       註冊日期、文件日期、值班週次使用的時區（IANA 名稱，例如 Asia/Taipei）
  deploy_target  「已註冊」的 caller 會被部署到哪裡，顯示在 PR 說明與 docs/CALLERS.md，
                 例如「Lambda 的 `ALLOWED_CALLERS`」。換 adapter 時一起改。

  python scripts/registry_config.py   把所有設定寫到 $GITHUB_OUTPUT（給 workflow 用）
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = ROOT / "registry.config.json"
REQUIRED = ("timezone", "deploy_target")


@lru_cache(maxsize=1)
def load() -> dict[str, str]:
    cfg = json.loads(CONFIG_FILE.read_text())
    missing = [k for k in REQUIRED if not cfg.get(k)]
    if missing:
        raise ValueError(f"registry.config.json 缺少設定：{', '.join(missing)}")
    ZoneInfo(cfg["timezone"])  # 時區名稱錯誤時在這裡就失敗
    return cfg


def tz() -> ZoneInfo:
    return ZoneInfo(load()["timezone"])


def today() -> date:
    return datetime.now(tz()).date()


def local_date(timestamp: str) -> date:
    """把 GitHub event 的 ISO 8601 時間（例如 2026-12-06T14:31:35Z）轉成設定時區的日期。"""
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(tz()).date()


def main() -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    for key, value in load().items():
        print(f"{key}={value}")
        if out:
            with open(out, "a") as f:
                f.write(f"{key}<<__EOF__\n{value}\n__EOF__\n")


if __name__ == "__main__":
    main()
