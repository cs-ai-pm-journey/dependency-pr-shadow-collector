"""Who counts as a bot (section 5; decided 2026-12-09)."""

from __future__ import annotations

from typing import Any

NEUTRAL_LOGINS = frozenset({"web-flow"})
KNOWN_BOT_RAW = frozenset({
    ("dependabot[bot]", "support@github.com"),
    ("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com"),
    ("github-merge-queue[bot]", "118344674+github-merge-queue@users.noreply.github.com"),
})


def is_bot_user(user: dict[str, Any] | None) -> bool:
    return bool(user) and (user.get("type") == "Bot" or str(user.get("login", "")).endswith("[bot]"))


def commit_has_human(commit: dict[str, Any]) -> tuple[bool, bool]:
    """(edited, null_author) for one commit from GET /pulls/{n}/commits.
    A non-bot author or committer is an edit; web-flow is neutral. When the
    account is null, the raw name and email are checked against known bots;
    anything else counts as an edit and is tallied."""
    edited = False
    null_seen = False
    for role in ("author", "committer"):
        account = commit.get(role)
        raw = (commit.get("commit") or {}).get(role) or {}
        if account:
            if account.get("login") in NEUTRAL_LOGINS or is_bot_user(account):
                continue
            edited = True
        else:
            null_seen = True
            if (raw.get("name"), raw.get("email")) in KNOWN_BOT_RAW or raw.get("name") == "GitHub":
                continue
            edited = True
    return edited, null_seen


def human_force_push(timeline: list[dict[str, Any]]) -> bool:
    return any(e.get("event") == "head_ref_force_pushed" and not is_bot_user(e.get("actor")) for e in timeline)
