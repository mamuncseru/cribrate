"""Limits found by the first real verification run (CRT-DQI case study,
run 1).  One section per item; each test was written before its fix."""

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from cribrate.checks import deterministic as det
from cribrate.cli import main
from cribrate.model import CribrateError, Project

PY = Path(sys.executable).as_posix()


@pytest.fixture(autouse=True)
def nobody(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr("cribrate.signing.IDENTITY", home / "identity.json")
    monkeypatch.setattr("cribrate.cli.REGISTRY", home / "projects")
    for name in ("CRIBRATE_KEY", "CRIBRATE_NAME"):
        monkeypatch.delenv(name, raising=False)


def make(root, claim, files=None, config="project: t\n"):
    (root / "cribrate/claims").mkdir(parents=True, exist_ok=True)
    (root / "cribrate.yml").write_text(textwrap.dedent(config), encoding="utf-8")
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


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                   cwd=root, check=True, capture_output=True)


def commit(root, msg="c"):
    git(root, "add", "-A")
    git(root, "commit", "-qm", msg)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()


def check(root, cid="k"):
    p = Project(root)
    return p.state(p.claim("c"))["checks"][cid]


F = """\
    import sys
    def f(n):
        return sum(k for k in range(n) if k % 3 == 0)
    if __name__ == "__main__":
        print(f(int(sys.argv[1])))
    """


# ------------------- 1. helper files under cribrate/ in scratch copies -------------------

HELPER_CLAIM = f"""
    id: c
    title: T
    kind: computational
    statement: The sum of the multiples of 3 below 1000 is 166,833.
    waive: {{fidelity: test}}
    checks:
      - id: k
        type: command
        run: [{PY}, -c, "pass"]
        mutate: [code/f.py]
      - id: v
        type: values
        values:
          - {{text: "166,833", run: [{PY}, cribrate/tools/val.py], format: "{{:,}}"}}
"""
HELPER = """\
    import runpy, sys
    sys.argv = ["f", "1000"]
    runpy.run_path("code/f.py", run_name="__main__")
    """


def test_helper_files_under_cribrate_are_in_the_scratch_copy(tmp_path):
    make(tmp_path, HELPER_CLAIM, {"code/f.py": F, "cribrate/tools/val.py": HELPER})
    git(tmp_path, "init", "-q")
    commit(tmp_path)
    assert cli(tmp_path, "run") == 0
    k = check(tmp_path)
    assert k["status"] in ("pass", "ask") and "5 of 5 single-token variants are noticed" in k["summary"], k["summary"]
    root = Path(det.scratch_copy(Project(tmp_path))[1])
    assert (root / "cribrate/tools/val.py").is_file()
    assert not (root / "cribrate/records").exists()


def test_helper_files_under_cribrate_are_inputs(tmp_path):
    make(tmp_path, HELPER_CLAIM, {"code/f.py": F, "cribrate/tools/val.py": HELPER})
    git(tmp_path, "init", "-q")
    commit(tmp_path)
    cli(tmp_path, "run")
    assert check(tmp_path, "v")["status"] == "pass"
    (tmp_path / "cribrate/tools/val.py").write_text(HELPER + "# changed\n", encoding="utf-8")
    assert check(tmp_path, "v")["status"] == "out of date"
    # cribrate's own state is never an input
    assert not any(n.startswith("cribrate/records/") for n in Project(tmp_path).tree())


# ------------------- 2. per-check launcher and env -------------------

LAUNCH = """\
    import os, subprocess, sys
    os.environ["LAUNCHED"] = "yes"
    sys.exit(subprocess.call(sys.argv[1:]))
    """
SHOW = "import os; print(os.environ.get('LAUNCHED', 'none'), os.environ.get('FOO', 'unset'), os.environ.get('GONE', 'unset'))"


