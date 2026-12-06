"""AWS Lambda adapter：讀取打包進 Lambda 的 callers.json、檢查 Lambda 的限制、解析 public key。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

# repo 根目錄（adapters/aws-lambda/src/caller_registry/keys.py 往上四層）；Lambda 裡改用 CALLERS_FILE 環境變數
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CALLERS_FILE = REPO_ROOT / "callers" / "callers.json"

# Lambda 所有環境變數合計上限 4KB，保留空間給其他變數
MAX_ENV_BYTES = 3500

Caller = dict[str, Any]


class InvalidPublicKey(ValueError):
    pass


def load_callers(path: Path | str = DEFAULT_CALLERS_FILE) -> list[Caller]:
    return json.loads(Path(path).read_text())["callers"]


def allowed_callers_env(callers: list[Caller]) -> str:
    return ",".join(c["id"] for c in callers)


def parse_public_key(pem: str):
    """回傳 (key, JWT algorithm)。algorithm 由註冊的 key 型別決定，
    驗證時只接受這個 algorithm，避免 token header 指定 alg 造成 algorithm confusion。"""
    try:
        key = serialization.load_pem_public_key(pem.encode())
    except Exception as e:  # noqa: BLE001 - cryptography 會丟多種例外
        raise InvalidPublicKey(f"無法解析 PEM public key：{e}") from e

    if isinstance(key, ec.EllipticCurvePublicKey):
        alg = {"secp256r1": "ES256", "secp384r1": "ES384"}.get(key.curve.name)
        if alg is None:
            raise InvalidPublicKey(f"不支援的 EC curve：{key.curve.name}（請用 P-256 或 P-384）")
        return key, alg
    if isinstance(key, rsa.RSAPublicKey):
        if key.key_size < 2048:
            raise InvalidPublicKey("RSA key 至少要 2048 bits")
        return key, "RS256"
    if isinstance(key, ed25519.Ed25519PublicKey):
        return key, "EdDSA"
    raise InvalidPublicKey("只支援 EC (P-256/P-384)、RSA (>=2048) 或 Ed25519 public key")


def normalize_public_key(pem: str) -> str:
    key, _ = parse_public_key(pem)
    return key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()


def check_lambda_limits(callers: list[Caller]) -> list[str]:
    """Lambda 所有環境變數合計上限 4KB；ALLOWED_CALLERS 超過時改用其他存放方式（例如 SSM、DynamoDB）。"""
    size = len(allowed_callers_env(callers).encode())
    if size > MAX_ENV_BYTES:
        return [f"ALLOWED_CALLERS is {size} bytes, exceeds {MAX_ENV_BYTES} (Lambda env limit is 4KB)"]
    return []
