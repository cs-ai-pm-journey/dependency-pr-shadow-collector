# Shadow collector pre-registration

Purpose: fix, before any outcome exists, what the collector measures, which pull requests count, how the agent and the rule are compared, and what each possible result would mean. Status: frozen at the time of the commit that adds this file. Everything written after outcomes are seen is labeled POST-HOC. Changes before the first readout are numbered, dated amendments at the bottom, never edits.

## 1. The question
Given a dependency-update pull request from Dependabot, saved at a fixed snapshot, will it be merged unchanged within 14 days of being opened? The agent gives a probability. A fixed rule gives yes or no. Two reference forecasters give the base rate.

## 2. Population
1. Public GitHub repositories chosen by the repo rule in section 3.
2. Pull requests authored by `dependabot[bot]` (type Bot) that are Dependabot version-update PRs.
3. Excluded, with a published count for each: security-update PRs (DECIDED 2026-12-16: exclude PRs labeled `security`, and repos where most Dependabot PRs carry that label; unlabeled security updates cannot be detected and that is stated as a limitation); Renovate PRs (decided 2026-12-09); PRs from repos that auto-merge (detected by `merged_by` being a bot, or by merges within seconds of opening, not only by the `auto_merge` field); PRs already merged or closed at snapshot time.
4. Holiday cohort: PRs opened Dec 15 to Jan 2 are reported separately and never pooled into the headline number.
5. Repos owned by my employer or me, and Surface Zero's own repo, are excluded. DECIDED 2026-12-16: exclude both, no own-repo cohort. Excluded: owners `asaulters` and `cs-ai-pm-journey`, and any owner login or repo name containing "zenbusiness", "automaticdataprocessing" or "automatic-data-processing", or containing the token "adp" set off by a hyphen, underscore or dot (case-insensitive). ADP (Automatic Data Processing) is included because it acquired my employer. A bare "adp" substring is not used because it matches unrelated names. If the exact employer or ADP organization logins are found, they are added by amendment. DECIDED 2026-12-16, extended 2026-12-17.

## 3. Repo selection rule (about 50 repos)
Frozen with the date the list was drawn (2026-12-16):
1. Candidates: public, not a fork, not archived, at least 3 Dependabot PRs and at least 3 human merges of any PR in the last 90 days.
2. Exclude auto-merge repos and the repos in section 2.5.
3. Rank the remaining candidates by SHA-256 of `owner/repo`, keep the first 50, and store the list with its draw date.
4. No star floor. A star floor selects popular projects and would make results look like the published studies on popular repos instead of ordinary ones. DECIDED 2026-12-16: no star floor; the activity floor in item 3 above is the only screen.
5. How the candidate pool is built without Search's 1000-result cap: DECIDED 2026-12-16: fixed time-slice searches (pre-chosen days and windows, written here before the pull), repo names only, outcome fields discarded, then the criteria and hash rank apply. Known bias: repos opening more Dependabot PRs are likelier to appear. The slice plan and results are in 3a.
State the pool size before ranking. If fewer than 50 qualify, say so and run with fewer; the interval rules in section 8 apply.

