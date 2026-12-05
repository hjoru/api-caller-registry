"""給 caller 用的小工具：產生 key pair、簽 JWT。

  python scripts/caller_token.py keygen --out-dir ./keys
  python scripts/caller_token.py sign --caller-id my-service --key ./keys/private.pem
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

DEFAULT_AUDIENCE = "api-caller-registry"


def keygen(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    private_path = out_dir / "private.pem"
    private_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    private_path.chmod(0o600)
    (out_dir / "public.pem").write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ))
    print(f"private key: {private_path}（自己保管，不要上傳）")
    print(f"public key : {out_dir / 'public.pem'}（貼到註冊 issue）")


def sign(caller_id: str, key_path: Path, audience: str, ttl: int) -> str:
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if isinstance(key, ec.EllipticCurvePrivateKey):
        alg = {"secp256r1": "ES256", "secp384r1": "ES384"}[key.curve.name]
    elif key.__class__.__name__.startswith("Ed25519"):
        alg = "EdDSA"
    else:
        alg = "RS256"
    now = int(time.time())
    claims = {"iss": caller_id, "sub": caller_id, "aud": audience, "iat": now, "exp": now + ttl}
    return jwt.encode(claims, key, algorithm=alg)


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keygen")
    k.add_argument("--out-dir", type=Path, default=Path("keys"))
    s = sub.add_parser("sign")
    s.add_argument("--caller-id", required=True)
    s.add_argument("--key", type=Path, required=True)
    s.add_argument("--audience", default=DEFAULT_AUDIENCE)
    s.add_argument("--ttl", type=int, default=300, help="token 有效秒數（上限由 API 決定，預設 3600）")
    args = p.parse_args()

    if args.cmd == "keygen":
        keygen(args.out_dir)
    else:
        print(sign(args.caller_id, args.key, args.audience, args.ttl))


if __name__ == "__main__":
    main()
