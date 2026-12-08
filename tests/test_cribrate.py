import os
import subprocess
import sys
import textwrap

import pytest
import yaml

from cribrate import mutate, stats
from cribrate.checks import cite
from cribrate.cli import main
from cribrate.model import CribrateError, Project

PY = sys.executable


def make(root, claim, files=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "cribrate.yml").write_text("project: t\n")
    (root / "cribrate/claims").mkdir(parents=True, exist_ok=True)
    (root / "cribrate/claims/c.yml").write_text(textwrap.dedent(claim))
    for name, text in (files or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(textwrap.dedent(text))
    return Project(root)


def cli(root, *argv):
    old = os.getcwd()
    os.chdir(root)
    try:
        return main(list(argv))
    finally:
        os.chdir(old)


def status(root, check="k"):
    p = Project(root)
    return p.check_state(p.claim("c"), p.claim("c").check(check))


CODE = {
    "code/f.py": """\
        import sys
        def f(n):
            return sum(k for k in range(n) if k % 3 == 0)
        if __name__ == "__main__":
            print(f(int(sys.argv[1])))
        """,
    "code/ref.py": """\
        import sys
        n, t = int(sys.argv[1]), 0
        for k in range(0, n, 3):
            t += k
        print(t)
        """,
    "code/test_f.py": """\
        from f import f
        def test_f():
            assert f(1) == 0
        """,
}
COMP = f"""
    id: c
    title: T
    kind: computational
    public: true
    statement: The sum of the multiples of 3 below 1000 is 166,833.
    checks:
      - id: k
        type: command
        run: {PY} -m pytest -q -p no:cacheprovider code
        mutate: [code/f.py]
        cross: false
      - id: v
        type: values
        values:
          - {{text: "166,833", run: "{PY} code/f.py 1000", format: "{{:,}}"}}
      - id: d
        type: differential
        reference: {PY} code/ref.py {{input}}
        candidate: {PY} code/f.py {{input}}
        inputs: [1, 4, 10, 99, 1000]
        independent: written separately for the test
        files: [code/ref.py, code/f.py]
"""


def test_full_cycle_computational(tmp_path, capsys):
    make(tmp_path, COMP, CODE)
    assert cli(tmp_path, "run") == 0
    p = Project(tmp_path)
    c = p.claim("c")
    st = p.states(c)
    assert st["v"]["status"] == "pass" and st["d"]["status"] == "pass"
    # the tests use one input, so some variants of f survive and are put to a person
    assert st["k"]["status"] == "escalated" and st["k"]["open"]
    assert p.stage(c) == "open" and cli(tmp_path, "check") == 1
    with pytest.raises(CribrateError):
        p.sign("c", "Ada", "2026-01-01")
    for e in p.inbox():
        with pytest.raises(CribrateError):                       # accepting needs a reason
            p.decide(e["key"], "accept", "Ada", "2026-01-01")
        p.decide(e["key"], "accept", "Ada", "2026-01-01", note="covered by the differential check")
    assert p.stage(c) == "ready"
    p.sign("c", "Ada", "2026-01-01", minutes=6)
    assert p.stage(c) == "signed" and cli(tmp_path, "check") == 0
    assert cli(tmp_path, "brief", "c") == 0 and cli(tmp_path, "report") == 0 and cli(tmp_path, "status") == 0
    out = capsys.readouterr().out
    assert "independent recomputation" in out and "Ada (author)" in out and "No audits recorded" in out


def test_everything_lapses_when_content_changes(tmp_path):
    p = make(tmp_path, COMP, CODE)
    cli(tmp_path, "run")
    for e in p.inbox():
        p.decide(e["key"], "accept", "Ada", "2026-01-01", note="ok")
    p.sign("c", "Ada", "2026-01-01")
    f = tmp_path / "code/ref.py"
    f.write_text(f.read_text() + "# a comment\n")
    p = Project(tmp_path)
    # a command depends on the whole project unless `files` narrows it
    assert status(tmp_path, "d")["status"] == "stale" and status(tmp_path, "k")["status"] == "stale"
    assert p.stage(p.claim("c")) == "open" and cli(tmp_path, "check") == 1
    cli(tmp_path, "run")
    assert Project(tmp_path).stage(p.claim("c")) == "ready"      # checks pass again, the signature does not carry over


def test_decisions_survive_edits_elsewhere(tmp_path):
    p = make(tmp_path, COMP, CODE)
    cli(tmp_path, "run")
    keys = {e["key"] for e in p.inbox()}
    for k in keys:
        p.decide(k, "accept", "Ada", "2026-01-01", note="ok")
    f = tmp_path / "code/f.py"
    f.write_text("# header added later\n" + f.read_text())
    cli(tmp_path, "run")
    assert Project(tmp_path).inbox() == []                       # same lines, shifted: still decided


def test_other_checks_of_the_claim_catch_variants(tmp_path):
    make(tmp_path, COMP.replace("        cross: false\n", ""), CODE)
    cli(tmp_path, "run")
    s = status(tmp_path)
    assert s["status"] == "pass" and "only by the claim's other checks" in s["summary"]


def test_reject_fails_the_claim(tmp_path):
    p = make(tmp_path, COMP, CODE)
    cli(tmp_path, "run")
    p.decide(p.inbox()[0]["key"], "reject", "Ada", "2026-01-01")
    assert status(tmp_path)["status"] == "fail"


def test_wrong_number_and_disagreeing_implementations_fail(tmp_path):
    make(tmp_path, COMP.replace("166,833", "166,834"), CODE)
    assert cli(tmp_path, "run", "--only", "v") == 1 and "recomputed 166,833" in status(tmp_path, "v")["summary"]
    make(tmp_path / "b", COMP, dict(CODE, **{"code/ref.py": "import sys\nprint(int(sys.argv[1]))\n"}))
    assert cli(tmp_path / "b", "run", "--only", "d") == 1 and status(tmp_path / "b", "d")["status"] == "fail"


def test_vacuous_checks_are_caught(tmp_path):
    few = COMP.replace("inputs: [1, 4, 10, 99, 1000]", "inputs: [1, 2]")
    make(tmp_path, few, CODE)
    cli(tmp_path, "run", "--only", "d")
    assert status(tmp_path, "d")["status"] == "vacuous"


def test_covers_cannot_be_typed_and_waivers_are_shown(tmp_path):
    claim = """
        id: c
        title: T
        kind: theorem-prose
        statement: S.
        checks:
          - {id: k, type: command, run: "true"EXTRA}
    """
    with pytest.raises(CribrateError, match="unknown option"):       # a check cannot say what it covers
        make(tmp_path, claim.replace("EXTRA", ", covers: derivation"))
    claim = claim.replace("EXTRA", "")
    p = make(tmp_path / "a", claim)
    c = p.claim("c")
    assert p.evidence(c)["derivation"]["checks"] == [] and "nothing establishes `derivation`" in p.blockers(c)
    with pytest.raises(CribrateError):
        make(tmp_path / "w", claim + "    waive: {derivation: ''}\n")
    q = make(tmp_path / "x", claim + "    waive: {derivation: 'exercise'}\n")
    assert q.choices(q.claim("c")) == ["obligation `derivation` waived: exercise"]


def test_reading_is_explicit_and_bound_to_the_text(tmp_path):
    claim = """
        id: c
        title: T
        kind: theorem-prose
        statement: S.
        checks:
          - {id: k, type: reading, establishes: derivation, files: [{path: proof.md, lines: [2, 3]}]}
    """
    p = make(tmp_path, claim, {"proof.md": "title\nstep one\nstep two\nremark\n"})
    assert p.human_minutes(p.claim("c")) == 13                   # 10 for the unread text, 3 for the brief
    cli(tmp_path, "run")
    (item,) = p.inbox()
    assert "lines 2-3" in item["context"]
    p.decide(item["key"], "accept", "Ada", "2026-01-01", note="read both steps")
    p.sign("c", "Ada", "2026-01-01")
    (tmp_path / "proof.md").write_text("title\nstep one\nstep two changed\nremark\n")
    cli(tmp_path, "run")
    assert len(Project(tmp_path).inbox()) == 1                    # the text changed: read again


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True,
                   capture_output=True)