### 3a. Repo draw, executed 2026-12-16 (scripts `selection/pool_discovery.py` and `selection/pool_stage2_select.py`, added in the same commit as this file)
- Pool: Dependabot PRs created in the first 5 minutes of every hour (UTC) on 2026-12-08, 09 and 10: 72 slices, 24,896 PRs reported by Search, 24,892 retrieved (4 missed in two slices, a GitHub paging gap), 13,108 distinct repos. No slice reached the 1000-result cap (largest 517). Only repo names and counts were kept.
- Known pool bias: a repo that opens more Dependabot PRs is more likely to appear. Repos with weekly or monthly schedules that fell outside the slices are under-represented.
- Exclusions by name: 0 repos matched among the 133 tested (`asaulters`, `cs-ai-pm-journey`, "zenbusiness"). The ADP names were added after the draw; applying them removes one repo from the 13,108-repo pool (a personal repo with "adp" as a name token) and none of the 133 tested, so the draw is unchanged.
- Ranking: SHA-256 of the lowercase `owner/repo`, ascending. Walked from the top and tested until 50 passed. 133 repos were tested (ranks 1 to 133). Test window for the 90-day counts: 2026-09-09 to 2026-12-08.
- Failures among the 133: under 3 human merges 47, under 3 Dependabot PRs 20, fork 10, auto-merge 6 (2 by merge speed, 4 by a bot as `merged_by`), passed 50.
- Stand-in for "human merges": merged PRs in the window not authored by Dependabot, Renovate or github-actions. Known weakness: PRs opened by coding agents (for example Copilot) count as human-authored.
- Auto-merge screen: of up to 10 merged Dependabot PRs in the window, 50 percent or more merged within 120 seconds, or 50 percent or more of up to 5 had a bot as `merged_by`.
- Selected list: `pool-discovery/selected_repos.csv`, sha256 `c116aaf156069bbd2a7fa6ff7591a986a6ab569e90b2b6dc417c9abe773bc235`. Evaluated list sha256 `9e3b4b4e0fff59f7ba870f4915d39fcd0433c4c66366133ffa1adb3aaca90970`, pool list sha256 `be660b4e7dcb41478bbdb12e3cac9335928fed583fda511ec37bb37cd162084a`. The hashes are the public commitment. The files themselves stay out of the public repo until the publication form for repo names is decided, because the collector never publishes usernames and many selected repos are owned by individual accounts. The form is decided by amendment before any repo name is published, and no later than the B17 data release. Options: names for organization-owned repos and hashed ids for user-owned repos, all names, or all hashed ids.
- Repos in the list: one owner has two repos (`navikt`). Volume is concentrated: the largest repo has 29 percent of the 90-day Dependabot PR volume and the top 5 have 56 percent, which is why the per-repo cap in section 4 exists.
- Frozen list rule (proposed 2026-12-17): the list is not refreshed and no repo is replaced. Attrition is recorded, never fixed by swapping.
  - Repo goes private, is deleted, or is archived: PRs already snapshotted stay in the data. If outcomes can no longer be read, the PR is recorded as outcome_unavailable, counted and reported by repo, and excluded from the primary scores. A sensitivity run scores them as "no".
  - Repo starts auto-merging after the draw: the repo is NOT removed, because dropping repos after their outcomes show fast merges would remove "yes" outcomes and bias the result. It is annotated auto_merge_later, and every headline number is also reported without those repos.
  - New PRs from a repo that is private, deleted or archived stop arriving; that is recorded as attrition with the date.
  - Before any outcome is read, the list may grow by an amendment that adds the next hash-ranked passing repos as a separate tagged cohort. It may never shrink by choice.
  - DECIDED 2026-12-17: confirmed by Adam.

## 4. Unit, clock and snapshot
- Unit: one pull request. Clock: 14 days after GitHub's `created_at`.
- A PR is eligible only if it is under 24 hours old at snapshot time and still open, with no non-bot commit or force push, at that moment.
- Snapshot: saved at the first completed CI run, or 6 hours after opening if CI has not finished. The agent and the rule see exactly the same snapshot, including the CI state captured at that time. CI state is stored at snapshot, never re-fetched.
- Per-repo, per-day cap, then a global cap of 20 new PRs a day. Selection is by SHA-256 of `owner/repo#number`, first N per repo and then first 20 overall. The per-repo N is set from a discovery-only dry run (no snapshots, no outcomes) and written here before freeze. DECIDED 2026-12-16: N set from the dry run. N = 2 (dry run 2026-12-16: the 50 repos opened about 29 Dependabot PRs a day over the 90 days before Dec 8 before eligibility filters; with N = 2 the expected collected volume is about 20 a day and no repo exceeds about 10 percent of it, against 29 percent with no cap. Dependabot opens PRs in bursts, so real days are lumpier than this estimate. Changes only by amendment.)
- Every PR seen but not snapshotted gets a row with a reason: over_cap, rate_limited, already_resolved, api_error, over_budget. Skips are data and are reported by reason in every readout.
- A run that ends rate limited is a failed run: it alerts and retries only the missing PRs.

