import json
from datetime import date

import pytest

import registry_config


@pytest.fixture
def config(tmp_path, monkeypatch):
    f = tmp_path / "registry.config.json"
    monkeypatch.setattr(registry_config, "CONFIG_FILE", f)
    registry_config.load.cache_clear()
    yield f
    registry_config.load.cache_clear()


def test_repo_config_is_valid():
    registry_config.load.cache_clear()
    assert registry_config.load()["timezone"]


def test_local_date_uses_configured_timezone(config):
    config.write_text(json.dumps({"timezone": "Asia/Taipei", "deploy_target": "x"}))
    # UTC 16:30 已經是台北隔天
    assert registry_config.local_date("2026-12-06T16:30:00Z") == date(2026, 12, 7)
    registry_config.load.cache_clear()
    config.write_text(json.dumps({"timezone": "UTC", "deploy_target": "x"}))
    assert registry_config.local_date("2026-12-06T16:30:00Z") == date(2026, 12, 6)


@pytest.mark.parametrize("cfg", [{"timezone": "Asia/Taipei"}, {"timezone": "Not/AZone", "deploy_target": "x"}])
def test_invalid_config_is_rejected(config, cfg):
    config.write_text(json.dumps(cfg))
    with pytest.raises(Exception):
        registry_config.load()
