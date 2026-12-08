"""Tests for `cribrate scan` on LaTeX reports and for `--exclude`."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from cribrate import literals
from cribrate.artifacts import ArtifactError, ArtifactIndex, glob_regex
from cribrate.cli import main
from cribrate.literals import extract_latex
from cribrate.mcp_server import call_tool
from cribrate.scan import ScanError, render_text, scan_report


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def doc(body: str, preamble: str = "") -> str:
    return "\\documentclass{article}\n" + preamble + "\\begin{document}\n" + body + "\n\\end{document}\n"


def found(text: str):
    return {n.text: n for n in extract_latex(text)}


def results(text: str):
    return [n.text for n in extract_latex(text) if n.result_like]


# --- reading LaTeX -----------------------------------------------------------

class TestLatexReading:
    def test_preamble_and_comments_are_left_out(self):
        text = doc("\\section{Results}\nAccuracy 0.91 % was 0.95\nand 94.2\\% held. % 0.99\n",
                   preamble="\\usepackage[margin=2.5cm]{geometry}\n\\setlength{\\parskip}{0.5em}\n")
        assert [(n.text, n.line, n.col, n.percent) for n in extract_latex(text)] == [
            ("0.91", 6, 10, False), ("94.2\\%", 7, 5, True)]

    def test_line_and_column_point_at_the_tex(self):
        text = doc("\\section{Results}\n\\textbf{Top-1} is \\emph{$0.913$} and $1{,}304$ runs.")
        info = {n.text: (n.line, n.col) for n in extract_latex(text)}
        line = text.splitlines()[3]
        assert info["0.913"] == (4, line.index("0.913") + 1)
        assert info["1{,}304"] == (4, line.index("1{,}304") + 1)

    def test_crlf_gives_the_same_positions(self):
        text = doc("\\section{Results}\nA 0.5 and\n\\begin{tabular}{rr}\na & b \\\\ \\hline\n1.5 & 2.5 \\\\\n"
                   "\\end{tabular}\n% gone\nB 0.7.")
        unix = [(n.line, n.col, n.text, n.context) for n in extract_latex(text)]
        assert unix and [(n.line, n.col, n.text, n.context) for n in extract_latex(text.replace("\n", "\r\n"))] \
            == unix

    def test_thousands_and_spacing_inside_numbers(self):
        got = found(doc("\\section{Results}\nWe saw 1{,}304 and 12\\,345 and 4~600 and $2{,}569$ cases."))
        assert {t: n.value for t, n in got.items()} == {"1{,}304": 1304, "12\\,345": 12345, "4~600": 4600,
                                                        "2{,}569": 2569}
        assert all(n.exponent == 0 for n in got.values())

    def test_precision_is_the_literal_as_written(self):
        got = found(doc("\\section{Results}\nWe got $0.9100$ and \\num{1.20e-3} and $2.3 \\times 10^{-7}$."))
        assert got["0.9100"].exponent == -4
        assert got["1.20e-3"].value == Decimal("1.20e-3") and got["1.20e-3"].exponent == -5
        assert got["2.3 \\times 10^{-7}"].value == Decimal("2.3e-7")

    def test_plus_minus_and_percent(self):
        nums = extract_latex(doc("\\section{Results}\nAccuracy $0.91 \\pm 0.02$ and $45.1\\%$."))
        assert [(n.text, n.role, n.percent) for n in nums] == [("0.91", "value", False),
                                                              ("0.02", "uncertainty", False),
                                                              ("45.1\\%", "value", True)]

    def test_siunitx(self):
        nums = extract_latex(doc("\\section{Results}\nIt took \\SI{12.5}{\\milli\\second}, reached "
                                 "\\SI{94.2}{\\percent} and \\qty[mode=text]{3.0}{\\percent}; "
                                 "\\num{1234} items in \\SIrange{0.1}{0.4}{\\second}."))
        assert [(n.text, n.percent, n.role) for n in nums] == [
            ("12.5", False, "value"), ("94.2", True, "value"), ("3.0", True, "value"), ("1234", False, "value"),
            ("0.1", False, "range-low"), ("0.4", False, "range-high")]

    def test_references_citations_labels_and_files_are_context(self):
        text = doc("\\section{Results}\n\\label{sec:4}As in Section~\\ref{sec:3} and Table~2, "
                   "\\cite[Thm.~184]{hw2008} and \\eqref{eq:7}, we get 0.5.\n"
                   "\\begin{figure}\\includegraphics[width=0.8\\linewidth]{fig-3.pdf}"
                   "\\caption{Error 0.25.}\\end{figure}")
        nums = extract_latex(text)
        assert [n.text for n in nums if n.result_like] == ["0.5", "0.25"]
        reasons = {n.text: n.reason for n in nums if not n.result_like}
        assert reasons == {"3": "a reference to a section, figure, table or equation",
                           "2": "a reference to a section, figure, table or equation",
                           "184": "a citation", "7": "a reference to a section, figure, table or equation"}

    def test_math_indices_powers_and_formula_parts_are_context(self):
        text = doc("\\section{Results}\nOver $\\mathbb{F}_2$ with $x_1$, $2^{n}$, $10^9$ steps, "
                   "$\\tfrac12$, $\\frac{1}{3}$, $\\sqrt{2}$, $(0,1)$, $2\\ell+1$ and $\\log_21.1$ the cost "
                   "was $1.135^n$ and $390$ in total.")
        nums = extract_latex(text)
        assert [n.text for n in nums if n.result_like] == ["1.1", "1.135", "390"]
        reasons = {n.reason for n in nums if not n.result_like}
        assert reasons == {"a math index", "a power in a formula", "part of a formula"}

    def test_decimals_in_formulas_are_read(self):
        assert results(doc("\\section{Results}\nWith $\\mu_i=0.6$ we get $0.207m$ and "
                           "$b=0.28<\\tfrac13$.")) == ["0.6", "0.207", "0.28"]

    def test_bounds_from_tex_relations(self):
        nums = {n.text: n.relation for n in extract_latex(doc("\\section{Results}\n$p<0.001$, $r\\le 0.054$, "
                                                              "$q \\geq 0.7$."))}
        assert nums == {"0.001": "<", "0.054": "<=", "0.7": ">="}

    def test_sections_drive_results_like_markdown_headings(self):
        text = doc("\\begin{abstract}\nWe reach 390 constraints.\n\\end{abstract}\n"
                   "\\section{Introduction}\nWe use 7 tricks.\n"
                   "\\section{Results}\nWe won 7 races.\n\\subsection{Mixup}\nWe won 8 races.\n"
                   "\\paragraph{Setup.} We bought 9 machines.\n"
                   "\\section*{Discussion}\nIt took 10 days.\n\\section{Methods}\nWe used 11 tools.\n")
        assert [(n.text, n.result_like) for n in extract_latex(text)] == [
            ("390", True), ("7", False), ("7", True), ("8", True), ("9", False), ("10", True), ("11", False)]

    def test_no_sections_means_everything_is_results(self):
        assert results(doc("We won 7 races.")) == ["7"]
        assert results("Snippet without a document: 7 wins.") == ["7"]

    def test_tables_header_rows_and_captions(self):
        text = doc("\\section{Setup}\nWe ran 5 jobs.\n"
                   "\\begin{table}[t]\\centering\n\\begin{tabular}{@{}lrr@{}}\n\\toprule\n"
                   "Model & $n=128$ & 2026 \\\\\n\\midrule\n"
                   "mixup & 56 & 0.854 \\\\\ncutmix & 1{,}304 & 227--569 \\\\\n"
                   "\\multicolumn{2}{c}{total} & 3 \\\\\n\\bottomrule\n\\end{tabular}\n"
                   "\\caption{Accuracy over 3 seeds; 12 failures.}\n\\end{table}\n")
        nums = extract_latex(text)
        got = [(n.text, n.result_like, n.in_table, n.reason) for n in nums]
        assert got[0] == ("5", False, False, "a whole number outside the results sections")
        assert ("128", False, True, "a table header") in got and ("2026", False, True, "a table header") in got
        body = [(n.text, n.role) for n in nums if n.in_table and n.result_like]
        assert body == [("56", "value"), ("0.854", "value"), ("1{,}304", "value"), ("227", "range-low"),
                        ("569", "range-high"), ("3", "value")]
        assert [n.context for n in nums if n.text == "0.854"] == ["mixup | 56 | 0.854"]
        caption = {n.text: n for n in nums if not n.in_table and n.line > 12}
        assert caption["3"].reason.startswith("a count") and caption["12"].result_like

    def test_a_table_without_a_rule_has_no_header(self):
        text = doc("\\section{Setup}\n\\begin{tabular}{rr}\n1 & 2 \\\\\n3 & 4\n\\end{tabular}")
        assert [(n.text, n.result_like) for n in extract_latex(text)] == [("1", True), ("2", True), ("3", True),
                                                                         ("4", True)]

    def test_verbatim_listings_drawings_comments_and_bibliography(self):
        text = doc("\\section{Results}\n\\begin{verbatim}\nacc = 0.999\n\\end{verbatim}\n"
                   "\\begin{lstlisting}[language=Python]\nlr = 0.1\n\\end{lstlisting}\n"
                   "\\begin{tikzpicture}\\draw (0.5,1.5) -- (2,3);\\end{tikzpicture}\n"
                   "\\begin{comment}\nold 0.77\n\\end{comment}\n"
                   "Inline \\verb|x=0.33| and 0.91.\n"
                   "\\begin{thebibliography}{9}\\bibitem{a} A. Author, 2019, pp. 1--12.\\end{thebibliography}")
        nums = extract_latex(text)
        assert [n.text for n in nums if n.result_like] == ["0.91"]
        reasons = {n.text: n.reason for n in nums if not n.result_like}
        assert reasons["0.999"] == reasons["0.1"] == reasons["0.33"] == "inside a code block"
        assert reasons["0.5"] == "inside a drawing" and reasons["2019"] == "a citation"
        assert "0.77" not in reasons

    def test_equation_environments_are_math(self):
        text = doc("\\section{Results}\n\\begin{equation}\\label{eq:1}\n  f(x) = 2x^2 + 0.5\n\\end{equation}\n"
                   "\\begin{align*}\n a &= 3 \\\\ b &= 0.25\n\\end{align*}")
        assert results(text) == ["0.5", "0.25"]

    def test_user_macros_for_greek_letters_are_followed(self):
        text = doc("\\section{Results}\nWith $\\eps=0.01$ we get 0.5.", preamble="\\newcommand{\\eps}{\\varepsilon}\n")
        nums = {n.text: n.reason for n in extract_latex(text)}
        assert nums == {"0.01": "a setting or sample size, not a result", "0.5": ""}

    def test_quotes_and_dashes_are_prose(self):
        nums = extract_latex(doc("\\section{Results}\n``Repetitions'' rose from 12--38\\% and ``runs'' 0.5."))
        assert [(n.text, n.role, n.percent) for n in nums] == [("12", "range-low", True),
                                                              ("38\\%", "range-high", True),
                                                              ("0.5", "value", False)]

    def test_context_is_plain_text(self):
        n = found(doc("\\section{Results}\nThe \\textbf{margin} is only $2.1$ standard deviations "
                      "(\\cref{tab:x}).\nNext sentence."))["2.1"]
        assert n.context == "The margin is only 2.1 standard deviations (\\cref{tab:x})."

    def test_unbalanced_input_does_not_crash(self):
        for text in ("\\section{Results", "$0.5", "\\begin{tabular}{rr} 1 & 2", "\\frac{1", "{{{", "\\",
                     "50\\%\\", "\\verb", "\\begin{verbatim}", "x^", "$x_$"):
            extract_latex(text)

    def test_file_suffixes(self, tmp_path):
        for suffix in (".tex", ".ltx", ".latex"):
            assert [n.text for n in literals.extract_file(write(tmp_path / f"r{suffix}", "Got 0.5."))] == ["0.5"]


# --- scanning a LaTeX report -------------------------------------------------

class TestLatexScan:
    def test_scan_matches_tex_numbers(self, tmp_path):
        write(tmp_path / "paper.tex", doc("\\section{Results}\nAccuracy $0.913$ on 1{,}304 instances; "
                                          "error \\SI{8.7}{\\percent}.\n"))
        write(tmp_path / "runs" / "m.json", '{"acc": 0.9131, "runs": 1304.0, "err": 0.0871}')
        r = scan_report("paper.tex", ["runs"], root=tmp_path)
        assert {n.number.text: n.status for n in r.numbers} == {"0.913": "MATCH", "1{,}304": "MATCH",
                                                               "8.7": "MATCH"}

    def test_cli_reads_tex(self, tmp_path, monkeypatch, capsys):
        write(tmp_path / "paper.tex", doc("\\section{Results}\nAccuracy $0.5$.\n"))
        write(tmp_path / "runs" / "m.json", '{"acc": 0.7}')
        monkeypatch.chdir(tmp_path)
        assert main(["scan", "paper.tex", "--against", "runs"]) == 1
        out = capsys.readouterr().out
        assert "NO SOURCE (1)" in out and "4:11" in out


    def test_demo_readme_shows_the_real_output(self, monkeypatch, capsys):
        demo = Path(__file__).parent.parent / "examples" / "scan-demo"
        readme = (demo / "README.md").read_text(encoding="utf-8")
        command = "$ cribrate scan mixup-ablation.tex --against runs/\n"
        shown = readme[readme.index(command) + len(command):].split("\n```", 1)[0]
        monkeypatch.setenv("COLUMNS", "88")
        monkeypatch.chdir(demo)
        assert main(["scan", "mixup-ablation.tex", "--against", "runs/"]) == 1
        assert capsys.readouterr().out.rstrip("\n") == shown
        assert main(["scan", "mixup-ablation.md", "--against", "runs/", "--exclude", "cutmix-s2-old"]) == 1
        line = "Searched 7 files under runs/ (26 values). Skipped 1 path: 1 excluded by --exclude."
        assert line in capsys.readouterr().out and line in readme


# --- --exclude -----------------------------------------------------------------

@pytest.fixture
def tree(tmp_path):
    runs = tmp_path / "runs"
    write(runs / "a" / "metrics.json", '{"acc": 0.913}')
    write(runs / "code" / "fplll-strategies" / "default.json", '{"x": [0.913, 0.5]}')
    write(runs / "code" / "fplll-strategies" / "deep" / "more.json", '{"x": 0.913}')
    write(runs / "b" / "Big.JSON", '{"y": 0.913}')
    write(tmp_path / "r.md", "# Results\n\nAccuracy 0.913.\n")
    return tmp_path


class TestExclude:
    @pytest.mark.parametrize("pattern, path, hit", [
        ("code/fplll-strategies", "code/fplll-strategies", True),
        ("code/fplll-strategies", "x/code/fplll-strategies", False),
        ("**/fplll-strategies", "code/fplll-strategies", True),
        ("**/fplll-strategies", "fplll-strategies", True),
        ("**/fplll-strategies/**", "code/fplll-strategies/default.json", True),
        ("*.json", "a.json", True),
        ("*.json", "a/b.json", False),
        ("**/*.json", "a/b/c.json", True),
        ("a/**/c", "a/c", True),
        ("a/**/c", "a/x/y/c", True),
        ("run-?", "run-1", True),
        ("run-?", "run-10", False),
        ("run-[0-9]", "run-7", True),
        ("run-[!0-9]", "run-7", False),
        ("*.JSON", "a.json", False),               # case-sensitive on every platform
        ("./a/*.json", "a/b.json", True),
        ("a\\*.json", "a/b.json", True),            # a Windows separator is a /
        ("a+b(1).json", "a+b(1).json", True),       # regex characters are literal
    ])
    def test_glob(self, pattern, path, hit):
        assert bool(glob_regex(pattern).fullmatch(path)) is hit

    @pytest.mark.parametrize("pattern", ["", "/", "a/[bc"])
    def test_bad_globs(self, pattern):
        with pytest.raises(ArtifactError):
            glob_regex(pattern)

    def test_excluded_files_are_counted_one_by_one(self, tree):
        idx = ArtifactIndex.build(["runs"], root=tree, exclude=["**/fplll-strategies", "**/*.JSON"])
        assert [f.path for f in idx.files] == ["runs/a/metrics.json"]
        assert sorted(s.path for s in idx.skipped if s.reason == "excluded by --exclude") == [
            "runs/b/Big.JSON", "runs/code/fplll-strategies/deep/more.json",
            "runs/code/fplll-strategies/default.json"]
        assert idx.skip_summary() == {"excluded by --exclude": 3}

    def test_paths_are_relative_to_each_against_root(self, tree):
        idx = ArtifactIndex.build(["runs/code", "runs/a"], root=tree, exclude=["fplll-strategies/deep"])
        assert sorted(f.path for f in idx.files) == ["runs/a/metrics.json", "runs/code/fplll-strategies/default.json"]
        assert [s.path for s in idx.skipped] == ["runs/code/fplll-strategies/deep/more.json"]

    def test_a_single_file_against_matches_its_name(self, tree):
        idx = ArtifactIndex.build(["runs/a/metrics.json"], root=tree, exclude=["metrics.*"])
        assert idx.files == [] and [s.reason for s in idx.skipped] == ["excluded by --exclude"]

    def test_unused_pattern_is_noted(self, tree):
        idx = ArtifactIndex.build(["runs"], root=tree, exclude=["nothing-here"])
        assert [(n.path, n.reason) for n in idx.notes] == [("--exclude nothing-here", "matched no path")]

    def test_scan_result_and_text(self, tree):
        r = scan_report("r.md", ["runs"], root=tree, exclude=["**/fplll-strategies"])
        assert r.numbers[0].status == "AMBIGUOUS"  # a/metrics.json and b/Big.JSON
        assert r.to_dict()["skipped"] == {"total": 2, "reasons": {"excluded by --exclude": 2}}
        text = render_text(r)
        assert "Skipped 2 paths: 2 excluded by --exclude." in text
        assert "--exclude '**/fplll-strategies'" in text
        r = scan_report("r.md", ["runs"], root=tree, exclude=["**/fplll-strategies", "b"])
        assert r.numbers[0].status == "MATCH"

    def test_bad_glob_is_a_scan_error(self, tree):
        with pytest.raises(ScanError, match="unclosed"):
            scan_report("r.md", ["runs"], root=tree, exclude=["[x"])

    def test_cli_repeatable(self, tree, monkeypatch, capsys):
        monkeypatch.chdir(tree)
        assert main(["scan", "r.md", "--against", "runs", "--exclude", "**/fplll-strategies",
                     "--exclude", "b", "--json"]) == 0
        d = json.loads(capsys.readouterr().out)
        assert d["skipped"] == {"total": 3, "reasons": {"excluded by --exclude": 3}}
        assert main(["scan", "r.md", "--against", "runs", "--exclude", "[x"]) == 2
        assert "unclosed" in capsys.readouterr().err

    def test_mcp_exclude(self, tree):
        (tree / "cribrate.yml").write_text("project: t\n", encoding="utf-8")
        env = call_tool("scan_report", {"project": str(tree), "report": "r.md", "against": ["runs"],
                                        "exclude": ["**/fplll-strategies", "b"]})
        assert env["ok"], env
        assert env["data"]["skipped"]["reasons"] == {"excluded by --exclude": 3}
        assert env["data"]["counts"]["MATCH"] == 1
        bad = call_tool("scan_report", {"project": str(tree), "report": "r.md", "against": ["runs"],
                                        "exclude": [3]})
        assert not bad["ok"] and bad["errors"][0]["code"] == "E_USAGE"
        bad = call_tool("scan_report", {"project": str(tree), "report": "r.md", "against": ["runs"],
                                        "exclude": ["[x"]})
        assert not bad["ok"] and bad["errors"][0]["code"] == "E_USAGE"
