"""API Lambda：驗證 caller 自己簽的 JWT，並用 ALLOWED_CALLERS 環境變數做授權。

JWT 規格（caller 端用自己的 private key 簽）：
  header : alg 必須符合該 caller 設定的 key 型別（ES256 / ES384 / RS256 / EdDSA）
  iss    : caller id
  sub    : caller id
  aud    : JWT_AUDIENCE（預設 api-caller-registry）
  iat/exp: 必填，有效期不能超過 JWT_MAX_LIFETIME_SECONDS

Public key 不放在 repo，由管理員用 adapters/aws-lambda/scripts/set_caller_key.py 寫到 SSM Parameter Store：
  {KEY_PARAMETER_PREFIX}/{caller id}/public-key
Lambda 會快取 KEY_CACHE_SECONDS 秒，換 key 不用重新部署。

回應：
  401  沒帶 token / token 格式錯誤 / 簽章或 claim 驗證失敗
  403  caller 不在 ALLOWED_CALLERS，或還沒設定 public key
  200  通過
"""
from __future__ import annotations

import json
import logging
import os
import time
from functools import lru_cache
from typing import Any

import jwt

from caller_registry.allowlist import DEFAULT_CALLERS_FILE, load_callers
from caller_registry.keys import InvalidPublicKey, parse_public_key

LEEWAY_SECONDS = 30
logger = logging.getLogger()
logger.setLevel(logging.INFO)

_ssm_client = None
_key_cache: dict[str, tuple[float, Any]] = {}


@lru_cache(maxsize=1)
def _config() -> dict[str, Any]:
    allowed = {s.strip() for s in os.environ.get("ALLOWED_CALLERS", "").split(",") if s.strip()}
    callers_file = os.environ.get("CALLERS_FILE", str(DEFAULT_CALLERS_FILE))
    registry = {c["id"]: c for c in load_callers(callers_file)}
    return {
        "allowed": allowed,
        "registry": registry,
        "audience": os.environ.get("JWT_AUDIENCE", "api-caller-registry"),
        "max_lifetime": int(os.environ.get("JWT_MAX_LIFETIME_SECONDS", "3600")),
        "key_prefix": os.environ.get("KEY_PARAMETER_PREFIX", "/api-caller-registry/prod/callers"),
        "key_cache_seconds": int(os.environ.get("KEY_CACHE_SECONDS", "300")),
    }


def _fetch_public_key_pem(caller_id: str) -> str | None:
    """從 SSM 讀 caller 的 public key；還沒設定時回傳 None。"""
    global _ssm_client
    import boto3  # Lambda runtime 內建

    if _ssm_client is None:
        _ssm_client = boto3.client("ssm")
    name = f"{_config()['key_prefix']}/{caller_id}/public-key"
    try:
        return _ssm_client.get_parameter(Name=name)["Parameter"]["Value"]
    except _ssm_client.exceptions.ParameterNotFound:
        return None


def _public_key(caller_id: str):
    """回傳 (key, alg)，沒有可用的 key 時回傳 None。結果（包含「沒有 key」）會快取一段時間。"""
    now = time.monotonic()
    cached = _key_cache.get(caller_id)
    if cached and now - cached[0] < _config()["key_cache_seconds"]:
        return cached[1]

    pem = _fetch_public_key_pem(caller_id)
    value = None
    if pem:
        try:
            value = parse_public_key(pem)
        except InvalidPublicKey:
            logger.error("invalid public key in SSM for caller %s", caller_id)
    _key_cache[caller_id] = (now, value)
    return value


def _response(status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body),
    }


def _bearer_token(event: dict[str, Any]) -> str:
    for k, v in (event.get("headers") or {}).items():
        if k.lower() == "authorization" and isinstance(v, str):
            scheme, _, token = v.strip().partition(" ")
            if scheme.lower() == "bearer":
                return token.strip()
    return ""


def authenticate(event: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """回傳 (status, 已驗證的 claims 或錯誤訊息)。"""
    cfg = _config()
    token = _bearer_token(event)
    if not token:
        return 401, {"message": "missing bearer token"}

    # 先讀出 iss 才知道要用哪把 public key；這裡的值尚未驗證，只拿來查表
    try:
        unverified = jwt.decode(token, options={"verify_signature": False})
    except jwt.InvalidTokenError:
        return 401, {"message": "malformed token"}
    caller_id = unverified.get("iss")

    # 先查白名單，未註冊的 caller 不會觸發 SSM 查詢
    if not isinstance(caller_id, str) or caller_id not in cfg["allowed"]:
        return 403, {"message": "caller is not registered"}

    key_info = _public_key(caller_id)
    if key_info is None:
        return 403, {"message": "caller has no public key configured"}

    key, alg = key_info
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[alg],
            audience=cfg["audience"],
            issuer=caller_id,
            leeway=LEEWAY_SECONDS,
            options={"require": ["iss", "sub", "aud", "iat", "exp"]},
        )
    except jwt.InvalidTokenError as e:
        return 401, {"message": f"invalid token: {e}"}

    if claims["sub"] != caller_id:
        return 401, {"message": "sub must equal iss"}
    if claims["iat"] > time.time() + LEEWAY_SECONDS:
        return 401, {"message": "iat is in the future"}
    if claims["exp"] - claims["iat"] > cfg["max_lifetime"]:
        return 401, {"message": f"token lifetime exceeds {cfg['max_lifetime']} seconds"}
    return 200, claims


def main(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    status, result = authenticate(event)
    if status != 200:
        return _response(status, result)

    caller = _config()["registry"].get(result["iss"], {"id": result["iss"]})
    # ---- 實際的 API 邏輯放這裡，result 是已驗證的 JWT claims ----
    return _response(200, {
        "message": f"hello, {caller['id']}",
        "caller": {"id": caller["id"], "owner": caller.get("owner")},
        "claims": result,
    })
