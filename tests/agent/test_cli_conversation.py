"""The CLI is a thin loop over the agent core (R-08, R-09)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Any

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


def test_each_conversation_gets_a_random_session_id_with_enough_entropy(
    make_rig: MakeRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_env", lambda: NO_ENV)
    rig = make_rig([])
    seen: list[str] = []

    class Spy:
        def request(self, method: str, url: str, **kwargs: Any) -> Any:
            seen.append(kwargs["headers"]["X-Session-Id"])
            return rig.http.request(method, url, **kwargs)

    for _ in range(2):
        done = cli.main(
            [],
            read=lambda _p: "quit",
            write=lambda _t: None,
            http=Spy(),  # type: ignore[arg-type]  # a stand-in client that records the header
            model=ScriptedModel([]),
            clock=rig.clock,
        )
        assert done == 0
    sessions = set(seen)
    assert len(sessions) == 2  # a fresh one each time
    for session in sessions:
        assert re.fullmatch(r"cli-[A-Za-z0-9_-]{22}", session)  # 128 bits from the secrets module
