"""A change to a check's own logic puts results made by the older logic out of date."""

from cribrate import checks
from cribrate.checks import BEHAVIOUR


def test_every_versioned_type_exists():
    assert set(BEHAVIOUR) <= set(checks.HANDLERS)
    assert all(isinstance(v, int) and v >= 1 for v in BEHAVIOUR.values())


def test_bumping_a_version_changes_the_subject_and_version_1_adds_nothing(tmp_path, monkeypatch):
    from cribrate.model import Project
    (tmp_path / "cribrate.yml").write_text("schema: 1\nproject: t\ndir: cribrate\n", encoding="utf-8")
    (tmp_path / "data.csv").write_text("a\n1\n", encoding="utf-8")
    (tmp_path / "cribrate" / "claims").mkdir(parents=True)
    (tmp_path / "cribrate" / "claims" / "c.yml").write_text(
        "id: c\ntitle: t\nkind: empirical\nstatement: x\nchecks:\n"
        "  - {id: r, type: rule, data: {d: data.csv}, rules: [{name: B, when: \"len(d) > 5\"}], otherwise: A, claimed: A}\n", encoding="utf-8")
    p = Project(tmp_path)
    claim = p.claim("c")
    check = claim.checks[0]
    monkeypatch.setitem(BEHAVIOUR, "rule", 1)
    v1 = p.subject(claim, check)
    monkeypatch.delitem(BEHAVIOUR, "rule")
    assert p.subject(claim, check) == v1                     # absent and 1 are the same: old ids survive
    monkeypatch.setitem(BEHAVIOUR, "rule", 2)
    v2 = p.subject(claim, check)
    monkeypatch.setitem(BEHAVIOUR, "rule", 3)
    assert len({v1, v2, p.subject(claim, check)}) == 3
