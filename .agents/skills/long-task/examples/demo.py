"""Tiny two-stage data job. Set WB_DEMO_FAIL=1 to exercise a failed run."""
import json
import os
from pathlib import Path
import sys
import time


folder = Path(os.environ["WB_ATTEMPT"])
result = folder / "result.json"
first = os.environ["WB_STAGE"] == "squares"

if sys.argv[1] == "verify":
    expected = [1, 4, 9, 16, 25, 36] if first else 91
    if json.loads(result.read_text()) != expected:
        sys.exit("unexpected data")
elif first:
    numbers = []
    progress = Path(os.environ["WB_PROGRESS"])
    for i in range(1, 7):
        time.sleep(1)
        if os.environ.get("WB_DEMO_FAIL") == "1" and i == 4:
            sys.exit("injected demo failure")
        numbers.append(i * i)
        tmp = progress.with_suffix(".tmp")
        tmp.write_text(str(i))
        tmp.replace(progress)
    result.write_text(json.dumps(numbers))
else:
    source = Path(os.environ["WB_PREVIOUS"]) / "result.json"
    result.write_text(json.dumps(sum(json.loads(source.read_text()))))
