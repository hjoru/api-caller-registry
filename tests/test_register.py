import json

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

import register_caller
from conftest import public_pem


def issue_body(caller_id, key_pem, description="_No response_"):
    return (
        f"### Caller ID\n\n{caller_id}\n\n"
        f"### Description\n\n{description}\n\n"
        f"### Public Key\n\n```text\n{key_pem.strip()}\n```\n"
    )


@pytest.fixture
def registry(tmp_path, monkeypatch):
    f = tmp_path / "callers.json"
    f.write_text(json.dumps({"callers": []}))
    monkeypatch.setattr(register_caller, "load_callers", lambda: json.loads(f.read_text())["callers"])
    monkeypatch.setattr(register_caller, "save_callers",
                        lambda c: f.write_text(json.dumps({"callers": c})))
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    for k in ("CALLER_ID", "CALLER_DESCRIPTION", "CALLER_PUBLIC_KEY"):
        monkeypatch.delenv(k, raising=False)
    return f, out


def run(monkeypatch, body, requester):
    monkeypatch.setenv("ISSUE_BODY", body)
    monkeypatch.setenv("REQUESTER", requester)
    register_caller.main()


def test_parse_issue_form():
    pem = public_pem(ec.generate_private_key(ec.SECP256R1()))
    fields = register_caller.parse_issue_form(issue_body("my-svc", pem))
    assert fields["Caller ID"] == "my-svc"
    assert fields["Description"] == ""
    assert fields["Public Key"] == pem.strip()


def test_register_then_rotate(registry, monkeypatch):
    f, out = registry
    pem1 = public_pem(ec.generate_private_key(ec.SECP256R1()))
    pem2 = public_pem(ec.generate_private_key(ec.SECP256R1()))

    run(monkeypatch, issue_body("my-svc", pem1, "demo"), "alice")
    callers = json.loads(f.read_text())["callers"]
    assert callers[0]["id"] == "my-svc" and callers[0]["owner"] == "alice"
    assert "action<<__EOF__\nregistered" in out.read_text()

    run(monkeypatch, issue_body("my-svc", pem2), "alice")
    callers = json.loads(f.read_text())["callers"]
    assert callers[0]["public_key"] == pem2 and callers[0]["description"] == "demo"
    assert "action<<__EOF__\nrotated" in out.read_text()


def test_other_owner_cannot_take_over(registry, monkeypatch):
    pem = public_pem(ec.generate_private_key(ec.SECP256R1()))
    run(monkeypatch, issue_body("my-svc", pem), "alice")
    with pytest.raises(SystemExit):
        run(monkeypatch, issue_body("my-svc", public_pem(ec.generate_private_key(ec.SECP256R1()))), "mallory")


def test_invalid_key_rejected(registry, monkeypatch):
    with pytest.raises(SystemExit):
        run(monkeypatch, issue_body("my-svc", "not a key"), "alice")
