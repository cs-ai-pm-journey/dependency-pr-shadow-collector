"""Daily outcomes job (section 5). Reads a PR's outcome only after its full
14-day horizon from `created_at` has passed, and only for predicted PRs.
The guard is enforced in `outcome_for`, so no caller can read early."""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from collector.github import ApiError, GitHub, RateLimited
from collector.identities import commit_has_human, human_force_push, is_bot_user
from collector.jobs.snapshot import parse_ts, ts
from collector.store import Store

HORIZON = timedelta(days=14)
_SUPERSEDED = re.compile(r"Superseded by #(\d+)")


class HorizonNotReached(RuntimeError):
    pass


def outcome_for(gh: GitHub, row: dict[str, Any], now: datetime) -> dict[str, Any]:
    created = parse_ts(row["created_at"])
    deadline = created + HORIZON
    if now < deadline:
        raise HorizonNotReached(f"{row['key']}: horizon ends {ts(deadline)}")
    repo, n = row["repo"], row["number"]
    base = {"key": row["key"], "repo": repo, "number": n, "created_at": row["created_at"],
            "horizon_end": ts(deadline), "read_at": ts(now)}
    try:
        pr = gh.get(f"/repos/{repo}/pulls/{n}")
    except ApiError:
        return {**base, "end_state": "outcome_unavailable", "label": None}
    commits = gh.get_pages(f"/repos/{repo}/pulls/{n}/commits")
    timeline = gh.get_pages(f"/repos/{repo}/issues/{n}/timeline")
    comments = gh.get_pages(f"/repos/{repo}/issues/{n}/comments")

    edits = [commit_has_human(c) for c in commits]
    human_push = human_force_push(timeline)
    edited = any(e for e, _ in edits) or human_push
    merged_at = pr.get("merged_at")
    closed_at = pr.get("closed_at")
    if merged_at and parse_ts(merged_at) <= deadline:
        end_state = "merged_after_edits" if edited else "merged_unchanged"
    elif closed_at and not merged_at and parse_ts(closed_at) <= deadline:
        end_state = "closed_unmerged"
    else:
        end_state = "open_at_day_14"

    closed_events = [e for e in timeline if e.get("event") == "closed"]
    superseded = next((m.group(1) for c in comments if is_bot_user(c.get("user"))
                       for m in [_SUPERSEDED.search(c.get("body") or "")] if m), None)
    return {
        **base, "end_state": end_state, "label": 1 if end_state == "merged_unchanged" else 0,
        "edited": edited, "human_force_push": human_push,
        "null_author_commits": sum(1 for _, null in edits if null),
        "merged_by_bot": is_bot_user(pr.get("merged_by")) if merged_at else None,
        "closed_by": None if not closed_events else ("bot" if is_bot_user(closed_events[-1].get("actor")) else "human"),
        "superseded_by": int(superseded) if superseded else None,
    }


def run(gh: GitHub, store: Store, now: datetime | None = None) -> tuple[str, Counter]:
    now = now or datetime.now(UTC)
    counts: Counter = Counter()
    done = store.keys("outcomes")
    status = "ok"
    for row in store.rows("predictions"):
        if row["key"] in done or now < parse_ts(row["created_at"]) + HORIZON:
            continue
        try:
            out = outcome_for(gh, row, now)
        except RateLimited:
            status = "rate_limited"
            break
        except ApiError:
            counts["api_error"] += 1
            status = "api_error"
            continue
        store.append("outcomes", row["created_at"][:10], out)
        counts[out["end_state"]] += 1
    return status, counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    args = ap.parse_args(argv)
    started = datetime.now(UTC)
    store = Store(args.data)
    gh = GitHub(os.environ.get("GITHUB_TOKEN"))
    status, counts = run(gh, store, started)
    store.log_run({"job": "outcomes", "started_at": ts(started), "finished_at": ts(datetime.now(UTC)),
                   "status": status, "api_calls": gh.calls, "counts": dict(counts)})
    print(f"outcomes job: {status}; api calls {gh.calls}; " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
