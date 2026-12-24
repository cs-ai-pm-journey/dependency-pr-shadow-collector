"""Daily prediction job (section 6; Amendment 4, items 1, 3 and 5).

Selects each finished UTC day's stored snapshots by hash with the caps and the
budget slice, then runs the rule and calls the agent once per selected PR on the
stored snapshot. One call per PR, never re-run: an attempt row is written before
each call, so a crash after a call can never lead to a second call.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from collector.jobs.snapshot import ts
from collector.prompt import PROMPT_SHA256, PROMPT_VERSION, load_template, parse_response, render
from collector.rule import Metadata, rule_predict
from collector.select import select_day
from collector.store import Store, pr_key

MODEL = "claude-haiku-5-5"
MAX_TOKENS = 8000
MAX_RETRIES = 2  # SDK retries on transient errors before any response; a returned response is never re-asked
PRICE_PER_MTOK = {"input": 0.10, "output": 0.50}  # listed price, recorded on every row
MONTH_LINE_USD = 6.00
STOP_FRACTION = 0.90
DAILY_SLICE_USD = MONTH_LINE_USD / 30
SELECTION_HOUR_UTC = (8, 30)


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * PRICE_PER_MTOK["input"] + output_tokens * PRICE_PER_MTOK["output"]) / 1_000_000


def days_ready(store: Store, now: datetime) -> list[str]:
    """Finished UTC days with snapshots whose selection has not run, once today's 08:30 UTC has passed."""
    cutoff_day = (now - timedelta(days=1)).date().isoformat()
    if (now.hour, now.minute) < SELECTION_HOUR_UTC:
        cutoff_day = (now - timedelta(days=2)).date().isoformat()
    done = store.keys("selections")
    days = sorted({r["created_at"][:10] for r in store.rows("snapshots")})
    return [d for d in days if d <= cutoff_day and d not in done]


def month_spend(store: Store, month: str) -> float:
    return sum(r.get("cost_usd") or 0.0 for r in store.rows("predictions") if (r.get("called_at") or "").startswith(month))


def call_agent(client: Any, prompt: str) -> dict[str, Any]:
    request = {"model": MODEL, "max_tokens": MAX_TOKENS, "max_retries": MAX_RETRIES,
               "temperature": "not set (rejected by this model)", "effort": "default"}
    try:
        resp = client.messages.create(model=MODEL, max_tokens=MAX_TOKENS, messages=[{"role": "user", "content": prompt}])
    except Exception as exc:  # noqa: BLE001 - recorded as invalid, never retried here
        return {"request": request, "error_type": type(exc).__name__, "raw_response": None, "text": None,
                "input_tokens": None, "output_tokens": None, "cost_usd": 0.0}
    text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    usage = resp.usage
    return {"request": request, "error_type": None, "raw_response": resp.model_dump(mode="json"), "text": text,
            "model_returned": getattr(resp, "model", None), "stop_reason": getattr(resp, "stop_reason", None),
            "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
            "cost_usd": cost_usd(usage.input_tokens, usage.output_tokens)}


def key_check(client: Any) -> None:
    client.messages.count_tokens(model=MODEL, messages=[{"role": "user", "content": "health check"}])


