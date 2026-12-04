"""Require 100% line and branch coverage on the domain-rules modules.

Reads a Cobertura XML report (written by `make test`) and the module list from
`[tool.riverbend.domain-coverage]` in pyproject.toml. A listed module that does not exist yet
(an empty stub phase) is skipped; one that exists but was not measured fails. Every coverage
exclusion in these modules needs an inline justification (`# pragma: no cover - why`).
"""

from __future__ import annotations

import sys
import tomllib
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path

PARTIAL_BRANCH_PREFIXES = ("100%",)


def load_modules(pyproject: Path) -> list[str]:
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    return list(data["tool"]["riverbend"]["domain-coverage"]["modules"])


def gaps(xml_text: str, modules: Sequence[str], exists: Sequence[str]) -> dict[str, list[str]]:
    """Map each failing module to human-readable reasons. Empty dict means all good."""
    root = ET.fromstring(xml_text)
    by_name = {c.get("filename", ""): c for c in root.iter("class")}
    problems: dict[str, list[str]] = {}
    for module in modules:
        # Reports are relative to the `src` source root: src/riverbend/x.py -> riverbend/x.py
        key = module.removeprefix("src/")
        cls = by_name.get(key)
        if cls is None:
            if module in exists:
                problems[module] = ["exists but was not measured"]
            continue
        reasons: list[str] = []
        for line in cls.iter("line"):
            number = line.get("number", "?")
            if line.get("hits") == "0":
                reasons.append(f"line {number} not executed")
            condition = line.get("condition-coverage")
            if condition is not None and not condition.startswith(PARTIAL_BRANCH_PREFIXES):
                reasons.append(f"line {number} branches {condition}")
        if reasons:
            problems[module] = reasons
    return problems


def main(argv: Sequence[str]) -> int:
    report = Path(argv[1] if len(argv) > 1 else "test-results/coverage.xml")
    modules = load_modules(Path("pyproject.toml"))
    exists = [m for m in modules if Path(m).exists()]
    problems = gaps(report.read_text(encoding="utf-8"), modules, exists)
    for module, reasons in problems.items():
        print(
            f"::error::{module} must be 100% line and branch: {'; '.join(reasons)}", file=sys.stderr
        )
    if problems:
        return 1
    print(f"domain coverage ok ({len(exists)} of {len(modules)} modules present)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
