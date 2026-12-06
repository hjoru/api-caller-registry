"""解析 caller 的 public key（存在 SSM，由管理員用 scripts/set_caller_key.py 設定）。"""
from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa


class InvalidPublicKey(ValueError):
    pass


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
