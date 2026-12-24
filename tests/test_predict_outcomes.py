from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from collector.jobs import outcomes, predict
from collector.jobs.snapshot import run as snapshot_run
from collector.store import Store
from tests.fakes import HUMAN, FakeGitHub, bot_commit, pr, routes_for

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def ago(hours, base=NOW):
    return (base - timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


class FakeMessages:
    def __init__(self, replies, fail_key=False, raise_on_create=None):
        self.replies = list(replies)
        self.created = 0
        self.fail_key = fail_key
        self.raise_on_create = raise_on_create

    def count_tokens(self, **kw):
        if self.fail_key:
            raise PermissionError("expired")

    def create(self, **kw):
        assert "temperature" not in kw and kw["model"] == "claude-haiku-5-5"
        self.created += 1
        if self.raise_on_create:
            raise self.raise_on_create
        text = self.replies.pop(0)
        return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking="..."), SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=6000, output_tokens=400), model="claude-haiku-5-5",
                               stop_reason="end_turn", model_dump=lambda mode=None: {"raw": text})


def client(replies=(), **kw):
    return SimpleNamespace(messages=FakeMessages(replies, **kw))


def seeded(tmp_path, n_prs=3, repo="o/r"):
    store = Store(tmp_path)
    prs = [pr(i, ago(3)) for i in range(1, n_prs + 1)]
    snapshot_run(FakeGitHub(routes_for(repo, prs)), store, [repo], NOW)
    return store


def test_selection_waits_for_the_day_to_finish_and_0830(tmp_path):
    store = seeded(tmp_path)
    c = client(["70\nr"] * 3)
    status, counts = predict.run(store, c, NOW)  # same day: nothing selected
    assert status == "ok" and c.messages.created == 0
    status, counts = predict.run(store, c, datetime(2026, 12, 24, 8, 0, tzinfo=UTC))  # before 08:30 next day
    assert c.messages.created == 0
    status, counts = predict.run(store, c, datetime(2026, 12, 24, 8, 45, tzinfo=UTC))
    assert counts["predicted"] == 2 and counts["over_cap"] == 1  # per-repo cap of 2
    rows = store.rows("predictions")
    assert all(r["valid"] and r["probability"] == 70 and r["rule_prediction"] == 1 for r in rows)
    assert all(r["cost_usd"] == pytest.approx(6000 * 0.10 / 1e6 + 400 * 0.50 / 1e6) for r in rows)


def test_never_called_twice_and_crash_after_call_is_call_lost(tmp_path):
    store = seeded(tmp_path, n_prs=1)
    later = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
    key = store.rows("snapshots")[0]["key"]
    store.append("attempts", "2026-12-23", {"key": key, "attempted_at": "x"})  # simulated crash after a call
    c = client(["70\nr"])
    predict.run(store, c, later)
    assert c.messages.created == 0 and store.rows("predictions")[0]["invalid_reason"] == "call_lost"
    predict.run(store, c, later + timedelta(days=1))
    assert c.messages.created == 0 and len(store.rows("predictions")) == 1


