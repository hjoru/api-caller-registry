from cryptography.hazmat.primitives.asymmetric import ec, rsa

from caller_registry.registry import load_callers, validate_callers
from conftest import public_pem


def test_repo_callers_json_is_valid():
    assert validate_callers(load_callers()) == []


def test_validation_errors():
    good = public_pem(ec.generate_private_key(ec.SECP256R1()))
    weak = public_pem(rsa.generate_private_key(public_exponent=65537, key_size=1024))
    errors = validate_callers([
        {"id": "ok-id", "owner": "a", "public_key": good},
        {"id": "ok-id", "owner": "a", "public_key": good},
        {"id": "Bad_ID", "owner": "a", "public_key": good},
        {"id": "no-owner", "owner": "", "public_key": good},
        {"id": "weak-key", "owner": "a", "public_key": weak},
        {"id": "no-key", "owner": "a", "public_key": "garbage"},
    ])
    assert len(errors) == 5
