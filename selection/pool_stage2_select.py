#!/usr/bin/env python3
"""
B14 repo selection, stage 2 of 2. READ-ONLY. Public data only.

Input : pool-discovery/pool_repos.csv   (from pool_discovery.py)
Rule  : drop excluded owners/names, rank every remaining repo by SHA-256 of the
        lowercase "owner/repo", then walk the ranking from the top and test each
        repo until 50 pass. Tests, in this order, stop at the first failure:
          1. exists, public, not a fork, not archived
          2. at least 3 Dependabot PRs created in the 90-day window
          3. at least 3 merged PRs in the window authored by someone other than
             Dependabot, Renovate or github-actions (stand-in for "human merges")
          4. not an auto-merge repo: of up to 10 merged Dependabot PRs created in
             the window, 50 percent or more merged within 120 s of opening, or (only
             if GITHUB_TOKEN is set) 50 percent or more of up to 5 of them have a
             bot as merged_by.
Window: 2026-09-09 to 2026-12-08 (fixed, so the run is reproducible).
What is stored per repo: pass/fail, reason, counts and an estimated daily volume.
No per-PR outcome is stored. Only repo-level screen results are kept.

Usage:  python3 -u pool_stage2_select.py [TARGET]      (TARGET defaults to 50)
Optional: export GITHUB_TOKEN=...  (a fine-grained token with NO permissions,
          public data only; raises limits and enables the merged_by check)
Output: pool-discovery/evaluated_repos.csv, pool-discovery/selected_repos.csv,
        pool-discovery/stage2_status.txt
"""
import csv, hashlib, json, os, sys, time, urllib.request, urllib.error, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "pool-discovery")
TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 50
TOKEN = os.environ.get("GITHUB_TOKEN")
SLEEP = 2.5 if TOKEN else 7
W_START, W_END = "2026-09-09", "2026-12-08"
SLICE_DAYS, SLICE_FRACTION = 3, 5 / 60   # 3 days, first 5 minutes of each hour
BLOCK_OWNERS = {"asaulters", "cs-ai-pm-journey"}
BOTS = ["-author:app/dependabot", "-author:app/renovate", "-author:app/github-actions"]

def fail(msg):
    open(os.path.join(OUT, "stage2_status.txt"), "w").write("FAILED: " + msg + "\n")
    print("FAILED:", msg); sys.exit(1)

def get(url, tries=5):
    for i in range(tries):
        h = {"Accept": "application/vnd.github+json", "User-Agent": "adam-b14-stage2"}
        if TOKEN: h["Authorization"] = "Bearer " + TOKEN
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            if e.code == 404: return {"_404": True}
            if e.code in (403, 429):
                wait = int(e.headers.get("Retry-After") or 60)
                print("rate limited, waiting", wait); time.sleep(wait + 2); continue
            if e.code >= 500:
                print('server error', e.code, 'retrying'); time.sleep(10 * (i + 1)); continue
            if e.code == 422: return {"_422": True}
            fail("HTTP %s on %s" % (e.code, url))
        except Exception:
            time.sleep(5)
    fail("gave up: " + url)

def search(q, per_page=1):
    d = get("https://api.github.com/search/issues?q=%s&per_page=%d" % (urllib.parse.quote(q, safe=":+/-=.,>"), per_page))
    time.sleep(SLEEP)
    if d.get("_422") or d.get("_404"):
        return None
    if d.get("incomplete_results"):
        fail("incomplete_results for query " + q)
    return d

def secs(a, b):
    from datetime import datetime
    f = "%Y-%m-%dT%H:%M:%SZ"
    return (datetime.strptime(b, f) - datetime.strptime(a, f)).total_seconds()

