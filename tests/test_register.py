import json

import pytest

import register_caller

TODAY = "2026-12-06"
EXISTING = {"id": "old-svc", "owner": "bob", "description": "existing", "registeredAt": "2026-01-01"}


def issue_body(caller_id, description="_No response_"):
    return f"### Caller ID\n\n{caller_id}\n\n### Description\n\n{description}\n"


def new_entry(**overrides):
    entry = {"id": "my-svc", "owner": "alice", "description": "demo service", "registeredAt": TODAY}
    entry.update(overrides)
    return entry


@pytest.fixture
def env(tmp_path, monkeypatch):
    f = tmp_path / "callers.json"
    f.write_text(json.dumps({"callers": [EXISTING]}))
    monkeypatch.setattr(register_caller, "load_callers", lambda: json.loads(f.read_text())["callers"])
    monkeypatch.setattr(register_caller, "save_callers", lambda c: f.write_text(json.dumps({"callers": c})))
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("REQUESTER", "alice")
    monkeypatch.setenv("REG_DATE", TODAY)
    monkeypatch.setenv("ISSUE_BODY", issue_body("My-Svc", "demo  service"))
    for k in ("CALLER_ID", "CALLER_DESCRIPTION"):
        monkeypatch.delenv(k, raising=False)

    class Env:
        callers_file = f
        output = out

        def respond(self, payload):
            """模擬模型輸出，執行 apply。payload 可以是 dict 或原始字串。"""
            r = tmp_path / "response.txt"
            r.write_text(payload if isinstance(payload, str) else json.dumps(payload))
            register_caller.cmd_apply(r)

        def callers(self):
            return json.loads(f.read_text())["callers"]

        def error(self):
            return out.read_text() if out.exists() else ""

    return Env()


def ok(callers, caller_id="my-svc"):
    return {"status": "ok", "caller_id": caller_id, "callers": callers}


# ---------- parse / prompt ----------

def test_parse_issue_form():
    assert register_caller.parse_issue_form(issue_body("my-svc")) == {"Caller ID": "my-svc", "Description": ""}


def test_prompt_contains_request_and_marks_data(env, tmp_path):
    out = tmp_path / "prompt.txt"
    register_caller.cmd_prompt(out)
    text = out.read_text()
    assert "申請人 GitHub 帳號：alice" in text
    assert f"今天日期：{TODAY}" in text
    assert "<request>" in text and "My-Svc" in text
    assert "<callers_json>" in text and "old-svc" in text


def test_prompt_from_workflow_dispatch(env, monkeypatch, tmp_path):
    monkeypatch.delenv("ISSUE_BODY")
    monkeypatch.setenv("CALLER_ID", "dispatch-svc")
    out = tmp_path / "prompt.txt"
    register_caller.cmd_prompt(out)
    assert "dispatch-svc" in out.read_text()


# ---------- 正常情況 ----------

def test_valid_model_output_is_applied(env):
    env.respond(ok([new_entry(), EXISTING]))
    ids = [c["id"] for c in env.callers()]
    assert ids == ["my-svc", "old-svc"] or sorted(ids) == ["my-svc", "old-svc"]
    assert "caller_id<<__EOF__\nmy-svc" in env.output.read_text()


def test_model_output_wrapped_in_code_fence(env):
    env.respond("```json\n" + json.dumps(ok([EXISTING, new_entry()])) + "\n```")
    assert len(env.callers()) == 2


def test_empty_description_allowed(env, monkeypatch):
    monkeypatch.setenv("ISSUE_BODY", issue_body("my-svc"))
    env.respond(ok([EXISTING, new_entry(description="")]))
    assert len(env.callers()) == 2


# ---------- 模型拒絕 / 輸出壞掉 ----------

def test_model_rejection_is_reported(env):
    with pytest.raises(SystemExit):
        env.respond({"status": "rejected", "reason": "id 太短"})
    assert "id 太短" in env.error()
    assert len(env.callers()) == 1


def test_non_json_output_fails(env):
    with pytest.raises(SystemExit):
        env.respond("好的，這是更新後的檔案：...")
    assert len(env.callers()) == 1


def test_unknown_status_fails(env):
    with pytest.raises(SystemExit):
        env.respond({"status": "maybe", "callers": [EXISTING, new_entry()]})


# ---------- 不依賴模型的前置檢查 ----------

def test_invalid_id_rejected_before_model(env, monkeypatch):
    monkeypatch.setenv("ISSUE_BODY", issue_body("-bad"))
    with pytest.raises(SystemExit):
        env.respond(ok([EXISTING, new_entry(id="-bad")], "-bad"))
    assert "格式不正確" in env.error()


def test_duplicate_id_rejected_before_model(env, monkeypatch):
    monkeypatch.setenv("ISSUE_BODY", issue_body("old-svc"))
    with pytest.raises(SystemExit):
        env.respond(ok([EXISTING], "old-svc"))
    assert "已經被 @bob 註冊" in env.error()


# ---------- 模型輸出錯誤或被 prompt injection 誘導 ----------

@pytest.mark.parametrize("callers, message", [
    ([new_entry()], "刪除了既有的 caller"),
    ([dict(EXISTING, owner="alice"), new_entry()], "修改了既有的 caller"),
    ([EXISTING], "剛好新增 1 個"),
    ([EXISTING, new_entry(), new_entry(id="extra-svc")], "剛好新增 1 個"),
    ([EXISTING, new_entry(id="other-svc")], "不一致"),
    ([EXISTING, new_entry(owner="mallory")], "owner 必須是申請人"),
    ([EXISTING, new_entry(registeredAt="2020-01-01")], "registeredAt"),
    ([EXISTING, dict(new_entry(), public_key="-----BEGIN PUBLIC KEY-----")], "欄位"),
    ([EXISTING, new_entry(description="a\nb")], "單行"),
    ([EXISTING, new_entry(description="x" * 201)], "200"),
    ([EXISTING, new_entry(), new_entry()], "重複的 id"),
])
def test_bad_model_output_is_rejected(env, callers, message):
    with pytest.raises(SystemExit):
        env.respond(ok(callers))
    assert message in env.error()
    assert env.callers() == [EXISTING]


def test_nfkc_normalized_existing_entry_is_kept_verbatim(env):
    """gh aw 會把全形標點正規化成半形；既有資料仍視為未修改，且存檔保留原文。"""
    original = {**EXISTING, "description": "舊服務：測試，用途"}
    env.callers_file.write_text(json.dumps({"callers": [original]}, ensure_ascii=False))
    normalized = {**original, "description": "舊服務:測試,用途"}
    env.respond(ok([new_entry(), normalized]))
    saved = {c["id"]: c for c in env.callers()}
    assert saved["old-svc"] == original
    assert saved["my-svc"] == new_entry()


def test_mention_wrapped_existing_entry_is_kept_verbatim(env):
    """gh aw 會把 @mention 包成 ``@name``；既有資料仍視為未修改。"""
    original = {**EXISTING, "description": "ask @bob"}
    env.callers_file.write_text(json.dumps({"callers": [original]}))
    env.respond(ok([new_entry(), {**original, "description": "ask ``@bob``"}]))
    assert {c["id"]: c for c in env.callers()}["old-svc"] == original


def test_reg_date_uses_issue_creation_time_in_configured_timezone(monkeypatch):
    monkeypatch.delenv("REG_DATE", raising=False)
    monkeypatch.setenv("ISSUE_CREATED_AT", "2026-12-06T16:30:00Z")
    assert register_caller.reg_date() == "2026-12-07"  # registry.config.json 是 Asia/Taipei
