import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from caller_registry.allowlist import check_lambda_limits, load_callers
from caller_registry.keys import InvalidPublicKey, parse_public_key
from conftest import public_pem


def test_repo_callers_json_fits_lambda_env():
    assert check_lambda_limits(load_callers()) == []


def test_lambda_env_limit():
    callers = [{"id": f"svc-{i:036d}", "owner": "a"} for i in range(100)]
    assert check_lambda_limits(callers)


def test_parse_public_key_algorithms():
    assert parse_public_key(public_pem(ec.generate_private_key(ec.SECP256R1())))[1] == "ES256"
    assert parse_public_key(public_pem(ec.generate_private_key(ec.SECP384R1())))[1] == "ES384"
    assert parse_public_key(public_pem(rsa.generate_private_key(public_exponent=65537, key_size=2048)))[1] == "RS256"


def test_parse_public_key_rejects_weak_or_invalid():
    with pytest.raises(InvalidPublicKey):
        parse_public_key(public_pem(rsa.generate_private_key(public_exponent=65537, key_size=1024)))
    with pytest.raises(InvalidPublicKey):
        parse_public_key("garbage")