### 4a. What the agent sees, and leakage (DECIDED 2026-12-17)
- The agent gets one text prompt built from the snapshot and nothing else: no tools, no web access, no repo history, no outcomes from this repo or any other.
- Snapshot contents: PR title; PR body as it stands at snapshot, with compatibility-score badges and links removed; the bot commit message (it carries `update-type`); changed file names with added and deleted line counts; CI check names and conclusions at snapshot; dependency name, old and new version, and ecosystem, parsed from the title and branch name.
- Not included: repository owner or name, any person's name, anything posted after the snapshot (comments, reviews, labels, later commits), and the compatibility score.
- The rule uses the same snapshot and reads only `update-type` and CI. The agent therefore has no input the rule lacks except the free text.
- A body longer than 40,000 characters is cut there with a marker. Every cut is recorded.
- The prompt text and its hash are committed to the repo before the first snapshot is taken. That commit is recorded under Amendments as a dated record of a step this document already requires, not a change of design.

## 5. Outcomes
Primary end state at day 14, evaluated in this order, first match wins:
1. Merged unchanged: merged within 14 days and not edited.
2. Merged after edits.
3. Closed unmerged within 14 days.
4. Open at day 14.
The prediction target is "yes" for state 1 and "no" for all others. A PR still open at day 14 is a "no", not censored.
"Edited" means any commit with a non-bot author or committer (`web-flow` is neutral), or any force push by a non-bot. Raw commit identity is checked when `author` is null: a known bot identity is a bot, anything else counts as edited and is tallied. Human rebases count as edits; the number is reported. A human merging the PR is not an edit.
Annotations recorded but not part of the label: superseded (Dependabot's "Superseded by #N" comment), CI result, reverted within a window, bump type, group PR, closed by bot or human. Superseded PRs are labeled strictly (no); a published sensitivity analysis credits the successor's merge.

## 6. The predictors
Agent: model `claude-haiku-5-5` (exact ID pinned, recorded on every row), prompt version FROZEN in the repo with a hash, no temperature set. Temperature 0 was first planned, but the API rejects temperature for this model. Adaptive thinking is on by default with depth set by an effort parameter. Effort is left at its default, so no setting was chosen by looking at results. DECIDED 2026-12-17. The full request parameters and the raw response are recorded on every row. One call per PR, never re-run. Runs are therefore not reproducible; the stored prediction is the record. Verified 2026-12-17 by a live call: the API returned invalid_request_error, "`temperature` is deprecated for this model." It returns an integer from 1 to 99, the probability that the PR is merged unchanged within 14 days. Yes means 50 or more. Nothing is clipped or rounded at scoring time. An invalid or missing response is recorded as invalid and scored as 0.5, with the count reported. The agent never abstains. Cost per prediction (model, prompt version, tokens, dollars) is recorded. The collector line of the shared gate is $6 a month; the job stops at 90 percent of it and records the rest as over_budget, in hash order using a daily slice of about 1/30 of the line. A provider spend limit is the backstop. DECIDED 2026-12-16: $6 is the plan, with modest headroom allowed; any change to the line is a numbered, dated amendment made before outcomes exist and stays inside the shared $25 gate.
Rule: patch and minor bumps with green CI are yes, major bumps are no, using Dependabot's own `update-type` from the bot commit's message. A 0.x minor bump follows the bot's label (minor). If the label is missing, the rule predicts the majority class and the PR is reported in a separate "no label" group.
References: constant 0.5; constant base rate (an oracle, computed on the scored sample and labeled as such); majority class as a hard guess. All are scored on the same PRs.

## 7. Analysis
Primary comparison: accuracy at threshold 0.5, agent against rule, on the same PRs, with a paired cluster bootstrap by repo on the difference. This compares hard predictions with hard predictions. I am not using Brier as the head-to-head, because the rule gives a hard 0 or 1, so its Brier is just its error rate, and a probabilistic agent that hedges gets credit the rule cannot earn.
Secondary: the agent's Brier score against the constant 0.5 and constant base-rate references, with Brier skill score and a reliability table with bin counts. No recalibration in the registered analysis.
Intervals: cluster bootstrap by repo for every headline number, Wilson shown beside it only as a contrast. Report the number of repos and the largest repo's share of PRs. Dependency name and week are recorded for every PR. Sensitivity by dependency and week is a required secondary analysis. DECIDED 2026-12-16.
Not computed: log loss in the primary analysis. A repo counts toward the 30-repo minimum if it has at least one scored PR. Not published: any interval from fewer than 30 repos, or any headline interval wider than 0.25; those are reported as INCONCLUSIVE and still published. DECIDED 2026-12-16 (both figures come from the synthetic demo; amendable before outcomes).
No outcome is read until the full horizon has passed for the PRs in that readout. The first readout is B17.

## 8. What each result will mean
- The rule matches or beats the agent: the paired interval for (agent accuracy minus rule accuracy) includes 0 or is below 0.
- The agent beats the rule: that interval is entirely above 0. This is reported as a result for that cohort, not as proof of general ability.
- INCONCLUSIVE: too few repos or PRs to separate the two. It is never reported as a tie in the agent's favor.
- The agent is not better than the base rate if its Brier skill score interval includes 0.

## 9. Written predictions (before any outcome)
My four-state prediction among PRs still open at snapshot (written 2026-12-14, reasons mine):
1. Merged unchanged 60 to 65 percent. Most bot PRs are small version improvements that pass CI and get merged.
2. Merged after edits 10 to 15 percent. Maintainers sometimes rebase or fix a bot branch, and my union rule counts human rebases.
3. Closed unmerged 10 to 20 percent. Dependabot closes PRs itself when a newer version supersedes them.
4. Still open 5 to 15 percent. Grouped or low-priority PRs sit untouched past two weeks, especially where updates are batched monthly.
Written prediction: the rule will match or beat the agent overall; the agent may help only on major bumps or mixed CI.
Rejection rule: one PR type I expect the rule to handle better than the agent: patch bumps with green CI. DECIDED 2026-12-16.
My probability that the rule's accuracy is at least the agent's: 80 percent. DECIDED 2026-12-16 ("at least" includes the paired interval containing 0).

## 10. Data handling
Read-only. The collector never posts, comments or labels anything and never publishes usernames. It stays inside GitHub API limits and honors retry-after. Registration entries (purpose, owner, risk class, permissions, data touched, status) will exist for the collector and Surface Zero before the collector first runs. Data publication and license: the data will be published whatever the result (commitment made 2026-12-16); the license is chosen at B17. DECIDED 2026-12-16.

## 11. Inspected before freeze (disclosure)
During learning I read six real PRs from pallets/flask and mastodon/mastodon, and a few others while testing label formats. None is in the data window. I did not look at any PR in the collection window. The repo draw read repo names and counts of Dependabot PRs created on 2026-12-08 to 10, and, for screening, repo-level history in the 90 days before 2026-12-08 (counts, how fast merged Dependabot PRs were merged, and who merged them). No per-PR outcome was stored. On 2026-12-17 I measured the character length of the title and body of 100 open Dependabot PRs to estimate cost; no outcome was read.

## Amendments

### Amendment 1 (2026-12-17): freeze record
Administrative. The Freeze section below was written before the commit and says "not yet". The freeze happened on 2026-12-17 at 13:25:21 UTC, in commit 6274aa6d7e06b798f8780aef48f335473762875d, the first commit of this repo. No design element changed.

### Amendment 2 (2026-12-17): reason field
Made before any snapshot and before any outcome exists. The agent returns its probability first and then one sentence giving its main reason. The sentence is stored on the row, is never scored and is never read by the rule. A missing or empty reason does not make a prediction invalid. Section 6 and everything else are unchanged. The change follows the project's own spec, which asks for a confidence and a short reason.

### Amendment 3 (2026-12-23): CI definitions, hash input, polling and capture time
Made before any snapshot and before any outcome exists. It defines terms section 4 and section 6 use but do not define. No design element changes.

1. CI sources. "CI" means every check run (Checks API) and every commit status (Statuses API) on the PR's head commit at capture time.
2. When CI counts as completed. "The first completed CI run" in section 4 means the first moment every check run and every commit status on the head commit has reached a final state. A PR is snapshotted at the first poll at which that is true, or at the first poll 6 or more hours after `created_at`, whichever comes first.
3. Green CI, as the rule reads it:
   - Green: CI completed and every check finished as success, skipped or neutral, and every status is success.
   - Not green: any check finished as failure, timed_out, cancelled, action_required, stale or startup_failure, or any status is failure or error.
   - A check name that ran more than once: only its latest finished result counts.
   - Checks still running when the 6-hour snapshot is taken: not green. The count of PRs snapshotted with CI pending is reported.
   - No CI at all (no check runs and no statuses at snapshot): not green, so the rule predicts no. These PRs are reported as their own "no CI" group in every readout. The rule never uses an outcome-based default here.
   - Required and optional checks count the same, because a repo's required checks cannot be read without admin access. Stated as a limitation.
4. Hash input. The per-PR selection hash in section 4 is SHA-256 of the lowercase string `owner/repo#number`, hex digest, ascending, matching the lowercase `owner/repo` used for the repo ranking in section 3a.
5. Polling and capture time. The snapshot job runs every 60 minutes on GitHub Actions' schedule, which can run late. Every row records `ci_completed_at` (the latest completion time among the head commit's checks and statuses, or empty if CI was not complete), `captured_at` (when the snapshot was actually taken) and `first_seen_at`. Eligibility in section 4 (under 24 hours old, still open, no non-bot commit or force push) is checked at `captured_at`. What the agent sees is exactly section 4a, read at `captured_at`.
6. Skip reasons. The reasons in section 4 are extended with one per exclusion and eligibility rule: `security`, `renovate`, `auto_merge_repo`, `excluded_owner`, `over_age` (24 hours or older when first seen), `edited_before_snapshot` and `not_version_update`. Skips remain data and are reported by reason.

