"""檢查 callers/callers.json 是否合法（CI 與部署前執行）。adapter 自己的限制由 adapter 另外檢查。"""
import sys

from callers import load_callers, validate_callers

errors = validate_callers(load_callers())
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("callers.json OK")
