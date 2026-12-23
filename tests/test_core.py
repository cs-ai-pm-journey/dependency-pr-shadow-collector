import hashlib

import pytest

from collector.ci import ci_state
from collector.prompt import PROMPT_SHA256, load_template, parse_response, render
from collector.rule import parse_metadata, rule_predict
from collector.select import pr_hash, select_day
from collector.snapshot import build_fields, cap_commit_message, clean_body, cut_body, parse_title

MSG = """Bump lodash from 4.17.20 to 4.17.21

Bumps [lodash](https://github.com/lodash/lodash) from 4.17.20 to 4.17.21.
- [Release notes](https://github.com/lodash/lodash/releases)

---
updated-dependencies:
- dependency-name: lodash
  dependency-version: 4.17.21
  dependency-type: direct:production
  update-type: version-update:semver-patch
...

Signed-off-by: dependabot[bot] <support@github.com>"""

GROUP = """Bump the npm group with 2 updates

---
updated-dependencies:
- dependency-name: a
  update-type: version-update:semver-minor
- dependency-name: b
  update-type: version-update:semver-major
..."""


def run(name, conclusion, id_=1, status="completed", at="2026-12-23T10:00:00Z"):
    return {"id": id_, "name": name, "status": status, "conclusion": conclusion, "completed_at": at}


# CI, Amendment 3
def test_all_pass_skipped_neutral_is_green():
    s = ci_state([run("a", "success"), run("b", "skipped", 2), run("c", "neutral", 3)], [])
    assert s.category == "green" and s.complete and s.completed_at == "2026-12-23T10:00:00Z"


def test_any_failure_is_not_green():
    assert ci_state([run("a", "success"), run("b", "timed_out", 2)], []).category == "failed"


def test_rerun_latest_result_counts():
    s = ci_state([run("test", "failure", 1), run("test", "success", 5)], [])
    assert s.category == "green" and s.lines == ["test: success"]


def test_pending_is_not_green_and_not_complete():
    s = ci_state([run("a", "success"), run("b", None, 2, status="in_progress")], [])
    assert s.category == "pending" and not s.complete and s.completed_at is None and s.n_pending == 1


def test_no_ci_is_its_own_category():
    s = ci_state([], [])
    assert s.category == "no_ci" and not s.green


def test_status_failure_and_unknown_conclusion_are_not_green():
    assert ci_state([], [{"context": "ci/x", "state": "error"}]).category == "failed"
    assert ci_state([run("a", "something_new")], []).category == "failed"


def test_status_pending_blocks_completion():
    s = ci_state([run("a", "success")], [{"context": "ci/x", "state": "pending"}])
    assert s.category == "pending" and not s.complete


# Rule, section 6 and Amendment 4 item 4
def test_rule_patch_green_yes_major_no_and_no_label():
    m = parse_metadata(MSG)
    assert m.update_types == ["semver-patch"] and m.dependency_names == ["lodash"]
    assert rule_predict(m, "green") == 1
    assert rule_predict(m, "pending") == 0 and rule_predict(m, "no_ci") == 0
    g = parse_metadata(GROUP)
    assert g.largest_bump == "semver-major" and rule_predict(g, "green") == 0
    assert parse_metadata("Bump x\n\nno block").has_block is False
    assert rule_predict(parse_metadata("updated-dependencies:\n- dependency-name: x\n"), "green") is None


# Snapshot, section 4a and Amendment 4 item 2
def test_clean_body_removes_badges_and_keeps_link_text():
    body = ("Bumps [lodash](https://x/y) from 1 to 2.\n"
            "[![Dependabot compatibility score](https://dependabot-badges.githubapp.com/badges/compatibility_score?a=1)]"
            "(https://docs.github.com/x)\nSee [notes](https://r/(v2)).")
    out = clean_body(body)
    assert "compatibility" not in out and "https://" not in out and "Bumps lodash from 1 to 2." in out and "See notes." in out


def test_body_cut_records_characters():
    text, cut = cut_body("x" * 40_010)
    assert cut == 10 and text.startswith("x" * 40_000) and "[cut: 10 more characters" in text
    assert cut_body("short") == ("short", 0)


def test_commit_message_cap_keeps_head_and_metadata_block():
    long = "Bump a from 1 to 2\n" + "release notes " * 600 + "\n---\n" + MSG[MSG.index("updated-dependencies:"):]
    text, removed = cap_commit_message(long)
    assert removed > 0 and text.startswith(long[:2000]) and text.endswith("support@github.com>")
    assert "update-type: version-update:semver-patch" in text and "[cut:" in text
    assert cap_commit_message(MSG) == (MSG, 0)


def test_parse_title_and_build_fields_exclude_repo_identity():
    assert parse_title("Bump lodash from 4.17.20 to 4.17.21") == {
        "dependency_name": "lodash", "old_version": "4.17.20", "new_version": "4.17.21"}
    assert parse_title("Bump the npm group across 1 directory with 2 updates")["dependency_name"] == "not stated"
    pr = {"title": "Bump lodash from 4.17.20 to 4.17.21", "body": "hi", "head": {"ref": "dependabot/npm_and_yarn/lodash-4.17.21"},
          "user": {"login": "dependabot[bot]"}, "base": {"repo": {"full_name": "someone/secret-repo"}}}
    fields, cuts = build_fields(pr, MSG, [{"filename": "package.json", "additions": 1, "deletions": 1}], ["test: success"])
    assert fields["ecosystem"] == "npm_and_yarn" and cuts == {"body_cut_chars": 0, "commit_cut_chars": 0}
    assert "someone" not in str(fields) and "secret-repo" not in str(fields)


# Prompt, Amendment 4 items 1 and 3
def test_frozen_prompt_hash_and_render_ignores_braces_in_fields():
    tpl = load_template()
    assert hashlib.sha256(tpl.encode()).hexdigest() == PROMPT_SHA256
    fields = {k: "v" for k in ("title", "dependency_name", "old_version", "new_version", "ecosystem",
                                "commit_message", "changed_files", "ci_checks")}
    fields["body"] = "{title} stays literal"
    out = render(tpl, fields)
    assert "{title} stays literal" in out and "{" not in out.replace("{title} stays literal", "")


def test_render_refuses_missing_fields():
    with pytest.raises(KeyError):
        render("{title} {body}", {"title": "x"})


@pytest.mark.parametrize("text,expected", [
    ("72\nMinor bump with green CI.", (72, "Minor bump with green CI.")),
    ("  \n5\n\n  reason here ", (5, "reason here")),
    ("72", (72, None)),
    ("72%\nx", (None, None)),
    ("0\nx", (None, None)),
    ("100\nx", (None, None)),
    ("About 70\nx", (None, None)),
    ("", (None, None)),
])
def test_parse_response(text, expected):
    assert parse_response(text) == expected


# Selection, section 4 and Amendment 3 item 4
def test_hash_is_lowercase_owner_repo_number():
    assert pr_hash("Owner/Repo", 7) == hashlib.sha256(b"owner/repo#7").hexdigest()


def test_select_day_caps_per_repo_then_global_in_hash_order():
    prs = [("o/a", n) for n in range(5)] + [(f"o/r{i}", 1) for i in range(30)]
    selected, over = select_day(prs)
    assert len(selected) == 20 and len(selected) + len(over) == 35
    assert sum(1 for r, _ in selected if r == "o/a") <= 2
    hashes = [pr_hash(*p) for p in selected]
    assert hashes == sorted(hashes)
    assert select_day(prs) == (selected, over)  # deterministic
