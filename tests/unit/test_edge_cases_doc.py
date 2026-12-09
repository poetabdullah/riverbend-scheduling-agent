"""docs/EDGE_CASES.md stays true: ids, statuses, requirement and test links are checked."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = (ROOT / "docs" / "EDGE_CASES.md").read_text(encoding="utf-8")
REQUIREMENTS = (ROOT / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8")
CATALOGUE = (ROOT / "src" / "riverbend" / "evals" / "catalogue.py").read_text(encoding="utf-8")
PREFIXES = {"BK", "CX", "IN", "FQ", "VF", "EM", "CL", "SP", "SI"}
ROW = re.compile(r"^\| ([A-Z]{2}-\d{2}) \|(.*)\|$", re.MULTILINE)


def rows() -> list[tuple[str, list[str]]]:
    return [(m[1], [cell.strip() for cell in m[2].split("|")]) for m in ROW.finditer(DOC)]


def requirement_status(identifier: str) -> str | None:
    match = re.search(rf"^\| {identifier} \| .*? \| .*? \| (\w+) \|", REQUIREMENTS, re.MULTILINE)
    return match[1] if match else None


def test_the_catalogue_has_rows_with_unique_ids_and_known_flows() -> None:
    ids = [identifier for identifier, _ in rows()]
    assert len(ids) > 60
    assert len(ids) == len(set(ids))
    assert {identifier[:2] for identifier in ids} == PREFIXES


def test_every_row_has_six_cells_after_the_id_and_a_known_status() -> None:
    for identifier, cells in rows():
        assert len(cells) == 6, identifier  # situation, expected, where, status, test, requirement
        assert cells[3] in {"exists", "manual", "new"}, identifier


def test_every_row_links_to_real_requirements() -> None:
    for identifier, cells in rows():
        linked = re.findall(r"R-\d+", cells[5])
        assert linked, identifier
        for requirement in linked:
            assert requirement_status(requirement) is not None, f"{identifier}: {requirement}"


def test_an_existing_row_names_a_test_file_or_recorded_scenario_that_is_there() -> None:
    for identifier, cells in rows():
        status, test = cells[3], cells[4]
        if status not in {"exists", "manual"}:
            continue
        if test.startswith("eval:"):
            assert f'"{test.removeprefix("eval:")}"' in CATALOGUE, f"{identifier}: {test}"
        else:
            assert (ROOT / test).is_file(), f"{identifier}: {test}"


def test_a_new_row_is_tied_to_a_decided_requirement_and_says_when_it_will_be_tested() -> None:
    for identifier, cells in rows():
        status, test = cells[3], cells[4]
        if status != "new":
            continue
        assert test.startswith(("TBD [", "eval:", "tests/")), f"{identifier}: {test}"
        decided = [requirement_status(r) == "decided" for r in re.findall(r"R-\d+", cells[5])]
        assert any(decided), identifier


def test_every_hardening_requirement_is_covered_by_at_least_one_row() -> None:
    """R-169 onward are the hardening rules; each must appear in a catalogue row."""
    covered = {r for _, cells in rows() for r in re.findall(r"R-\d+", cells[5])}
    hardening = {
        f"R-{n}"
        for n in map(int, re.findall(r"^\| R-(\d+) \|", REQUIREMENTS, re.MULTILINE))
        if n >= 169
    }
    assert sorted(hardening - covered) == []
