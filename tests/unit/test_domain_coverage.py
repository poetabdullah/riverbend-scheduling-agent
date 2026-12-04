import pytest
from check_domain_coverage import gaps

MODULE = "src/riverbend/domain/scheduling.py"


def report(lines: str) -> str:
    return (
        "<coverage><packages><package><classes>"
        f'<class filename="riverbend/domain/scheduling.py"><lines>{lines}</lines></class>'
        "</classes></package></packages></coverage>"
    )


@pytest.mark.parametrize(
    ("lines", "ok"),
    [
        ('<line number="1" hits="1"/>', True),
        (
            '<line number="1" hits="1"/>'
            '<line number="2" hits="3" branch="true" condition-coverage="100% (2/2)"/>',
            True,
        ),
        ('<line number="1" hits="1"/><line number="2" hits="0"/>', False),
        ('<line number="2" hits="1" branch="true" condition-coverage="50% (1/2)"/>', False),
        ("", True),
    ],
)
def test_present_module_must_be_fully_covered(lines: str, ok: bool) -> None:
    assert (gaps(report(lines), [MODULE], [MODULE]) == {}) is ok


def test_missing_stub_module_is_skipped() -> None:
    assert gaps("<coverage/>", [MODULE], []) == {}


def test_existing_but_unmeasured_module_fails() -> None:
    assert gaps("<coverage/>", [MODULE], [MODULE]) == {MODULE: ["exists but was not measured"]}


def test_failure_reasons_name_the_line() -> None:
    result = gaps(report('<line number="7" hits="0"/>'), [MODULE], [MODULE])
    assert result == {MODULE: ["line 7 not executed"]}