EMP = """
    id: c
    title: T
    kind: empirical
    statement: The attack stays below the baseline at every size.
    checks:
      - {id: k, type: git-order, before: reg.md, after: [data.csv], frozen_until: "\\n---\\n", pinned: [run.py]}
      - id: r
        type: rule
        data: {runs: data.csv}
        rules: [{name: FAIL, when: "any(r['attack'] >= r['base'] for r in runs)"}]
        claimed: SURVIVES
      - {id: x, type: rerun, run: "PYBIN run.py", produces: [data.csv]}
""".replace("PYBIN", PY)
RUN = "open('data.csv','w').write('m,attack,base\\n10,3,5\\n20,7,9\\n')\n"


def empirical(root, order=("reg", "data")):
    make(root, EMP, {"run.py": RUN})
    git(root, "init", "-q")
    git(root, "add", "run.py", "cribrate.yml", "cribrate"); git(root, "commit", "-qm", "code")
    steps = {"reg": ("reg.md", "rule: FAIL if attack >= base\n---\n"), "data": ("data.csv", "m,attack,base\n10,3,5\n20,7,9\n")}
    for s in order:
        (root / steps[s][0]).write_text(steps[s][1])
        git(root, "add", steps[s][0]); git(root, "commit", "-qm", s)


def test_empirical_path(tmp_path):
    empirical(tmp_path)
    assert cli(tmp_path, "run") == 0
    assert all(status(tmp_path, i)["status"] == "pass" for i in "krx")
    (tmp_path / "reg.md").write_text("rule: FAIL if attack > base\n---\nresults\n")
    git(tmp_path, "commit", "-qam", "edit rule")
    cli(tmp_path, "run")
    assert "edited after registration" in status(tmp_path)["summary"]


