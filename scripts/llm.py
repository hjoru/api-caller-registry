"""呼叫 Gemini API（Google AI Studio 免費額度）產生文字。只用標準函式庫。

  python scripts/llm.py --system SYSTEM_PROMPT_FILE --prompt PROMPT_FILE --out RESPONSE_FILE [--json]

環境變數：
  GEMINI_API_KEY   必填（GitHub Actions 中來自 secrets.GEMINI_API_KEY）
  GEMINI_MODEL     選填，預設 gemini-3.5-flash-lite

任何非預期的回應（HTTP 錯誤、不是 JSON、沒有產出文字、被安全機制擋下）都直接失敗，
不會把奇怪的內容當成模型輸出往下傳。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
RETRY_STATUS = {429, 500, 503}
MAX_ATTEMPTS = 4
TIMEOUT_SECONDS = 120


class LLMError(RuntimeError):
    pass


def _post(url: str, api_key: str, body: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                raw = resp.read().decode()
                content_type = resp.headers.get("Content-Type", "")
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            if e.code in RETRY_STATUS and attempt < MAX_ATTEMPTS:
                wait = 2 ** attempt * 5
                print(f"Gemini API HTTP {e.code}，{wait} 秒後重試（第 {attempt} 次）", file=sys.stderr)
                time.sleep(wait)
                continue
            hint = "（免費額度可能已用完，等額度恢復後再重跑）" if e.code == 429 else ""
            raise LLMError(f"Gemini API HTTP {e.code}{hint}: {detail}") from e
        except urllib.error.URLError as e:
            raise LLMError(f"無法連線到 Gemini API：{e.reason}") from e

    if "application/json" not in content_type:
        raise LLMError(f"Gemini API 回傳的不是 JSON（Content-Type: {content_type!r}）：{raw[:200]!r}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise LLMError(f"Gemini API 回傳的 JSON 無法解析：{raw[:200]!r}") from e


def extract_text(data: dict) -> str:
    feedback = data.get("promptFeedback") or {}
    if feedback.get("blockReason"):
        raise LLMError(f"請求被 Gemini 擋下：{feedback['blockReason']}")
    candidates = data.get("candidates") or []
    if not candidates:
        raise LLMError(f"Gemini 沒有回傳任何結果：{json.dumps(data)[:300]}")
    candidate = candidates[0]
    finish = candidate.get("finishReason")
    if finish not in (None, "STOP"):
        raise LLMError(f"Gemini 產出未正常結束（finishReason={finish}），可能被截斷或被擋下")
    parts = (candidate.get("content") or {}).get("parts") or []
    # 有些模型會先輸出 thought part，只取正式輸出
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text.strip():
        raise LLMError("Gemini 回傳的內容是空的")
    return text


def generate(system_prompt: str, prompt: str, *, json_output: bool = False,
             api_key: str | None = None, model: str | None = None) -> str:
    api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise LLMError("缺少 GEMINI_API_KEY：請到 Google AI Studio 申請 API key，並設成 repo secret GEMINI_API_KEY")
    model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL

    config: dict = {"temperature": 0, "maxOutputTokens": 8192}
    if json_output:
        config["responseMimeType"] = "application/json"
    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": config,
    }
    return extract_text(_post(ENDPOINT.format(model=model), api_key, body))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--system", type=Path, required=True)
    p.add_argument("--prompt", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--json", action="store_true", help="要求模型輸出 JSON")
    args = p.parse_args()
    try:
        text = generate(args.system.read_text(), args.prompt.read_text(), json_output=args.json)
    except LLMError as e:
        print(str(e), file=sys.stderr)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write(f"error<<__EOF__\n{e}\n__EOF__\n")
        sys.exit(1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text)
    print(f"wrote {args.out} ({len(text)} chars)")


if __name__ == "__main__":
    main()