def test_invalid_reply_and_api_error_are_recorded_not_retried(tmp_path):
    store = seeded(tmp_path, n_prs=2)
    predict.run(store, client(["about seventy", "x"]), datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    assert {r["invalid_reason"] for r in store.rows("predictions")} == {"unparseable"}
    store2 = seeded(tmp_path / "b", n_prs=1)
    c = client(raise_on_create=TimeoutError("t"))
    predict.run(store2, c, datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    assert c.messages.created == 1 and store2.rows("predictions")[0]["invalid_reason"] == "TimeoutError"


def test_key_check_failure_makes_no_calls_and_selects_nothing(tmp_path):
    store = seeded(tmp_path)
    c = client(["70\nr"] * 3, fail_key=True)
    status, _ = predict.run(store, c, datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    assert status == "key_check_failed" and c.messages.created == 0 and store.rows("selections") == []


def test_budget_slice_records_over_budget(tmp_path, monkeypatch):
    store = seeded(tmp_path, n_prs=2)
    monkeypatch.setattr(predict, "DAILY_SLICE_USD", 0.0001)
    predict.run(store, client(["70\nr"] * 2), datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    assert len(store.rows("predictions")) == 1
    assert [r["reason"] for r in store.rows("skips") if r["reason"] == "over_budget"] == ["over_budget"]


def test_late_snapshot_after_selection_is_recorded_not_predicted(tmp_path):
    store = seeded(tmp_path, n_prs=1)
    predict.run(store, client(["70\nr"]), datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    late = pr(50, ago(20))  # created on the 22nd/23rd, first seen after an outage
    store.append("snapshots", late["created_at"][:10], {"key": "o/r#50", "repo": "o/r", "number": 50, "created_at": "2026-12-23T01:00:00Z"})
    c = client(["70\nr"])
    status, counts = predict.run(store, c, datetime(2026, 12, 24, 10, 0, tzinfo=UTC))
    assert counts["after_selection"] == 1 and c.messages.created == 0


# Outcomes, section 5
def test_outcome_refuses_to_read_before_the_horizon():
    row = {"key": "o/r#1", "repo": "o/r", "number": 1, "created_at": "2026-12-23T09:00:00Z"}
    gh = FakeGitHub({})
    with pytest.raises(outcomes.HorizonNotReached):
        outcomes.outcome_for(gh, row, datetime(2027, 1, 6, 8, 59, tzinfo=UTC))
    assert gh.calls == 0


def outcome_routes(merged_at=None, closed_at=None, commits=None, timeline=(), comments=()):
    return {"/repos/o/r/pulls/1": {"merged_at": merged_at, "closed_at": closed_at, "merged_by": HUMAN if merged_at else None},
            "/repos/o/r/pulls/1/commits": commits or [bot_commit()],
            "/repos/o/r/issues/1/timeline": list(timeline), "/repos/o/r/issues/1/comments": list(comments)}


ROW = {"key": "o/r#1", "repo": "o/r", "number": 1, "created_at": "2026-12-23T09:00:00Z"}
AFTER = datetime(2027, 1, 7, tzinfo=UTC)


@pytest.mark.parametrize("routes,state,label", [
    (outcome_routes(merged_at="2026-12-24T00:00:00Z", closed_at="2026-12-24T00:00:00Z"), "merged_unchanged", 1),
    (outcome_routes(merged_at="2026-12-24T00:00:00Z", closed_at="2026-12-24T00:00:00Z",
                    timeline=[{"event": "head_ref_force_pushed", "actor": HUMAN}]), "merged_after_edits", 0),
    (outcome_routes(merged_at="2026-12-24T00:00:00Z", closed_at="2026-12-24T00:00:00Z",
                    commits=[bot_commit(), bot_commit(message="fix", author=HUMAN)]), "merged_after_edits", 0),
    (outcome_routes(closed_at="2026-12-30T00:00:00Z"), "closed_unmerged", 0),
    (outcome_routes(merged_at="2027-01-06T10:00:00Z", closed_at="2027-01-06T10:00:00Z"), "open_at_day_14", 0),
    (outcome_routes(), "open_at_day_14", 0),
])
def test_end_states(routes, state, label):
    out = outcomes.outcome_for(FakeGitHub(routes), ROW, AFTER)
    assert out["end_state"] == state and out["label"] == label


def test_superseded_and_unavailable():
    r = outcome_routes(closed_at="2026-12-30T00:00:00Z",
                       comments=[{"user": {"login": "dependabot[bot]", "type": "Bot"}, "body": "Superseded by #42."}],
                       timeline=[{"event": "closed", "actor": {"login": "dependabot[bot]", "type": "Bot"}}])
    out = outcomes.outcome_for(FakeGitHub(r), ROW, AFTER)
    assert out["superseded_by"] == 42 and out["closed_by"] == "bot"
    assert outcomes.outcome_for(FakeGitHub({}), ROW, AFTER)["end_state"] == "outcome_unavailable"
