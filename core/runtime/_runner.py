"""Run one generated adapter in a separate, isolated Python process (see core/runtime).

Usage: python -I _runner.py <adapter.py>, with the inputs as JSON on stdin. Prints
{"result": ...} or {"error": "..."} as JSON. It imports nothing from the repo.
"""

import importlib.util
import json
import sys


def main() -> None:
    inputs = json.loads(sys.stdin.read())
    spec = importlib.util.spec_from_file_location("adapter", sys.argv[1])
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        result = module.run(inputs)
    except Exception as e:  # report the adapter's own failure as an error, not a crash
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return
    try:
        print(json.dumps({"result": result}))
    except (TypeError, ValueError) as e:
        print(json.dumps({"error": f"result is not JSON: {e}"}))


if __name__ == "__main__":
    main()