def predict_day(store: Store, client: Any, template: str, day: str, now: datetime, counts: Counter) -> None:
    snaps = {r["key"]: r for r in store.rows("snapshots", day)}
    selected, over = select_day([(r["repo"], r["number"]) for r in snaps.values()])
    for repo, n in over:
        store.append("skips", day, {"key": pr_key(repo, n), "repo": repo, "number": n, "reason": "over_cap",
                                    "created_at": snaps[pr_key(repo, n)]["created_at"], "recorded_at": ts(now)})
        counts["over_cap"] += 1
    month = now.strftime("%Y-%m")
    spent_month = month_spend(store, month)
    spent_day = 0.0
    attempted = store.keys("attempts")
    for rank, (repo, n) in enumerate(selected, start=1):
        key = pr_key(repo, n)
        snap = snaps[key]
        if key in store.keys("predictions"):
            continue
        base = {"key": key, "repo": repo, "number": n, "created_at": snap["created_at"], "day": day, "selection_rank": rank}
        if key in attempted:  # a call may have happened before a crash: never call again
            store.append("predictions", day, {**base, "valid": False, "probability": None, "invalid_reason": "call_lost",
                                              "called_at": None, "cost_usd": 0.0})
            counts["call_lost"] += 1
            continue
        if spent_month >= MONTH_LINE_USD * STOP_FRACTION or spent_day >= DAILY_SLICE_USD:
            store.append("skips", day, {**base, "reason": "over_budget", "recorded_at": ts(now)})
            counts["over_budget"] += 1
            continue
        meta = Metadata(has_block=True, dependency_names=snap["dependency_names"], update_types=snap["update_types"])
        rule = rule_predict(meta, snap["ci_category"])
        prompt = render(template, snap["fields"])
        store.append("attempts", day, {"key": key, "attempted_at": ts(datetime.now(UTC))})
        result = call_agent(client, prompt)
        probability, reason = parse_response(result["text"])
        row = {**base, "called_at": ts(datetime.now(UTC)), "model": MODEL, "prompt_version": PROMPT_VERSION,
               "prompt_sha256": PROMPT_SHA256, "prompt": prompt, **result,
               "probability": probability, "reason": reason, "valid": probability is not None,
               "invalid_reason": None if probability is not None else (result["error_type"] or "unparseable"),
               "rule_prediction": rule, "rule_group": "no_label" if rule is None else None,
               "ci_category": snap["ci_category"], "largest_bump": meta.largest_bump,
               "price_per_mtok": PRICE_PER_MTOK}
        store.append("predictions", day, row)
        spent_month += result["cost_usd"] or 0.0
        spent_day += result["cost_usd"] or 0.0
        counts["predicted"] += 1
        counts["invalid"] += 0 if row["valid"] else 1
    store.append("selections", day, {"key": day, "selected": len(selected), "over_cap": len(over), "run_at": ts(now)})


def record_after_selection(store: Store, now: datetime, counts: Counter) -> None:
    """A snapshot for a day whose selection already ran (possible only after an
    outage) is never predicted; it is recorded as `after_selection` (Amendment 5)."""
    done_days = store.keys("selections")
    handled = store.keys("predictions") | store.keys("skips")
    for snap in store.rows("snapshots"):
        if snap["created_at"][:10] in done_days and snap["key"] not in handled:
            store.append("skips", snap["created_at"][:10], {"key": snap["key"], "repo": snap["repo"], "number": snap["number"],
                                                             "created_at": snap["created_at"], "reason": "after_selection",
                                                             "recorded_at": ts(now)})
            counts["after_selection"] += 1


def run(store: Store, client: Any, now: datetime | None = None) -> tuple[str, Counter]:
    now = now or datetime.now(UTC)
    counts: Counter = Counter()
    try:
        key_check(client)
    except Exception as exc:  # noqa: BLE001
        counts[f"key_check_failed_{type(exc).__name__}"] += 1
        return "key_check_failed", counts
    template = load_template()
    record_after_selection(store, now, counts)
    for day in days_ready(store, now):
        predict_day(store, client, template, day, now, counts)
        counts["days_selected"] += 1
    return "ok", counts


def main(argv: list[str] | None = None) -> int:
    import anthropic

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    args = ap.parse_args(argv)
    started = datetime.now(UTC)
    store = Store(args.data)
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=MAX_RETRIES,
                                 timeout=anthropic.Timeout(120.0, connect=10.0))
    status, counts = run(store, client, started)
    store.log_run({"job": "predict", "started_at": ts(started), "finished_at": ts(datetime.now(UTC)),
                   "status": status, "counts": dict(counts)})
    print(f"predict job: {status}; " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
