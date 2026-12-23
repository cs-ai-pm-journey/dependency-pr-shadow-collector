"""Daily selection (section 4; Amendment 3, item 4; Amendment 4, item 5)."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable

PER_REPO_CAP = 2
GLOBAL_CAP = 20


def pr_hash(repo: str, number: int) -> str:
    return hashlib.sha256(f"{repo}#{number}".lower().encode()).hexdigest()


def select_day(prs: Iterable[tuple[str, int]], per_repo: int = PER_REPO_CAP, global_cap: int = GLOBAL_CAP) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    """prs: (repo, number) for one UTC day's snapshotted PRs. Returns (selected, over_cap),
    both in hash order: first `per_repo` per repo by hash, then the first `global_cap` overall."""
    ordered = sorted(set(prs), key=lambda p: pr_hash(*p))
    taken: dict[str, int] = defaultdict(int)
    per_repo_pass: list[tuple[str, int]] = []
    over: list[tuple[str, int]] = []
    for repo, num in ordered:
        if taken[repo.lower()] < per_repo:
            taken[repo.lower()] += 1
            per_repo_pass.append((repo, num))
        else:
            over.append((repo, num))
    selected = per_repo_pass[:global_cap]
    over.extend(per_repo_pass[global_cap:])
    return selected, sorted(over, key=lambda p: pr_hash(*p))
