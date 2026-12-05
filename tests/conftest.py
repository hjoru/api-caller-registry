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
def api(tmp_path, monkeypatch, ec_key, rsa_key):
    """svc-a (EC) 與 svc-b (RSA) 已註冊；svc-c 有 key 但不在 ALLOWED_CALLERS。"""
    other = ec.generate_private_key(ec.SECP256R1())
    callers = [
        {"id": "svc-a", "owner": "alice", "public_key": public_pem(ec_key)},
        {"id": "svc-b", "owner": "bob", "public_key": public_pem(rsa_key)},
        {"id": "svc-c", "owner": "carol", "public_key": public_pem(other)},
    ]
    f = tmp_path / "callers.json"
    f.write_text(json.dumps({"callers": callers}))
    monkeypatch.setenv("CALLERS_FILE", str(f))
    monkeypatch.setenv("ALLOWED_CALLERS", "svc-a, svc-b")

    from caller_registry import handler
    handler._config.cache_clear()
    handler._public_key.cache_clear()
    yield handler
    handler._config.cache_clear()
    handler._public_key.cache_clear()
