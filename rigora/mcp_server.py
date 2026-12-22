"""Line-delimited JSON-RPC transport for Rigora's headless tools.

Every registered command is a tool. Failures come back as ``isError`` with a
``structuredContent.error`` object carrying a stable ``code``. Long commands
can also run as jobs: ``job_start`` returns a job id at once, ``job_status``
reports progress, ``job_cancel`` stops it and removes partial output, and
``job_result`` returns the outcome. Repeating a ``request_id`` returns the
same job rather than running the command again.
"""

from __future__ import annotations

import json
import logging
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from rigora.command_ops import CommandError
from rigora.command_registry import COMMANDS, argument_problems, run
from rigora.puppet.schema_check import validate

logger = logging.getLogger("Rigora.mcp")

_JOB_TOOLS = {
    "job_start": {
        "description": "Start a command as a background job; returns its job id.",
        "input_schema": {"type": "object", "properties": {
            "command": {"type": "string", "enum": sorted(COMMANDS)},
            "arguments": {"type": "object"},
            "request_id": {"type": "string"}}, "required": ["command"]},
    },
    "job_status": {
        "description": "State and frame progress of a job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}},
                         "required": ["job_id"]},
    },
    "job_cancel": {
        "description": "Cancel a running job; its partial output is removed.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}},
                         "required": ["job_id"]},
    },
    "job_result": {
        "description": "The result or error of a finished job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}},
                         "required": ["job_id"]},
    },
}
_jobs = None


def _job_manager():
    global _jobs
    if _jobs is None:
        from rigora.command_jobs import JobManager
        _jobs = JobManager()
    return _jobs


def _run_job_tool(name: str, arguments: dict) -> dict:
    manager = _job_manager()
    if name == "job_start":
        command = arguments["command"]
        inner = arguments.get("arguments", {})
        problems = argument_problems(command, inner)
        if problems:
            raise CommandError("invalid_input", "; ".join(problems))
        return manager.start(command, inner, arguments.get("request_id"))
    return {"job_status": manager.status, "job_cancel": manager.cancel,
            "job_result": manager.result}[name](arguments["job_id"])


def _error_result(error: CommandError) -> dict:
    return {"content": [{"type": "text", "text": str(error)}],
            "structuredContent": {"error": error.to_dict()}, "isError": True}


PROTOCOL_VERSION = "2025-03-26"


class RequestError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _invoke(params: dict) -> dict:
    name = params.get("name")
    if not isinstance(name, str) or (name not in COMMANDS and name not in _JOB_TOOLS):
        raise RequestError(-32602, "Unknown tool name")
    arguments = params.get("arguments", {})
    if name in _JOB_TOOLS:
        problems = validate(arguments, {**_JOB_TOOLS[name]["input_schema"],
                                        "additionalProperties": False})
    else:
        problems = argument_problems(name, arguments)
    if problems:
        raise RequestError(-32602, "; ".join(problems))
    try:
        value = _run_job_tool(name, arguments) if name in _JOB_TOOLS else run(name, arguments)
    except CommandError as error:
        return _error_result(error)
    except (OSError, ValueError) as error:
        return _error_result(CommandError("failed", str(error)))
    return {
        "content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
        "structuredContent": value,
        "isError": False,
    }


def _package_version() -> str:
    try:
        return version("rigora")
    except PackageNotFoundError:
        return "unknown"


def _dispatch(method: str, params: dict) -> dict:
    if method == "initialize":
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "rigora", "version": _package_version()},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {
            "tools": [
                {
                    "name": name,
                    "description": item["description"],
                    "inputSchema": item["input_schema"],
                }
                for name, item in {**COMMANDS, **_JOB_TOOLS}.items()
            ]
        }
    if method == "tools/call":
        return _invoke(params)
    raise RequestError(-32601, "Method not found")


def handle_message(message: Any) -> dict | list | None:
    """The reply to one request or batch; ``None`` when nothing is to be sent."""
    if isinstance(message, list) and message:
        replies = [reply for item in message if (reply := _handle_one(item)) is not None]
        return replies or None
    return _handle_one(message)


def _handle_one(message: Any) -> dict | None:
    msg_id = message.get("id") if isinstance(message, dict) else None
    try:
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            raise RequestError(-32600, "Invalid Request")
        if not isinstance(message.get("method"), str):
            raise RequestError(-32600, "method must be a string")
        if "id" not in message:
            return None            # a notification is never answered, not even with an error
        if isinstance(msg_id, bool) or not isinstance(msg_id, (str, int, type(None))):
            msg_id = None
            raise RequestError(-32600, "Invalid request id")
        params = message.get("params", {})
        if not isinstance(params, dict):
            raise RequestError(-32602, "params must be an object")
        return {"jsonrpc": "2.0", "id": msg_id, "result": _dispatch(message["method"], params)}
    except RequestError as error:
        return _error_reply(msg_id, error.code, str(error))
    except Exception:   # noqa: BLE001 - one failed call must not end the session
        logger.exception("request failed")
        return _error_reply(msg_id, -32603, "Internal error")


def _error_reply(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _reply_to_line(line: bytes) -> dict | list | None:
    try:
        # ValueError covers bad UTF-8, bad JSON and absurdly long integers.
        message = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError):
        return _error_reply(None, -32700, "Parse error")
    return handle_message(message)


def main() -> int:
    """Serve requests, one JSON message per line, until standard input closes."""
    # MCP stdio is UTF-8 whatever the locale. Reading bytes keeps one undecodable line
    # from ending the session; ASCII-only replies can carry any string back.
    try:
        for line in sys.stdin.buffer:
            response = _reply_to_line(line)
            if response is not None:
                print(json.dumps(response), flush=True)
    finally:
        if _jobs is not None:
            _jobs.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
