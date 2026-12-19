"""Offline provenance checks for npm package-lock.json v2 and v3."""
import json
import re
from collections import Counter
from urllib.parse import urlsplit

MAX_LOCK_BYTES = 8_000_000


def optional_text(meta, field, location):
    value = meta.get(field)
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ValueError(f"{location}: invalid {field} field")
    return value


def load_packages(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_LOCK_BYTES + 1)
    if len(raw) > MAX_LOCK_BYTES:
        raise ValueError("Lockfile exceeds the size limit")
    try:
        lock = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid lockfile JSON") from exc
    if not isinstance(lock, dict) or type(lock.get("lockfileVersion")) is not int or lock["lockfileVersion"] not in (2, 3):
        raise ValueError("Expected an npm lockfile version 2 or 3")
    packages = lock.get("packages")
    if not isinstance(packages, dict) or any(not isinstance(meta, dict) for meta in packages.values()):
        raise ValueError("Expected a packages object with package metadata entries")
    if "" not in packages:
        raise ValueError("Missing the root package entry")

    return lock["lockfileVersion"], packages


def inspect(path):
    version, packages = load_packages(path)
    counts = Counter()
    findings = []
    for location, meta in sorted(packages.items()):
        if "node_modules" not in location.split("/"):
            counts["project_or_workspace"] += 1
            continue
        evidence = "package-lock.json#/packages/" + location.replace("~", "~0").replace("/", "~1")

        def flag(issue, severity):
            findings.append({"asset": location, "issue": issue, "severity": severity, "evidence": evidence})

        if meta.get("link") is True:
            counts["linked"] += 1
            continue
        if meta.get("inBundle") is True:
            counts["bundled"] += 1
            continue

        resolved = optional_text(meta, "resolved", location)
        integrity = optional_text(meta, "integrity", location)
        if resolved is None:
            counts["source_not_recorded"] += 1
            continue
        try:
            url = urlsplit(resolved)
        except ValueError as exc:
            raise ValueError(f"{location}: invalid resolved field") from exc
        scheme = url.scheme.lower()
        if scheme.startswith("git+") or scheme in ("git", "ssh"):
            counts["git"] += 1
            if re.fullmatch(r"[a-fA-F0-9]{40}|[a-fA-F0-9]{64}", url.fragment) is None:
                flag("GIT_REF_NOT_PINNED", "medium")
        elif scheme in ("http", "https"):
            if not url.hostname:
                raise ValueError(f"{location}: invalid remote source")
            counts["remote_with_integrity" if integrity else "remote_without_integrity"] += 1
            if scheme == "http":
                flag("PLAINTEXT_ARTIFACT_SOURCE", "medium")
            if not integrity:
                flag("ARTIFACT_INTEGRITY_NOT_RECORDED", "low")
        elif scheme == "file" or not scheme:
            counts["local_or_relative"] += 1
        else:
            counts["other_source"] += 1

    inventory = {"lockfile_version": version, "entries": len(packages),
                 "counts": dict(sorted(counts.items()))}
    return inventory, {"findings": findings, "next": None}
