"""Read-only inventory finding triage; Python 3.10+, standard library only."""
import argparse
import json
import math
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import agent_diff
import npm_lock

SEVERITY = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
MAX_BYTES = 1_000_000


class IntakeError(ValueError):
    """The input could not be collected and validated in full."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def origin(url):
    try:
        p = urlsplit(url)
        if p.username is not None or p.password is not None or p.fragment:
            raise IntakeError("URL must not contain credentials or a fragment")
        if not p.hostname:
            raise IntakeError("URL must include a host")
        if p.scheme != "https" and not (
            p.scheme == "http" and p.hostname in {"127.0.0.1", "::1", "localhost"}
        ):
            raise IntakeError("Use HTTPS, or HTTP on loopback for local practice")
        return p.scheme, p.hostname.lower(), p.port or (443 if p.scheme == "https" else 80)
    except ValueError as exc:
        raise IntakeError(str(exc)) from exc


def validate_page(page, n):
    if not isinstance(page, dict) or set(("findings", "next")) - page.keys():
        raise IntakeError(f"Page {n}: expected findings and next")
    if not isinstance(page["findings"], list):
        raise IntakeError(f"Page {n}: findings must be an array")
    nxt = page["next"]
    if nxt is not None and (
        not isinstance(nxt, str) or not nxt or nxt.strip() != nxt
        or re.search(r"[\x00-\x20\x7f\\]", nxt)
    ):
        raise IntakeError(f"Page {n}: next must be a URL or null")
    return page


def read_json(stream):
    raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise IntakeError("JSON input exceeds the size limit")
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise IntakeError("Invalid JSON response") from exc


def api_pages(first, timeout, max_pages):
    if not math.isfinite(timeout) or timeout <= 0 or max_pages < 1:
        raise IntakeError("Timeout and page limit must be positive")
    scope = origin(first)
    client = build_opener(ProxyHandler({}), NoRedirect())
    seen = set()
    url = first
    for n in range(1, max_pages + 1):
        if origin(url) != scope:
            raise IntakeError(f"Page {n}: pagination must stay on the original origin")
        if url in seen:
            raise IntakeError(f"Page {n}: pagination loop")
        seen.add(url)
        try:
            request = Request(url, headers={"Accept": "application/json"})
            with client.open(request, timeout=timeout) as response:
                page = validate_page(read_json(response), n)
        except (URLError, OSError, IntakeError, ValueError) as exc:
            detail = f"HTTP {exc.code}" if hasattr(exc, "code") else (
                str(exc) if isinstance(exc, IntakeError) else "request failed or timed out"
            )
            raise IntakeError(f"Page {n}: {detail}") from exc
        yield page
        if page["next"] is None:
            return
        url = urljoin(url, page["next"])
    raise IntakeError("Page limit reached before the end of the feed")


def demo_pages(path):
    with path.open("rb") as source:
        payload = read_json(source)
    if not isinstance(payload, list) or not payload:
        raise IntakeError("Fixture must contain at least one page")
    for n, raw_page in enumerate(payload, 1):
        page = validate_page(raw_page, n)
        expected = f"/findings?page={n + 1}" if n < len(payload) else None
        if page["next"] != expected:
            raise IntakeError(f"Fixture page {n}: unexpected next page")
        yield page


def required(row, field, location):
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise IntakeError(f"{location}: missing or invalid {field}")
    return value.strip()


def report(pages, normalize_asset=str.lower):
    by_key = {}
    received = page_count = 0
    for page_count, page in enumerate(pages, 1):
        for index, row in enumerate(page["findings"], 1):
            received += 1
            where = f"Page {page_count}, row {index}"
            if not isinstance(row, dict):
                raise IntakeError(f"{where}: expected a finding object")
            asset = normalize_asset(required(row, "asset", where))
            issue = required(row, "issue", where).upper()
            evidence = required(row, "evidence", where)
            severity = required(row, "severity", where).lower()
            if severity not in SEVERITY:
                raise IntakeError(f"{where}: unsupported severity")
            owner = row.get("owner")
            if owner is not None and (not isinstance(owner, str) or not owner.strip()):
                raise IntakeError(f"{where}: owner must be nonempty text or null")
            key = asset, issue
            item = by_key.setdefault(key, {"severity": severity, "owners": set(), "evidence": set()})
            if SEVERITY[severity] < SEVERITY[item["severity"]]:
                item["severity"] = severity
            if owner is not None:
                item["owners"].add(owner.strip())
            item["evidence"].add(evidence)

    records = []
    for (asset, issue), item in by_key.items():
        owners = sorted(item["owners"])
        records.append({
            "asset": asset, "issue": issue, "severity": item["severity"],
            "owners": owners, "evidence": sorted(item["evidence"]),
            "decision": "needs_owner" if not owners else (
                "owner_conflict" if len(owners) > 1 else "ready_for_review"
            ),
        })
    records.sort(key=lambda item: (SEVERITY[item["severity"]], item["asset"], item["issue"]))
    return {"status": "complete", "pages": page_count, "received": received,
            "unique": len(records), "findings": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Use bundled synthetic data offline")
    source.add_argument("--url", help="Read a caller-provided JSON feed")
    source.add_argument("--npm-lock", type=Path, help="Audit a local npm lockfile without installing anything")
    source.add_argument("--npm-diff", type=Path, nargs=2, metavar=("BEFORE", "AFTER"), help="Compare npm lockfiles; emit versioned JSON")
    source.add_argument("--contract", action="store_true", help="Describe the agent-facing command as JSON")
    parser.add_argument("--max-changes", type=int, default=agent_diff.DEFAULT_LIMIT)
    parser.add_argument("--timeout", type=float, default=5.0, help="Seconds per network operation")
    parser.add_argument("--max-pages", type=int, default=25)
    args = parser.parse_args()
    if args.contract:
        print(json.dumps(agent_diff.contract(), indent=2))
        return 0
    if args.npm_diff:
        return agent_diff.emit_diff(*args.npm_diff, args.max_changes)
    try:
        if args.npm_lock:
            inventory, findings = npm_lock.inspect(args.npm_lock)
            output = report([findings], normalize_asset=lambda asset: asset)
            output["inventory"] = inventory
        else:
            pages = demo_pages(Path(__file__).with_name("fixtures") / "pages.json") if args.demo else (
                api_pages(args.url, args.timeout, args.max_pages)
            )
            output = report(pages)
    except (ValueError, OSError) as exc:
        print(f"Intake failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
