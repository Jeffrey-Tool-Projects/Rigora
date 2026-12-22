"""Long-running commands as jobs with ids, progress, cancel and results (R6.3).

Each job runs one registered command in a child ``python -m rigora.cli``
process, so a render gets its own main thread for OpenGL and a crash cannot
take the MCP server down. Progress comes from the child's ``progress N/T``
lines; cancelling creates the job's cancel file, which the command checks
between frames and answers by discarding its partial output. A ``request_id``
makes starting idempotent: repeating it returns the existing job instead of
running the command (and its writes) again. :meth:`JobManager.close` stops
whatever still runs, because nobody can collect its result any more.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from rigora.command_registry import COMMANDS

RUNNING, DONE, FAILED, CANCELLED = "running", "done", "failed", "cancelled"
_PROGRESS = re.compile(r"progress (\d+)/(\d+)")
_CLOSE_SECONDS = 10.0      # how long running jobs get to clean up on close


def cli_arguments(name: str, arguments: dict, options: tuple[str, ...] = ()) -> list[str]:
    """Command-line arguments equivalent to an MCP ``arguments`` object.

    Values are joined to their option and the input file follows ``--``, so a
    name that starts with a dash is never mistaken for an option.
    """
    schema = COMMANDS[name]["input_schema"]["properties"]
    argv = [name.replace("_", "-"), *options]
    positional = []
    for key, value in arguments.items():
        kind = schema[key].get("type")
        flag = key.replace("_", "-")
        if key in ("path", "source"):
            positional.append(str(value))
        elif kind == "boolean":
            argv.append(("--" if value else "--no-") + flag)
        elif kind in ("array", "object"):
            argv.append(f"--{flag}={json.dumps(value)}")
        else:
            argv.append(f"--{flag}={value}")
    return [*argv, "--", *positional] if positional else argv


@dataclass
class Job:
    id: str
    command: str
    request_id: str | None
    state: str = RUNNING
    progress: int = 0
    total: int = 0
    result: dict | None = None
    error: dict | None = None
    started: float = field(default_factory=time.monotonic)
    cancel_file: Path | None = None
    process: subprocess.Popen | None = None

    def status(self) -> dict:
        out = {"job_id": self.id, "command": self.command, "state": self.state,
               "progress": self.progress, "total": self.total,
               "elapsed_seconds": round(time.monotonic() - self.started, 2)}
        if self.error:
            out["error"] = self.error
        return out


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._by_request: dict[str, str] = {}
        self._lock = threading.Lock()
        self._folder = Path(tempfile.mkdtemp(prefix="rigora-jobs-"))

    def start(self, command: str, arguments: dict, request_id: str | None = None) -> dict:
        if command not in COMMANDS:
            raise ValueError(f"unknown command {command!r}")
        with self._lock:
            if request_id and request_id in self._by_request:
                return self.jobs[self._by_request[request_id]].status()
            job = Job(uuid4().hex[:12], command, request_id)
            options = ["--json"]
            if COMMANDS[command].get("long_running"):
                job.cancel_file = self._folder / f"{job.id}.cancel"
                options += ["--progress", f"--cancel-file={job.cancel_file}"]
            # The child must not inherit standard input: that is the MCP server's own
            # pipe, which the server is blocked reading. Registering the job only once
            # it runs leaves the request id free when the process cannot be started.
            job.process = subprocess.Popen(
                [sys.executable, "-m", "rigora.cli",
                 *cli_arguments(command, arguments, tuple(options))],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace")
            self.jobs[job.id] = job
            if request_id:
                self._by_request[request_id] = job.id
        threading.Thread(target=self._watch, args=(job, job.process), daemon=True).start()
        return job.status()

    def _watch(self, job: Job, process: subprocess.Popen) -> None:
        diagnostics: deque[str] = deque(maxlen=5)

        def read_progress() -> None:
            for line in process.stderr:
                match = _PROGRESS.search(line)
                if match:
                    job.progress, job.total = int(match[1]), int(match[2])
                elif line.strip():
                    diagnostics.append(line.strip())

        reader = threading.Thread(target=read_progress, daemon=True)
        reader.start()
        output = process.stdout.read()
        process.wait()
        reader.join(timeout=5)
        self._finish(job, process.returncode, output, list(diagnostics))

    @staticmethod
    def _finish(job: Job, returncode: int, output: str, diagnostics: list[str]) -> None:
        """Turn the child's exit status and output into the job's outcome."""
        try:
            payload = json.loads(output) if output.strip() else {}
        except json.JSONDecodeError:
            payload = {"error": {"code": "failed", "message": output.strip()[-500:]}}
        if isinstance(payload, list) and payload:
            payload = payload[0]
        if returncode == 0:
            job.result, job.state = payload, DONE
        else:
            job.error = payload.get("error") if isinstance(payload, dict) else None
            job.error = job.error or {
                "code": "failed", "message": "\n".join([f"exit {returncode}", *diagnostics])}
            job.state = CANCELLED if job.error.get("code") == "cancelled" else FAILED

    def status(self, job_id: str) -> dict:
        return self._job(job_id).status()

    def cancel(self, job_id: str) -> dict:
        job = self._job(job_id)
        if job.state == RUNNING:
            if job.cancel_file is None:
                raise ValueError("this command finishes too quickly to cancel")
            job.cancel_file.write_text("cancel", encoding="utf-8")
        return job.status()

    def result(self, job_id: str) -> dict:
        job = self._job(job_id)
        if job.state == RUNNING:
            return {**job.status(), "result": None}
        return {**job.status(), "result": job.result}

    def wait(self, job_id: str, timeout: float = 600.0) -> dict:
        deadline = time.monotonic() + timeout
        while self._job(job_id).state == RUNNING and time.monotonic() < deadline:
            time.sleep(0.05)
        return self.result(job_id)

    def close(self) -> None:
        """Cancel or end every running job, then remove the working folder."""
        running = [job for job in self.jobs.values()
                   if job.process is not None and job.process.poll() is None]
        for job in running:
            if job.cancel_file is not None:
                job.cancel_file.write_text("cancel", encoding="utf-8")
        deadline = time.monotonic() + _CLOSE_SECONDS
        for job in running:
            try:
                job.process.wait(max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                job.process.terminate()
                job.process.wait()
        shutil.rmtree(self._folder, ignore_errors=True)

    def _job(self, job_id: str) -> Job:
        if job_id not in self.jobs:
            raise ValueError(f"no job {job_id!r}")
        return self.jobs[job_id]
