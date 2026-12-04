from pathlib import Path

from run_mutation import domain_modules


def test_no_modules_when_directory_is_missing_or_empty(tmp_path: Path) -> None:
    assert domain_modules(tmp_path / "absent") == []
    (tmp_path / "__init__.py").write_text("")
    assert domain_modules(tmp_path) == []


def test_modules_exclude_init_and_are_sorted(tmp_path: Path) -> None:
    for name in ["b.py", "a.py", "__init__.py"]:
        (tmp_path / name).write_text("")
    assert [p.name for p in domain_modules(tmp_path)] == ["a.py", "b.py"]
