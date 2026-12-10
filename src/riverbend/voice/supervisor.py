"""Start, talk to and stop the speech worker subprocess (R-161).

The server owns one worker, shared by successive calls. A background reader takes whole frames off
the worker's output into a queue, so a caller that is cancelled while waiting (a hang-up) can never
leave half a frame behind. A failure to start, a silent worker, a worker that exits, a refused
version, or a broken pipe all surface as `WorkerUnavailable` with a message the caller can be
told; the server never carries on as if the worker were there. `restart` stops what is left of the
worker and starts a new one: the session does it once per call after a crash (R-162, R-206), the
server does it before a call if the worker is down. The request-id counter is never reset, so an id
is never used twice in the life of this object, whatever process it was sent to.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
from collections.abc import Mapping, Sequence

from riverbend.voice import protocol as p
from riverbend.voice.errors import (
    EXIT_ESPEAK_UNAVAILABLE,
    EXIT_MODELS_MISSING,
    ProtocolError,
    WorkerUnavailable,
)

Item = tuple[p.Message, bytes] | WorkerUnavailable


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
        self._reader: asyncio.Task[None] | None = None
        self._inbox: asyncio.Queue[Item] = asyncio.Queue()
        self._failure: WorkerUnavailable | None = None
        self._ids = itertools.count(1)
        self.ready: p.Ready | None = None

    def next_request_id(self) -> int:
        """Request ids are unique for the life of the worker, across calls, so a late reply to an
        earlier call can never be mistaken for a reply to the current one."""
        return next(self._ids)

    @property
    def alive(self) -> bool:
        """The process is running and has not failed."""
        process = self._process
        return process is not None and self._failure is None and process.returncode is None

    async def restart(self) -> p.Ready:
        """Stop whatever is left of the worker and start a new one (models reload, which takes
        as long as the first start). Raises `WorkerUnavailable` if the new one cannot start."""
        await self.stop()
        return await self.start()

    async def start(self) -> p.Ready:
        """Spawn the worker and wait for its `ready` (model loading takes several seconds)."""
        self._failure = None
        self._inbox = asyncio.Queue()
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
        self._reader = asyncio.create_task(self._read_frames(self._process))
        try:
            await self.send(p.Hello(version=p.PROTOCOL_VERSION))
            message, _ = await asyncio.wait_for(self.receive(), self._startup_timeout)
            ready = self._check_ready(message)
        except TimeoutError as problem:
            await self.stop()
            raise WorkerUnavailable("The speech worker did not become ready in time.") from problem
        except WorkerUnavailable:
            await self.stop()
            raise
        except asyncio.CancelledError:  # a hang-up while the models load: leave no process behind
            await asyncio.shield(self.stop())
            raise
        self.ready = ready
        return ready

    def _check_ready(self, message: p.Message) -> p.Ready:
        if isinstance(message, p.WorkerError):
            raise WorkerUnavailable(f"The speech worker refused to start: {message.message}")
        if not isinstance(message, p.Ready):
            raise WorkerUnavailable("The speech worker's first message was not ready.")
        try:
            p.check_version(message.version)
        except ProtocolError as problem:
            raise WorkerUnavailable(
                f"The speech worker is incompatible: {problem.message}"
            ) from problem
        return message

    async def send(self, message: p.Message, payload: bytes = b"") -> None:
        stdin = self._require().stdin
        if stdin is None:
            raise WorkerUnavailable("The speech worker has no input.")
        try:
            stdin.write(p.encode(message, payload))
            await stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as problem:
            raise self._failure or WorkerUnavailable("The speech worker stopped.") from problem

    async def receive(self) -> tuple[p.Message, bytes]:
        """The next message from the worker; raises `WorkerUnavailable` when it is gone.

        Safe to cancel: the reader owns the stream, so no frame is ever half-consumed."""
        item = await self._inbox.get()
        if isinstance(item, WorkerUnavailable):
            self._inbox.put_nowait(item)  # later callers see the same failure
            raise item
        return item

    async def stop(self) -> None:
        process, reader = self._process, self._reader
        self._process = self._reader = None
        if reader is not None:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        if process is None:
            return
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
        if process.stdout is not None:  # read to the end so the pipe's transport is closed
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(process.stdout.read(), self._stop_grace)

    def _require(self) -> asyncio.subprocess.Process:
        if self._failure is not None:
            raise self._failure
        if self._process is None:
            raise WorkerUnavailable("The speech worker is not running.")
        return self._process

    async def _read_frames(self, process: asyncio.subprocess.Process) -> None:
        """Move whole frames from the worker's output to the inbox until it ends."""
        stdout = process.stdout
        if stdout is None:
            return
        try:
            while True:
                prefix = await stdout.readexactly(4)
                body = await stdout.readexactly(p.frame_length(prefix))
                self._inbox.put_nowait(p.decode_from_worker(body))
        except asyncio.IncompleteReadError:
            failure = await self._exit_failure(process)
        except ProtocolError as problem:
            process.kill()
            failure = WorkerUnavailable(f"The speech worker broke the protocol: {problem.code}")
        self._failure = failure
        self._inbox.put_nowait(failure)

    @staticmethod
    async def _exit_failure(process: asyncio.subprocess.Process) -> WorkerUnavailable:
        code = await process.wait()
        if code == EXIT_MODELS_MISSING:
            return WorkerUnavailable(
                "The speech models are not installed. Run `make voice-models`, then start again."
            )
        if code == EXIT_ESPEAK_UNAVAILABLE:
            return WorkerUnavailable(
                "The pronunciation library (espeak-ng) could not be loaded. "
                "Run `uv sync` to reinstall it, then start again."
            )
        return WorkerUnavailable(f"The speech worker stopped (exit code {code}).")
