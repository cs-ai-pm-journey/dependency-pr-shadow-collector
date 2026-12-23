"""Dependabot metadata and the fixed rule (section 6; Amendment 4, item 4)."""

from __future__ import annotations

import re
from dataclasses import dataclass

BUMP_ORDER = {"semver-patch": 1, "semver-minor": 2, "semver-major": 3}
_UPDATE_TYPE = re.compile(r"update-type:\s*version-update:(semver-(?:patch|minor|major))")
_DEP_NAME = re.compile(r"-\s*dependency-name:\s*(\S+)")


@dataclass(frozen=True)
class Metadata:
    has_block: bool
    dependency_names: list[str]
    update_types: list[str]  # e.g. ["semver-minor"]

    @property
    def largest_bump(self) -> str | None:
        if not self.update_types:
            return None
        return max(self.update_types, key=lambda t: BUMP_ORDER[t])


def metadata_block(commit_message: str) -> str | None:
    """The `updated-dependencies:` block Dependabot appends to its commit message, to the end."""
    i = commit_message.find("updated-dependencies:")
    return None if i < 0 else commit_message[i:]


def parse_metadata(commit_message: str) -> Metadata:
    block = metadata_block(commit_message)
    if block is None:
        return Metadata(has_block=False, dependency_names=[], update_types=[])
    return Metadata(
        has_block=True,
        dependency_names=_DEP_NAME.findall(block),
        update_types=_UPDATE_TYPE.findall(block),
    )


def rule_predict(meta: Metadata, ci_category: str) -> int | None:
    """1 = yes, 0 = no, None = "no label" group (prediction filled at readout, section 6).
    Patch and minor with green CI are yes, major is no. Grouped PRs use the largest bump.
    A 0.x minor follows the bot's own label, which this reads unchanged."""
    bump = meta.largest_bump
    if bump is None:
        return None
    if bump == "semver-major":
        return 0
    return 1 if ci_category == "green" else 0
