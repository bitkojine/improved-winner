# Local MCP setup

Finding Triage exposes one tool, `npm-lock-diff`. It reads two npm v2/v3 lockfile snapshots and returns a bounded JSON comparison. It doesn't scan for vulnerabilities or change anything.

Use Python 3.10+ on Linux or macOS. Add a **local stdio** server in your MCP client's settings:

| Field | Value |
| --- | --- |
| Name | `finding-triage` |
| Command | `python3` or its absolute path |
| Arguments | `/absolute/path/to/improved-winner/mcp_server.py`, `--root`, `/absolute/path/to/approved-snapshots` |

Choose a dedicated directory containing only files the agent may read. Don't use your home directory or credential stores. No server listens on a port. A local configuration doesn't connect a hosted client automatically.

Call the tool with paths relative to that directory:

```json
{"before":"baseline/package-lock.json","after":"candidate/package-lock.json","max_changes":10}
```

The default is 25 details. Use 0 for counts only; the maximum is 100. Totals always cover the whole comparison. Inputs are capped at 8 MB each and calls at 60 per minute per process. Absolute paths, traversal, symlinks, and special files are denied. Some missing files or permission failures also return `PATH_DENIED`; error payloads omit local paths.

Check status before counts. JSON is returned as text, plus structured content with supported recent MCP versions. Source URLs and integrity strings aren't echoed, but paths and versions can still be sensitive. A client provider may receive tool results. The server doesn't fetch dependencies or execute code from inputs.

```sh
python3 -m unittest discover -s tests -p test_mcp_server.py -v
python3 tools/check_mcp_mutations.py
```

Tests exercise the [stdio protocol](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) against a real subprocess. They don't verify installation in every client.
