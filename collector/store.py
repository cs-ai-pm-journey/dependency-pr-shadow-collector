"""Append-only JSONL storage in the private data repo, one file per UTC day of
`created_at` for snapshots, skips, predictions and outcomes. A PR is never
written twice to the same table, so a job that runs twice changes nothing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TABLES = ("snapshots", "skips", "attempts", "predictions", "outcomes", "selections", "attrition")


def pr_key(repo: str, number: int) -> str:
    return f"{repo.lower()}#{number}"


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        for t in TABLES:
            (self.root / t).mkdir(parents=True, exist_ok=True)
        (self.root / "runs").mkdir(parents=True, exist_ok=True)

    def _file(self, table: str, day: str) -> Path:
        return self.root / table / f"{day}.jsonl"

    def rows(self, table: str, day: str | None = None) -> list[dict[str, Any]]:
        files = [self._file(table, day)] if day else sorted((self.root / table).glob("*.jsonl"))
        out: list[dict[str, Any]] = []
        for f in files:
            if f.exists():
                out.extend(json.loads(line) for line in f.read_text().splitlines() if line.strip())
        return out

    def keys(self, table: str) -> set[str]:
        return {r["key"] for r in self.rows(table)}

    def append(self, table: str, day: str, row: dict[str, Any]) -> bool:
        """False, and nothing written, when this key is already in the table."""
        if row["key"] in self.keys(table):
            return False
        with self._file(table, day).open("a") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
        return True

    def pending(self) -> dict[str, Any]:
        f = self.root / "pending.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def save_pending(self, pending: dict[str, Any]) -> None:
        (self.root / "pending.json").write_text(json.dumps(pending, sort_keys=True, indent=1) + "\n")

    def log_run(self, row: dict[str, Any]) -> None:
        month = row["started_at"][:7]
        with (self.root / "runs" / f"{month}.jsonl").open("a") as fh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