### Amendment 4 (2026-12-23): frozen prompt, commit message cap, response parsing, grouped updates
Made before any snapshot and before any outcome exists.

1. Frozen prompt. The agent's prompt is `prompts/predict_v1.txt`, SHA-256 `d551751235ec5d32360949ea6062df788e770087532085734ebe2d3d184cce31`, committed with this amendment. Every row records the prompt version and its hash. The collector refuses to run if the file's hash does not match. This is the dated record of the step section 4a requires.
2. Commit message cap. This changes what the agent sees, so it is recorded here. Dependabot often repeats the release notes from the PR body in the commit message, which section 4a does not cap; one of 10 measured PRs had a 20,308-character commit message. If the bot commit message is longer than 4,000 characters, the agent sees its first 2,000 characters, a marker line, and the full metadata block at the end (from `updated-dependencies:` onward). Every cut is recorded. The rule is unaffected, because it reads `update-type` from the full message. Measurement: 10 open PRs from repos outside the selected and evaluated lists, no outcomes read (vault note snapshot-size-measurement-2026-12-23).
3. Response parsing. The agent's text reply is read after removing surrounding whitespace. Valid only if the first non-empty line is an integer from 1 to 99 and nothing else. The next non-empty line, if any, is the reason (Amendment 2). Anything else is invalid and scored 0.5, as section 6 says. The raw response is stored either way.
4. Grouped updates. A grouped PR lists several dependencies, each with its own `update-type`. The rule reads the largest bump among them (major over minor over patch). A PR whose commit message has no `updated-dependencies` block is skipped as `not_version_update`. A PR with the block but no `update-type` goes to the "no label" group in section 6.
5. When selection and prediction happen. The caps in section 4 rank a whole day's PRs by hash, which cannot be done until the day is over, while snapshots must be taken within hours. So: the hourly job snapshots every eligible PR and stores the snapshot. A daily job, at 08:30 UTC, takes the PRs whose `created_at` falls on the previous UTC day, applies the hash order, the per-repo cap of 2, the global cap of 20 and the budget slice, and only then calls the agent and the rule on the stored snapshots. The agent and the rule see exactly the stored snapshot, never anything fetched later. Snapshotted PRs that are not selected are recorded as `over_cap` (or `over_budget`) and are never predicted. Reading GitHub to take a snapshot costs nothing, so snapshotting PRs that are later left out changes no budget.

