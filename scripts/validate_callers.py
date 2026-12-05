"""檢查 callers/callers.json 是否合法（CI 與部署前執行）。"""
import sys

import _path  # noqa: F401
from caller_registry.registry import load_callers, validate_callers

errors = validate_callers(load_callers())
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("callers.json OK")
