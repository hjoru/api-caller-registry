"""管理員用：設定、查看或撤銷 caller 的 public key（存在 SSM Parameter Store）。

  # 設定 / 更換（caller 私下提供 public.pem 之後）
  python adapters/aws-lambda/scripts/set_caller_key.py set --caller-id my-service --public-key-file public.pem

  # 查看目前的 key
  python adapters/aws-lambda/scripts/set_caller_key.py show --caller-id my-service

  # 撤銷（caller 之後會收到 403）
  python adapters/aws-lambda/scripts/set_caller_key.py delete --caller-id my-service

Lambda 會快取 key（預設 300 秒），變更最晚在快取過期後生效。
需要本機 AWS 憑證有 ssm:PutParameter / GetParameter / DeleteParameter 權限。
region 使用 AWS CLI 的設定（AWS_REGION 或 profile），也可以用 --region 指定。
--name / --stage 要與 infra/app 的 Terraform 變數 name / stage 一致。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from caller_registry.allowlist import load_callers
from caller_registry.keys import InvalidPublicKey, normalize_public_key, parse_public_key


def parameter_name(name: str, stage: str, caller_id: str) -> str:
    # 與 infra/app 的 key_prefix 相同
    return f"/{name}/{stage}/callers/{caller_id}/public-key"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["set", "show", "delete"])
    p.add_argument("--caller-id", required=True)
    p.add_argument("--public-key-file", type=Path, help="set 時必填，PEM 格式")
    p.add_argument("--name", default="api-caller-registry")
    p.add_argument("--stage", default="prod")
    p.add_argument("--region", help="預設使用 AWS CLI 的設定")
    args = p.parse_args()

    registered = {c["id"] for c in load_callers()}
    if args.action == "set" and args.caller_id not in registered:
        sys.exit(f'"{args.caller_id}" 不在 callers/callers.json，請先完成註冊 PR 並 merge。')

    ssm = boto3.client("ssm", region_name=args.region)
    name = parameter_name(args.name, args.stage, args.caller_id)

    if args.action == "set":
        if not args.public_key_file:
            sys.exit("set 需要 --public-key-file")
        try:
            pem = normalize_public_key(args.public_key_file.read_text())
            _, alg = parse_public_key(pem)
        except InvalidPublicKey as e:
            sys.exit(str(e))
        ssm.put_parameter(Name=name, Value=pem, Type="String", Overwrite=True,
                          Description=f"JWT public key for caller {args.caller_id}")
        print(f"已設定 {name}（{alg}），最晚 5 分鐘內生效")
    elif args.action == "show":
        try:
            print(ssm.get_parameter(Name=name)["Parameter"]["Value"])
        except ssm.exceptions.ParameterNotFound:
            sys.exit(f"{name} 尚未設定")
    else:
        try:
            ssm.delete_parameter(Name=name)
            print(f"已刪除 {name}，最晚 5 分鐘內生效")
        except ssm.exceptions.ParameterNotFound:
            sys.exit(f"{name} 本來就不存在")


if __name__ == "__main__":
    main()
