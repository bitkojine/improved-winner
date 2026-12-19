"""Local read-only MCP tool for comparing two explicitly scoped npm snapshots."""
import argparse
from collections import deque
from contextlib import contextmanager
import json
import os
import stat
import sys
from time import monotonic

from agent_diff import COMMAND, DEFAULT_LIMIT, SCHEMA_VERSION, DiffInputError, compare

CURRENT = "2025-11-25"
SUPPORTED = {CURRENT, "2025-06-18", "2025-03-26", "2024-11-05"}
MAX_FRAME = 65_536
MAX_PATH = 1024
MAX_CHANGES = 100
MAX_CALLS_PER_MINUTE = 60
TOOL = {
    "name": COMMAND,
    "description": "Compare two local npm v2/v3 lockfile snapshots. Changes are review evidence, not security verdicts.",
    "inputSchema": {
        "type": "object",
        "properties": {
            **{name: {"type": "string", "maxLength": MAX_PATH, "minLength": 1,
                      "description": "Lockfile path relative to the configured workspace root"}
               for name in ("before", "after")},
            "max_changes": {"type": "integer", "minimum": 0, "maximum": MAX_CHANGES,
                            "default": DEFAULT_LIMIT},
        },
        "required": ["before", "after"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True, "destructiveHint": False,
                    "idempotentHint": True, "openWorldHint": False},
}


class Snapshot:
    def __init__(self, fd):
        self.fd = fd

    def open(self, mode):
        return os.fdopen(os.dup(self.fd), mode)


@contextmanager
def snapshot(root_fd, path, side):
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts) or any(
        char == "\\" or ord(char) < 32 or ord(char) == 127 for char in path
    ):
        raise DiffInputError("PATH_DENIED", side)

    current = os.dup(root_fd)
    fd = None
    try:
        try:
            for part in parts[:-1]:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
                os.close(current)
                current = next_fd
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=current)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise DiffInputError("PATH_DENIED", side)
        except (OSError, UnicodeError) as exc:
            raise DiffInputError("PATH_DENIED", side) from exc
        yield Snapshot(fd)
    finally:
        if fd is not None:
            os.close(fd)
        os.close(current)


def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def rpc_error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def rpc_result(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def tool_error(code, side=None):
    result = {"schema_version": SCHEMA_VERSION, "command": COMMAND, "status": "error",
              "error": {"code": code}}
    if side is not None:
        result["error"]["input"] = side
    return result


def diff(root_fd, arguments):
    if not isinstance(arguments, dict) or set(arguments) - {"before", "after", "max_changes"}:
        return tool_error("INVALID_ARGUMENTS")
    for side in ("before", "after"):
        value = arguments.get(side)
        if not isinstance(value, str) or not 1 <= len(value) <= MAX_PATH:
            return tool_error("INVALID_ARGUMENTS", side)
    limit = arguments.get("max_changes", DEFAULT_LIMIT)
    if type(limit) is not int or not 0 <= limit <= MAX_CHANGES:
        return tool_error("INVALID_ARGUMENTS", "max_changes")
    try:
        with snapshot(root_fd, arguments["before"], "before") as before:
            with snapshot(root_fd, arguments["after"], "after") as after:
                return compare(before, after, limit)
    except DiffInputError as exc:
        return tool_error(exc.code, exc.input_name)


class Session:
    def __init__(self, root_fd):
        self.root_fd = root_fd
        self.version = None
        self.ready = False
        self.calls = deque()

    def dispatch(self, message):
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return rpc_error(None, -32600, "Invalid Request")
        request_id = message.get("id")
        has_id = "id" in message
        method = message.get("method")
        if not isinstance(method, str) or (has_id and type(request_id) not in (int, str)):
            return rpc_error(None, -32600, "Invalid Request")
        params = message.get("params", {})
        if not has_id:
            if method == "notifications/initialized" and self.version is not None and isinstance(params, dict):
                self.ready = True
            return None
        if not isinstance(params, dict):
            return rpc_error(request_id, -32602, "Invalid params")
        if method == "ping":
            return rpc_result(request_id, {})
        if method == "initialize":
            version = params.get("protocolVersion")
            info = params.get("clientInfo")
            if (self.version is not None or not isinstance(version, str)
                    or not isinstance(params.get("capabilities"), dict)
                    or not isinstance(info, dict) or not isinstance(info.get("name"), str)
                    or not isinstance(info.get("version"), str)):
                return rpc_error(request_id, -32602, "Invalid initialize params")
            self.version = version if version in SUPPORTED else CURRENT
            return rpc_result(request_id, {"protocolVersion": self.version, "capabilities": {"tools": {}},
                                           "serverInfo": {"name": "improved-winner", "version": "0.1.0"}})
        if not self.ready:
            return rpc_error(request_id, -32000, "Initialization incomplete")
        if method == "tools/list":
            if "cursor" in params:
                return rpc_error(request_id, -32602, "Invalid cursor")
            return rpc_result(request_id, {"tools": [TOOL]})
        if method == "tools/call":
            if "arguments" in params and not isinstance(params["arguments"], dict):
                return rpc_error(request_id, -32602, "Invalid call params")
            if params.get("name") != COMMAND:
                return rpc_error(request_id, -32602, "Unknown tool")
            now = monotonic()
            while self.calls and self.calls[0] <= now - 60:
                self.calls.popleft()
            if len(self.calls) >= MAX_CALLS_PER_MINUTE:
                payload = tool_error("RATE_LIMITED")
            else:
                self.calls.append(now)
                payload = diff(self.root_fd, params.get("arguments", {}))
            result = {"content": [{"type": "text", "text": encode(payload)}],
                      "isError": payload["status"] == "error"}
            if self.version in {CURRENT, "2025-06-18"}:
                result["structuredContent"] = payload
            return rpc_result(request_id, result)
        return rpc_error(request_id, -32601, "Method not found")


def reject_constant(_value):
    raise ValueError("Non-JSON constant")


def serve(root_fd, source, sink):
    session = Session(root_fd)
    while line := source.readline(MAX_FRAME + 1):
        if len(line) > MAX_FRAME:
            while line and not line.endswith(b"\n"):
                line = source.readline(MAX_FRAME + 1)
            response = rpc_error(None, -32700, "Message too large")
        else:
            try:
                message = json.loads(line.decode("utf-8"), parse_constant=reject_constant)
            except (ValueError, RecursionError):
                response = rpc_error(None, -32700, "Parse error")
            else:
                response = session.dispatch(message)
        if response is not None:
            sink.write(encode(response) + "\n")
            sink.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Absolute path of the authorized workspace")
    args = parser.parse_args()
    if not os.path.isabs(args.root):
        parser.error("--root must be an absolute workspace path")
    if os.open not in os.supports_dir_fd or not all(
        hasattr(os, flag) for flag in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")
    ):
        parser.error("This platform lacks secure relative file opening")
    try:
        root = os.open(args.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        parser.error("Could not open authorized workspace")
    try:
        serve(root, sys.stdin.buffer, sys.stdout)
    finally:
        os.close(root)


if __name__ == "__main__":
    main()
