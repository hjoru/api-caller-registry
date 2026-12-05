"""把 Lambda 程式碼、依賴與 callers.json 打包到 build/lambda（給 CDK 當 asset）。

cryptography 有 native code，所以用 --platform 抓 Lambda (Amazon Linux, x86_64, py3.12) 的 wheel，
不需要 Docker。
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "lambda"

shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
subprocess.run([
    sys.executable, "-m", "pip", "install",
    "-r", str(ROOT / "src" / "requirements.txt"),
    "--target", str(OUT),
    "--platform", "manylinux2014_x86_64",
    "--implementation", "cp",
    "--python-version", "3.12",
    "--only-binary=:all:",
    "--quiet",
], check=True)
shutil.copytree(ROOT / "src" / "caller_registry", OUT / "caller_registry",
                ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(ROOT / "callers" / "callers.json", OUT / "callers.json")
print(f"built {OUT}")
