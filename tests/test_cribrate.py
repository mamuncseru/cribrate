import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

from cribrate import mutate, signing, stats
from cribrate.checks import cite
from cribrate.cli import main
from cribrate.model import CribrateError, Project
from cribrate.store import Store, record_id

# Forward slashes: a Windows path such as C:\hostedtoolcache\... is not valid inside
# double-quoted YAML (\h is an escape), and bash accepts either separator.
PY = Path(sys.executable).as_posix()


@pytest.fixture(autouse=True)
def nobody(tmp_path_factory, monkeypatch):
    """No identity and no project registry from the machine running the tests."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr("cribrate.signing.IDENTITY", home / "identity.json")
    monkeypatch.setattr("cribrate.cli.REGISTRY", home / "projects")
    monkeypatch.delenv("CRIBRATE_KEY", raising=False)
    monkeypatch.delenv("CRIBRATE_NAME", raising=False)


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
    return p.state(p.claim("c"))["checks"][check]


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
    st = p.state(c)["checks"]
    assert st["v"]["status"] == "pass" and st["d"]["status"] == "pass"
    # the tests use one input, so some variants of f survive and are put to a person
    assert st["k"]["status"] == "ask" and st["k"]["questions"]
    assert p.stage(c) == "open" and cli(tmp_path, "check") == 1
    with pytest.raises(CribrateError):
        p.sign("c", by="Ada")
    with pytest.raises(CribrateError, match="whose name"):       # nobody is configured on this machine
        p.answer("c#1", "harmless", "a reason")
    for e in p.inbox():
        with pytest.raises(CribrateError, match="needs a reason"):
            p.answer(e["ref"], "harmless", by="Ada")
        p.answer(e["ref"], "harmless", "covered by the differential check", by="Ada")
    assert p.stage(c) == "ready" and cli(tmp_path, "check", "--strict") == 1      # public, not signed
    p.sign("c", minutes=6, by="Ada")
    assert p.stage(c) == "signed" and cli(tmp_path, "check", "--strict") == 0
    assert cli(tmp_path, "brief", "c") == 0 and cli(tmp_path, "report") == 0 and cli(tmp_path, "status") == 0
    out = capsys.readouterr().out
    assert "independent recomputation" in out and "Ada (author, unsigned name)" in out and "No audits recorded" in out
    assert "typed, not signed" in out and "Next: nothing to do" in out


def test_everything_lapses_when_content_changes(tmp_path):
    p = make(tmp_path, COMP, CODE)
    cli(tmp_path, "run")
    for e in p.inbox():
        p.answer(e["ref"], "yes", "ok", by="Ada")
    p.sign("c", by="Ada")
    f = tmp_path / "code/ref.py"
    f.write_text(f.read_text() + "# a comment\n")
    p = Project(tmp_path)
    # a command depends on the whole project unless `files` narrows it
    assert status(tmp_path, "d")["status"] == "out of date" and status(tmp_path, "k")["status"] == "out of date"
    assert "code/ref.py changed" in status(tmp_path, "k")["summary"]             # and says what changed
    st = p.state(p.claim("c"))
    assert st["stage"] == "open" and "code/ref.py changed" in st["lapsed"][0]["why"] and cli(tmp_path, "check") == 1
    cli(tmp_path, "run")
    q = Project(tmp_path)
    assert q.stage(q.claim("c")) == "ready"                      # checks pass again, the signature does not carry over
    f.write_text(f.read_text().replace("# a comment\n", ""))
    assert Project(tmp_path).stage(q.claim("c")) == "signed"     # the signed content is back: so is the signature


def test_decisions_survive_edits_elsewhere(tmp_path):
    p = make(tmp_path, COMP, CODE)
    cli(tmp_path, "run")
    for e in p.inbox():
        p.answer(e["key"][:12], "yes", "ok", by="Ada")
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
    p.answer("c#1", "matters", by="Ada")
    assert status(tmp_path)["status"] == "fail" and cli(tmp_path, "check") == 1
    Project(tmp_path).answer("c#1", "unsure", "taking it back", by="Ada")        # a later record replaces the answer
    q = Project(tmp_path)
    assert status(tmp_path)["status"] == "ask" and q.inbox()[-1]["state"] == "unsure"
    assert "set aside as unsure" in __import__("cribrate.cli").cli.brief(q, q.claim("c"))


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
    assert p.state(c)["needs"]["derivation"]["checks"] == [] and "nothing establishes `derivation`" in p.state(c)["blockers"]
    with pytest.raises(CribrateError):
        make(tmp_path / "w", claim + "    waive: {derivation: ''}\n")
    q = make(tmp_path / "x", claim + "    waive: {derivation: 'exercise'}\n")
    assert q.narrowed(q.claim("c")) == ["`derivation` is skipped, with the reason: exercise"]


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
    p = Project(tmp_path)
    (item,) = p.inbox()
    assert "lines 2-3" in item["context"]
    assert item["ref"] == "c#1" and item["answers"] == ["it does", "it does not"] and item["look"] == [["proof.md", 2]]
    p.answer("c#1", "it-does", "read both steps", by="Ada")
    p.sign("c", by="Ada")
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
    assert good["status"] == "ask" and "support what is attributed" in good["questions"][0]["question"]
    assert good["questions"][0]["minutes"] == 0.5 and good["questions"][0]["answers"] == ["supports", "does not"]
    assert run("A different paper entirely", "reduces the problem to decoding of classical codes")["status"] == "fail"
    assert "Open it" in run("Decoded quantum interferometry", "a sentence that is not in the abstract at all")["questions"][0]["question"]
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


def test_audit_and_cli_basics(tmp_path, capsys):
    root = tmp_path / "p"
    root.mkdir()
    assert cli(root, "init") == 0
    for kind in ("theorem-formal", "theorem-prose", "empirical", "computational", "literature"):
        assert cli(root, "new", kind, "--kind", kind) == 0
    assert len(Project(root).claims) == 5                         # every starter file parses
    (root / "cribrate/claims").joinpath("theorem-prose.yml").write_text(textwrap.dedent("""
        id: theorem-prose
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
    assert cli(root, "accept", "x") == 2                          # the old command says what replaced it
    assert cli(root, "next") == 0 and "theorem-prose#1" in capsys.readouterr().out   # not a terminal: shows, does not ask
    assert cli(root, "answer", "theorem-prose#1", "yes") == 2     # no reason given
    assert cli(root, "answer", "theorem-prose#1", "maybe", "-m", "x") == 2
    assert cli(root, "answer", "theorem-prose#1", "yes", "-m", "read it", "--by", "Ada") == 0
    assert cli(root, "audit", "theorem-prose", "--agree", "--by", "Ada") == 2  # not signed yet
    assert cli(root, "identity", "--name", "Ada") == 0
    assert cli(root, "sign", "theorem-prose") == 0
    assert cli(root, "audit") == 0 and cli(root, "audit", "theorem-prose", "--agree", "--by", "Grace") == 0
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
    p.answer("c#1", "yes", "read", by="Ada")
    p.sign("c", by="Ada")
    f = tmp_path / "cribrate/claims/c.yml"
    f.write_text(f.read_text().replace("P(n).", "Q(n)."))          # the proof file is untouched
    cli(tmp_path, "run")
    q = Project(tmp_path)
    assert len(q.inbox()) == 1 and q.stage(q.claim("c")) == "open"  # the old answer was about another statement
    q.answer("c#1", "yes", "read again", by="Ada")
    before = q.state(q.claim("c"))["digest"]
    f.write_text(f.read_text().replace("derivation", "fidelity").replace("theorem-prose", "computational"))
    cli(tmp_path, "run")
    r = Project(tmp_path)
    assert r.state(r.claim("c"))["digest"] != before and len(r.inbox()) == 1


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
        p.subject(p.claim("c"), p.claim("c").check("k"))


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
    assert any("tied only to" in c for c in p.narrowed(p.claim("c")))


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
    assert cli(tmp_path, "run") == 2 and status(tmp_path)["status"] == "pending"    # an error, not a verdict


