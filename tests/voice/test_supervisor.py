"""Starting, talking to and stopping the worker subprocess (R-161)."""

from __future__ import annotations

import pytest

from riverbend.voice import protocol as p
from riverbend.voice.errors import WorkerUnavailable
from riverbend.voice.supervisor import WorkerProcess
from tests.voice.conftest import fake_worker, run


def test_the_worker_starts_and_answers_a_request() -> None:
    async def scenario() -> list[str]:
        worker = fake_worker()
        try:
            ready = await worker.start()
            assert ready == worker.ready
            assert (ready.stt, ready.tts) == ("fake-stt", "fake-tts")
            await worker.send(p.Synthesize(id=1, text="two words"))
            seen: list[str] = []
            while True:
                message, _ = await worker.receive()
                seen.append(message.type)
                if isinstance(message, p.SynthDone):
                    return seen
        finally:
            await worker.stop()

    assert run(scenario) == ["audio_out", "audio_out", "synth_done"]


def test_a_worker_that_dies_is_reported_with_its_exit_code() -> None:
    async def scenario() -> None:
        worker = fake_worker("crash_on_synth")
        try:
            await worker.start()
            await worker.send(p.Synthesize(id=1, text="hello"))
            with pytest.raises(WorkerUnavailable, match="exit code 7"):
                await worker.receive()
            with pytest.raises(WorkerUnavailable, match="not running"):
                await worker.send(p.Reset())
        finally:
            await worker.stop()

    run(scenario)


def test_missing_models_say_what_to_run() -> None:
    async def scenario() -> None:
        with pytest.raises(WorkerUnavailable, match="make voice-models"):
            await fake_worker("missing").start()

    run(scenario)


def test_a_worker_that_refuses_hello_fails_the_start() -> None:
    async def scenario() -> None:
        with pytest.raises(WorkerUnavailable, match="refused to start"):
            await fake_worker("refuse").start()

    run(scenario)


def test_a_worker_that_never_answers_fails_the_start_after_the_timeout() -> None:
    async def scenario() -> None:
        worker = fake_worker("silent", startup_timeout=0.5, stop_grace=0.2)
        with pytest.raises(WorkerUnavailable, match="did not become ready"):
            await worker.start()

    run(scenario)


def test_a_command_that_does_not_exist_fails_the_start_clearly() -> None:
    async def scenario() -> None:
        with pytest.raises(WorkerUnavailable, match="could not be started"):
            await WorkerProcess(["/no/such/python"], {}).start()

    run(scenario)


def test_stopping_twice_or_before_starting_is_harmless() -> None:
    async def scenario() -> None:
        worker = fake_worker()
        await worker.stop()
        await worker.start()
        await worker.stop()
        await worker.stop()

    run(scenario)
