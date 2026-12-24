"""Hourly snapshot job (section 4; Amendment 3, items 2, 5 and 6; Amendment 4, item 5).

Snapshots every eligible Dependabot version-update PR on the frozen repo list and
stores it. It never calls the model; the daily job does that on stored snapshots.
Logs print counts only, never a repo or PR name.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from collector.ci import ci_state
from collector.github import ApiError, GitHub, RateLimited
from collector.identities import commit_has_human, human_force_push, is_bot_user
from collector.repos import excluded_owner, load_selected
from collector.rule import parse_metadata
from collector.snapshot import build_fields
from collector.store import Store, pr_key

MAX_AGE = timedelta(hours=24)
CI_WAIT = timedelta(hours=6)
LOOKBACK = timedelta(hours=48)


def ts(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def day_of(created_at: str) -> str:
    return created_at[:10]


def skip(store: Store, counts: Counter, repo: str, pr: dict[str, Any], reason: str, now: datetime, **extra: Any) -> None:
    row = {"key": pr_key(repo, pr["number"]), "repo": repo, "number": pr["number"],
           "created_at": pr["created_at"], "reason": reason, "recorded_at": ts(now), **extra}
    if store.append("skips", day_of(pr["created_at"]), row):
        counts[f"skip_{reason}"] += 1


def bot_commit_message(commits: list[dict[str, Any]]) -> str:
    for c in reversed(commits):
        if is_bot_user(c.get("author")) or (c.get("commit") or {}).get("author", {}).get("name") == "dependabot[bot]":
            return (c.get("commit") or {}).get("message") or ""
    return ""


def process_pr(gh: GitHub, store: Store, repo: str, pr: dict[str, Any], pending: dict[str, Any], now: datetime, counts: Counter) -> None:
    key = pr_key(repo, pr["number"])
    created = parse_ts(pr["created_at"])
    first_seen = parse_ts(pending[key]["first_seen_at"]) if key in pending else now

    if first_seen - created >= MAX_AGE or now - created >= MAX_AGE:
        pending.pop(key, None)
        return skip(store, counts, repo, pr, "over_age", now)
    if pr.get("state") != "open":
        pending.pop(key, None)
        return skip(store, counts, repo, pr, "already_resolved", now)  # no merge or close detail is stored
    labels = sorted({(lb.get("name") or "").lower() for lb in pr.get("labels") or []})
    if "security" in labels:
        pending.pop(key, None)
        return skip(store, counts, repo, pr, "security", now)
    if excluded_owner(repo):
        pending.pop(key, None)
        return skip(store, counts, repo, pr, "excluded_owner", now)

    n = pr["number"]
    commits = gh.get_pages(f"/repos/{repo}/pulls/{n}/commits")
    edits = [commit_has_human(c) for c in commits]
    timeline = gh.get_pages(f"/repos/{repo}/issues/{n}/timeline")
    if any(e for e, _ in edits) or human_force_push(timeline):
        pending.pop(key, None)
        return skip(store, counts, repo, pr, "edited_before_snapshot", now)
    message = bot_commit_message(commits)
    meta = parse_metadata(message)
    if not meta.has_block:
        pending.pop(key, None)
        return skip(store, counts, repo, pr, "not_version_update", now)

    sha = pr["head"]["sha"]
    checks = gh.get_pages(f"/repos/{repo}/commits/{sha}/check-runs", key="check_runs")
    statuses = gh.get(f"/repos/{repo}/commits/{sha}/status", {"per_page": 100}).get("statuses", [])
    ci = ci_state(checks, statuses)
    if not ci.complete and now - created < CI_WAIT:
        pending[key] = {"repo": repo, "number": n, "created_at": pr["created_at"], "first_seen_at": ts(first_seen)}
        counts["waiting_for_ci"] += 1
        return

    files = gh.get_pages(f"/repos/{repo}/pulls/{n}/files", max_pages=3)
    fields, cuts = build_fields(pr, message, files, ci.lines)
    row = {
        "key": key, "repo": repo, "number": n, "created_at": pr["created_at"],
        "first_seen_at": ts(first_seen), "captured_at": ts(now), "ci_completed_at": ci.completed_at,
        "snapshot_trigger": "ci_complete" if ci.complete else "six_hours",
        "head_sha": sha, "ci_category": ci.category, "ci_pending_count": ci.n_pending,
        "ci_unknown_conclusions": ci.unknown_conclusions,
        "update_types": meta.update_types, "dependency_names": meta.dependency_names,
        "labels_at_snapshot": labels, "auto_merge_enabled_at_snapshot": pr.get("auto_merge") is not None,
        "null_author_commits": sum(1 for _, null in edits if null),
        "fields": fields, **cuts,
    }
    pending.pop(key, None)
    if store.append("snapshots", day_of(pr["created_at"]), row):
        counts["snapshotted"] += 1


def run(gh: GitHub, store: Store, repos: list[str], now: datetime | None = None) -> tuple[str, Counter]:
    now = now or datetime.now(UTC)
    known = store.keys("snapshots") | store.keys("skips")
    pending = store.pending()
    counts: Counter = Counter()
    status = "ok"
    try:
        for repo in repos:
            try:
                prs = gh.get(f"/repos/{repo}/pulls", {"state": "all", "sort": "created", "direction": "desc", "per_page": 50})
            except ApiError as exc:
                if exc.status in (404, 410, 451):  # private, deleted or blocked: attrition, recorded once, not a failure
                    if store.append("attrition", ts(now)[:10], {"key": repo.lower(), "repo": repo, "http_status": exc.status,
                                                                "first_recorded_at": ts(now)}):
                        counts["repo_unavailable_new"] += 1
                    counts["repo_unavailable"] += 1
                    continue
                counts["repo_list_error"] += 1
                status = "api_error"
                continue
            for pr in prs:
                if now - parse_ts(pr["created_at"]) > LOOKBACK:
                    break
                key = pr_key(repo, pr["number"])
                if key in known:
                    continue
                login = (pr.get("user") or {}).get("login")
                if login == "renovate[bot]":
                    skip(store, counts, repo, pr, "renovate", now)
                    continue
                if login != "dependabot[bot]" or not is_bot_user(pr.get("user")):
                    continue
                try:
                    process_pr(gh, store, repo, pr, pending, now, counts)
                except ApiError:
                    counts["pr_api_error"] += 1
                    status = "api_error"
                    pending.setdefault(key, {"repo": repo, "number": pr["number"], "created_at": pr["created_at"], "first_seen_at": ts(now)})
    except RateLimited:
        status = "rate_limited"
    finally:
        store.save_pending(pending)
    counts["pending_after_run"] = len(pending)
    return status, counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    args = ap.parse_args(argv)
    started = datetime.now(UTC)
    store = Store(args.data)
    repos = load_selected(os.path.join(args.data, "repos", "selected_repos.csv"))
    gh = GitHub(os.environ.get("GITHUB_TOKEN"))
    status, counts = run(gh, store, repos, started)
    store.log_run({"job": "snapshot", "started_at": ts(started), "finished_at": ts(datetime.now(UTC)),
                   "status": status, "api_calls": gh.calls, "counts": dict(counts)})
    print(f"snapshot job: {status}; api calls {gh.calls}; " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
