import hashlib

import pytest

from collector import repos


def test_load_refuses_a_changed_list(tmp_path):
    f = tmp_path / "selected_repos.csv"
    f.write_text("rank,repo,result\n1,a/b,pass\n")
    with pytest.raises(repos.RepoListMismatch):
        repos.load_selected(f)


def test_load_accepts_the_frozen_hash(tmp_path, monkeypatch):
    f = tmp_path / "selected_repos.csv"
    f.write_text("rank,repo,result\n1,a/b,pass\n2,c/d,pass\n")
    monkeypatch.setattr(repos, "SELECTED_SHA256", hashlib.sha256(f.read_bytes()).hexdigest())
    assert repos.load_selected(f) == ["a/b", "c/d"]


@pytest.mark.parametrize("repo,excluded", [
    ("asaulters/x", True), ("cs-ai-pm-journey/y", True), ("acme/zenbusiness-tools", True),
    ("acme/adp-connector", True), ("acme/my.adp.lib", True), ("acme/adapter", False), ("acme/roadmap", False),
])
def test_excluded_owner(repo, excluded):
    assert repos.excluded_owner(repo) is excluded
