import io
import json
import urllib.error

import pytest

import llm


class FakeResponse:
    def __init__(self, body, content_type="application/json; charset=UTF-8"):
        self._body = body.encode() if isinstance(body, str) else body
        self.headers = {"Content-Type": content_type}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ok_body(text, **candidate):
    c = {"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}
    c.update(candidate)
    return json.dumps({"candidates": [c]})


@pytest.fixture
def calls(monkeypatch):
    """記錄送出的 request；responses 依序回傳（可放 Exception）。"""
    state = {"requests": [], "responses": []}

    def fake_urlopen(req, timeout):
        state["requests"].append(req)
        r = state["responses"].pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    return state


def http_error(code, body="{}"):
    return urllib.error.HTTPError("u", code, "err", {}, io.BytesIO(body.encode()))


def test_success_and_request_shape(calls):
    calls["responses"].append(FakeResponse(ok_body('{"status": "ok"}')))
    assert llm.generate("SYS", "USER", json_output=True) == '{"status": "ok"}'

    req = calls["requests"][0]
    assert "gemini-3.5-flash-lite:generateContent" in req.full_url
    assert req.get_header("X-goog-api-key") == "test-key"
    body = json.loads(req.data)
    assert body["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert body["contents"][0]["parts"][0]["text"] == "USER"
    assert body["generationConfig"]["temperature"] == 0
    assert body["generationConfig"]["responseMimeType"] == "application/json"


def test_model_override(calls, monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    calls["responses"].append(FakeResponse(ok_body("x")))
    llm.generate("s", "u")
    assert "gemini-3.8-flash:generateContent" in calls["requests"][0].full_url


def test_plain_text_ok_response_fails(calls):
    """GitHub Models 停用後的行為：HTTP 200 + text/plain 'OK'。必須失敗，不能當成模型輸出。"""
    calls["responses"].append(FakeResponse("OK\r\n", content_type="text/plain"))
    with pytest.raises(llm.LLMError, match="不是 JSON"):
        llm.generate("s", "u")


def test_missing_api_key(calls, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY"):
        llm.generate("s", "u")
    assert calls["requests"] == []


def test_retries_then_succeeds(calls):
    calls["responses"] += [http_error(429), http_error(503), FakeResponse(ok_body("done"))]
    assert llm.generate("s", "u") == "done"
    assert len(calls["requests"]) == 3


def test_quota_exhausted_fails_with_hint(calls):
    calls["responses"] += [http_error(429)] * llm.MAX_ATTEMPTS
    with pytest.raises(llm.LLMError, match="額度"):
        llm.generate("s", "u")


def test_client_error_not_retried(calls):
    calls["responses"].append(http_error(400, '{"error": "bad request"}'))
    with pytest.raises(llm.LLMError, match="HTTP 400"):
        llm.generate("s", "u")
    assert len(calls["requests"]) == 1


@pytest.mark.parametrize("data, message", [
    ({"promptFeedback": {"blockReason": "SAFETY"}}, "擋下"),
    ({"candidates": []}, "沒有回傳"),
    ({"candidates": [{"content": {"parts": [{"text": "partial"}]}, "finishReason": "MAX_TOKENS"}]}, "MAX_TOKENS"),
    ({"candidates": [{"content": {"parts": [{"text": "  "}]}, "finishReason": "STOP"}]}, "空的"),
])
def test_bad_responses_fail(calls, data, message):
    calls["responses"].append(FakeResponse(json.dumps(data)))
    with pytest.raises(llm.LLMError, match=message):
        llm.generate("s", "u")


def test_thought_parts_are_skipped():
    data = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"text": "thinking...", "thought": True},
        {"text": "answer"},
    ]}}]}
    assert llm.extract_text(data) == "answer"
