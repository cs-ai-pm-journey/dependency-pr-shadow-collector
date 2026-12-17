#!/usr/bin/env python3
"""
B14 candidate-pool discovery. READ-ONLY. Public data only. Stage 1 of 2.

What it does: for fixed time slices (the first 5 minutes of every hour, UTC, on
three pre-chosen weekdays) it asks GitHub Search for Dependabot PRs created in
that slice and keeps ONLY the repository name and a count per repository.
It never writes state, merged, closed_at, labels or any other outcome field.

Slice plan (frozen in the pre-registration):
  days  : 2026-12-08, 2026-12-09, 2026-12-10 (Tue to Thu, UTC)
  hours : 00 to 23
  slice : minute 00:00 to 05:00 of each hour (72 slices)

Known bias: a repo that opens more Dependabot PRs is more likely to appear.
A slice with total_count over 1000 is truncated by GitHub; it is flagged.

Usage:   python3 pool_discovery.py
Output:  pool-discovery/slices.jsonl   one line per slice (resumable)
         pool-discovery/pool_repos.csv repo, prs_seen_in_slices
         pool-discovery/status.txt     COMPLETE or FAILED plus reason
Runs about 40 minutes unauthenticated. Safe to stop and rerun; it resumes.
"""
import json, os, sys, time, csv, urllib.request, urllib.error
from collections import Counter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pool-discovery")
os.makedirs(OUT, exist_ok=True)
SL = os.path.join(OUT, "slices.jsonl")
DAYS = ["2026-12-08", "2026-12-09", "2026-12-10"]
SLEEP = 7  # unauthenticated Search allows 10 per minute

def fail(msg):
    open(os.path.join(OUT, "status.txt"), "w").write("FAILED: " + msg + "\n")
    print("FAILED:", msg); sys.exit(1)

def get(url, tries=5):
    for i in range(tries):
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json", "User-Agent": "adam-b14-pool-discovery"})
        try:
            with urllib.request.urlopen(req, timeout=30) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                wait = int(e.headers.get("Retry-After") or 60)
                print("rate limited, waiting", wait, "s"); time.sleep(wait + 2)
                continue
            if e.code >= 500:
                print('server error', e.code, 'retrying'); time.sleep(10 * (i + 1)); continue
            if e.code == 422:
                return {"_422": True}
            fail("HTTP %s on %s" % (e.code, url))
        except Exception as e:
            time.sleep(5)
    fail("gave up after retries: " + url)

done = set()
if os.path.exists(SL):
    for l in open(SL):
        done.add(json.loads(l)["slice"])

for day in DAYS:
    for h in range(24):
        a = "%sT%02d:00:00Z" % (day, h); b = "%sT%02d:05:00Z" % (day, h)
        if a in done:
            continue
        repos = Counter(); total = None; got = 0
        for page in range(1, 11):
            q = "is:pr+author:app/dependabot+created:%s..%s" % (a, b)
            d = get("https://api.github.com/search/issues?q=%s&per_page=100&page=%d" % (q, page))
            time.sleep(SLEEP)
            if d.get("_422"):
                break
            total = d["total_count"]
            if d.get("incomplete_results"):
                fail("incomplete_results for slice " + a)
            for it in d["items"]:
                repos[it["repository_url"].split("/repos/")[1]] += 1   # name only
                got += 1
            if not d["items"] or got >= min(total, 1000):
                break
        rec = {"slice": a, "total_count": total, "retrieved": got,
               "truncated": bool(total and total > got), "repos": dict(repos)}
        open(SL, "a").write(json.dumps(rec) + "\n")
        print(a, "total", total, "retrieved", got, "truncated", rec["truncated"])

agg = Counter(); trunc = 0; nslices = 0
for l in open(SL):
    r = json.loads(l); nslices += 1; trunc += r["truncated"]
    agg.update(r["repos"])
with open(os.path.join(OUT, "pool_repos.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["repo", "prs_seen_in_slices"])
    for k, v in sorted(agg.items()):
        w.writerow([k, v])
open(os.path.join(OUT, "status.txt"), "w").write(
    "COMPLETE: %d slices, %d truncated, %d distinct repos\n" % (nslices, trunc, len(agg)))
print("COMPLETE:", nslices, "slices,", trunc, "truncated,", len(agg), "distinct repos")