# ----------------------------- records and identity -----------------------------

PROSE = """
    id: c
    title: T
    kind: theorem-prose
    public: true
    statement: For all n, P(n).
    checks:
      - {id: k, type: reading, establishes: derivation, files: [proof.md]}
"""


def keypair(path, kind="ed25519"):
    from cryptography.hazmat.primitives import serialization as S
    from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
    key = ed25519.Ed25519PrivateKey.generate() if kind == "ed25519" else rsa.generate_private_key(65537, 2048)
    path.write_bytes(key.private_bytes(S.Encoding.PEM, S.PrivateFormat.OpenSSH, S.NoEncryption()))
    pub = key.public_key().public_bytes(S.Encoding.OpenSSH, S.PublicFormat.OpenSSH).decode()
    path.with_name(path.name + ".pub").write_text(pub + "\n")
    return pub


def test_signatures_round_trip_and_reject_changes(tmp_path):
    for kind in ("ed25519", "rsa"):
        pub = keypair(tmp_path / kind, kind)
        sig = signing.sign(b"content", tmp_path / kind)
        assert signing.verify(b"content", sig) == signing.public_blob(pub)
        with pytest.raises(signing.SigningError, match="does not match"):
            signing.verify(b"content.", sig)
    import base64
    raw = base64.b64decode("".join(sig.splitlines()[1:-1])).replace(signing._s(signing.NAMESPACE), signing._s(b"git"))
    with pytest.raises(signing.SigningError, match="something else"):
        signing.verify(b"content", "-----BEGIN SSH SIGNATURE-----\n" + base64.b64encode(raw).decode()
                       + "\n-----END SSH SIGNATURE-----")
    with pytest.raises(signing.SigningError):
        signing.verify(b"content", "-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----")


