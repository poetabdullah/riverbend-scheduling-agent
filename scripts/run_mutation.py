"""Run mutation testing on the domain-rules modules only (manual or weekly, never per commit).

mutmut changes the domain code in small ways (a `<` becomes `<=`, a `+` becomes `-`) and reruns
the tests; a mutant the tests still pass is a "survivor", a rule no test protects. The kill rate is
killed / mutants. Results go to test-results/mutation.txt; survivors should be recorded as work.

mutmut depends on libcst, which ships no wheel for Intel macOS, so mutmut is installed on Python
3.14 only and runs in an isolated environment (`uv run --isolated --python 3.14`), whatever
interpreter the project uses. A run that does not complete reports no kill rate.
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
    """Killed mutants as a share of those the tests were run against (killed, survived, timed
    out, suspicious or a crash); None if none were. Mutants nothing covers, skipped ones and ones
    never checked are not in the denominator, and are listed in the summary."""
    checked = sum(
        stats.get(key, 0) for key in ("killed", "survived", "timeout", "suspicious", "segfault")
    )
    return stats["killed"] / checked if checked > 0 else None


def not_checked(stats: dict[str, int]) -> int:
    """Mutants mutmut generated but never ran the tests against."""
    accounted = sum(
        stats.get(key, 0)
        for key in (
            "killed",
            "survived",
            "timeout",
            "suspicious",
            "segfault",
            "no_tests",
            "skipped",
        )
    )
    return max(0, stats["total"] - accounted)


def summary(stats: dict[str, int], survivors: str) -> str:
    rate = kill_rate(stats)
    rate_text = "n/a (no mutants)" if rate is None else f"{rate:.1%}"
    return (
        f"mutants: {stats['total']}  killed: {stats['killed']}  survived: {stats['survived']}  "
        f"timeout: {stats.get('timeout', 0)}  no tests: {stats.get('no_tests', 0)}  "
        f"suspicious: {stats.get('suspicious', 0)}  skipped: {stats.get('skipped', 0)}  "
        f"not checked: {not_checked(stats)}\n"
        f"kill rate: {rate_text}\n\n"
        f"survivors (mutants no test caught):\n{survivors or '  none'}\n"
    )


def main() -> int:
    if not domain_modules():
        print("no domain modules yet; nothing to mutate")
        return 0
    OUTPUT.parent.mkdir(exist_ok=True)
    run = subprocess.run([*MUTMUT, "run"], check=False)
    if run.returncode != 0:
        # No report: a run that stopped early has checked nothing, and "0.0%" would say it had.
        print(f"mutmut run failed with exit code {run.returncode}; no kill rate", file=sys.stderr)
        return run.returncode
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
