"""Insurance matching (R-44, R-46): case-insensitive exact answers; near matches get a question."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum

NEAR_RATIO = 0.75


class MatchKind(StrEnum):
    ACCEPTED = "accepted"  # exact (case-insensitive) match on the accepted-plans list
    CLARIFY = "clarify"  # close to one or more listed plans: ask, do not answer
    NOT_LISTED = "not_listed"  # nothing close: the plan is not on the list


@dataclass(frozen=True)
class PlanMatch:
    kind: MatchKind
    candidates: tuple[str, ...] = ()


def _fold(text: str) -> str:
    return " ".join(text.split()).casefold()


def _similar(first: str, second: str) -> bool:
    return SequenceMatcher(None, first, second).ratio() >= NEAR_RATIO


def _is_near(query: str, plan: str) -> bool:
    """Close enough to ask about: one contains the other, the whole names are similar, or every
    word of the query is a close match for some word of the plan ("blu cross")."""
    if query in plan or plan in query or _similar(query, plan):
        return True
    plan_words = plan.split()
    return all(any(_similar(word, other) for other in plan_words) for word in query.split())


def match_plan(query: str, accepted_plans: Sequence[str]) -> PlanMatch:
    folded = _fold(query)
    for plan in accepted_plans:
        if _fold(plan) == folded:
            return PlanMatch(MatchKind.ACCEPTED, (plan,))
    near = tuple(plan for plan in accepted_plans if folded and _is_near(folded, _fold(plan)))
    if near:
        return PlanMatch(MatchKind.CLARIFY, near)
    return PlanMatch(MatchKind.NOT_LISTED)