### Amendment 5 (2026-12-23): request settings, late snapshots, repo-level exclusions, attrition record
Made before any snapshot and before any outcome exists. Settings fixed while building the collector, stated here so none is chosen after results.

1. Request settings. `max_tokens` 8000, so adaptive thinking cannot cut off the two-line answer. Timeout 120 seconds. The SDK may retry up to 2 times on a transient error that returned no answer; a returned answer is never asked again. All are recorded on every row with the raw response and token counts.
2. Late snapshots. A snapshot for a UTC day whose selection has already run (possible only after an outage) is never predicted. It is recorded with the skip reason `after_selection`.
3. Repo-level security exclusion. Section 2 excludes repos where most Dependabot PRs carry the `security` label. Each PR's labels are recorded at snapshot and security-labeled PRs are skipped with reason `security`, so the share per repo is computed at readout from those records, and the excluded repos and their counts are published.
4. Attrition record. A repo whose PR list returns 404, 410 or 451 is recorded once, with the date, in an attrition table, and the run does not fail. This is the record section 3a's frozen list rule asks for.

### Amendment 6 (2026-12-29): polling gaps and the trigger fix, invalid predictions in the accuracy comparison
Made before any outcome exists (the first PRs reach day 14 on 2027-01-06). Predictions already made are not changed.

