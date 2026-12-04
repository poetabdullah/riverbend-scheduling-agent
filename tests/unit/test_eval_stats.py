import pytest

from riverbend.evals.stats import pass_at_1, pass_hat_k, summarize, wilson_interval


@pytest.mark.parametrize(
    ("results", "rate", "all_pass"),
    [
        ([True], 1.0, True),
        ([False], 0.0, False),
        ([True, True, True, True, True], 1.0, True),
        ([True, True, True, True, False], 0.8, False),
        ([True, False], 0.5, False),
    ],
)
def test_pass_metrics(results: list[bool], rate: float, all_pass: bool) -> None:
    assert pass_at_1(results) == rate
    assert pass_hat_k(results) is all_pass


@pytest.mark.parametrize(("passes", "n", "low", "high"), [(5, 5, 0.566, 1.0), (0, 5, 0.0, 0.434)])
def test_wilson_known_values(passes: int, n: int, low: float, high: float) -> None:
    got_low, got_high = wilson_interval(passes, n)
    assert got_low == pytest.approx(low, abs=0.001)
    assert got_high == pytest.approx(high, abs=0.001)


@pytest.mark.parametrize(("passes", "n"), [(1, 0), (-1, 5), (6, 5)])
def test_wilson_rejects_bad_input(passes: int, n: int) -> None:
    with pytest.raises(ValueError, match="need n"):
        wilson_interval(passes, n)


@pytest.mark.parametrize("fn", [pass_at_1, pass_hat_k])
def test_empty_results_are_rejected(fn: object) -> None:
    with pytest.raises(ValueError, match="no results"):
        fn([])  # type: ignore[operator]  # parametrised callable is one of the two functions above


def test_summarize_bundles_the_metrics() -> None:
    summary = summarize("book", [True, True, False])
    assert (summary.runs, summary.passes, summary.pass_hat_k) == (3, 2, False)
    assert summary.wilson_low < summary.pass_at_1 < summary.wilson_high
