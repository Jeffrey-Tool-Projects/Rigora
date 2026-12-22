"""Child processes of the installer workers: live output, a deadline and cancelling."""
from __future__ import annotations

import subprocess
from threading import Event, Timer

from rigora.dependencies.python_finder import _subprocess_kwargs
from rigora.dependencies.subprocess_util import terminate_process

_PROCESS_TIMEOUT_MSG = "Process timed out"


class LiveProcessMixin:
    """For a ``QThread`` with a ``log`` signal: runs one child at a time and can stop it."""

    _proc: subprocess.Popen | None = None

    def _run_with_live_output(
        self, cmd: list[str], cwd: str | None = None, timeout: float = 600,
    ) -> int:
        """Run *cmd* and emit every line it prints; -1 when it timed out or was cancelled."""
        kwargs = _subprocess_kwargs()
        if cwd is not None:
            kwargs["cwd"] = cwd
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs)
        self._proc = proc
        expired = Event()

        def expire() -> None:
            expired.set()
            terminate_process(proc)

        # Reading blocks for as long as the child stays silent, so the deadline
        # has to come from another thread: ending the child closes the pipe.
        deadline = Timer(timeout, expire)
        deadline.daemon = True
        deadline.start()
        try:
            if self.isInterruptionRequested():
                return -1
            for line in proc.stdout:
                text = line.rstrip("\n\r")
                if text:
                    self.log.emit(text)
            proc.wait()
            if expired.is_set():
                self.log.emit(_PROCESS_TIMEOUT_MSG)
                return -1
            return -1 if self.isInterruptionRequested() else proc.returncode
        finally:
            deadline.cancel()
            terminate_process(proc)
            deadline.join()
            proc.stdout.close()
            self._proc = None

    def stop(self) -> None:
        """End the child off the UI thread when the dialog that owns this worker closes."""
        self.requestInterruption()
        terminate_process(self._proc)
