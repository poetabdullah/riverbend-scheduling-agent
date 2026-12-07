"""The one place a `.env` file is read (R-142): every command-line entry point uses `load_env`.

A variable that is already set to a real value wins, but one that is set and empty does not: a
shell that exports `ANTHROPIC_API_KEY=` must not hide the key in `.env` (python-dotenv's default
would). Reports and messages carry names and counts only, never a value.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, find_dotenv

CREDENTIAL_NAMES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


@dataclass(frozen=True)
class EnvReport:
    """What loading `.env` did. Holds names only."""

    path: Path | None  # the file that was looked at, if any
    file_found: bool
    names_in_file: tuple[str, ...]
    empty_in_file: tuple[str, ...]  # defined in the file with no value
    applied: tuple[str, ...]  # set from the file because the environment lacked a value
    has_credentials: bool

    def explain(self) -> str:
        """Why credentials are missing (or where they came from), without revealing any value."""
        if self.has_credentials:
            source = "from .env" if self.applied else "from the environment"
            return f"Model credentials found {source}."
        looked = str(self.path) if self.path else "the current directory and its parents"
        if not self.file_found:
            return (
                f"No model credentials: no .env file found (looked in {looked}). See .env.example."
            )
        empty = [n for n in self.empty_in_file if n in CREDENTIAL_NAMES]
        if empty:
            return f"No model credentials: {empty[0]} is in {looked} but its value is empty."
        names = ", ".join(self.names_in_file) or "no variables"
        return (
            f"No model credentials: {looked} defines {names}, but not ANTHROPIC_API_KEY. "
            "Check the name and that the line is not commented out."
        )


def has_credentials(environ: Mapping[str, str]) -> bool:
    return any(environ.get(name) for name in CREDENTIAL_NAMES)


def describe_credentials(report: EnvReport, environ: Mapping[str, str]) -> str:
    """The shape of the credential in use, never its value: where it came from, its length, whether
    it starts like an Anthropic key and whether stray characters (spaces, quotes, a carriage
    return, non-ASCII) could be breaking it. For diagnosing an authentication error."""
    for name in CREDENTIAL_NAMES:
        value = environ.get(name, "")
        if not value:
            continue
        source = ".env" if name in report.applied else "the environment"
        problems = []
        if value != value.strip():
            problems.append("leading or trailing whitespace")
        if any(ch.isspace() for ch in value.strip()):
            problems.append("whitespace inside")
        if any(ch in "\"'`" for ch in value):
            problems.append("a quote character")
        if not value.isascii():
            problems.append("non-ASCII characters")
        prefix = (
            "starts with sk-ant-"
            if value.strip().startswith("sk-ant-")
            else "does NOT start with sk-ant-"
        )
        flags = "; ".join(problems) or "no stray characters"
        return f"{name} from {source}: length {len(value)}, {prefix}, {flags}"
    return "no credential variable is set"


def load_env(
    path: Path | None = None, environ: MutableMapping[str, str] | None = None
) -> EnvReport:
    """Read `.env` (the given file, or the nearest one from the current directory) into `environ`.

    Only names that are unset or empty in `environ` are filled in, so a real value already in the
    environment is never replaced.
    """
    target = os.environ if environ is None else environ
    if path is None:
        found = find_dotenv(usecwd=True)
        path = Path(found) if found else None
    if path is None or not path.is_file():
        return EnvReport(path, False, (), (), (), has_credentials(target))
    values = dotenv_values(path)
    applied = []
    for name, value in values.items():
        if value and not target.get(name):
            target[name] = value
            applied.append(name)
    return EnvReport(
        path,
        True,
        tuple(values),
        tuple(name for name, value in values.items() if not value),
        tuple(applied),
        has_credentials(target),
    )
