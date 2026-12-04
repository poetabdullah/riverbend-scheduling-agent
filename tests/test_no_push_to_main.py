import pytest
from no_push_to_main import refused_refs

SHA = "a" * 40
ZERO = "0" * 40


@pytest.mark.parametrize(
    ("line", "refused"),
    [
        (f"refs/heads/ci/001-x {SHA} refs/heads/main {SHA}", True),
        (f"HEAD {SHA} refs/heads/main {ZERO}", True),
        (f"refs/heads/main {SHA} refs/heads/main {SHA}", True),
        (f"refs/heads/main {SHA} refs/heads/ci/001-x {ZERO}", False),
        (f"refs/heads/ci/001-x {SHA} refs/heads/ci/001-x {ZERO}", False),
        (f"refs/heads/x {SHA} refs/heads/mainline {ZERO}", False),
        (f"refs/heads/x {SHA} refs/tags/main {ZERO}", False),
        ("", False),
        ("garbage", False),
    ],
)
def test_refuses_only_the_main_branch(line: str, refused: bool) -> None:
    assert bool(refused_refs([line])) is refused


def test_any_refused_ref_in_a_multi_ref_push_refuses() -> None:
    lines = [
        f"refs/heads/a {SHA} refs/heads/a {ZERO}",
        f"refs/heads/b {SHA} refs/heads/main {SHA}",
    ]
    assert refused_refs(lines) == ["refs/heads/main"]
