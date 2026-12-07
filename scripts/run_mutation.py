"""Run mutation testing on the domain-rules modules only (manual or weekly, never per commit).

mutmut changes the domain code in small ways (a `<` becomes `<=`, a `+` becomes `-`) and reruns
the tests; a mutant the tests still pass is a "survivor", a rule no test protects. The kill rate is
killed / mutants. Results go to test-results/mutation.txt; survivors should be recorded as work.

mutmut depends on libcst, which has no Python 3.15 wheel, so it runs in an isolated 3.14
environment (`uv run --isolated --python 3.14`), whatever interpreter the project uses.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

DOMAIN_DIR = Path("src/riverbend/domain")
MUTMUT = ["uv", "run", "--isolated", "--python", "3.14", "mutmut"]
STATS = Path("mutants/mutmut-cicd-stats.json")
OUTPUT = Path("test-results/mutation.txt")


def domain_modules(directory: Path = DOMAIN_DIR) -> list[Path]:
    return sorted(p for p in directory.glob("*.py") if p.name != "__init__.py")


def kill_rate(stats: dict[str, int]) -> float | None:
    """Killed mutants as a share of those that were tried; None if none were."""
    tried = stats["total"] - stats.get("skipped", 0)
    return stats["killed"] / tried if tried > 0 else None


def summary(stats: dict[str, int], survivors: str) -> str:
    rate = kill_rate(stats)
    rate_text = "n/a (no mutants)" if rate is None else f"{rate:.1%}"
    return (
        f"mutants: {stats['total']}  killed: {stats['killed']}  survived: {stats['survived']}  "
        f"timeout: {stats.get('timeout', 0)}  no tests: {stats.get('no_tests', 0)}  "
        f"suspicious: {stats.get('suspicious', 0)}  skipped: {stats.get('skipped', 0)}\n"
        f"kill rate: {rate_text}\n\n"
        f"survivors (mutants no test caught):\n{survivors or '  none'}\n"
    )


def main() -> int:
    if not domain_modules():
        print("no domain modules yet; nothing to mutate")
        return 0
    OUTPUT.parent.mkdir(exist_ok=True)
    run = subprocess.run([*MUTMUT, "run"], check=False)
    exported = subprocess.run([*MUTMUT, "export-cicd-stats"], check=False)
    if exported.returncode != 0 or not STATS.is_file():
        print("mutmut produced no statistics; see its output above", file=sys.stderr)
        return 1
    survivors = subprocess.run(
        [*MUTMUT, "results"], check=False, capture_output=True, text=True
    ).stdout
    report = summary(json.loads(STATS.read_text(encoding="utf-8")), survivors)
    OUTPUT.write_text(report, encoding="utf-8")
    print(report)
    return run.returncode


if __name__ == "__main__":
    sys.exit(main())
