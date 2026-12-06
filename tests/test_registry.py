import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from caller_registry.registry import InvalidPublicKey, load_callers, parse_public_key, validate_callers
from conftest import public_pem


def test_repo_callers_json_is_valid():
    assert validate_callers(load_callers()) == []


def test_validation_errors():
    errors = validate_callers([
        {"id": "ok-id", "owner": "a"},
        {"id": "ok-id", "owner": "a"},
        {"id": "Bad_ID", "owner": "a"},
        {"id": "no-owner", "owner": ""},
        {"id": "has-key", "owner": "a", "public_key": "x"},
    ])
    assert len(errors) == 4


def test_parse_public_key_algorithms():
    assert parse_public_key(public_pem(ec.generate_private_key(ec.SECP256R1())))[1] == "ES256"
    assert parse_public_key(public_pem(ec.generate_private_key(ec.SECP384R1())))[1] == "ES384"
    assert parse_public_key(public_pem(rsa.generate_private_key(public_exponent=65537, key_size=2048)))[1] == "RS256"


def test_parse_public_key_rejects_weak_or_invalid():
    with pytest.raises(InvalidPublicKey):
        parse_public_key(public_pem(rsa.generate_private_key(public_exponent=65537, key_size=1024)))
    with pytest.raises(InvalidPublicKey):
        parse_public_key("garbage")
