"""The pure parts of the voice transcript recorder: cost, percentiles and the written page."""

from __future__ import annotations

import pytest
from voice_transcripts import Call, Line, Totals, Turn, latency_table, percentile, render


def test_cost_is_the_published_price_per_million_tokens() -> None:
    totals = Totals()
    totals.add(input=1_000_000, output=1_000_000, cache_write=1_000_000, cache_read=1_000_000)
    assert totals.calls == 1
    assert totals.cost_usd() == pytest.approx(2.00 + 10.00 + 2.50 + 0.10)


def test_nothing_used_costs_nothing() -> None:
    assert Totals().cost_usd() == 0


@pytest.mark.parametrize(
    ("values", "fraction", "expected"),
    [
        ([], 0.5, 0),
        ([7], 0.95, 7),
        ([1, 2, 3, 4, 5], 0.5, 3),
        ([5, 1, 3], 1.0, 5),
        ([5, 1, 3], 0, 1),
    ],
)
def test_percentile_is_the_nearest_rank_of_the_sorted_values(
    values: list[int], fraction: float, expected: int
) -> None:
    assert percentile(values, fraction) == expected


def test_the_latency_table_has_a_row_per_turn_and_the_median_and_worst() -> None:
    rows = latency_table([Turn(700, 350, 2000, 500, 3550), Turn(700, 300, 1000, 500, 2500)])
    assert len(rows) == 5  # header, rule, two turns, summary
    assert "3550 ms" in rows[2]
    assert rows[-1].endswith("3025 ms / 3550 ms |")


def test_an_empty_call_still_renders_a_page() -> None:
    page = render(Call("A call", "10 December 2026 10:00 UTC"), "claude-sonnet-5-5")
    assert page.startswith("# A call")
    assert "0 model calls" in page


def test_the_page_shows_each_line_with_its_time_and_marks_fixed_lines() -> None:
    call = Call("A call", "10 December 2026 10:00 UTC")
    call.lines = [
        Line(1.2, "Patient", "Hello"),
        Line(9.0, "Assistant", "Thank you for calling. Goodbye.", "fixed, no model call"),
    ]
    call.usage.add(1000, 100, 0, 0)
    page = render(call, "claude-sonnet-5-5")
    assert "**[   1.2 s] Patient:** Hello" in page
    assert "_(fixed, no model call)_" in page
    assert "1 model calls" in page
    assert "$0.003" in page
