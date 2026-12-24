# Registration: Surface Zero

Written 2026-12-23, before the dependency PR collector's first run (PREREGISTRATION.md, section 10).

| Field | Entry |
|---|---|
| Purpose | Suggest one label for a newly opened GitHub issue, as a comment. |
| Owner | asaulters |
| Risk class | Recommends. Posts a comment; cannot apply labels, close issues or change code. |
| Permissions | Its own GitHub App identity, installed only on repos its owner controls. Anthropic key held as a Fly.io secret. |
| Data touched | Issue title and body on the repos where it is installed; a run ledger on the hosted service. |
| Spend controls | $10 monthly ceiling with a fallback model at 70 percent and per-repo rate limits; it fails closed. |
| Failure alerts | Daily health check (model key probe and failed runs in the last 24 hours) that emails on failure, added 2026-12-23. |
| Status | Maintenance mode since December 2026: kept running, monthly dependency updates, no new features unless an outside repo installs it. |
