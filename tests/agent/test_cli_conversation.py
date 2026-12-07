"""The CLI is a thin loop over the agent core (R-08, R-09)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

from riverbend import cli
from riverbend.agent.model import ScriptedModel, call, say
from riverbend.config import EnvReport
from tests.agent.conftest import Rig

MakeRig = Callable[..., Rig]
NO_ENV = EnvReport(None, False, (), (), (), False)


def test_a_scripted_conversation_runs_through_the_cli(
    make_rig: MakeRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_env", lambda: NO_ENV)
    rig = make_rig([])
    model = ScriptedModel(
        [call("get_clinic_info", topic="phone"), say("The clinic phone is on file.")]
    )
    lines: Iterator[str] = iter(["what's your phone number?", "", "quit"])
    printed: list[str] = []
    code = cli.main(
        [],
        read=lambda _prompt: next(lines),
        write=printed.append,
        http=rig.http,
        model=model,
        clock=rig.clock,
    )
    assert code == 0
    assert printed[0].startswith(
        "Hello, this is the Riverbend General Hospital scheduling assistant"
    )
    assert printed[1] == "The clinic phone is on file."
    assert len(printed) == 2  # the blank line was ignored and quit ended the loop


def test_end_of_input_ends_the_conversation(
    make_rig: MakeRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_env", lambda: NO_ENV)
    rig = make_rig([])

    def eof(_prompt: str) -> str:
        raise EOFError

    assert (
        cli.main(
            [],
            read=eof,
            write=lambda _t: None,
            http=rig.http,
            model=ScriptedModel([]),
            clock=rig.clock,
        )
        == 0
    )