def test(repo, seen):
    r = get("https://api.github.com/repos/" + repo); time.sleep(SLEEP if not TOKEN else 0)
    if r.get("_404"): return "fail", "not_found", {}
    if r.get("private"): return "fail", "private", {}
    if r.get("fork"): return "fail", "fork", {}
    if r.get("archived"): return "fail", "archived", {}
    win = "created:%s..%s" % (W_START, W_END)
    d = search("repo:%s is:pr author:app/dependabot %s" % (repo, win))
    if d is None: return "fail", "search_error", {}
    ndep = d["total_count"]
    if ndep < 3: return "fail", "under_3_dependabot_prs", {"dep90": ndep}
    mw = "merged:%s..%s" % (W_START, W_END)
    d = search("repo:%s is:pr is:merged %s %s" % (repo, " ".join(BOTS), mw))
    if d is None: return "fail", "search_error", {"dep90": ndep}
    nh = d["total_count"]
    if nh < 3: return "fail", "under_3_human_merges", {"dep90": ndep, "hum90": nh}
    d = search("repo:%s is:pr is:merged author:app/dependabot %s" % (repo, win), per_page=10)
    if d is None: return "fail", "search_error", {"dep90": ndep, "hum90": nh}
    items = d["items"]; fast = 0; botm = 0; checked = 0
    for it in items:
        pr = it.get("pull_request", {})
        if pr.get("merged_at") and secs(it["created_at"], pr["merged_at"]) <= 120:
            fast += 1
    n = len(items)
    if TOKEN:
        for it in items[:5]:
            p = get(it["pull_request"]["url"])
            checked += 1
            mb = (p.get("merged_by") or {})
            if mb.get("type") == "Bot" or str(mb.get("login", "")).endswith("[bot]"):
                botm += 1
    info = {"dep90": ndep, "hum90": nh, "merged_dep_sampled": n, "fast_merges": fast,
            "bot_merged_by": botm, "merged_by_checked": checked}
    if n and fast / n >= 0.5: return "fail", "auto_merge_by_speed", info
    if checked and botm / checked >= 0.5: return "fail", "auto_merge_by_merged_by", info
    return "pass", "ok", info

if not os.path.exists(os.path.join(OUT, "status.txt")) or "COMPLETE" not in open(os.path.join(OUT, "status.txt")).read():
    fail("pool_discovery.py has not finished (no COMPLETE status)")

pool = {}
for row in csv.DictReader(open(os.path.join(OUT, "pool_repos.csv"))):
    pool[row["repo"]] = int(row["prs_seen_in_slices"])

import re
NAME_BLOCK = re.compile(r"zenbusiness|automatic-?data-?processing", re.I)
ADP_TOKEN = re.compile(r"(^|[-_.])adp($|[-_.])", re.I)
def blocked(r):
    owner, name = r.split("/", 1)
    return (owner.lower() in BLOCK_OWNERS or bool(NAME_BLOCK.search(r))
            or bool(ADP_TOKEN.search(owner)) or bool(ADP_TOKEN.search(name)))
excluded = [r for r in pool if blocked(r)]
cand = [r for r in pool if r not in excluded]
cand.sort(key=lambda r: hashlib.sha256(r.lower().encode()).hexdigest())
print("pool", len(pool), "excluded by name", len(excluded), "candidates", len(cand))

ev_path = os.path.join(OUT, "evaluated_repos.csv")
done = {}
if os.path.exists(ev_path):
    for row in csv.DictReader(open(ev_path)):
        done[row["repo"]] = row
fields = ["rank", "repo", "sha256", "result", "reason", "prs_seen_in_slices", "est_dep_prs_per_day",
          "dep90", "hum90", "merged_dep_sampled", "fast_merges", "bot_merged_by", "merged_by_checked"]
newfile = not os.path.exists(ev_path)
fh = open(ev_path, "a", newline=""); w = csv.DictWriter(fh, fieldnames=fields)
if newfile: w.writeheader()
passed = sum(1 for r in done.values() if r["result"] == "pass")
for rank, repo in enumerate(cand, 1):
    if passed >= TARGET: break
    if repo in done: continue
    res, reason, info = test(repo, pool[repo])
    row = {"rank": rank, "repo": repo, "sha256": hashlib.sha256(repo.lower().encode()).hexdigest(),
           "result": res, "reason": reason, "prs_seen_in_slices": pool[repo],
           "est_dep_prs_per_day": round(pool[repo] / SLICE_FRACTION / SLICE_DAYS, 2)}
    row.update(info); w.writerow(row); fh.flush(); done[repo] = row
    passed += res == "pass"
    print(rank, repo, res, reason, "| passed so far", passed)
fh.close()

rows = sorted(done.values(), key=lambda r: int(r["rank"]))
sel = [r for r in rows if r["result"] == "pass"][:TARGET]
with open(os.path.join(OUT, "selected_repos.csv"), "w", newline="") as f:
    ww = csv.DictWriter(f, fieldnames=fields); ww.writeheader(); ww.writerows(sel)
from collections import Counter
open(os.path.join(OUT, "stage2_status.txt"), "w").write(
    "COMPLETE: %d selected of target %d, %d evaluated, reasons %s, merged_by checked: %s\n" % (
        len(sel), TARGET, len(rows), dict(Counter(r["reason"] for r in rows)), bool(TOKEN)))
print(open(os.path.join(OUT, "stage2_status.txt")).read())
