# Registration: dependency PR shadow collector

Written 2026-12-23, before the collector's first run (PREREGISTRATION.md, section 10).

| Field | Entry |
|---|---|
| Purpose | Predict whether new Dependabot version-update PRs on 50 public repos are merged unchanged within 14 days, and compare the agent with a fixed rule, under the frozen pre-registration. |
| Owner | asaulters |
| Risk class | Observe only. Reads public data and writes nothing to any repository it watches. No action on anyone's behalf. |
| Permissions | GitHub: the private data repo's built-in Actions token, write access to that repo only, used to read the public GitHub API. Anthropic: one key in its own workspace with a $6 monthly limit, used for one call per selected PR. No personal access token. |
| Data touched | Public PR metadata from the 50 repos (title, body, bot commit, changed file names, CI results, and at day 14 the end state). Stored in a private repo. Usernames are never published; repo names are published only in the form decided by amendment before the B17 data release. |
| Model | claude-haiku-5-5, prompt prompts/predict_v1.txt (hash in Amendment 4). |
| Spend controls | Collector stops at 90 percent of its $6 monthly line and spends at most about 1/30 of the line a day; the workspace limit is the backstop. |
| Failure alerts | Every job exits with an error on any failure, and GitHub emails the failed run. The daily job checks the model key before any call. |
| Status | Built, tested against fakes, not yet running. |
