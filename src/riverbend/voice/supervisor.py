"""Start, talk to and stop the speech worker subprocess (R-161).

The server owns one worker. A failure to start, a silent worker, a worker that exits, or a broken
pipe all surface as `WorkerUnavailable` with a message the caller can be told; the server never
carries on as if the worker were there. Restarting once after a crash is a later change (R-162).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Mapping, Sequence

from riverbend.voice import protocol as p
from riverbend.voice.errors import ProtocolError, WorkerUnavailable

_EXIT_MODELS_MISSING = 3


class WorkerProcess:
    def __init__(
        self,
        command: Sequence[str],
        env: Mapping[str, str],
        *,
        startup_timeout: float = 120.0,
        stop_grace: float = 5.0,
    ) -> None:
        self._command = list(command)
        self._env = dict(env)
        self._startup_timeout = startup_timeout
        self._stop_grace = stop_grace
        self._process: asyncio.subprocess.Process | None = None
        self.ready: p.Ready | None = None

    async def start(self) -> p.Ready:
        """Spawn the worker and wait for its `ready` (model loading takes several seconds)."""
        try:
            self._process = await asyncio.create_subprocess_exec(
                *self._command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                env=self._env,  # a minimal environment: the worker is never handed the API key
            )
        except OSError as problem:
            raise WorkerUnavailable(
                f"The speech worker could not be started: {problem}"
            ) from problem
        try:
            await self.send(p.Hello(version=p.PROTOCOL_VERSION))
            message, _ = await asyncio.wait_for(self.receive(), self._startup_timeout)
        except TimeoutError as problem:
            await self.stop()
            raise WorkerUnavailable("The speech worker did not become ready in time.") from problem
        except WorkerUnavailable:
            await self.stop()
            raise
        if isinstance(message, p.WorkerError):
            await self.stop()
            raise WorkerUnavailable(f"The speech worker refused to start: {message.message}")
        if not isinstance(message, p.Ready):
            await self.stop()
            raise WorkerUnavailable("The speech worker's first message was not ready.")
        self.ready = message
        return message

    async def send(self, message: p.Message, payload: bytes = b"") -> None:
        process = self._require()
        assert process.stdin is not None  # created with a pipe
        try:
            process.stdin.write(p.encode(message, payload))
            await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as problem:
            raise await self._gone() from problem

    async def receive(self) -> tuple[p.Message, bytes]:
        """The next message from the worker; raises `WorkerUnavailable` when it is gone."""
        process = self._require()
        assert process.stdout is not None
        try:
            prefix = await process.stdout.readexactly(4)
            body = await process.stdout.readexactly(p.frame_length(prefix))
            return p.decode_from_worker(body)
        except asyncio.IncompleteReadError as problem:
            raise await self._gone() from problem
        except ProtocolError as problem:
            await self.stop()
            raise WorkerUnavailable(
                f"The speech worker broke the protocol: {problem.code}"
            ) from problem

    async def stop(self) -> None:
        process = self._process
        if process is None:
            return
        self._process = None
        with contextlib.suppress(BrokenPipeError, ConnectionResetError, ProtocolError):
            if process.stdin is not None and process.returncode is None:
                process.stdin.write(p.encode(p.Shutdown()))
                await process.stdin.drain()
                process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), self._stop_grace)
        except TimeoutError:
            process.kill()
            await process.wait()

    def _require(self) -> asyncio.subprocess.Process:
        if self._process is None:
            raise WorkerUnavailable("The speech worker is not running.")
        return self._process

    async def _gone(self) -> WorkerUnavailable:
        process = self._require()
        code = await process.wait()
        self._process = None
        if code == _EXIT_MODELS_MISSING:
            return WorkerUnavailable(
                "The speech models are not installed. Run `make voice-models`, then start again."
            )
        return WorkerUnavailable(f"The speech worker stopped (exit code {code}).")