def test_only_enrolled_keys_count_and_nobody_signs_for_another(tmp_path, monkeypatch, capsys):
    make(tmp_path, PROSE, {"proof.md": "a proof\n"})
    ada, eve = keypair(tmp_path / "ada"), keypair(tmp_path / "eve")
    (tmp_path / "cribrate/signers").write_text(f"# who may answer and sign\nAda {ada}\n")
    cli(tmp_path, "run")
    with pytest.raises(CribrateError, match="only signed records"):          # a typed name is not enough here
        Project(tmp_path).answer("c#1", "yes", "read", by="Ada")
    monkeypatch.setenv("CRIBRATE_NAME", "Ada")
    monkeypatch.setenv("CRIBRATE_KEY", str(tmp_path / "eve"))
    with pytest.raises(CribrateError, match="is not in cribrate/signers"):   # Eve's key, Ada's name
        Project(tmp_path).answer("c#1", "yes", "read")
    monkeypatch.setenv("CRIBRATE_KEY", str(tmp_path / "ada"))
    p = Project(tmp_path)
    rec = p.answer("c#1", "yes", "read")
    p.sign("c")
    assert p.stage(p.claim("c")) == "signed" and p.state(p.claim("c"))["signed"][0]["how"] == "signed"
    assert cli(tmp_path, "verify") == 0 and signing.fingerprint(signing.public_blob(ada)) in capsys.readouterr().out

    # Eve writes records by hand: unsigned in Ada's name, and signed with her own key in Ada's name.
    store = Store(tmp_path / "cribrate/records")
    forged = dict({k: v for k, v in rec.items() if k not in ("id", "sig", "ref")},
                  body=dict(rec["body"], answer="no", word="it does not"), supersedes=[rec["id"]])
    store.add(forged)
    from cribrate.store import payload
    store.add(dict(forged, at="2030-01-01T00:00:00Z", sig=signing.sign(payload(dict(forged, at="2030-01-01T00:00:00Z")), tmp_path / "eve")))
    q = Project(tmp_path)
    st = q.state(q.claim("c"))
    assert st["stage"] == "signed" and len(st["problems"]) == 2              # neither counts, both are reported
    assert cli(tmp_path, "verify") == 1 and cli(tmp_path, "check") == 1

    # A reader who trusts a different set of keys sees no valid signature at all.
    (tmp_path / "mine").write_text(f"Eve {eve}\n")
    r = Project(tmp_path, signers=tmp_path / "mine")
    assert r.stage(r.claim("c")) == "open"

    # Changing a record on disk is detected: its name is the hash of its content.
    path = next((tmp_path / "cribrate/records/c").glob(f"*/{rec['id']}.json"))
    path.write_text(path.read_text().replace('"read"', '"read carefully"'))
    s = Project(tmp_path)
    assert any("altered" in x for x in s.state(s.claim("c"))["problems"]) and s.stage(s.claim("c")) == "open"


