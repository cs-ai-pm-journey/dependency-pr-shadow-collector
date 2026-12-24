"""Read-only GitHub REST client. GET only: the collector never posts, comments or
labels anything (section 10). Honors retry-after and stops cleanly at rate limits."""

from __future__ import annotations

import time
from typing import Any

import httpx

API = "https://api.github.com"


class RateLimited(RuntimeError):
    """The run must end as a failed run and retry only the missing PRs (section 4)."""


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class GitHub:
    def __init__(self, token: str | None, client: httpx.Client | None = None, max_wait: float = 60.0):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "dependency-pr-shadow-collector"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.http = client or httpx.Client(base_url=API, headers=headers, timeout=30.0)
        self.max_wait = max_wait
        self.calls = 0

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        for attempt in range(3):
            self.calls += 1
            r = self.http.get(path, params=params)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (403, 429) and (r.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in r.headers):
                wait = float(r.headers.get("retry-after", "0") or 0)
                if 0 < wait <= self.max_wait and attempt < 2:
                    time.sleep(wait)
                    continue
                raise RateLimited(f"rate limited on a {path.split('/')[1] if '/' in path else 'call'} request")
            if r.status_code >= 500 and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise ApiError(f"HTTP {r.status_code}", r.status_code)
        raise ApiError("retries exhausted")

    def get_pages(self, path: str, params: dict[str, Any] | None = None, key: str | None = None, max_pages: int = 10) -> list[Any]:
        out: list[Any] = []
        for page in range(1, max_pages + 1):
            data = self.get(path, {**(params or {}), "per_page": 100, "page": page})
            items = data[key] if key else data
            out.extend(items)
            if len(items) < 100:
                break
        return out