def test_results_before_registration_and_wrong_verdict_and_stale_data(tmp_path):
    empirical(tmp_path, order=("data", "reg"))
    cli(tmp_path, "run", "--only", "k")
    assert status(tmp_path)["status"] == "fail"
    b = tmp_path / "b"
    empirical(b)
    (b / "data.csv").write_text("m,attack,base\n10,3,5\n20,9,9\n")
    git(b, "commit", "-qam", "new data")
    cli(b, "run")
    assert "computed verdict FAIL" in status(b, "r")["summary"]          # the text still claims SURVIVES
    assert "committed 9, regenerated 7" in status(b, "x")["summary"]     # and the data are not what the code writes


def test_rule_that_cannot_fail_is_vacuous(tmp_path):
    empirical(tmp_path)
    f = tmp_path / "cribrate/claims/c.yml"
    f.write_text(f.read_text().replace("any(r['attack'] >= r['base'] for r in runs)", "len(runs) == 0"))
    cli(tmp_path, "run", "--only", "r")
    assert status(tmp_path, "r")["status"] == "vacuous"


ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1</id>
<title>Decoded Quantum Interferometry</title><summary>We introduce a quantum algorithm for
optimization that reduces the problem to decoding of classical codes.</summary></entry></feed>"""


def test_citation(tmp_path):
    claim = """
        id: c
        title: T
        kind: literature
        statement: S.
        checks:
          - id: k
            type: citation
            sources:
              - id: "arXiv:1"
                title: "TITLE"
                says: "reduces optimization to decoding"
                quote: "QUOTE"
    """
    def run(title, quote, feed=ATOM):
        p = make(tmp_path, claim.replace("TITLE", title).replace("QUOTE", quote))
        for f in (tmp_path / ".cribrate/sources").glob("*"):
            f.unlink()
        return cite.citation(p, p.claim("c"), p.claim("c").check("k"), get=lambda url: feed.encode())

    good = run("Decoded quantum interferometry", "reduces the problem to decoding of classical codes")
    assert good["status"] == "escalated" and "support what is attributed" in good["escalations"][0]["question"]
    assert good["escalations"][0]["minutes"] == 0.5
    assert run("A different paper entirely", "reduces the problem to decoding of classical codes")["status"] == "fail"
    assert "Open it" in run("Decoded quantum interferometry", "a sentence that is not in the abstract at all")["escalations"][0]["question"]
    assert run("Decoded quantum interferometry", "x", feed="<feed xmlns='http://www.w3.org/2005/Atom'/>")["status"] == "fail"


def test_mutants():
    src = 'def f(a, b):\n    """doc with < and 3"""\n    # comment 5 <\n    if a <= b + 1:\n        return a\n    return b - a\n'
    ms = mutate.mutants("f.py", src)
    assert {(m.line, m.old, m.new) for m in ms} == {(4, "<=", "<"), (4, "+", "-"), (4, "1", "2"), (6, "-", "+")}
    assert "a < b + 1" in ms[0].apply(src)
    lean = "theorem t (h : ∀ n, n ≤ k) : a → b := fun x => x\n"
    assert {(m.old, m.new) for m in mutate.mutants("t.lean", lean)} == {("∀", "∃"), ("≤", "<")}


def test_lower_bound():
    assert stats.lower_bound(0, 5) == 0
    assert abs(stats.lower_bound(5, 5) - 0.05 ** (1 / 5)) < 1e-6
    assert abs(stats.lower_bound(14, 14) - 0.8074) < 1e-3
    assert stats.lower_bound(2, 4) < 0.1


def test_audit_and_cli_basics(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("cribrate.cli.REGISTRY", tmp_path / "reg")
    root = tmp_path / "p"
    root.mkdir()
    assert cli(root, "init") == 0
    for kind in ("theorem-formal", "theorem-prose", "empirical", "computational", "literature"):
        assert cli(root, "new", kind, "--kind", kind) == 0
    assert len(Project(root).claims) == 5                         # every starter file parses
    (root / "cribrate/claims").joinpath("theorem-prose.yml").write_text(textwrap.dedent("""
        id: c
        title: T
        kind: theorem-prose
        statement: S.
        checks: [{id: k, type: reading, establishes: derivation, files: [p.md]}]
    """))
    for k in ("theorem-formal", "empirical", "computational", "literature"):
        (root / f"cribrate/claims/{k}.yml").unlink()
    (root / "p.md").write_text("a proof\n")
    cli(root, "run")
    assert cli(root, "inbox", "--all") == 0 and "a person" not in capsys.readouterr().err
    key = Project(root).inbox()[0]["key"]
    assert cli(root, "accept", key[:6]) == 2                      # no reason given
    assert cli(root, "accept", key[:6], "--note", "read it", "--by", "Ada") == 0
    assert cli(root, "audit", "c", "--agree", "--by", "Ada") == 2  # not signed yet
    assert cli(root, "sign", "c", "--by", "Ada") == 0
    assert cli(root, "audit") == 0 and cli(root, "audit", "c", "--agree", "--by", "Grace") == 0
    assert cli(root, "report") == 0
    assert "1 of 1 audited claims agreed (true agreement rate at least 5%" in capsys.readouterr().out


def test_answers_lapse_when_the_statement_or_kind_changes(tmp_path):
    claim = """
        id: c
        title: T
        kind: theorem-prose
        statement: For all n, P(n).
        checks:
          - {id: k, type: reading, establishes: derivation, files: [proof.md]}
    """
    p = make(tmp_path, claim, {"proof.md": "a proof\n"})
    cli(tmp_path, "run")
    p.decide(p.inbox()[0]["key"], "accept", "Ada", "2026-01-01", note="read")
    p.sign("c", "Ada", "2026-01-01")
    f = tmp_path / "cribrate/claims/c.yml"
    f.write_text(f.read_text().replace("P(n).", "Q(n)."))          # the proof file is untouched
    cli(tmp_path, "run")
    q = Project(tmp_path)
    assert len(q.inbox()) == 1 and q.stage(q.claim("c")) == "open"  # the old answer was about another statement
    q.decide(q.inbox()[0]["key"], "accept", "Ada", "2026-01-02", note="read again")
    before = q.claim_digest(q.claim("c"))
    f.write_text(f.read_text().replace("derivation", "fidelity").replace("theorem-prose", "computational"))
    cli(tmp_path, "run")
    r = Project(tmp_path)
    assert r.claim_digest(r.claim("c")) != before and len(r.inbox()) == 1


def test_unknown_options_and_escaping_paths_are_errors(tmp_path):
    with pytest.raises(CribrateError, match="unknown option"):
        make(tmp_path, COMP.replace("mutate: [code/f.py]", "mutat: [code/f.py]"), CODE)
    p = make(tmp_path / "b", """
        id: c
        title: T
        kind: theorem-prose
        statement: S.
        checks: [{id: k, type: reading, establishes: derivation, files: [../../etc/passwd]}]
    """)
    with pytest.raises(CribrateError, match="leaves the project"):
        p.check_digest(p.claim("c"), p.claim("c").check("k"))


def test_rule_expressions_cannot_run_code():
    from cribrate.checks.deterministic import _verdict, compile_rule
    env = {"runs": [{"a": 1, "b": 2}, {"a": 5, "b": 2}]}
    assert _verdict({"rules": [{"name": "F", "when": "any(r['a'] > mean([s['b'] for s in runs]) for r in runs)"}]}, env)[0] == "F"
    for bad in ("__import__('os').system('true')", "runs.__class__", "(lambda: 1)()", "open('x')",
                "[c for c in ().__class__.__mro__]"):
        with pytest.raises(CribrateError):
            compile_rule(bad, {"runs"})


def test_commands_do_not_see_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent")
    monkeypatch.setenv("MY_API_TOKEN", "s3cret")
    claim = """
        id: c
        title: T
        kind: computational
        statement: S.
        checks:
          - {id: k, type: command, files: [x.txt],
             run: 'test -z "$SSH_AUTH_SOCK" && test -z "$MY_API_TOKEN" && test -n "$HOME"'}
    """
    p = make(tmp_path, claim, {"x.txt": "x"})
    assert cli(tmp_path, "run") == 0 and status(tmp_path)["status"] == "pass"
    assert any("tied only to" in c for c in p.choices(p.claim("c")))


def test_a_run_that_overlaps_an_edit_is_not_recorded(tmp_path):
    claim = """
        id: c
        title: T
        kind: computational
        statement: S.
        checks:
          - {id: k, type: command, files: [x.txt], run: "echo changed >> x.txt"}
    """
    make(tmp_path, claim, {"x.txt": "x"})
    assert cli(tmp_path, "run") == 1 and status(tmp_path)["status"] == "pending"
