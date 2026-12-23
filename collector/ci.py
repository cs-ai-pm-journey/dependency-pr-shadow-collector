"""CI state at snapshot, as the rule reads it (Amendment 3, items 1 to 3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

PASS_CONCLUSIONS = frozenset({"success", "skipped", "neutral"})
FAIL_CONCLUSIONS = frozenset({"failure", "timed_out", "cancelled", "action_required", "stale", "startup_failure"})


@dataclass(frozen=True)
class CIState:
    category: str  # "green", "failed", "pending" or "no_ci"
    complete: bool  # every check run and status has reached a final state
    completed_at: str | None  # latest completion time, only when complete
    lines: list[str] = field(default_factory=list)  # "name: result" for the prompt
    n_pending: int = 0
    unknown_conclusions: list[str] = field(default_factory=list)

    @property
    def green(self) -> bool:
        return self.category == "green"


def latest_per_name(check_runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A check name that ran more than once: only its latest run counts (Amendment 3, item 3).
    Check run ids increase over time, so the highest id is the latest run."""
    latest: dict[str, dict[str, Any]] = {}
    for run in check_runs:
        name = run.get("name") or ""
        if name not in latest or int(run.get("id", 0)) > int(latest[name].get("id", 0)):
            latest[name] = run
    return [latest[k] for k in sorted(latest)]


def ci_state(check_runs: list[dict[str, Any]], statuses: list[dict[str, Any]]) -> CIState:
    """check_runs: from GET /commits/{sha}/check-runs. statuses: the `statuses` list from
    GET /commits/{sha}/status (already one per context, the latest)."""
    runs = latest_per_name(check_runs)
    if not runs and not statuses:
        return CIState(category="no_ci", complete=True, completed_at=None)

    lines: list[str] = []
    pending = 0
    failed = False
    unknown: list[str] = []
    times: list[str] = []

    for run in runs:
        name = run.get("name") or "(unnamed check)"
        if run.get("status") != "completed":
            pending += 1
            lines.append(f"{name}: {run.get('status') or 'unknown'}")
            continue
        conclusion = (run.get("conclusion") or "").lower()
        lines.append(f"{name}: {conclusion or 'none'}")
        if run.get("completed_at"):
            times.append(run["completed_at"])
        if conclusion in FAIL_CONCLUSIONS:
            failed = True
        elif conclusion not in PASS_CONCLUSIONS:
            unknown.append(conclusion or "none")  # fail safe: an unrecognized result is not green

    for st in sorted(statuses, key=lambda s: s.get("context") or ""):
        context = st.get("context") or "(unnamed status)"
        state = (st.get("state") or "").lower()
        lines.append(f"{context}: {state or 'unknown'}")
        if state == "pending":
            pending += 1
            continue
        if st.get("updated_at"):
            times.append(st["updated_at"])
        if state in ("failure", "error"):
            failed = True
        elif state != "success":
            unknown.append(state or "unknown")

    complete = pending == 0
    if failed or unknown:
        category = "failed"
    elif not complete:
        category = "pending"
    else:
        category = "green"
    return CIState(
        category=category,
        complete=complete,
        completed_at=max(times) if complete and times else None,
        lines=lines,
        n_pending=pending,
        unknown_conclusions=unknown,
    )