def test_records_merge_as_a_set_and_opposite_answers_conflict(tmp_path):
    make(tmp_path, PROSE, {"proof.md": "a proof\n"})
    cli(tmp_path, "run")
    a, b = Project(tmp_path), Project(tmp_path)
    b.state(b.claim("c"))                                         # both look before either answers, as on two branches
    a.answer("c#1", "yes", "fine", by="Ada")
    b.answer("c#1", "no", by="Grace")
    p = Project(tmp_path)
    st = p.state(p.claim("c"))
    assert st["questions"][0]["state"] == "conflict" and st["checks"]["k"]["status"] == "fail"
    assert "opposite answers" in st["checks"]["k"]["summary"]
    p.answer("c#1", "yes", "we talked; Grace's point is covered by step 2", by="Grace")
    assert Project(tmp_path).stage(p.claim("c")) == "ready"
    # removing a record a signature covers breaks the signature
    q = Project(tmp_path)
    sig = q.sign("c", by="Ada")
    assert len(sig["body"]["covers"]) == 2 and q.stage(q.claim("c")) == "signed"
    q.retract("c", by="Ada")
    assert Project(tmp_path).stage(q.claim("c")) == "ready"
    q = Project(tmp_path)
    sig = q.sign("c", by="Ada")
    victim = [i for i in sig["body"]["covers"] if q.store.all("c") and
              next(r for r in q.store.all("c") if r["id"] == i)["kind"] == "result"][0]
    next((tmp_path / "cribrate/records/c").glob(f"*/{victim}.json")).unlink()
    r = Project(tmp_path)
    st = r.state(r.claim("c"))
    assert st["stage"] == "open" and "no longer in the repository" in st["lapsed"][0]["why"]


def test_json_lint_and_help_for_assistants(tmp_path, capsys):
    import json
    make(tmp_path, PROSE, {"proof.md": "a proof\n"})
    assert cli(tmp_path, "lint") == 0
    cli(tmp_path, "run")
    capsys.readouterr()
    assert cli(tmp_path, "status", "--json") == 0
    d = json.loads(capsys.readouterr().out)
    assert d["claims"][0]["state"] == "ask" and d["claims"][0]["questions"][0]["id"] == "c#1"
    assert cli(tmp_path, "inbox", "--json") == 0
    assert json.loads(capsys.readouterr().out)[0]["answers"] == ["it does", "it does not", "unsure"]
    assert cli(tmp_path, "check", "--json") == 1 and json.loads(capsys.readouterr().out)["questions_waiting"] == 1
    f = tmp_path / "cribrate/claims/c.yml"
    good = f.read_text()
    f.write_text(good.replace("files: [proof.md]", "files: [proof.md], minuts: 3"))
    assert cli(tmp_path, "lint") == 2 and "c.yml:8" in capsys.readouterr().out      # file, line, and what is allowed
    assert cli(tmp_path, "status") == 0                                              # still usable with a broken file
    f.write_text(good.replace("files: [proof.md]", "files: [nowhere.md]"))
    assert cli(tmp_path, "lint") == 2 and "nowhere.md" in capsys.readouterr().out
    f.write_text(good.replace("kind: theorem-prose", "kind: empirical"))
    assert cli(tmp_path, "lint") == 2 and "nothing establishes `execution`" in capsys.readouterr().out
    f.write_text(good)
    assert cli(tmp_path, "agents", "--write", "AGENTS.md") == 0 and cli(tmp_path, "agents", "--write", "AGENTS.md") == 0
    text = (tmp_path / "AGENTS.md").read_text()
    assert text.count("cribrate:begin") == 1 and "must never" in text
    assert cli(tmp_path, "words") == 0 and cli(tmp_path) == 0


