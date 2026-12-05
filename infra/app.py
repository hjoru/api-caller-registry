import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "infra"))

import aws_cdk as cdk  # noqa: E402

from caller_registry.registry import allowed_callers_env, load_callers, validate_callers  # noqa: E402
from stack import ApiCallerRegistryStack  # noqa: E402

callers = load_callers()
errors = validate_callers(callers)
if errors:
    raise SystemExit("callers.json invalid:\n" + "\n".join(errors))
if not (ROOT / "build" / "lambda").is_dir():
    raise SystemExit("build/lambda 不存在，請先執行 python scripts/build_lambda.py")

app = cdk.App()
stage = app.node.try_get_context("stage") or "dev"
ApiCallerRegistryStack(
    app,
    f"api-caller-registry-{stage}",
    allowed_callers=allowed_callers_env(callers),
    lambda_asset=str(ROOT / "build" / "lambda"),
)
app.synth()