def env_claim(extra=""):
    return f"""
    id: c
    title: T
    kind: computational
    statement: S.
    waive: {{fidelity: test}}
    checks:
      - id: k
        type: command
        run: [{PY}, -c, "{SHOW}"]
        expect: "^$EXPECT$"
{textwrap.indent(textwrap.dedent(extra), ' ' * 8)}"""


@pytest.mark.parametrize("extra, config_extra, expect", [
    ("", "", "yes unset here"),
    ("launcher: []", "", "none unset here"),
    ("launcher: null", "", "none unset here"),
    ("env: {FOO: check}", "env: {FOO: project}\n", "yes check here"),
    ("", "env: {FOO: project, GONE: null}\n", "yes project unset"),
    ("env: {GONE: null}", "", "yes unset unset"),
])
def test_per_check_launcher_and_env(tmp_path, monkeypatch, extra, config_extra, expect):
    monkeypatch.setenv("GONE", "here")
    monkeypatch.delenv("FOO", raising=False)
    config = f"project: t\nlauncher: [{PY}, launch.py]\n" + config_extra
    make(tmp_path, env_claim(extra).replace("$EXPECT$", expect), {"launch.py": LAUNCH}, config)
    assert cli(tmp_path, "run") == 0, check(tmp_path)["summary"]


def test_env_must_be_a_mapping_of_names(tmp_path):
    with pytest.raises(CribrateError, match="env"):
        make(tmp_path, env_claim("env: [FOO]").replace("$EXPECT$", "x"))


def test_git_used_by_cribrate_never_goes_through_a_launcher(tmp_path):
    claim = """
    id: c
    title: T
    kind: empirical
    statement: S.
    waive: {execution: t, analysis: t}
    checks:
      - {id: k, type: git-order, before: reg.md, after: [data.csv]}
    """
    make(tmp_path, claim, {"reg.md": "rule\n"}, "project: t\nlauncher: [no-such-launcher-anywhere]\n")
    git(tmp_path, "init", "-q")
    commit(tmp_path, "reg")
    (tmp_path / "data.csv").write_text("a\n1\n", encoding="utf-8")
    commit(tmp_path, "data")
    assert cli(tmp_path, "run") == 0
    assert check(tmp_path)["status"] == "pass"


@pytest.mark.skipif(not shutil.which("lake"), reason="needs a Lean toolchain")
@pytest.mark.parametrize("own, code", [("", 1), (", launcher: []", 0)])   # 1: the build fails through it
def test_lean_check_with_its_own_launcher(tmp_path, own, code):
    from test_case_study_gaps import LEAN_CLAIM, LEAN_FILES
    claim = LEAN_CLAIM.replace("witnesses: [WITNESS]}", "witnesses: [T.uses]" + own + "}")
    make(tmp_path, claim, LEAN_FILES, f"project: t\nlauncher: [{PY}, -c, 'import sys; sys.exit(9)']\n")
    if os.environ.get("CRIBRATE_TEST_LEAN_TOOLCHAIN"):
        (tmp_path / "formal/lean-toolchain").write_text(os.environ["CRIBRATE_TEST_LEAN_TOOLCHAIN"] + "\n",
                                                         encoding="utf-8")
    assert cli(tmp_path, "run") == code


# ------------------- 3. the environment the child actually gets -------------------

VALUES_RUN = f"""
    id: c
    title: T
    kind: computational
    statement: The answer is 4,242.
    waive: {{fidelity: test}}
    checks:
      - id: v
        type: values
        values:
          - {{text: "4,242", run: [{PY}, -c, "print(4242)"], format: "{{:,}}"}}
"""