def test_one_run_at_a_time_and_environment_is_recorded(tmp_path):
    p = make(tmp_path, PROSE, {"proof.md": "a proof\n"})
    with p.lock():
        assert cli(tmp_path, "run") == 2
    assert cli(tmp_path, "run") == 0
    q = Project(tmp_path)
    res = q.state(q.claim("c"))["checks"]["k"]["results"][0]
    assert res["body"]["env"]["python"] and res["schema"] == 1 and record_id(res) == res["id"]
    (tmp_path / "cribrate.yml").write_text("project: t\nsetup: 'true'\n")
    r = Project(tmp_path)
    s = r.state(r.claim("c"))["checks"]["k"]
    assert s["status"] == "ask" and s["env_changed"]              # reported, and the result still stands
    (tmp_path / "cribrate.yml").write_text("schema: 99\n")
    with pytest.raises(CribrateError, match="Upgrade"):
        Project(tmp_path)


LEAN = {
    "formal/lakefile.toml": 'name = "t"\ndefaultTargets = ["T"]\n[[lean_lib]]\nname = "T"\n',
    "formal/T.lean": "theorem two : 1 + 1 = 2 := rfl\ntheorem two_holds : 1 + 1 = 2 ∧ True := ⟨two, trivial⟩\n",
}
LEAN_CLAIM = """
    id: c
    title: T
    kind: theorem-formal
    statement: One plus one is two.
    waive: {statement: "test fixture"}
    checks:
      - {id: k, type: lean, dir: formal, module: T, theorems: [two], witnesses: [two_holds]}
"""


@pytest.mark.skipif(not __import__("shutil").which("lake"), reason="needs a Lean toolchain")
def test_lean_kernel_check(tmp_path):
    make(tmp_path, LEAN_CLAIM, LEAN)
    if os.environ.get("CRIBRATE_TEST_LEAN_TOOLCHAIN"):            # for machines where elan has no default toolchain
        (tmp_path / "formal/lean-toolchain").write_text(os.environ["CRIBRATE_TEST_LEAN_TOOLCHAIN"] + "\n")
    assert cli(tmp_path, "run") == 0 and status(tmp_path)["status"] == "pass"
    assert "assumptions" in Project(tmp_path).state(Project(tmp_path).claim("c"))["needs"]
    f = tmp_path / "formal/T.lean"
    f.write_text(f.read_text().replace(":= rfl", ":= sorry"))
    assert cli(tmp_path, "run") == 1 and status(tmp_path)["status"] == "fail"


def test_next_walks_through_the_questions(tmp_path, monkeypatch, capsys):
    make(tmp_path, COMP, CODE)
    cli(tmp_path, "run")
    n = len(Project(tmp_path).inbox())
    assert n >= 2
    typed = iter(["x", "y", "", "the differential check covers it", "u", ""] + ["s"] * n)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    monkeypatch.setenv("CRIBRATE_NAME", "Ada")
    assert cli(tmp_path, "next") == 0
    out = capsys.readouterr().out
    assert "1 of" in out and "2 answers recorded" in out
    states = [q["state"] for q in Project(tmp_path).state(Project(tmp_path).claim("c"))["questions"]]
    assert states.count("yes") == 1 and states.count("unsure") == 1 and states.count("open") == n - 2
