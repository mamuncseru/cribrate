"""Gaps found while preparing the CRT-DQI case study: numbers quoted in
LaTeX (G2), Lean witnesses that do not use the theorem (G4), PYTHONPATH in
the environment (G5), the time report (G6) and `next --minutes` (G14)."""

import json
import os
import shutil
import textwrap

import pytest

from cribrate.checks.deterministic import tex_number, tex_uncomment
from cribrate.checks.lean import witness_use
from cribrate.cli import main, pythonpath_warnings
from cribrate.model import Project


@pytest.fixture(autouse=True)
def nobody(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr("cribrate.signing.IDENTITY", home / "identity.json")
    monkeypatch.setattr("cribrate.cli.REGISTRY", home / "projects")
    for name in ("CRIBRATE_KEY", "CRIBRATE_NAME"):
        monkeypatch.delenv(name, raising=False)


def make(root, claim, files=None):
    (root / "cribrate/claims").mkdir(parents=True, exist_ok=True)
    (root / "cribrate.yml").write_text("project: t\n", encoding="utf-8")
    (root / "cribrate/claims/c.yml").write_text(textwrap.dedent(claim), encoding="utf-8")
    for name, text in (files or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(textwrap.dedent(text), encoding="utf-8")
    return Project(root)


def cli(root, *argv):
    old = os.getcwd()
    os.chdir(root)
    try:
        return main(list(argv))
    finally:
        os.chdir(old)


# ----------------------------- G2: values in LaTeX -----------------------------

@pytest.mark.parametrize("text, tex", [
    ("1,304", "about $1{,}304$ gates"), ("1,304", r"1\,304"), ("1,304", "1~304"), ("1,304", r"1{\,}304"),
    ("1,304", r"\num{1304}"), ("1,304", r"\num[group-separator={,}]{1,304}"), ("1,304", r"1\thinspace 304"),
    ("0.207", "$0.207$"), ("2.1", "2{.}1"), ("18%", r"18\%"), ("-0.5", "$-0.5$"), ("4,600", "4{,}600."),
])
def test_latex_renderings_of_a_number_are_found(text, tex):
    assert tex_number(text).search(tex)


@pytest.mark.parametrize("text, tex", [
    ("1,304", "21{,}304"), ("1,304", "1{,}3045"), ("0.207", "10.207"), ("304", "1{,}304"), ("0.20", "0.207"),
    ("1,304", "1304"),               # outside \num, the grouping is part of what the text quotes
])
def test_a_number_inside_a_longer_one_is_not_found(text, tex):
    assert not tex_number(text).search(tex)


def test_latex_comments_are_ignored():
    assert not tex_number("1,304").search(tex_uncomment("cost % was 1{,}304\n"))
    assert tex_number("18%").search(tex_uncomment(r"rate 18\% % comment" + "\n"))


TEX_CLAIM = """
    id: c
    title: T
    kind: computational
    statement: The table gives 1,304 gates.
    waive: {fidelity: "test fixture"}
    checks:
      - id: v
        type: values
        values:
          - {text: "1,304", json: out.json, key: gates, format: "{:,}", in: [paper.tex], near: gates}
"""


def test_values_check_matches_latex_in_tex_files(tmp_path):
    make(tmp_path, TEX_CLAIM, {"out.json": '{"gates": 1304}\n',
                               "paper.tex": "% draft: 1,305\nWe need $1{,}304$ gates.\n"})
    assert cli(tmp_path, "run") == 0
    p = Project(tmp_path)
    assert p.state(p.claim("c"))["checks"]["v"]["status"] == "pass"
    (tmp_path / "paper.tex").write_text("We need $1{,}305$ gates.  % was 1,304\n", encoding="utf-8")
    assert cli(tmp_path, "run") == 1
    p = Project(tmp_path)
    assert "does not occur in paper.tex" in p.state(p.claim("c"))["checks"]["v"]["summary"]


def test_markdown_matching_outside_math_is_unchanged(tmp_path):
    # LaTeX forms count in .tex files and, since run 1 of the case study, inside math spans of
    # other files (tests/test_run1_limits.py); outside math, Markdown is matched literally.
    make(tmp_path, TEX_CLAIM.replace("paper.tex", "paper.md"),
         {"out.json": '{"gates": 1304}\n', "paper.md": "We need 1{,}304 gates.\n"})
    assert cli(tmp_path, "run") == 1


# ------------------------- G4: witnesses use the theorem -------------------------

def test_witness_use_from_probe_output():
    out = "CRIBRATE-REACH 0: .\nCRIBRATE-REACH 1: 0 1.\n"
    assert witness_use(out, ["a", "b"], ["w"]) == []
    bad = witness_use(out, ["a", "b"], ["w", "v"])
    assert len(bad) == 1 and "witness v does not use a or b" in bad[0]
    bad = witness_use("CRIBRATE-REACH 0: 1.\n", ["a", "b"], ["w"])
    assert bad == ["no witness uses b, so nothing shows that its hypotheses can hold together"]
    assert "could not tell" in witness_use("", ["a"], ["w"])[0]


LEAN_FILES = {
    "formal/lakefile.toml": 'name = "t"\ndefaultTargets = ["T"]\n[[lean_lib]]\nname = "T"\n',
    "formal/T.lean": "import T.Basic\n",
    "formal/T/Basic.lean": """\
        namespace T
        theorem main (n : Nat) (h : 0 < n) : 0 < n * n := Nat.mul_pos h h
        theorem helper : 0 < 3 * 3 := main 3 (by decide)
        theorem uses : True := by
          have _ := helper
          trivial
        theorem vacuous : True := trivial
        end T
        """,
}
LEAN_CLAIM = """
    id: c
    title: T
    kind: theorem-formal
    statement: The square of a positive number is positive.
    waive: {statement: "test fixture"}
    checks:
      - {id: k, type: lean, dir: formal, module: T, theorems: [T.main], witnesses: [WITNESS]}
"""


@pytest.mark.skipif(not shutil.which("lake"), reason="needs a Lean toolchain")
@pytest.mark.parametrize("witness, ok", [("T.uses", True), ("T.vacuous", False)])
def test_lean_witness_must_use_the_theorem(tmp_path, witness, ok):
    make(tmp_path, LEAN_CLAIM.replace("WITNESS", witness), LEAN_FILES)
    if os.environ.get("CRIBRATE_TEST_LEAN_TOOLCHAIN"):            # for machines where elan has no default toolchain
        (tmp_path / "formal/lean-toolchain").write_text(os.environ["CRIBRATE_TEST_LEAN_TOOLCHAIN"] + "\n")
    assert cli(tmp_path, "run") == (0 if ok else 1)
    p = Project(tmp_path)
    st = p.state(p.claim("c"))
    if ok:
        assert st["checks"]["k"]["status"] == "pass" and st["needs"]["assumptions"]["done"]
    else:
        assert st["checks"]["k"]["status"] == "fail" and not st["needs"]["assumptions"]["done"]
        assert "witness T.vacuous does not use T.main" in st["checks"]["k"]["summary"]
    assert not list((tmp_path / "formal").glob("CribrateProbe*"))


# ------------------------------ G5: PYTHONPATH ------------------------------

def test_pythonpath_is_recorded_with_results(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([".", str(tmp_path)]))
    make(tmp_path, TEX_CLAIM, {"out.json": '{"gates": 1304}\n', "paper.tex": "$1{,}304$ gates\n"})
    cli(tmp_path, "run")
    p = Project(tmp_path)
    env = p.state(p.claim("c"))["checks"]["v"]["results"][0]["body"]["env"]
    assert env["pythonpath"] == os.pathsep.join([".", str(tmp_path)])
    monkeypatch.delenv("PYTHONPATH")
    assert "pythonpath" not in p.env_info()


def test_lint_warns_about_relative_pythonpath(tmp_path, monkeypatch, capsys):
    absolute = str(tmp_path)
    assert pythonpath_warnings({"PYTHONPATH": absolute}) == []
    assert pythonpath_warnings({}) == []
    for value, shown in [(".", "."), (os.pathsep.join([absolute, "src"]), "src"),
                         (os.pathsep + absolute, "(empty: the current folder)")]:
        w = pythonpath_warnings({"PYTHONPATH": value})
        assert len(w) == 1 and shown in w[0] and absolute not in w[0]
    make(tmp_path, TEX_CLAIM, {"out.json": "{}\n", "paper.tex": "\n"})
    monkeypatch.setenv("PYTHONPATH", ".")
    assert cli(tmp_path, "lint") == 0                 # a warning, not an error
    assert "PYTHONPATH contains ." in capsys.readouterr().out


# ------------------------- G6: time, and G14: next --minutes -------------------------

READINGS = """
    id: c
    title: T
    kind: theorem-prose
    statement: It follows.
    checks:
      - {id: short, type: reading, establishes: derivation, minutes: 5, files: [a.md]}
      - {id: long, type: reading, establishes: derivation, minutes: 30, files: [b.md]}
"""


def test_next_offers_only_what_fits(tmp_path, monkeypatch, capsys):
    make(tmp_path, READINGS, {"a.md": "one\n", "b.md": "two\n"})
    cli(tmp_path, "run")
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    asked = []
    typed = iter(["y", "read it"])
    monkeypatch.setattr("builtins.input", lambda prompt="": asked.append(prompt) or next(typed))
    monkeypatch.setenv("CRIBRATE_NAME", "Ada")
    assert cli(tmp_path, "next", "--minutes", "10") == 0
    out = capsys.readouterr().out
    assert "1 answer recorded" in out and "1 question would not fit in 10 min" in out
    p = Project(tmp_path)
    states = {q["check"]: q["state"] for q in p.state(p.claim("c"))["questions"]}
    assert states == {"short": "yes", "long": "open"}
    assert cli(tmp_path, "next", "--minutes", "10") == 0
    assert "No question fits in 10 min" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli(tmp_path, "next", "--minutes", "30") == 0                 # now it fits, and is shown
    assert "1 of 1" in capsys.readouterr().out


def test_time_report(tmp_path, capsys):
    make(tmp_path, READINGS, {"a.md": "one\n", "b.md": "two\n"})
    cli(tmp_path, "run")
    p = Project(tmp_path)
    p.answer("c#1", "it does", "checked", by="Ada", seconds=40)
    p.answer("c#2", "it does", "checked", by="Ada")              # no time given
    capsys.readouterr()
    assert cli(tmp_path, "report", "--json") == 0
    t = json.loads(capsys.readouterr().out)["time"]
    c = t["claims"][0]
    assert t["schema"] == 1 and c["id"] == "c" and c["stage"] == "ready"
    assert c["checks"] == dict(total=2, settled_by_machine=0, settled_with_a_person=2, waiting_for_a_person=0,
                               not_settled=0)
    assert c["questions"] == dict(total=2, decided=2, unsure=0, conflict=0, open=0, reached_a_person=2)
    assert c["person"]["answer_seconds"] == 40 and c["person"]["reading_seconds"] == 40
    assert c["person"]["answers"] == 2 and c["person"]["answers_untimed"] == 1
    assert set(c["machine"]["seconds_by_type"]) == {"reading"} and c["machine"]["runs"] == 2
    Project(tmp_path).sign("c", minutes=7, by="Ada")
    assert cli(tmp_path, "report", "--json") == 0
    t = json.loads(capsys.readouterr().out)["time"]
    assert t["total"]["person"]["signing_minutes"] == 7 and t["total"]["person"]["signatures"] == 1
    assert t["total"]["checks"]["total"] == 2
    assert cli(tmp_path, "report") == 0
    out = capsys.readouterr().out
    assert "## Time" in out and "40 s (40 s), 1 untimed | 7 min |" in out
    assert cli(tmp_path, "brief", "c") == 0
    assert "2 question(s) reached a person, 40 s measured (1 answer(s) untimed); 0 open" in capsys.readouterr().out
