"""A fake read-only GitHub: a dict from path to JSON, plus a log of what was asked."""

from collector.github import ApiError, RateLimited


class FakeGitHub:
    def __init__(self, routes, rate_limit_after=None):
        self.routes = routes
        self.calls = 0
        self.paths = []
        self.rate_limit_after = rate_limit_after

    def get(self, path, params=None):
        self.calls += 1
        self.paths.append(path)
        if self.rate_limit_after is not None and self.calls > self.rate_limit_after:
            raise RateLimited("fake")
        if path not in self.routes:
            raise ApiError("HTTP 404", 404)
        value = self.routes[path]
        return value() if callable(value) else value

    def get_pages(self, path, params=None, key=None, max_pages=10):
        data = self.get(path, params)
        return data[key] if key else data


MSG = """Bump lodash from 4.17.20 to 4.17.21

---
updated-dependencies:
- dependency-name: lodash
  update-type: version-update:semver-patch
...

Signed-off-by: dependabot[bot] <support@github.com>"""

BOT = {"login": "dependabot[bot]", "type": "Bot"}
HUMAN = {"login": "maintainer", "type": "User"}


def pr(number, created_at, state="open", labels=(), user=BOT):
    return {"number": number, "created_at": created_at, "state": state, "user": user,
            "labels": [{"name": n} for n in labels], "title": "Bump lodash from 4.17.20 to 4.17.21",
            "body": "Bumps lodash.", "head": {"sha": f"sha{number}", "ref": "dependabot/npm_and_yarn/lodash-4.17.21"},
            "auto_merge": None, "merged_at": "2026-12-24T00:00:00Z" if state == "closed" else None}


def bot_commit(message=MSG, author=BOT, committer=None):
    return {"author": author, "committer": committer or {"login": "web-flow", "type": "User"},
            "commit": {"message": message, "author": {"name": "dependabot[bot]", "email": "support@github.com"}}}


def routes_for(repo, prs, commits=None, checks=None, statuses=(), timeline=()):
    r = {f"/repos/{repo}/pulls": prs}
    for p in prs:
        n = p["number"]
        r[f"/repos/{repo}/pulls/{n}/commits"] = (commits or {}).get(n, [bot_commit()])
        r[f"/repos/{repo}/issues/{n}/timeline"] = list(timeline)
        r[f"/repos/{repo}/commits/sha{n}/check-runs"] = {"check_runs": (checks or {}).get(n, [
            {"id": 1, "name": "test", "status": "completed", "conclusion": "success", "completed_at": "2026-12-23T10:30:00Z"}])}
        r[f"/repos/{repo}/commits/sha{n}/status"] = {"statuses": list(statuses)}
        r[f"/repos/{repo}/pulls/{n}/files"] = [{"filename": "package.json", "additions": 1, "deletions": 1}]
    return r
