import json
from datetime import UTC, datetime, timedelta

from collector.jobs.snapshot import run
from collector.store import Store
from tests.fakes import HUMAN, FakeGitHub, bot_commit, pr, routes_for

REPO = "Some-Owner/Some-Repo"
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def ago(hours):
    return (NOW - timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


def test_green_pr_is_snapshotted_once_without_repo_identity_in_prompt_fields(tmp_path):
    store = Store(tmp_path)
    gh = FakeGitHub(routes_for(REPO, [pr(1, ago(2))]))
    status, counts = run(gh, store, [REPO], NOW)
    assert status == "ok" and counts["snapshotted"] == 1
    row = store.rows("snapshots")[0]
    assert row["ci_category"] == "green" and row["snapshot_trigger"] == "ci_complete"
    assert row["update_types"] == ["semver-patch"] and row["captured_at"] == "2026-12-23T12:00:00Z"
    assert "some-owner" not in json.dumps(row["fields"]).lower() and "some-repo" not in json.dumps(row["fields"]).lower()
    status, counts = run(gh, store, [REPO], NOW + timedelta(hours=1))
    assert len(store.rows("snapshots")) == 1 and counts["snapshotted"] == 0


def test_pending_ci_waits_then_snapshots_at_six_hours_keeping_first_seen(tmp_path):
    store = Store(tmp_path)
    running = [{"id": 1, "name": "test", "status": "in_progress", "conclusion": None}]
    gh = FakeGitHub(routes_for(REPO, [pr(2, ago(1))], checks={2: running}))
    status, counts = run(gh, store, [REPO], NOW)
    assert counts["waiting_for_ci"] == 1 and store.rows("snapshots") == []
    assert store.pending()[f"{REPO.lower()}#2"]["first_seen_at"] == "2026-12-23T12:00:00Z"
    run(gh, store, [REPO], NOW + timedelta(hours=5, minutes=30))
    row = store.rows("snapshots")[0]
    assert row["snapshot_trigger"] == "six_hours" and row["ci_category"] == "pending"
    assert row["first_seen_at"] == "2026-12-23T12:00:00Z" and store.pending() == {}


def test_skip_reasons_are_recorded_without_outcome_detail(tmp_path):
    store = Store(tmp_path)
    prs = [pr(3, ago(2), labels=["security"]), pr(4, ago(2), state="closed"), pr(5, ago(30)),
           pr(6, ago(2)), pr(7, ago(2)), pr(8, ago(2), user={"login": "renovate[bot]", "type": "Bot"})]
    commits = {6: [bot_commit(), bot_commit(message="fix", author=HUMAN)], 7: [bot_commit(message="Bump x, no metadata")]}
    gh = FakeGitHub(routes_for(REPO, prs, commits=commits))
    run(gh, store, [REPO], NOW)
    reasons = {r["number"]: r["reason"] for r in store.rows("skips")}
    assert reasons == {3: "security", 4: "already_resolved", 5: "over_age", 6: "edited_before_snapshot",
                       7: "not_version_update", 8: "renovate"}
    assert "merged" not in json.dumps(store.rows("skips"))


def test_over_age_inside_lookback_is_recorded(tmp_path):
    store = Store(tmp_path)
    gh = FakeGitHub(routes_for(REPO, [pr(9, ago(30))]))
    run(gh, store, [REPO], NOW)
    assert [r["reason"] for r in store.rows("skips")] == ["over_age"]


def test_human_force_push_is_an_edit(tmp_path):
    store = Store(tmp_path)
    gh = FakeGitHub(routes_for(REPO, [pr(10, ago(2))], timeline=[{"event": "head_ref_force_pushed", "actor": HUMAN}]))
    run(gh, store, [REPO], NOW)
    assert [r["reason"] for r in store.rows("skips")] == ["edited_before_snapshot"]


def test_rate_limit_ends_the_run_as_failed_and_keeps_state(tmp_path):
    store = Store(tmp_path)
    running = [{"id": 1, "name": "test", "status": "queued", "conclusion": None}]
    gh = FakeGitHub(routes_for(REPO, [pr(11, ago(1))], checks={11: running}))
    run(gh, store, [REPO], NOW)
    gh.rate_limit_after = gh.calls  # every further call is rate limited
    status, _ = run(gh, store, [REPO], NOW + timedelta(hours=1))
    assert status == "rate_limited" and f"{REPO.lower()}#11" in store.pending()


def test_unavailable_repo_is_attrition_recorded_once_not_a_failure(tmp_path):
    store = Store(tmp_path)
    status, counts = run(FakeGitHub({}), store, ["gone/repo"], NOW)
    assert status == "ok" and counts["repo_unavailable_new"] == 1
    status, counts = run(FakeGitHub({}), store, ["gone/repo"], NOW + timedelta(hours=1))
    assert status == "ok" and counts["repo_unavailable_new"] == 0 and len(store.rows("attrition")) == 1


def test_server_error_on_a_repo_fails_the_run(tmp_path):
    from collector.github import ApiError

    def boom():
        raise ApiError("HTTP 502", 502)

    status, counts = run(FakeGitHub({f"/repos/{REPO}/pulls": boom}), Store(tmp_path), [REPO], NOW)
    assert status == "api_error" and counts["repo_list_error"] == 1
