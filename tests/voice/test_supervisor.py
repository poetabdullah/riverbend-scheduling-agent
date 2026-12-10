"""Starting, talking to and stopping the worker subprocess (R-161)."""

from __future__ import annotations

import asyncio
from pathlib import Path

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
            with pytest.raises(WorkerUnavailable, match="exit code 7"):
                await worker.send(p.Reset())  # later callers see the same failure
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


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        ("ready_old", "incompatible"),
        ("big_prefix", "broke the protocol: frame_too_large"),
        ("unknown_type", "broke the protocol: unknown_type"),
    ],
)
def test_a_worker_with_the_wrong_version_or_a_broken_reply_fails_the_start(
    mode: str, message: str
) -> None:
    async def scenario() -> None:
        with pytest.raises(WorkerUnavailable, match=message):
            await fake_worker(mode, stop_grace=0.2).start()

    run(scenario)


def test_cancelling_a_wait_never_leaves_half_a_frame_behind() -> None:
    async def scenario() -> list[str]:
        worker = fake_worker()
        try:
            await worker.start()
            for request in range(1, 6):
                await worker.send(p.Synthesize(id=request, text="one two three"))
            seen: list[str] = []
            done = 0
            while done < 5:
                try:
                    message, _ = await asyncio.wait_for(worker.receive(), 0.0005)
                except TimeoutError:
                    continue  # a hang-up looks like this: the wait is cancelled mid-read
                seen.append(message.type)
                done += isinstance(message, p.SynthDone)
            return seen
        finally:
            await worker.stop()

    seen = run(scenario)
    assert seen.count("synth_done") == 5
    assert seen.count("audio_out") == 15


def test_request_ids_are_unique_across_calls() -> None:
    worker = fake_worker()
    assert [worker.next_request_id() for _ in range(3)] == [1, 2, 3]


def test_a_missing_pronunciation_library_says_how_to_fix_it() -> None:
    async def scenario() -> None:
        with pytest.raises(WorkerUnavailable, match=r"espeak-ng.*uv sync"):
            await fake_worker("no_espeak").start()

    run(scenario)


def test_a_crashed_worker_is_started_again_and_request_ids_go_on_from_where_they_were() -> None:
    async def scenario() -> None:
        worker = fake_worker("crash_on_synth")
        try:
            await worker.start()
            first = worker.next_request_id()
            await worker.send(p.Synthesize(id=first, text="hello"))
            with pytest.raises(WorkerUnavailable, match="exit code 7"):
                await worker.receive()
            assert not worker.alive
            ready = await worker.restart()
            assert (worker.alive, worker.ready) == (True, ready)
            assert worker.next_request_id() == first + 1  # never reused, so no stale reply fits
            await worker.send(p.Reset())  # the new process takes input again
        finally:
            await worker.stop()

    run(scenario)


def test_a_restart_gives_the_new_worker_a_fresh_inbox() -> None:
    async def scenario() -> None:
        worker = fake_worker("crash_on_synth")
        try:
            await worker.start()
            await worker.send(p.Synthesize(id=1, text="hello"))
            with pytest.raises(WorkerUnavailable):
                await worker.receive()  # the failure stays queued for any later caller
            await worker.restart()
            await worker.send(p.Synthesize(id=2, text="hello again"))
            with pytest.raises(
                WorkerUnavailable, match="exit code 7"
            ):  # its own death, not the old
                await worker.receive()
        finally:
            await worker.stop()

    run(scenario)


def test_a_restart_that_cannot_start_raises_and_leaves_no_worker(tmp_path: Path) -> None:
    async def scenario() -> None:
        worker = fake_worker("restart_missing", state=tmp_path / "launches")
        try:
            await worker.start()
            with pytest.raises(WorkerUnavailable, match="make voice-models"):
                await worker.restart()
            assert not worker.alive
            with pytest.raises(WorkerUnavailable, match="make voice-models"):
                await worker.send(p.Reset())
        finally:
            await worker.stop()

    run(scenario)


def test_a_start_that_is_cancelled_while_the_models_load_leaves_no_process_behind() -> None:
    async def scenario() -> None:
        worker = fake_worker("silent", startup_timeout=60.0, stop_grace=0.2)
        starting = asyncio.create_task(worker.start())
        await asyncio.sleep(0.5)  # the process is up and never answers hello
        starting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await starting
        assert not worker.alive

    run(scenario)
