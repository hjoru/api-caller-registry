import json
import time

from cryptography.hazmat.primitives.asymmetric import ec


def call(api, token=None, header="Authorization"):
    headers = {header: f"Bearer {token}"} if token else {}
    res = api.main({"headers": headers})
    return res["statusCode"], json.loads(res["body"])


def test_valid_ec_token(api, ec_key, make_token):
    status, body = call(api, make_token(ec_key))
    assert status == 200
    assert body["caller"] == {"id": "svc-a", "owner": "alice"}


def test_valid_rsa_token_lowercase_header(api, rsa_key, make_token):
    status, _ = call(api, make_token(rsa_key, alg="RS256", iss="svc-b", sub="svc-b"), header="authorization")
    assert status == 200


def test_missing_token_is_401(api):
    assert call(api)[0] == 401


def test_malformed_token_is_401(api):
    assert call(api, "not-a-jwt")[0] == 401


def test_unregistered_caller_is_403(api, ec_key, make_token):
    assert call(api, make_token(ec_key, iss="nobody", sub="nobody"))[0] == 403


def test_registered_but_not_allowed_is_403(api, make_token):
    key = ec.generate_private_key(ec.SECP256R1())
    assert call(api, make_token(key, iss="svc-c", sub="svc-c"))[0] == 403


def test_wrong_key_is_401(api, make_token):
    forged = ec.generate_private_key(ec.SECP256R1())
    assert call(api, make_token(forged))[0] == 401


def test_impersonating_other_caller_is_401(api, ec_key, make_token):
    # svc-a 的 key 簽了 iss=svc-b 的 token，會用 svc-b 的 key 驗 → 失敗
    assert call(api, make_token(ec_key, iss="svc-b", sub="svc-b"))[0] == 401


def test_alg_must_match_registered_key(api, rsa_key, make_token):
    # svc-a 註冊的是 EC key，拿 RS256 簽的 token 要被拒絕
    assert call(api, make_token(rsa_key, alg="RS256"))[0] == 401


def test_expired_token_is_401(api, ec_key, make_token):
    now = int(time.time())
    assert call(api, make_token(ec_key, iat=now - 1000, exp=now - 500))[0] == 401


def test_wrong_audience_is_401(api, ec_key, make_token):
    assert call(api, make_token(ec_key, aud="other-api"))[0] == 401


def test_sub_must_equal_iss(api, ec_key, make_token):
    assert call(api, make_token(ec_key, sub="someone-else"))[0] == 401


def test_missing_exp_is_401(api, ec_key, make_token):
    assert call(api, make_token(ec_key, exp=None))[0] == 401


def test_lifetime_too_long_is_401(api, ec_key, make_token):
    now = int(time.time())
    assert call(api, make_token(ec_key, iat=now, exp=now + 86400))[0] == 401
