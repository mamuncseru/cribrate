import textwrap

import pytest
import yaml

from warrant import stats
from warrant.cli import main
from warrant.model import Project, WarrantError


def make(tmp_path, claim, files=None, policy="policy: {public: 3, default: 0}\n"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "warrant.yml").write_text("project: t\n" + policy)
    (tmp_path / "warrant/claims").mkdir(parents=True)
    (tmp_path / "warrant/claims/c.yml").write_text(textwrap.dedent(claim))
    for name, text in (files or {}).items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return Project(tmp_path)


FORMAL = """
    id: c
    title: T
    kind: theorem-formal
    public: true
    statement: For all n, P(n).
    artifacts: [proof.lean]
    evidence:
      - {obligation: derivation, by: machine, method: lean, artifacts: [proof.lean]}
      - {by: reviewer, reviewer: r2, independent: true, findings: 2, open: 0}
    obligations:
      fidelity: {sheet: sheet.md}
"""
FILES = {"proof.lean": "theorem t : True := trivial\n", "sheet.md": "- [ ] a\n- [ ] b\n- [x] c\n"}


def sign_all(p, role="author"):
    for ob in ("fidelity", "assumptions", "scope"):
        p.sign("c", ob, "Ada", "2026-01-01", role=role)


def test_levels_climb_with_evidence(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    c = p.claim("c")
    assert p.level(c) == 2                       # machine + independent review, no person yet
    p.sign("c", "fidelity", "Ada", "2026-01-01")
    assert p.level(c) == 2                       # one of three human obligations
    sign_all(p)
    assert p.level(c) == 3
    p.sign("c", "scope", "Grace", "2026-01-02", role="external")
    assert p.level(c) == 4


def test_no_review_caps_at_one_and_no_machine_at_zero(tmp_path):
    p = make(tmp_path, FORMAL.replace("independent: true", "independent: false"), FILES)
    sign_all(p)
    assert p.level(p.claim("c")) == 1
    q = make(tmp_path / "b", FORMAL.replace("{obligation: derivation, by: machine, method: lean, artifacts: [proof.lean]}",
                                            "{by: reviewer, reviewer: r3, independent: true, open: 0}"), FILES)
    assert q.level(q.claim("c")) == 0


def test_open_findings_block_cross_examination(tmp_path):
    p = make(tmp_path, FORMAL.replace("open: 0", "open: 1"), FILES)
    assert p.level(p.claim("c")) == 1
    assert any("findings still open" in g for _, g in p.machine_gaps())


def test_signoff_goes_stale_when_artifact_changes(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    sign_all(p)
    (tmp_path / "proof.lean").write_text("theorem t : True := by trivial\n")
    p = Project(tmp_path)
    assert {s.state for s in p.states(p.claim("c")) if s.obligation.who == "human"} == {"stale"}
    assert p.level(p.claim("c")) == 2
    assert main_in(tmp_path, ["check"]) == 1


def test_sheet_change_stales_only_its_obligation(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    sign_all(p)
    (tmp_path / "sheet.md").write_text("- [ ] a changed\n")
    st = {s.obligation.name: s.state for s in Project(tmp_path).states(p.claim("c"))}
    assert st == {"derivation": "discharged", "fidelity": "stale", "assumptions": "discharged", "scope": "discharged"}


def test_statement_whitespace_does_not_stale_but_words_do(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    sign_all(p)
    f = tmp_path / "warrant/claims/c.yml"
    f.write_text(f.read_text().replace("For all n, P(n).", "For all  n,   P(n)."))
    assert Project(tmp_path).level(p.claim("c")) == 3
    f.write_text(f.read_text().replace("P(n).", "Q(n)."))
    p2 = Project(tmp_path)
    assert p2.level(p2.claim("c")) == 2


def test_failed_signoff_drops_to_zero(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    sign_all(p)
    p.sign("c", "assumptions", "Ada", "2026-01-03", verdict="fail", note="hypothesis is vacuous")
    assert p.level(p.claim("c")) == 0
    assert any("failed" in v for v in p.violations())


def test_missing_artifact_is_reported_not_crashed(tmp_path):
    p = make(tmp_path, FORMAL, {"sheet.md": "x"})
    assert p.level(p.claim("c")) == 0
    assert all(s.state == "missing" for s in p.states(p.claim("c")))
    with pytest.raises(WarrantError):
        p.sign("c", "scope", "Ada", "2026-01-01")


def test_sign_validation(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    with pytest.raises(WarrantError):
        p.sign("c", "nope", "Ada", "2026-01-01")
    with pytest.raises(WarrantError):
        p.sign("c", "scope", " ", "2026-01-01")
    with pytest.raises(WarrantError):
        p.sign("c", "scope", "Ada", "2026-01-01", sampled=5)


def test_drop_needs_reason_and_custom_obligations(tmp_path):
    with pytest.raises(WarrantError):
        make(tmp_path, FORMAL + "      scope: {drop: true}\n", FILES)
    p = make(tmp_path / "b", FORMAL + "      scope: {drop: true, reason: covered by c2}\n"
                                      "      novelty: {minutes: 45}\n", FILES)
    assert list(p.claim("c").obligations) == ["derivation", "fidelity", "assumptions", "novelty"]


def test_queue_order_and_policy(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    names = [s.obligation.name for _, s in p.queue()]
    assert names == ["scope", "assumptions", "fidelity"]          # quickest first at equal importance
    assert any("policy requires 3" in v for v in p.violations())
    sign_all(p)
    assert p.violations() == [] and p.queue() == []


def test_sheet_items_counts_checkboxes(tmp_path):
    p = make(tmp_path, FORMAL, FILES)
    assert p.sheet_items(p.claim("c"), "fidelity") == 3
    assert p.sheet_items(p.claim("c"), "scope") is None


def main_in(path, argv, monkeypatch=None):
    import os
    old = os.getcwd()
    os.chdir(path)
    try:
        return main(argv)
    finally:
        os.chdir(old)


def test_cli_round_trip(tmp_path, capsys):
    assert main_in(tmp_path, ["init"]) == 0
    assert main_in(tmp_path, ["new", "k", "--kind", "literature", "--title", "Prior work"]) == 0
    assert main_in(tmp_path, ["status"]) == 0
    assert main_in(tmp_path, ["sample", "k", "sources", "-n", "4", "--of", "30", "--always", "1,2", "--seed", "s"]) == 0
    out = capsys.readouterr().out
    assert "always check" in out and "--sampled 6 --of 30" in out
    assert main_in(tmp_path, ["sign", "k", "sources", "--by", "Ada", "--sampled", "6", "--of", "30"]) == 0
    assert main_in(tmp_path, ["sign", "k", "scope", "--by", "Ada"]) == 0
    assert main_in(tmp_path, ["queue", "--hours", "1"]) == 0
    assert main_in(tmp_path, ["report"]) == 0
    assert "sources: Ada" in capsys.readouterr().out
    assert main_in(tmp_path, ["check"]) == 0                      # not public, default policy 0
    rec = yaml.safe_load((tmp_path / "warrant/signoffs/k.yml").read_text())
    assert rec[0]["sampled"] == 6 and rec[0]["of"] == 30
    assert main_in(tmp_path, ["sign", "k", "nope", "--by", "Ada"]) == 2


def test_defect_bound_exact():
    assert stats.defect_bound(20, 20) == 0
    assert stats.defect_bound(5, 20) == 8          # C(12,5)/C(20,5) = 0.051 >= 0.05 > C(11,5)/C(20,5)
    assert stats.defect_bound(30, 1000) in range(90, 100)          # close to the rule of three, 3/n
    n = stats.sample_size(20, 1)
    assert stats.defect_bound(n, 20) <= 1 < stats.defect_bound(n - 1, 20)


def test_two_reviewers_and_seeding():
    r = stats.two_reviewers(6, 4, 2)
    assert r["found"] == 8 and abs(r["estimated_total"] - (7 * 5 / 3 - 1)) < 1e-12
    assert stats.two_reviewers(3, 3, 3)["estimated_remaining"] == 0
    s = stats.seeded(10, 8, 4)
    assert s["detection_rate"] == 0.8 and abs(s["estimated_remaining"] - 1.0) < 1e-12
    assert stats.seeded(5, 0, 2)["estimated_total"] is None
    with pytest.raises(ValueError):
        stats.two_reviewers(1, 1, 2)
