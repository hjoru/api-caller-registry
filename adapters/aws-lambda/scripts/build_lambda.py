"""檢查 Lambda 的限制，並把 Lambda 程式碼、依賴與 callers.json 打包成 build/lambda.zip（給 Terraform 部署）。

- cryptography 有 native code，所以用 --platform 抓 Lambda (Amazon Linux, x86_64, py3.12) 的 wheel，不需要 Docker。
- zip 內的檔案順序與時間戳固定，內容沒變時 hash 也不變，Terraform 就不會重新部署 Lambda。
"""
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ADAPTER = Path(__file__).resolve().parents[1]
ROOT = ADAPTER.parents[1]
STAGING = ROOT / "build" / "lambda"
ZIP_PATH = ROOT / "build" / "lambda.zip"
FIXED_DATE = (1980, 1, 1, 0, 0, 0)

sys.path.insert(0, str(ADAPTER / "src"))
from caller_registry.allowlist import check_lambda_limits, load_callers  # noqa: E402

errors = check_lambda_limits(load_callers())
if errors:
    sys.exit("\n".join(errors))

shutil.rmtree(STAGING, ignore_errors=True)
STAGING.mkdir(parents=True)
subprocess.run([
    sys.executable, "-m", "pip", "install",
    "-r", str(ADAPTER / "src" / "requirements.txt"),
    "--target", str(STAGING),
    "--platform", "manylinux2014_x86_64",
    "--implementation", "cp",
    "--python-version", "3.12",
    "--only-binary=:all:",
    "--no-compile",
    "--quiet",
], check=True)
shutil.copytree(ADAPTER / "src" / "caller_registry", STAGING / "caller_registry",
                ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(ROOT / "callers" / "callers.json", STAGING / "callers.json")

ZIP_PATH.unlink(missing_ok=True)
with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(p for p in STAGING.rglob("*") if p.is_file()):
        if "__pycache__" in path.parts:
            continue
        info = zipfile.ZipInfo(str(path.relative_to(STAGING)), FIXED_DATE)
        info.compress_type = zipfile.ZIP_DEFLATED
        mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
        info.external_attr = (0o100000 | mode) << 16
        zf.writestr(info, path.read_bytes())
print(f"built {ZIP_PATH}")
