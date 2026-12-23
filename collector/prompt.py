"""The frozen prompt (Amendment 4, items 1 and 3)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "predict_v1.txt"
PROMPT_VERSION = "predict_v1"
PROMPT_SHA256 = "d551751235ec5d32360949ea6062df788e770087532085734ebe2d3d184cce31"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_INT = re.compile(r"^\d{1,2}$")


class PromptHashMismatch(RuntimeError):
    pass


def load_template(path: Path = PROMPT_PATH) -> str:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != PROMPT_SHA256:
        raise PromptHashMismatch(f"{path.name} hash {digest} does not match the frozen {PROMPT_SHA256}")
    return raw.decode("utf-8")


def render(template: str, fields: dict[str, str]) -> str:
    """One pass over the template only, so text inside a field is never treated as a placeholder."""
    missing = set(_PLACEHOLDER.findall(template)) - set(fields)
    if missing:
        raise KeyError(f"missing prompt fields: {sorted(missing)}")
    return _PLACEHOLDER.sub(lambda m: fields[m.group(1)], template)


def parse_response(text: str | None) -> tuple[int | None, str | None]:
    """(probability 1 to 99, reason) or (None, reason) when invalid. Invalid is scored 0.5 later."""
    lines = [ln.strip() for ln in (text or "").strip().splitlines() if ln.strip()]
    if not lines or not _INT.match(lines[0]):
        return None, None
    value = int(lines[0])
    if not 1 <= value <= 99:
        return None, None
    return value, (lines[1] if len(lines) > 1 else None)
