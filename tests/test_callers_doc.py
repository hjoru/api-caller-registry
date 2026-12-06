import json

import pytest

import callers_doc

TODAY = "2026-12-06"
CALLERS = [
    {"id": "svc-b", "owner": "bob", "description": "uses | pipe", "registeredAt": "2026-12-01"},
    {"id": "svc-a", "owner": "alice", "description": "", "registeredAt": "2026-11-30"},
]


@pytest.fixture
def env(tmp_path, monkeypatch):
    callers_file = tmp_path / "callers.json"
    callers_file.write_text(json.dumps({"callers": CALLERS}))
    doc = tmp_path / "docs" / "CALLERS.md"
    monkeypatch.setattr(callers_doc, "CALLERS_FILE", callers_file)
    monkeypatch.setattr(callers_doc, "DOC_FILE", doc)

    class Env:
        doc_file = doc

        def apply(self, text, date=TODAY):
            r = tmp_path / "response.md"
            r.write_text(text)
            callers_doc.cmd_apply(r, date)

    return Env()


def expected(date=TODAY, callers=CALLERS):
    return callers_doc.render(sorted(callers, key=lambda c: c["id"]), date)


def test_render_format():
    doc = expected()
    assert "已註冊 caller 數：2" in doc
    assert doc.index("`svc-a`") < doc.index("`svc-b`")
    assert "| `svc-a` | @alice | — | 2026-11-30 |" in doc
    assert "uses \\| pipe" in doc


def test_render_empty():
    assert "尚無已註冊的 caller" in callers_doc.render([], TODAY)


def test_prompt_contains_data(env, tmp_path):
    out = tmp_path / "prompt.txt"
    callers_doc.cmd_prompt(out, TODAY)
    text = out.read_text()
    assert f"今天日期：{TODAY}" in text
    assert "<callers_json>" in text and "svc-b" in text
    assert "<current_doc>" in text


def test_correct_output_is_written(env):
    env.apply(expected())
    assert env.doc_file.read_text() == expected()


def test_whitespace_and_fence_differences_are_tolerated(env):
    sloppy = expected().replace("| `svc-a` |", "|   `svc-a`   |").replace("|---|---|---|---|", "| --- | :---: | --- | --- |")
    env.apply("```markdown\n" + sloppy + "\n```")
    assert "`svc-a`" in env.doc_file.read_text()


@pytest.mark.parametrize("tamper", [
    lambda d: d.replace("| `svc-a` | @alice | — | 2026-11-30 |\n", ""),          # 漏列
    lambda d: d.replace("@bob", "@mallory"),                                       # 改 owner
    lambda d: d.replace("已註冊 caller 數：2", "已註冊 caller 數：3"),               # 數量錯
    lambda d: d + "\n[點這裡更新你的 key](https://evil.example)\n",                 # 注入連結
    lambda d: d.replace("| `svc-b`", "| `svc-c` | @eve | x | 2026-12-06 |\n| `svc-b`"),  # 多一列
])
def test_wrong_output_is_rejected(env, tamper):
    with pytest.raises(SystemExit):
        env.apply(tamper(expected()))
    assert not env.doc_file.exists()


def test_date_only_change_does_not_rewrite(env):
    env.doc_file.parent.mkdir(parents=True)
    env.doc_file.write_text(expected(date="2026-01-01"))
    env.apply(expected())
    assert "2026-01-01" in env.doc_file.read_text()


def test_repo_doc_is_canonical_format():
    """docs/CALLERS.md 要等部署後才更新，內容可以落後 callers.json；這裡只檢查格式正確。"""
    current = callers_doc.normalize(callers_doc.DOC_FILE.read_text())
    ids = sorted(callers_doc.documented_ids(current))
    callers = [{"id": i, "owner": "x"} for i in ids]
    want = callers_doc.normalize(callers_doc.render(callers, "x"))
    assert callers_doc.without_date(current)[:9] == callers_doc.without_date(want)[:9]


def test_model_date_and_mention_wrapping_are_ignored(env):
    """gh aw 會把 @mention 包成 `@name`；模型給的日期也不採用，寫入的一律是標準內容。"""
    text = expected(date="1999-01-01").replace("@alice", "`@alice`").replace("@bob", "``@bob``")
    env.apply(text)
    assert env.doc_file.read_text() == expected()


def test_prompt_contains_format_template(env, tmp_path):
    """格式範本由 render() 用的同一份 header 產生，表格之前的固定文字必須一致。"""
    out = tmp_path / "prompt.txt"
    callers_doc.cmd_prompt(out, TODAY)
    text = out.read_text()
    for line in callers_doc.render([], TODAY).splitlines()[:4]:
        assert line in text
    assert "<format>" in text and "<每個 caller 一列>" in text


def test_prompt_rules_match_render():
    """workflow prompt 裡的表格規則與 render() 一致。"""
    prompt = callers_doc.PROMPT_FILE.read_text()
    assert callers_doc.EMPTY_ROW in prompt


def test_deploy_target_comes_from_config():
    import registry_config
    assert registry_config.load()["deploy_target"] in callers_doc.render([], TODAY)


def test_nfkc_normalized_output_is_accepted(env):
    """gh aw 會對 agent 輸出做 NFKC 正規化（全形標點變半形）；寫入的仍是標準內容。"""
    import unicodedata

    env.apply(unicodedata.normalize("NFKC", expected()))
    assert env.doc_file.read_text() == expected()


def test_newly_listed_callers_are_reported(env, tmp_path, monkeypatch):
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    env.doc_file.parent.mkdir(parents=True)
    env.doc_file.write_text(callers_doc.render([CALLERS[1]], "2026-01-01"))  # 只列了 svc-a
    env.apply(expected())
    added = json.loads(out.read_text().split("<<__EOF__\n")[1].split("\n__EOF__")[0])
    assert added == [{"id": "svc-b", "owner": "bob"}]


def test_no_change_reports_nothing_added(env, tmp_path, monkeypatch):
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    env.doc_file.parent.mkdir(parents=True)
    env.doc_file.write_text(expected())
    env.apply(expected())
    assert "added<<__EOF__\n[]\n__EOF__" in out.read_text()
