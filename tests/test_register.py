import json

import pytest

import register_caller


def issue_body(caller_id, description="_No response_"):
    return f"### Caller ID\n\n{caller_id}\n\n### Description\n\n{description}\n"


@pytest.fixture
def registry(tmp_path, monkeypatch):
    f = tmp_path / "callers.json"
    f.write_text(json.dumps({"callers": []}))
    monkeypatch.setattr(register_caller, "load_callers", lambda: json.loads(f.read_text())["callers"])
    monkeypatch.setattr(register_caller, "save_callers",
                        lambda c: f.write_text(json.dumps({"callers": c})))
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    for k in ("CALLER_ID", "CALLER_DESCRIPTION"):
        monkeypatch.delenv(k, raising=False)
    return f, out


def run(monkeypatch, body, requester):
    monkeypatch.setenv("ISSUE_BODY", body)
    monkeypatch.setenv("REQUESTER", requester)
    register_caller.main()


def test_parse_issue_form():
    fields = register_caller.parse_issue_form(issue_body("my-svc"))
    assert fields == {"Caller ID": "my-svc", "Description": ""}


def test_register(registry, monkeypatch):
    f, out = registry
    run(monkeypatch, issue_body("My-Svc", "demo  service"), "alice")
    callers = json.loads(f.read_text())["callers"]
    assert len(callers) == 1
    assert callers[0]["id"] == "my-svc"
    assert callers[0]["owner"] == "alice"
    assert callers[0]["description"] == "demo service"
    assert "public_key" not in callers[0]
    assert "caller_id<<__EOF__\nmy-svc" in out.read_text()


def test_duplicate_is_rejected(registry, monkeypatch):
    run(monkeypatch, issue_body("my-svc"), "alice")
    with pytest.raises(SystemExit):
        run(monkeypatch, issue_body("my-svc"), "alice")


def test_invalid_id_is_rejected(registry, monkeypatch):
    with pytest.raises(SystemExit):
        run(monkeypatch, issue_body("-bad"), "alice")
