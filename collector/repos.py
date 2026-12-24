"""The frozen repo list (section 3a) and the owner exclusions (section 2, item 5)."""

from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path

SELECTED_SHA256 = "c116aaf156069bbd2a7fa6ff7591a986a6ab569e90b2b6dc417c9abe773bc235"
_ADP_TOKEN = re.compile(r"(^|[-_.])adp([-_.]|$)", re.IGNORECASE)


class RepoListMismatch(RuntimeError):
    pass


def load_selected(path: str | Path) -> list[str]:
    """The 50 repos drawn 2026-12-16. Refuses a file that is not byte-identical to the frozen one."""
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SELECTED_SHA256:
        raise RepoListMismatch(f"repo list hash {digest[:12]} does not match the frozen {SELECTED_SHA256[:12]}")
    rows = list(csv.DictReader(raw.decode("utf-8").splitlines()))
    return [r["repo"] for r in rows if r.get("result", "pass") == "pass"]


def excluded_owner(repo: str) -> bool:
    owner, _, name = repo.lower().partition("/")
    if owner in ("asaulters", "cs-ai-pm-journey"):
        return True
    for needle in ("zenbusiness", "automaticdataprocessing", "automatic-data-processing"):
        if needle in owner or needle in name:
            return True
    return bool(_ADP_TOKEN.search(owner) or _ADP_TOKEN.search(name))
