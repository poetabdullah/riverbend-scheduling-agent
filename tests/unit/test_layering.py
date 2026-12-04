"""The domain stays pure (R-119): no web framework, database or higher-layer imports."""

import ast
from pathlib import Path

DOMAIN = Path(__file__).resolve().parents[2] / "src" / "riverbend" / "domain"
FORBIDDEN = ("sqlalchemy", "fastapi", "alembic", "starlette", "httpx", "anthropic")
FORBIDDEN_INTERNAL = ("riverbend.api", "riverbend.storage", "riverbend.agent", "riverbend.cli")


def imported_modules(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_domain_modules_import_nothing_from_higher_layers_or_frameworks() -> None:
    offenders = [
        f"{path.name}: {name}"
        for path in DOMAIN.glob("*.py")
        for name in imported_modules(path)
        if name.split(".")[0] in FORBIDDEN or name.startswith(FORBIDDEN_INTERNAL)
    ]
    assert offenders == []
