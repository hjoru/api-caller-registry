"""callers.json 的讀寫與驗證，Lambda、GitHub Action 與 CDK 共用。"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CALLERS_FILE = REPO_ROOT / "callers" / "callers.json"

# 小寫英數與 -，3~40 字元，不能以 - 開頭或結尾
CALLER_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
# Lambda 所有環境變數合計上限 4KB，保留空間給其他變數
MAX_ENV_BYTES = 3500

Caller = dict[str, Any]


class InvalidPublicKey(ValueError):
    pass


def load_callers(path: Path | str = DEFAULT_CALLERS_FILE) -> list[Caller]:
    return json.loads(Path(path).read_text())["callers"]


def save_callers(callers: list[Caller], path: Path | str = DEFAULT_CALLERS_FILE) -> None:
    ordered = sorted(callers, key=lambda c: c["id"])
    Path(path).write_text(json.dumps({"callers": ordered}, indent=2, ensure_ascii=False) + "\n")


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


def validate_callers(callers: list[Caller]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for c in callers:
        cid = c.get("id", "")
        if not isinstance(cid, str) or not CALLER_ID_PATTERN.match(cid):
            errors.append(f'invalid caller id: "{cid}"')
        if cid in seen:
            errors.append(f'duplicate caller id: "{cid}"')
        seen.add(cid)
        if not c.get("owner"):
            errors.append(f'caller "{cid}" has no owner')
        try:
            parse_public_key(c.get("public_key", ""))
        except InvalidPublicKey as e:
            errors.append(f'caller "{cid}": {e}')

    size = len(allowed_callers_env(callers).encode())
    if size > MAX_ENV_BYTES:
        errors.append(f"ALLOWED_CALLERS is {size} bytes, exceeds {MAX_ENV_BYTES} (Lambda env limit is 4KB)")
    return errors
