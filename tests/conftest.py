import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa


def public_pem(key) -> str:
    return key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()


@pytest.fixture
def ec_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def make_token():
    def _make(key, alg="ES256", **overrides):
        now = int(time.time())
        claims = {"iss": "svc-a", "sub": "svc-a", "aud": "api-caller-registry", "iat": now, "exp": now + 300}
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, key, algorithm=alg)
    return _make


@pytest.fixture
def key_store():
    """模擬 SSM：caller id -> PEM。fetch_count 記錄實際查詢次數（驗證快取用）。"""
    class Store(dict):
        fetch_count = 0
    return Store()


@pytest.fixture
def api(tmp_path, monkeypatch, ec_key, rsa_key, key_store):
    """
    svc-a (EC) 與 svc-b (RSA)：已註冊、已設定 key
    svc-c：已設定 key，但不在 ALLOWED_CALLERS
    svc-d：已註冊，但還沒設定 key
    """
    callers = [{"id": cid, "owner": f"owner-{cid}"} for cid in ("svc-a", "svc-b", "svc-c", "svc-d")]
    f = tmp_path / "callers.json"
    f.write_text(json.dumps({"callers": callers}))
    monkeypatch.setenv("CALLERS_FILE", str(f))
    monkeypatch.setenv("ALLOWED_CALLERS", "svc-a, svc-b, svc-d")
    monkeypatch.setenv("KEY_CACHE_SECONDS", "300")

    key_store.update({
        "svc-a": public_pem(ec_key),
        "svc-b": public_pem(rsa_key),
        "svc-c": public_pem(ec.generate_private_key(ec.SECP256R1())),
    })

    from caller_registry import handler

    def fake_fetch(caller_id):
        key_store.fetch_count += 1
        return key_store.get(caller_id)

    monkeypatch.setattr(handler, "_fetch_public_key_pem", fake_fetch)
    handler._config.cache_clear()
    handler._key_cache.clear()
    yield handler
    handler._config.cache_clear()
    handler._key_cache.clear()
