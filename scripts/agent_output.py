"""從 gh aw 的 agent 輸出（$GH_AW_AGENT_OUTPUT）取出自訂 safe output 工具的參數。

  python scripts/agent_output.py AGENT_OUTPUT TOOL FIELD --out FILE

agent 必須剛好呼叫一次 TOOL，且 FIELD 是非空字串，否則失敗（錯誤訊息也寫到 $GITHUB_OUTPUT 的 error）。
取出的內容仍是 AI 產出，後續一律交給驗證腳本檢查。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


class AgentOutputError(RuntimeError):
    pass


def extract(agent_output: str, tool: str, field: str) -> str:
    try:
        data = json.loads(agent_output)
    except json.JSONDecodeError as e:
        raise AgentOutputError(f"agent 輸出不是合法的 JSON：{e}") from e
    items = [i for i in (data.get("items") or []) if isinstance(i, dict) and i.get("type") == tool]
    if len(items) != 1:
        raise AgentOutputError(f"AI 必須剛好呼叫一次 {tool}，實際呼叫 {len(items)} 次")
    value = items[0].get(field)
    if not isinstance(value, str) or not value.strip():
        raise AgentOutputError(f"{tool} 的 {field} 必須是非空字串")
    return value


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("agent_output", type=Path)
    p.add_argument("tool")
    p.add_argument("field")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    try:
        if not args.agent_output.is_file():
            raise AgentOutputError("找不到 agent 輸出，AI 可能沒有完成執行")
        value = extract(args.agent_output.read_text(), args.tool, args.field)
    except AgentOutputError as e:
        print(str(e), file=sys.stderr)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write(f"error<<__EOF__\n{e}\n__EOF__\n")
        sys.exit(1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(value)
    print(f"wrote {args.out} ({len(value)} chars)")


if __name__ == "__main__":
    main()