1. Polling gaps, disclosed. GitHub Actions ran the hourly snapshot schedule far less often than requested. From 2026-12-24 13:00 to 2026-12-29 10:41 UTC there were 19 snapshot runs over about 111 hours: a median gap of 5.9 hours and a longest gap of 10.9 hours, against 60 minutes planned. The daily job started between 6.5 and 11 hours after 08:35 UTC. No run failed, so no alert fired. Effects: snapshots were captured later than planned, and more PRs were already merged or closed when first seen (recorded as `already_resolved`, counted). Every PR affected is in the holiday cohort, which is reported separately. `captured_at` and `ci_completed_at` on every row show the actual lag.
2. Trigger fix. From the date this amendment is committed, an external scheduler (a Fly.io scheduled machine) starts the snapshot workflow once an hour through GitHub's workflow-dispatch API, using a token limited to running workflows in the private data repo. The GitHub schedule stays on as a backup. A second run in the same hour changes nothing, because snapshots are stored once per PR and runs are queued, never parallel. The 7-day unattended check restarts on the day the trigger is live.
3. Invalid predictions in the accuracy comparison. Section 6 scores an invalid response as 0.5, and "yes" means 50 or more, so an invalid response would count as a hard "yes". For the primary accuracy comparison in section 7, an invalid prediction is scored as wrong whatever the outcome, so a format failure can never help the agent. Brier scoring keeps 0.5 as registered. Invalid counts are reported.
4. Parsing sensitivity, not a change. 3 of the first 44 responses were invalid, all because the model wrapped its answer in tags or labels (for example `<line1>20</line1>` or `Line 1: 14`). The frozen rule in Amendment 4 stays the primary rule. A published sensitivity analysis also scores each response by the first integer from 1 to 99 left after removing tag markup and "Line 1:" labels. The prompt is not changed.

## Freeze
FROZEN: not yet. To freeze: commit the public version to the public repo, before any collector build code. The commit time on GitHub is the freeze time.
