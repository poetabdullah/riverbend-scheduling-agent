"""Cassettes are only evidence for the prompt and tools they were recorded with (R-73, R-74, A-12).

Three paths are allowed or refused: a cassette matches the current prompt; or its scenario is in
the manifest with exactly the manifest's earlier hash; anything else fails, which includes every
future edit to the prompt or the tool definitions.
"""

from __future__ import annotations

import difflib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from riverbend.agent.model import say
from riverbend.agent.prompt import load_system_prompt
from riverbend.domain.config import load_seed
from riverbend.evals.cassette import Cassette
from riverbend.evals.fingerprint import (
    AllowedPrevious,
    cassette_problem,
    prompt_hash,
    revision_note,
    short_hash,
    tools_hash,
)

ROOT = Path(__file__).resolve().parents[2]
CASSETTE_DIR = Path(__file__).parent / "cassettes"
MANIFEST_PATH = CASSETTE_DIR / "ALLOWED_PREVIOUS_PROMPT.json"
HISTORY = ROOT / "src" / "riverbend" / "prompts" / "history"
CONFIG = load_seed(ROOT / "data" / "seed.json")
TYPE_IDS = [t.id for t in CONFIG.types]
CURRENT_PROMPT = prompt_hash()
CURRENT_TOOLS = tools_hash(TYPE_IDS)
MANIFEST = AllowedPrevious.load(MANIFEST_PATH)
CASSETTES = {p.stem: Cassette.load(p) for p in CASSETTE_DIR.glob("*.json") if p != MANIFEST_PATH}


def make(scenario: str, prompt: str, tools: str) -> Cassette:
    return Cassette(scenario, "recorded", "m", ("hi",), (say("hello"),), prompt, tools)


ALLOWED = AllowedPrevious("old000000000", "history/old.md", "why", frozenset({"in_manifest"}))
NOW, TOOLS = "new000000000", "tools0000000"


# ----- the check, path by path ----------------------------------------------------------


def test_path_one_a_cassette_recorded_under_the_current_prompt_is_valid() -> None:
    assert cassette_problem(make("anything", NOW, TOOLS), NOW, TOOLS, ALLOWED) is None


def test_path_two_a_manifest_scenario_with_the_exact_earlier_hash_is_valid() -> None:
    assert (
        cassette_problem(make("in_manifest", ALLOWED.prompt_hash, TOOLS), NOW, TOOLS, ALLOWED)
        is None
    )


@pytest.mark.parametrize(
    ("scenario", "prompt", "expected"),
    [
        (
            "not_in_manifest",
            "old000000000",
            "not in the allowed manifest",
        ),  # right hash, wrong scenario
        (
            "in_manifest",
            "other0000000",
            "not in the allowed manifest",
        ),  # right scenario, wrong hash
        ("not_in_manifest", "other0000000", "not in the allowed manifest"),
    ],
)
def test_path_three_any_other_mismatch_fails(scenario: str, prompt: str, expected: str) -> None:
    problem = cassette_problem(make(scenario, prompt, TOOLS), NOW, TOOLS, ALLOWED)
    assert problem is not None
    assert expected in problem
    assert scenario in problem


def test_a_future_prompt_edit_fails_every_cassette_not_in_the_manifest() -> None:
    edited = prompt_hash(load_system_prompt() + "\nAn extra rule.\n")
    failing = [
        name
        for name, cassette in CASSETTES.items()
        if cassette_problem(cassette, edited, CURRENT_TOOLS, MANIFEST)
    ]
    assert edited != CURRENT_PROMPT
    # the four recorded under the current prompt now fail; the manifest scenarios still do not
    assert sorted(failing) == sorted(set(CASSETTES) - MANIFEST.scenarios)


def test_a_tool_definition_change_fails_every_cassette_even_a_manifest_one() -> None:
    changed = tools_hash([*TYPE_IDS, "a-new-type"])
    assert changed != CURRENT_TOOLS
    for name, cassette in CASSETTES.items():
        problem = cassette_problem(cassette, CURRENT_PROMPT, changed, MANIFEST)
        assert problem is not None, name
        assert "tool definitions changed" in problem


# ----- the committed recordings ----------------------------------------------------------


def test_every_committed_cassette_is_valid_for_the_current_prompt_and_tools() -> None:
    assert len(CASSETTES) == 24
    problems = [
        cassette_problem(c, CURRENT_PROMPT, CURRENT_TOOLS, MANIFEST) for c in CASSETTES.values()
    ]
    assert [p for p in problems if p] == []


def test_the_manifest_names_exactly_the_cassettes_recorded_under_the_earlier_prompt() -> None:
    earlier = {n for n, c in CASSETTES.items() if c.prompt_hash == MANIFEST.prompt_hash}
    assert earlier == set(MANIFEST.scenarios)
    assert len(MANIFEST.scenarios) == 18
    assert MANIFEST.prompt_hash != CURRENT_PROMPT
    assert MANIFEST.reason
    assert all(c.prompt_hash in (CURRENT_PROMPT, MANIFEST.prompt_hash) for c in CASSETTES.values())


# ----- the earlier prompt revision is kept so it can be diffed ---------------------------------


def test_the_earlier_prompt_is_committed_under_its_own_hash() -> None:
    path = ROOT / MANIFEST.history_file
    assert path == HISTORY / f"{MANIFEST.prompt_hash}.md"
    assert short_hash(path.read_text(encoding="utf-8")) == MANIFEST.prompt_hash


def test_the_only_differences_are_rule_7_and_the_handoff_brevity_line() -> None:
    earlier = (HISTORY / f"{MANIFEST.prompt_hash}.md").read_text(encoding="utf-8").splitlines()
    current = load_system_prompt().splitlines()
    diff = [d for d in difflib.unified_diff(earlier, current, lineterm="", n=0) if d[:1] in "+-"]
    changes = [d for d in diff if not d.startswith(("+++", "---"))]
    assert len(changes) == 4
    removed = [d for d in changes if d.startswith("-")]
    added = [d for d in changes if d.startswith("+")]
    assert len(removed) == 1
    assert removed[0].startswith("-7. Tool results")  # the rule that was renumbered
    assert any(d.startswith("+7. Never invent rules, limits or policies") for d in added)
    assert any(d.startswith("+8. Tool results") for d in added)
    assert any(
        d.startswith("+After request_handoff, say the reference and the clinic phone")
        for d in added
    )


def test_hashes_are_stable_short_digests() -> None:
    assert short_hash("a") == short_hash("a")
    assert short_hash("a") != short_hash("b")
    assert len(CURRENT_PROMPT) == len(CURRENT_TOOLS) == 12


def test_the_transcript_note_says_which_revision_was_recorded() -> None:
    current = revision_note(make("x", NOW, TOOLS), NOW)
    earlier = revision_note(make("x", "old000000000", TOOLS), NOW)
    assert current == f"`{NOW}` (the current prompt)"
    assert "an earlier revision" in earlier
    assert "rule 7 and the handoff-brevity line" in earlier
    assert "`old000000000`" in earlier


def test_the_manifest_file_is_valid_json_with_the_documented_fields() -> None:
    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert set(data) == {"prompt_hash", "history_file", "reason", "scenarios"}
    assert data["scenarios"] == sorted(data["scenarios"])
    assert replace(make("x", NOW, TOOLS), scenario="y").scenario == "y"
