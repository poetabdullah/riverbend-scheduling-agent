from hypothesis import given
from hypothesis import strategies as st

from riverbend.evals.stats import wilson_interval


@given(
    st.integers(min_value=1, max_value=500).flatmap(
        lambda n: st.tuples(st.integers(0, n), st.just(n))
    )
)
def test_wilson_interval_brackets_the_rate_inside_unit_range(pair: tuple[int, int]) -> None:
    passes, n = pair
    low, high = wilson_interval(passes, n)
    assert 0.0 <= low <= passes / n <= high <= 1.0
