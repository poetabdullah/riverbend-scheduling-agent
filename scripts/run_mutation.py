"""Run mutation testing on the domain-rules modules only (manual or weekly, never per commit).

Skips cleanly while no domain module exists yet. Results go to test-results/mutation.txt;
survivors should be recorded as work items.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

DOMAIN_DIR = Path("src/riverbend/domain")
# mutmut depends on libcst, which has no 3.15 wheel; run it in an isolated 3.14 environment.
MUTMUT = ["uv", "run", "--isolated", "--python", "3.14", "--group", "mutation", "mutmut"]
OUTPUT = Path("test-results/mutation.txt")


def domain_modules(directory: Path = DOMAIN_DIR) -> list[Path]:
    return sorted(p for p in directory.glob("*.py") if p.name != "__init__.py")


def main() -> int:
    modules = domain_modules()
    if not modules:
        print("no domain modules yet; nothing to mutate")
        return 0
    OUTPUT.parent.mkdir(exist_ok=True)
    run = subprocess.run(["mutmut", "run"], check=False)
    results = subprocess.run(
        ["mutmut", "results"],
        check=False,
        capture_output=True,
        text=True,
    )
    OUTPUT.write_text(results.stdout, encoding="utf-8")
    print(results.stdout)
    return run.returncode


if __name__ == "__main__":
    sys.exit(main())
