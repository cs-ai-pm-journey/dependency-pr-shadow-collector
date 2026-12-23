"""What the agent sees (section 4a; Amendment 4, item 2). Pure functions over
data already fetched, so the exact text the agent saw can be rebuilt from a row."""

from __future__ import annotations

import re
from typing import Any

from collector.rule import metadata_block

BODY_LIMIT = 40_000
COMMIT_LIMIT = 4_000
COMMIT_HEAD = 2_000

_BADGE = re.compile(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)|!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]*)\]\((?:[^()]|\([^)]*\))*\)")
_TITLE = re.compile(r"\b(?:[Bb]ump|[Uu]pdate)\s+(?P<name>\S+)(?:\s+requirement)?\s+from\s+(?P<old>\S+)\s+to\s+(?P<new>\S+)")


def clean_body(body: str | None) -> str:
    """Badges (the compatibility score among them) removed, links reduced to their text."""
    text = _BADGE.sub("", body or "")
    return _MD_LINK.sub(r"\1", text)


def cut_body(text: str) -> tuple[str, int]:
    """Returns (text the agent sees, characters cut). Every cut is recorded on the row."""
    if len(text) <= BODY_LIMIT:
        return text, 0
    cut = len(text) - BODY_LIMIT
    return text[:BODY_LIMIT] + f"\n[cut: {cut} more characters of the body not shown]", cut


def cap_commit_message(message: str) -> tuple[str, int]:
    """Amendment 4, item 2: over 4,000 characters, keep the first 2,000, a marker,
    and the full metadata block. Returns (text, characters removed)."""
    if len(message) <= COMMIT_LIMIT:
        return message, 0
    block = metadata_block(message) or ""
    head = message[:COMMIT_HEAD]
    removed = len(message) - len(head) - len(block)
    if removed <= 0:
        return message, 0
    return f"{head}\n[cut: {removed} characters of the commit message not shown]\n{block}", removed


def parse_title(title: str) -> dict[str, str]:
    m = _TITLE.search(title or "")
    if not m:
        return {"dependency_name": "not stated", "old_version": "not stated", "new_version": "not stated"}
    return {"dependency_name": m["name"], "old_version": m["old"], "new_version": m["new"].rstrip(".")}


def ecosystem_from_branch(branch: str) -> str:
    parts = (branch or "").split("/")
    return parts[1] if len(parts) > 2 and parts[0] == "dependabot" else "not stated"


def file_lines(files: list[dict[str, Any]]) -> str:
    return "\n".join(f"{f['filename']} +{f.get('additions', 0)} -{f.get('deletions', 0)}" for f in files) or "(none)"


def build_fields(pr: dict[str, Any], commit_message: str, files: list[dict[str, Any]], ci_lines: list[str]) -> tuple[dict[str, str], dict[str, int]]:
    """Fields for prompts/predict_v1.txt, plus the cut record. No repo owner or name,
    no person's name, no compatibility score, nothing posted after the snapshot."""
    body, body_cut = cut_body(clean_body(pr.get("body")))
    message, commit_cut = cap_commit_message(commit_message)
    fields = {
        "title": pr.get("title") or "",
        **parse_title(pr.get("title") or ""),
        "ecosystem": ecosystem_from_branch((pr.get("head") or {}).get("ref", "")),
        "commit_message": message,
        "changed_files": file_lines(files),
        "ci_checks": "\n".join(ci_lines) or "(no checks or statuses)",
        "body": body or "(empty)",
    }
    return fields, {"body_cut_chars": body_cut, "commit_cut_chars": commit_cut}