def test_unset_pythonpath_is_recorded_and_not_linted(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTHONPATH", ".")
    make(tmp_path, VALUES_RUN, config="project: t\nenv: {PYTHONPATH: null}\n")
    assert cli(tmp_path, "run") == 0
    p = Project(tmp_path)
    env = p.state(p.claim("c"))["checks"]["v"]["results"][0]["body"]["env"]
    assert "pythonpath" not in env
    capsys.readouterr()
    assert cli(tmp_path, "lint") == 0
    assert "PYTHONPATH" not in capsys.readouterr().out


def test_check_env_pythonpath_is_what_is_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", ".")
    make(tmp_path, VALUES_RUN + f"        env: {{PYTHONPATH: {tmp_path.as_posix()}}}\n")
    assert cli(tmp_path, "run") == 0
    p = Project(tmp_path)
    env = p.state(p.claim("c"))["checks"]["v"]["results"][0]["body"]["env"]
    assert env["pythonpath"] == tmp_path.as_posix()


@pytest.mark.skipif(os.name == "nt", reason="`env` is a POSIX program")
def test_env_launcher_that_unsets_pythonpath_is_understood(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTHONPATH", ".")
    make(tmp_path, VALUES_RUN, config="project: t\nlauncher: [env, -u, PYTHONPATH, OMP_NUM_THREADS=2]\n")
    assert cli(tmp_path, "run") == 0
    p = Project(tmp_path)
    assert "pythonpath" not in p.state(p.claim("c"))["checks"]["v"]["results"][0]["body"]["env"]
    capsys.readouterr()
    cli(tmp_path, "lint")
    assert "PYTHONPATH" not in capsys.readouterr().out


def test_lint_still_warns_when_a_check_inherits_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTHONPATH", ".")
    make(tmp_path, VALUES_RUN)
    cli(tmp_path, "lint")
    assert "PYTHONPATH contains ." in capsys.readouterr().out


# ------------------- 4. rule expressions: math and str methods -------------------

@pytest.mark.parametrize("expr, value", [
    ("math.log2(x) == 3", True),
    ("math.floor(math.pi) == 3 and math.isclose(math.sqrt(2) ** 2, 2)", True),
    ("s.startswith('lat') and s.endswith('+polish')", True),
    ("s.lower().upper().strip() == 'LATTICE+POLISH'", True),
    ("s.split('+')[1] == 'polish' and s.replace('+', '-').count('-') == 1", True),
    ("s.find('polish') == 8", True),
    ("all(t.startswith('a') for t in ['ab', 'ac'])", True),
])
def test_rule_allows_math_and_safe_str_methods(expr, value):
    code = det.compile_rule(expr, {"x", "s"})
    assert det.rule_eval(code, {"x": 8, "s": "lattice+polish"}) is value


@pytest.mark.parametrize("expr", [
    "x.__class__",
    "s.__len__()",
    "math.__dict__",
    "math.log2.__name__",
    "s.startswith.__self__",
    "s.format(1)",
    "s.encode()",
    "s.join(['a'])",
    "math.sys",
    "math",
    "open('f')",
    "__import__('os')",
    "(lambda: 1)()",
    "getattr(s, 'lower')()",
    "[c for c in ().__class__.__mro__]",
    "s.upper",
])
def test_rule_refuses_everything_else(expr):
    with pytest.raises(CribrateError):
        det.compile_rule(expr, {"x", "s"})


def test_str_methods_apply_only_to_text():
    code = det.compile_rule("x.count(1) > 0", {"x"})
    with pytest.raises(CribrateError, match="text"):
        det.rule_eval(code, {"x": [1, 2]})


# ------------------- 5. the rule self-test on JSON objects -------------------

def rule_claim(when, data="s.json", extra=""):
    return f"""
    id: c
    title: T
    kind: empirical
    statement: S.
    waive: {{execution: t, protocol: t}}
    checks:
      - id: r
        type: rule
        data: {{s: {data}}}
        rules: [{{name: KILL, when: "{when}"}}]
        otherwise: SAME
        claimed: SAME
{textwrap.indent(textwrap.dedent(extra), ' ' * 8)}"""


def test_rule_over_a_json_object_is_self_tested(tmp_path):
    make(tmp_path, rule_claim("s['rule']['crt'] < 0.5 * s['rule']['rs']"),
         {"s.json": json.dumps({"rule": {"crt": 0.9, "rs": 1.0}, "label": "x"})})
    assert cli(tmp_path, "run") == 0
    assert check(tmp_path, "r")["status"] == "pass"


def test_rule_over_nested_rows_is_self_tested(tmp_path):
    make(tmp_path, rule_claim("any(r['a'] > r['b'] for r in s['runs'])"),
         {"s.json": json.dumps({"runs": [{"a": 1, "b": 2}, {"a": 2, "b": 3}]})})
    assert cli(tmp_path, "run") == 0
    assert check(tmp_path, "r")["status"] == "pass"


RATIO = "s['x'][0] / s['x'][1] > 2"
RATIO_DATA = {"s.json": json.dumps({"x": [3.0, 2.0]})}


def test_scale_invariant_rule_is_still_vacuous_by_default(tmp_path):
    make(tmp_path, rule_claim(RATIO), RATIO_DATA)
    assert cli(tmp_path, "run") == 1
    assert check(tmp_path, "r")["status"] == "vacuous"


@pytest.mark.parametrize("perturb", ["[{key: s.x, by: offset}]", "[{key: /s/x, by: offset}]"])
def test_declared_offset_perturbation(tmp_path, perturb):
    make(tmp_path, rule_claim(RATIO, extra=f"self_test: {{perturb: {perturb}}}"), RATIO_DATA)
    assert cli(tmp_path, "run") == 0, check(tmp_path, "r")["summary"]
    assert check(tmp_path, "r")["status"] == "pass"


def test_declared_shuffle_perturbation(tmp_path):
    when = "s['x'][0] / s['x'][1] > 1"
    make(tmp_path, rule_claim(when, extra="self_test: {perturb: [{key: s.x, by: shuffle}]}"),
         {"s.json": json.dumps({"x": [1.0, 3.0]})})
    assert cli(tmp_path, "run") == 0
    p = Project(tmp_path)
    assert any("self_test" in n for n in p.narrowed(p.claim("c")))         # printed on the brief


def test_self_test_waiver_is_printed_on_the_brief(tmp_path, capsys):
    make(tmp_path, rule_claim(RATIO, extra="self_test: {reason: a ratio of one column}"), RATIO_DATA)
    assert cli(tmp_path, "run") == 0
    assert check(tmp_path, "r")["status"] == "pass"
    capsys.readouterr()
    cli(tmp_path, "brief", "c")
    assert "not self-tested: a ratio of one column" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["self_test: {reason: ''}", "self_test: {perturb: [{key: s.x, by: twist}]}",
                                 "self_test: {perturb: [{by: offset}]}", "self_test: {colour: red}",
                                 "self_test: yes"])
def test_self_test_is_validated(tmp_path, bad):
    with pytest.raises(CribrateError, match="self_test"):
        make(tmp_path, rule_claim(RATIO, extra=bad), RATIO_DATA)


def test_perturbation_of_an_unknown_key_is_an_error(tmp_path):
    make(tmp_path, rule_claim(RATIO, extra="self_test: {perturb: [{key: s.y, by: offset}]}"), RATIO_DATA)
    assert cli(tmp_path, "run") == 2
    assert check(tmp_path, "r")["status"] == "error"


# ------------------- 6. git-order: registration appended to an existing file -------------------

ORDER = """
    id: c
    title: T
    kind: empirical
    statement: S.
    waive: {execution: t, analysis: t}
    checks:
      - id: k
        type: git-order
        before: lattice.md
        after: [results2.csv]
        frozen_until: "### K2 results"
"""


def appended(root):
    make(root, ORDER, {"lattice.md": "# K1, registered\nrule A\n\n---\n"})
    git(root, "init", "-q")
    commit(root, "K1 registered")
    (root / "results1.csv").write_text("a\n1\n", encoding="utf-8")
    commit(root, "K1 results")
    with open(root / "lattice.md", "a", encoding="utf-8") as fh:
        fh.write("K1 results: killed\n\n## K2, pre-registered\nrule B\n\n### K2 results\n")
    reg = commit(root, "K2 registered")
    (root / "results2.csv").write_text("b\n2\n", encoding="utf-8")
    commit(root, "K2 results")
    with open(root / "lattice.md", "a", encoding="utf-8") as fh:
        fh.write("crossover recorded\n")
    commit(root, "K2 results text")
    return reg


def test_registration_appended_to_an_existing_file(tmp_path):
    reg = appended(tmp_path)
    assert cli(tmp_path, "run") == 0, check(tmp_path)["summary"]
    assert f"registered at {reg[:8]}" in check(tmp_path)["summary"]


def test_registration_from_a_heading(tmp_path):
    reg = appended(tmp_path)
    spec = (tmp_path / "cribrate/claims/c.yml").read_text(encoding="utf-8")
    (tmp_path / "cribrate/claims/c.yml").write_text(spec + '    from: "## K2, pre-registered"\n', encoding="utf-8")
    assert cli(tmp_path, "run") == 0
    assert f"registered at {reg[:8]}" in check(tmp_path)["summary"]


def test_registered_text_edited_after_the_results(tmp_path):
    appended(tmp_path)
    text = (tmp_path / "lattice.md").read_text(encoding="utf-8")
    (tmp_path / "lattice.md").write_text(text.replace("rule B", "rule B'"), encoding="utf-8")
    commit(tmp_path, "edit rule")
    assert cli(tmp_path, "run") == 1
    assert "edited after registration" in check(tmp_path)["summary"]


def test_registered_text_edited_and_restored(tmp_path):
    appended(tmp_path)
    path = tmp_path / "lattice.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("rule B", "rule C"), encoding="utf-8")
    edit = commit(tmp_path, "edit")
    path.write_text(text, encoding="utf-8")
    commit(tmp_path, "restore")
    assert cli(tmp_path, "run") == 1
    s = check(tmp_path)["summary"]
    assert "edited" in s and edit[:8] in s


def test_marker_added_with_the_results(tmp_path):
    # As in the case study: the registration ends the file, and the marker heading arrives with the results.
    make(tmp_path, ORDER, {"lattice.md": "# K1\nrule A\n\n## K2, pre-registered\nrule B\n"})
    git(tmp_path, "init", "-q")
    reg = commit(tmp_path, "registered")
    (tmp_path / "results2.csv").write_text("b\n2\n", encoding="utf-8")
    commit(tmp_path, "data")
    with open(tmp_path / "lattice.md", "a", encoding="utf-8") as fh:
        fh.write("\n### K2 results\nkilled\n")
    commit(tmp_path, "results text")
    assert cli(tmp_path, "run") == 0, check(tmp_path)["summary"]
    assert f"registered at {reg[:8]}" in check(tmp_path)["summary"]


def test_registered_text_cut_at_the_end_is_an_edit(tmp_path):
    make(tmp_path, ORDER, {"lattice.md": "rule A\nrule B\n### K2 results\n"})
    git(tmp_path, "init", "-q")
    commit(tmp_path, "registered")
    (tmp_path / "results2.csv").write_text("b\n2\n", encoding="utf-8")
    commit(tmp_path, "data")
    (tmp_path / "lattice.md").write_text("rule A\n### K2 results\n", encoding="utf-8")       # rule B dropped
    commit(tmp_path, "drop a rule")
    assert cli(tmp_path, "run") == 1
    assert "edited after registration" in check(tmp_path)["summary"]


def test_file_deleted_and_restored_is_not_an_edit(tmp_path):
    reg = appended(tmp_path)
    text = (tmp_path / "lattice.md").read_text(encoding="utf-8")
    (tmp_path / "lattice.md").unlink()
    commit(tmp_path, "untrack")
    (tmp_path / "lattice.md").write_text(text, encoding="utf-8")
    commit(tmp_path, "publish again")
    assert cli(tmp_path, "run") == 0, check(tmp_path)["summary"]
    assert f"registered at {reg[:8]}" in check(tmp_path)["summary"]


def test_from_heading_must_exist(tmp_path):
    appended(tmp_path)
    spec = (tmp_path / "cribrate/claims/c.yml").read_text(encoding="utf-8")
    (tmp_path / "cribrate/claims/c.yml").write_text(spec + '    from: "## K9"\n', encoding="utf-8")
    assert cli(tmp_path, "run") == 2
    assert "K9" in check(tmp_path)["summary"]


# ------------------- 7, 8. mutation and values: messages and weakness -------------------

MUT = f"""
    id: c
    title: T
    kind: computational
    statement: The sum of the multiples of 3 below 1000 is 166,833 and the stored one is 7.
    waive: {{fidelity: test}}
    checks:
      - id: k
        type: command
        run: [{PY}, -c, "pass"]
        mutate: [code/f.py]
      - id: v
        type: values
        values:
          - {{text: "166,833", run: [{PY}, code/f.py, "1000"], format: "{{:,}}"}}
          - {{text: "7", json: out.json, key: n}}
"""


def test_failing_values_check_blocks_mutation_and_says_what_to_do(tmp_path):
    make(tmp_path, MUT, {"code/f.py": F, "out.json": '{"n": 8}\n'})
    assert cli(tmp_path, "run") in (1, 2)
    s = check(tmp_path)["summary"]
    assert "does not pass in a clean copy" in s and "cross: false" in s and "errata" in s


def test_mutation_summary_names_bindings_that_cannot_notice(tmp_path):
    make(tmp_path, MUT, {"code/f.py": F, "out.json": '{"n": 7}\n'})
    cli(tmp_path, "run")
    s = check(tmp_path)["summary"]
    assert "1 value binding in `v` reads a committed file" in s, s


# ------------------- 9. LaTeX numbers in Markdown, scientific notation -------------------

SCI = """
    id: c
    title: T
    kind: computational
    statement: S.
    waive: {fidelity: test}
    checks:
      - id: v
        type: values
        values:
          - {text: "TEXT", json: out.json, key: d, format: "FMT", in: [IN]}
"""


def sci(tmp_path, text, fmt, name, body, value=2.2e-15):
    make(tmp_path, SCI.replace("TEXT", text).replace("FMT", fmt).replace("IN", name),
         {"out.json": json.dumps({"d": value}), name: body})
    return cli(tmp_path, "run")


@pytest.mark.parametrize("text, fmt, name, body", [
    (r"2.2\\times10^{-15}", "{:.1e}", "a.md", r"differs by $2.2\times 10^{-15}$ only"),
    (r"2.2\\times10^{-15}", "{:.1e}", "a.tex", r"differs by $2.2 \times 10^{-15}$ only"),
    ("2.2e-15", "{:.1e}", "a.tex", r"differs by $2.2\times10^{-15}$ only"),
    ("2.2e-15", "{:.1e}", "a.md", "differs by 2.2e-15 only"),
    ("2.2e-15", "{:.1e}", "a.md", r"differs by $2.2 \cdot 10^{-15}$ only"),
    ("2.2e-15", "{:.1e}", "a.tex", r"differs by \num{2.2e-15} only"),
])
def test_scientific_notation(tmp_path, text, fmt, name, body):
    assert sci(tmp_path, text, fmt, name, body) == 0, check(tmp_path, "v")["summary"]


def test_scientific_notation_mismatch(tmp_path):
    assert sci(tmp_path, r"2.2\\times10^{-15}", "{:.1e}", "a.md", r"$2.2\times10^{-15}$", value=1.8e-15) == 1
    assert "recomputed 1.8e-15" in check(tmp_path, "v")["summary"]


@pytest.mark.parametrize("body", [r"$2.2\times10^{-14}$", r"$12.2\times10^{-15}$", r"$2.2\times10^{-150}$"])
def test_scientific_notation_not_found_in_other_numbers(tmp_path, body):
    assert sci(tmp_path, "2.2e-15", "{:.1e}", "a.md", body) == 1


def test_markdown_math_spans_are_read_as_latex(tmp_path):
    claim = SCI.replace("TEXT", "1,304").replace("FMT", "{:,}").replace("IN", "a.md")
    make(tmp_path, claim, {"out.json": '{"d": 1304}', "a.md": "We need $1{,}304$ gates.\n"})
    assert cli(tmp_path, "run") == 0
    (tmp_path / "a.md").write_text("We need $21{,}304$ gates.\n", encoding="utf-8")
    assert cli(tmp_path, "run") == 1
    (tmp_path / "a.md").write_text("We need 1,304 gates.\n", encoding="utf-8")       # literal, as before
    assert cli(tmp_path, "run") == 0


# ------------------- 10. JSON Pointer keys -------------------

@pytest.mark.parametrize("key, value", [("/fits/0.1/a", 0.986), ("/list/0/x", 5), ("/we~1ird/t~0x", 3),
                                        ("list.0.x", 5)])
def test_json_pointer_keys(tmp_path, key, value):
    (tmp_path / "s.json").write_text(json.dumps({"fits": {"0.1": {"a": 0.986}}, "list": [{"x": 5}],
                                                 "we/ird": {"t~x": 3}}), encoding="utf-8")
    p = type("P", (), {"root": tmp_path})()
    assert det._lookup(p, {"json": "s.json", "key": key}) == value


def test_json_pointer_missing_key_is_named(tmp_path):
    (tmp_path / "s.json").write_text('{"a": {}}', encoding="utf-8")
    p = type("P", (), {"root": tmp_path})()
    with pytest.raises(CribrateError, match="/a/b"):
        det._lookup(p, {"json": "s.json", "key": "/a/b"})


# ------------------- 11. notes are not inputs: `ignore:` -------------------

def test_notes_do_not_put_code_checks_out_of_date(tmp_path):
    make(tmp_path, VALUES_RUN, config="project: t\nignore: [verification/**, docs/*.md]\n")
    git(tmp_path, "init", "-q")
    commit(tmp_path)
    cli(tmp_path, "run")
    assert check(tmp_path, "v")["status"] == "pass"
    for name in ("verification/catches.md", "verification/deep/run-1.json", "docs/x.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("note\n", encoding="utf-8")
    assert check(tmp_path, "v")["status"] == "pass"
    (tmp_path / "other.md").write_text("note\n", encoding="utf-8")
    assert check(tmp_path, "v")["status"] == "out of date"
    p = Project(tmp_path)
    assert any("ignore" in n for n in p.narrowed(p.claim("c")))
    assert not (Path(det.scratch_copy(p)[1]) / "verification/catches.md").exists()


def test_ignored_file_named_by_a_check_is_still_an_input(tmp_path, capsys):
    claim = VALUES_RUN.replace('format: "{:,}"', 'format: "{:,}", in: [verification/n.md]')
    make(tmp_path, claim, {"verification/n.md": "4,242\n"}, config="project: t\nignore: [verification/**]\n")
    cli(tmp_path, "run")
    assert check(tmp_path, "v")["status"] == "pass"
    (tmp_path / "verification/n.md").write_text("4,242 and more\n", encoding="utf-8")
    assert check(tmp_path, "v")["status"] == "out of date"
    capsys.readouterr()
    cli(tmp_path, "lint")
    assert "verification/n.md" in capsys.readouterr().out


def test_without_ignore_the_subject_is_unchanged(tmp_path):
    p = make(tmp_path, VALUES_RUN)
    c = p.claim("c")
    before = p.subject(c, c.checks[0])
    (tmp_path / "cribrate.yml").write_text("project: t\nignore: []\n", encoding="utf-8")
    p = Project(tmp_path)
    assert p.subject(p.claim("c"), c.checks[0]) == before


# ------------------- 12. ERROR checks write a record -------------------

ERR = f"""
    id: c
    title: T
    kind: computational
    statement: The answer is 4,242.
    waive: {{fidelity: test}}
    checks:
      - id: v
        type: values
        values:
          - {{text: "4,242", run: [{PY}, -c, "import time, sys; time.sleep(0.2); sys.exit('boom')"]}}
"""


def test_error_writes_a_result_record(tmp_path, capsys, monkeypatch):
    times = iter(f"2026-01-01T00:00:{s:02d}Z" for s in range(60))
    monkeypatch.setattr("cribrate.model.now", lambda: next(times))
    make(tmp_path, ERR)
    assert cli(tmp_path, "run") == 2
    p = Project(tmp_path)
    s = p.state(p.claim("c"))
    v = s["checks"]["v"]
    assert v["status"] == "error" and "boom" in v["summary"]
    assert s["stage"] == "open" and not s["needs"]["execution"]["done"]
    recs = [r for r in p.store.all("c") if r["kind"] == "result"]
    assert len(recs) == 1 and recs[0]["body"]["status"] == "error" and recs[0]["body"]["seconds"] >= 0.1
    t = p.time_spent(p.claim("c"))
    assert t["machine"]["runs"] == 1 and t["machine"]["seconds_all_runs"] >= 0.1
    assert t["machine"]["error_seconds"] >= 0.1 and t["machine"]["errors"] == 1
    assert t["checks"]["not_settled"] == 1
    assert cli(tmp_path, "check") == 1
    assert cli(tmp_path, "run") == 2                  # an error is run again, not reused
    assert len([r for r in Project(tmp_path).store.all("c") if r["kind"] == "result"]) == 2
    capsys.readouterr()
    cli(tmp_path, "status")
    assert "ERROR" in capsys.readouterr().out


def test_a_pass_replaces_an_error(tmp_path):
    make(tmp_path, ERR)
    cli(tmp_path, "run")
    spec = (tmp_path / "cribrate/claims/c.yml").read_text(encoding="utf-8")
    (tmp_path / "cribrate/claims/c.yml").write_text(spec.replace(
        "import time, sys; time.sleep(0.2); sys.exit('boom')", "print(4242)").replace(
        '"4,242", run', '"4,242", format: "{:,}", run'), encoding="utf-8")
    assert cli(tmp_path, "run") == 0
    assert check(tmp_path, "v")["status"] == "pass"


# ------------------- 13. next and inbox by kind -------------------

KINDS = f"""
    id: c
    title: T
    kind: computational
    statement: S.
    checks:
      - id: k
        type: command
        run: [{PY}, -c, "pass"]
        mutate: [code/f.py]
      - {{id: long, type: reading, establishes: fidelity, minutes: 30, files: [code/f.py]}}
      - {{id: short, type: reading, establishes: fidelity, minutes: 5, files: [code/f.py]}}
"""


def test_inbox_and_next_by_kind(tmp_path, capsys, monkeypatch):
    make(tmp_path, KINDS, {"code/f.py": F})
    cli(tmp_path, "run")
    p = Project(tmp_path)
    kinds = {q["check"]: q["kind"] for q in p.inbox()}
    assert kinds["long"] == "reading" and kinds["k"] == "mutant"
    capsys.readouterr()
    assert cli(tmp_path, "inbox", "--json", "--kind", "reading") == 0
    data = json.loads(capsys.readouterr().out)
    items = data["data"] if isinstance(data, dict) and "data" in data else data
    assert [q["check"] for q in items] == ["short", "long"]           # by estimate within a kind
    assert cli(tmp_path, "inbox", "--json", "--kind", "mutant", "--kind", "reading") == 0
    data = json.loads(capsys.readouterr().out)
    items = data["data"] if isinstance(data, dict) and "data" in data else data
    checks = [q["check"] for q in items]
    assert checks[-2:] == ["short", "long"] and set(checks[:-2]) == {"k"}
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli(tmp_path, "next", "--kind", "reading") == 0
    out = capsys.readouterr().out
    assert "1 of 2" in out and "c#" in out
    assert cli(tmp_path, "next", "--kind", "citation") == 0
    assert "No questions" in capsys.readouterr().out
