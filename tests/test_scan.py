"""Tests for `cribrate scan`: reading numbers, indexing artifacts, matching."""

import json
import os
import shutil
import time
import unicodedata
from decimal import Decimal
from pathlib import Path

import pytest

from cribrate import artifacts, literals, scan
from cribrate.artifacts import ArtifactIndex, version_stem
from cribrate.cli import main
from cribrate.literals import extract_markdown, tokens
from cribrate.scan import ScanError, scan_report

FIXTURE = Path(__file__).parent / "fixtures" / "scan"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def numbers_in(text: str, result_like=None):
    found = extract_markdown(text)
    if result_like is not None:
        found = [n for n in found if n.result_like == result_like]
    return found


def one(text: str):
    found = extract_markdown(text)
    assert len(found) == 1, [n.text for n in found]
    return found[0]


@pytest.fixture
def project(tmp_path):
    """A copy of the fixture with the stale run older on disk as well (the
    "-old" in its name already makes it older; see the next fixture)."""
    dst = tmp_path / "proj"
    shutil.copytree(FIXTURE, dst)
    old = dst / "runs" / "cutmix-s2-old" / "metrics.json"
    os.utime(old, ns=(10**18, 10**18))
    return dst


def by_text(result, line=None):
    return {(n.number.text if line is None else (n.number.line, n.number.text)): n for n in result.numbers}


# --- reading numbers ---------------------------------------------------------

class TestTokens:
    @pytest.mark.parametrize("text, value, exponent", [
        ("0.913", "0.913", -3), ("94.2%", "94.2", -1), ("1,234", "1234", 0), ("1,234.50", "1234.50", -2),
        ("1.2e-3", "0.0012", -4), ("3E+2", "3E+2", 2), ("-0.4", "-0.4", -1), ("+1.3", "1.3", -1),
        ("−0.4", "-0.4", -1), (".5", "0.5", -1), ("0.910", "0.910", -3), ("12", "12", 0),
    ])
    def test_literals(self, text, value, exponent):
        n = one(f"Result: {text} here.")
        assert n.value == Decimal(value)
        assert n.exponent == exponent
        assert n.text == text

    def test_percent_with_space(self):
        n = one("Accuracy 94.2 % overall.")
        assert n.percent and n.value == Decimal("94.2")

    @pytest.mark.parametrize("text", ["GPT-4", "ResNet50", "v0.2", "s1", "3rd", "8B", "top-1", "x2.5y", "3.5.1",
                                      "run_3", "Llama-3.1-8B"])
    def test_glued_to_words_is_not_a_literal(self, text):
        assert numbers_in(f"Model {text} was used.") == []

    def test_multiplier_x_is_a_literal(self):
        assert one("It is 3x faster.").value == 3

    @pytest.mark.parametrize("text", ["0.91 ± 0.02", "0.91±0.02", "0.91 +/- 0.02", "0.91 +- 0.02", "0.91 (±0.02)"])
    def test_plus_minus(self, text):
        a, b = numbers_in(f"Accuracy {text}.")
        assert (a.role, a.value) == ("value", Decimal("0.91"))
        assert (b.role, b.value, b.text) == ("uncertainty", Decimal("0.02"), "0.02")
        assert b.result_like

    @pytest.mark.parametrize("text", ["0.91-0.93", "0.91–0.93", "0.91 to 0.93", "0.91 - 0.93"])
    def test_ranges(self, text):
        a, b = numbers_in(f"Accuracy ranged {text} over seeds.")
        assert (a.role, a.value) == ("range-low", Decimal("0.91"))
        assert (b.role, b.value) == ("range-high", Decimal("0.93"))

    def test_range_percent_applies_to_both_ends(self):
        a, b = numbers_in("Accuracy 91-93% overall.")
        assert a.percent and b.percent

    def test_signed_number_after_space_is_not_a_range(self):
        a, b = numbers_in("Changes 0.5 -0.4 here.")
        assert a.role == b.role == "value" and b.value == Decimal("-0.4")

    def test_precision(self):
        n = one("Value 0.0120 here.")
        assert n.decimals == 4 and n.significant == 3
        assert one("Value 1,200 here.").decimals == 0
        assert one("Zero is 0.00 here.").significant == 1

    def test_tokens_keep_columns_after_normalising(self):
        line = "a 0.91 +/- 0.02 b"
        toks = tokens(line)
        assert [line[t.start:t.end].strip() for t in toks] == ["0.91", "+/- 0.02"]

    def test_plain_numbers(self):
        assert literals.plain_numbers("acc: 0.913, loss=1.79 step 3e-4 v2 x") == ["0.913", "1.79", "3e-4"]

    def test_parse_decimal(self):
        assert literals.parse_decimal(" 91.2% ") == Decimal("91.2")
        assert literals.parse_decimal("nan") is None
        assert literals.parse_decimal("1,000") is None
        assert literals.parse_decimal("") is None


class TestContext:
    @pytest.mark.parametrize("text, reason", [
        ("In 2024 we ran it.", "looks like a year"),
        ("See Section 3 for details.", "a reference to a section, figure, table or equation"),
        ("As in Eq. (2) above.", "a reference to a section, figure, table or equation"),
        ("Shown in Figure 4 below.", "a reference to a section, figure, table or equation"),
        ("Listed in Table 1 below.", "a reference to a section, figure, table or equation"),
        ("As shown before [12].", "a citation"),
        ("Prior work [3, 4] agrees.", "a citation"),
        ("Pandoc style [@smith2020, p. 4] agrees.", "a citation"),
        ("We used n = 12 participants.", "a setting or sample size, not a result"),
        ("Training with lr = 3e-4 throughout.", "a setting or sample size, not a result"),
        ("A batch size of 128 throughout.", "a setting or sample size, not a result"),
        ("We ran 3 seeds per method.", "a count (seeds, runs, samples, ...)"),
        ("Trained for 100 epochs.", "a count (seeds, runs, samples, ...)"),
        ("Value `0.913` in code.", "inline code"),
        ("Built with Python 3.10 today.", "a version number"),
        ("Logged on 2026-12-07 at night.", "a date or time"),
        ("Data in runs/exp/42/metrics.json today.", "a link or file path"),
        ("See [the run](https://example.org/run/42) here.", "a link or file path"),
    ])
    def test_context_reasons(self, text, reason):
        found = numbers_in("## Results\n\n" + text)
        assert found and all(not n.result_like for n in found), [(n.text, n.reason) for n in found]
        assert found[0].reason == reason

    def test_continued_ranges_and_lists(self):
        found = numbers_in("## Results\n\nSee Sections 3-4 and Tables 1 and 2; years 2019-2021.")
        assert [n.result_like for n in found] == [False] * 6

    def test_result_like_rules(self):
        text = ("# Report\n\n## Setup\n\nWe compared 7 methods at 0.91.\n\n"
                "## Results\n\nIt won 7 of the races. Accuracy 91%.\n")
        found = numbers_in(text)
        setup_7, setup_091 = found[0], found[1]
        assert not setup_7.result_like and setup_7.reason == "a whole number outside the results sections"
        assert setup_091.result_like
        assert [n.text for n in found if n.result_like and n.line > 6] == ["7", "91%"]

    def test_subsections_inherit_results(self):
        text = "# Report\n\n## Results\n\n### Mixup\n\nWon 7 races.\n\n## Method\n\nUsed 7 tricks.\n"
        assert [(n.text, n.result_like) for n in numbers_in(text)] == [("7", True), ("7", False)]

    def test_no_headings_means_everything_is_results(self):
        assert one("It won 7 of the races.").result_like is True
        assert one("The agent won 7 times overall.").result_like is False  # a count
        assert one("# Setup\n\nThe agent scored 7 overall.").result_like is False

    def test_code_fences_front_matter_and_comments(self):
        text = ("---\nversion: 0.5\n---\n# Results\n\n```python\nacc = 0.999\n```\n\n~~~\n0.5\n~~~\n\n"
                "<!-- hidden 0.7\nstill 0.8 -->\n\nAcc 0.91 and <!-- 0.6 --> done.\n")
        found = numbers_in(text)
        assert [n.text for n in found if n.result_like] == ["0.91"]
        reasons = {n.text: n.reason for n in found}
        assert reasons["0.999"] == "inside a code block"
        assert reasons["0.7"] == reasons["0.8"] == reasons["0.6"] == "an HTML comment"
        assert reasons["0.5"] in ("front matter", "inside a code block")

    def test_tables_and_captions(self):
        text = ("# Notes\n\nTable 2: Accuracy per method.\n\n| Method | Acc | Runs 3 |\n|---|---:|---|\n"
                "| mixup | 94 | 5 |\n\nTrailing 7 text.\n")
        found = numbers_in(text)
        info = {(n.line, n.text): n for n in found}
        assert not info[(3, "2")].result_like  # "Table 2" is a reference
        assert not info[(5, "3")].result_like and info[(5, "3")].reason == "a table header"
        assert info[(7, "94")].result_like and info[(7, "94")].in_table
        assert info[(7, "94")].context == "| mixup | 94 | 5 |"
        assert not info[(9, "7")].result_like

    def test_heading_and_list_numbers(self):
        found = numbers_in("## 2.1 Results\n\n1. Accuracy is 0.91.\n2) Loss is 1.8.\n")
        assert [(n.text, n.result_like) for n in found] == [("2.1", False), ("1", False), ("0.91", True),
                                                             ("2", False), ("1.8", True)]

    def test_context_is_the_sentence_across_wrapped_lines(self):
        found = numbers_in("# Results\n\nFirst sentence here. Mixup seed 2\nreached 93.1% on its own. Next one.\n")
        n = [n for n in found if n.text == "93.1%"][0]
        assert n.context == "Mixup seed 2 reached 93.1% on its own."
        assert (n.line, n.col) == (4, 9)

    def test_context_keeps_abbreviations(self):
        n = [n for n in numbers_in("# Results\n\nAs in Eq. 3 we get 0.91 here.")][-1]
        assert n.context == "As in Eq. 3 we get 0.91 here."

    @pytest.mark.parametrize("text, cue", [
        ("Mixup improves over CutMix by 1.3 points.", "improves"),
        ("A gain of 0.8 on the test set.", "gain"),
        ("Mixup is 1.3 points better.", "points"),
        ("Mixup is 0.9 pp higher.", "pp"),
        ("Mixup vs CutMix: 0.4 apart.", "vs"),
        ("Mixup reaches 0.94 accuracy.", ""),
    ])
    def test_cues(self, text, cue):
        assert [n for n in numbers_in(text) if n.result_like][0].cue == cue

    def test_crlf_and_cr_give_the_same_positions(self):
        text = "# Results\n\nAccuracy 0.91 and\nloss 1.8.\n"
        unix = [(n.line, n.col, n.text, n.context) for n in extract_markdown(text)]
        assert [(n.line, n.col, n.text, n.context) for n in extract_markdown(text.replace("\n", "\r\n"))] == unix
        assert [(n.line, n.col, n.text, n.context) for n in extract_markdown(text.replace("\n", "\r"))] == unix

    def test_bom_is_ignored(self):
        assert one("﻿Value 0.5 here.").col == 7

    def test_long_context_is_cut_around_the_number(self):
        n = [n for n in numbers_in("x " * 300 + "value 0.913 " + "y " * 300) if n.text == "0.913"][0]
        assert "0.913" in n.context and len(n.context) <= literals.MAX_CONTEXT + 6

    def test_formats(self, tmp_path):
        assert [n.text for n in literals.extract_file(write(tmp_path / "a.tex", "0.5"))] == ["0.5"]
        with pytest.raises(literals.ReportFormatError, match="Markdown"):
            literals.extract_file(write(tmp_path / "a.docx", "0.5"))
        bad = tmp_path / "bad.md"
        bad.write_bytes(b"caf\xe9 0.5")
        with pytest.raises(literals.ReportFormatError, match="UTF-8"):
            literals.extract_file(bad)
        assert ".md" in literals.EXTRACTORS


# --- indexing artifacts --------------------------------------------------------

class TestArtifacts:
    def test_json_keeps_text_and_pointers(self, tmp_path):
        write(tmp_path / "r" / "m.json", '{"test": {"acc": 0.9130, "n": 3}, "a/b": {"~x": [1.5, 2e-3]},'
                                         ' "s": "0.5", "ok": true, "bad": NaN}')
        idx = ArtifactIndex.build([tmp_path / "r"])
        got = {(l.key, l.text) for l in idx.leaves}
        assert got == {("/test/acc", "0.9130"), ("/test/n", "3"), ("/a~1b/~0x/0", "1.5"), ("/a~1b/~0x/1", "2e-3")}
        assert idx.at(f"{(tmp_path / 'r').as_posix()}/m.json", "/test/acc").value == Decimal("0.9130")

    def test_display_paths_follow_the_against_argument(self, tmp_path, monkeypatch):
        write(tmp_path / "runs" / "a" / "m.json", '{"x": 1.5}')
        monkeypatch.chdir(tmp_path)
        assert [f.path for f in ArtifactIndex.build(["./runs/"]).files] == ["runs/a/m.json"]
        assert [f.path for f in ArtifactIndex.build(["runs/a/m.json"]).files] == ["runs/a/m.json"]
        assert [f.path for f in ArtifactIndex.build(["a"], root=tmp_path / "runs").files] == ["a/m.json"]

    def test_jsonl(self, tmp_path):
        write(tmp_path / "log.jsonl", '{"acc": 0.5}\n\n{"acc": 0.6, "step": 2}\nnot json\n')
        idx = ArtifactIndex.build([tmp_path])
        assert sorted((l.key, l.text) for l in idx.leaves) == [("line 1 /acc", "0.5"), ("line 3 /acc", "0.6")]
        assert idx.counters == 1  # /step is a counter, not a measurement
        assert "1 line(s) are not JSON (first: line 4)" in idx.notes[0].reason

    def test_csv_with_id_column(self, tmp_path):
        write(tmp_path / "s.csv", "method,acc,note\nmixup,0.942,ok\ncutmix,92.9%,\n")
        idx = ArtifactIndex.build([tmp_path])
        assert sorted((l.key, l.text) for l in idx.leaves) == [("column=acc&row=method:cutmix", "92.9"),
                                                               ("column=acc&row=method:mixup", "0.942")]

    def test_csv_numeric_id_column_by_header(self, tmp_path):
        write(tmp_path / "s.csv", "seed,acc\n1,0.94\n2,0.95\n")
        keys = sorted(l.key for l in ArtifactIndex.build([tmp_path]).leaves)
        assert keys == ["column=acc&row=seed:1", "column=acc&row=seed:2"]

    def test_csv_without_id_column(self, tmp_path):
        write(tmp_path / "s.csv", "lr,acc\n0.1,0.94\n0.1,0.95\n")
        keys = sorted(l.key for l in ArtifactIndex.build([tmp_path]).leaves)
        assert keys == ["column=acc&row-index=0", "column=acc&row-index=1", "column=lr&row-index=0",
                        "column=lr&row-index=1"]

    def test_tsv_odd_headers(self, tmp_path):
        write(tmp_path / "s.tsv", "x\tacc&f1\tacc&f1\t\n0.5\t0.6\t0.7\t0.8\n")
        keys = sorted(l.key for l in ArtifactIndex.build([tmp_path]).leaves)
        assert keys == ["column-index=1&row-index=0", "column-index=2&row-index=0", "column-index=3&row-index=0",
                        "column=x&row-index=0"]

    def test_notebook_outputs(self, tmp_path):
        nb = {"nbformat": 4, "nbformat_minor": 5, "cells": [
            {"id": "abc", "cell_type": "code", "source": "print(0.123)", "outputs": [
                {"output_type": "stream", "name": "stdout", "text": ["acc 0.913\n", "loss 1.79\n"]},
                {"output_type": "execute_result", "data": {"text/plain": "0.5", "application/json": {"a": 0.25}}}]},
            {"cell_type": "code", "source": "", "outputs": [
                {"output_type": "display_data", "data": {"text/plain": ["7.5"], "image/png": "iVBOR0.5"}}]},
            {"id": "md", "cell_type": "markdown", "source": "0.77"}]}
        write(tmp_path / "n.ipynb", json.dumps(nb))
        idx = ArtifactIndex.build([tmp_path])
        assert sorted((l.key, l.text) for l in idx.leaves) == [
            ("cell-id=abc/output/0/stream#0", "0.913"), ("cell-id=abc/output/0/stream#1", "1.79"),
            ("cell-id=abc/output/1/application/json/a", "0.25"), ("cell-id=abc/output/1/text/plain#0", "0.5"),
            ("cell-index=1/output/0/text/plain#0", "7.5")]
        assert "no id" in idx.notes[0].reason

    def test_skips_are_recorded(self, tmp_path):
        write(tmp_path / "ok.json", '{"a": 1.5}')
        write(tmp_path / "notes.txt", "0.5")
        write(tmp_path / "broken.json", "{")
        (tmp_path / "bin.json").write_bytes(b"\x00\x01{}")
        (tmp_path / "latin.csv").write_bytes(b"caf\xe9,1\n")
        write(tmp_path / "big.json", '{"a": [' + ",".join(["1.5"] * 1000) + "]}")
        write(tmp_path / ".git" / "x.json", '{"a": 1.5}')
        write(tmp_path / "__pycache__" / "x.json", '{"a": 1.5}')
        idx = ArtifactIndex.build([tmp_path], max_bytes=1000)
        reasons = {Path(s.path).name: s.reason for s in idx.skipped}
        assert reasons["notes.txt"] == "not a format scan reads"
        assert reasons["broken.json"].startswith("could not be parsed as JSON")
        assert reasons["bin.json"] == "binary, not text"
        assert reasons["latin.csv"] == "not UTF-8 text"
        assert reasons["big.json"].startswith("larger than")
        assert reasons[".git"] == reasons["__pycache__"] == "hidden or tool directory"
        assert [f.path.rpartition("/")[2] for f in idx.files] == ["ok.json"]
        assert sum(idx.skip_summary().values()) == len(idx.skipped) == 7

    @pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
    def test_directory_links_are_not_followed(self, tmp_path):
        write(tmp_path / "real" / "m.json", '{"a": 1.5}')
        (tmp_path / "top").mkdir()
        try:
            os.symlink(tmp_path / "real", tmp_path / "top" / "link", target_is_directory=True)
        except OSError:
            pytest.skip("cannot create symlinks here (Windows without developer mode)")
        idx = ArtifactIndex.build([tmp_path / "top"])
        assert idx.files == [] and idx.skipped[0].reason == "a link to a directory, not followed"

    def test_walk_order_is_nfc_code_point_order(self, tmp_path):
        # "e" plus a combining accent is stored as written on most file
        # systems and shown in NFC; case-insensitive file systems (Windows,
        # macOS by default) merge "b" and "B", so the expected order is
        # computed from what the file system kept.
        for name in ["b", "B", "a", "e\u0301x", "\u00e9a", "Z", "_"]:
            write(tmp_path / name / "m.json", '{"x": 1.5}')
        kept = sorted(unicodedata.normalize("NFC", n) for n in os.listdir(tmp_path))
        files = [f.path.split("/")[-2] for f in ArtifactIndex.build([tmp_path]).files]
        assert files == kept
        assert files[0] in ("B", "Z") and files[-2:] == ["\u00e9a", "\u00e9x"]
        assert all(f == unicodedata.normalize("NFC", f) for f in files)

    def test_overlapping_against_paths_are_read_once(self, tmp_path):
        write(tmp_path / "runs" / "a" / "m.json", '{"x": 1.5}')
        idx = ArtifactIndex.build([tmp_path / "runs", tmp_path / "runs" / "a"])
        assert len(idx.files) == 1

    def test_missing_path(self, tmp_path):
        with pytest.raises(artifacts.ArtifactError, match="does not exist"):
            ArtifactIndex.build([tmp_path / "nope"])

    @pytest.mark.parametrize("name, stem", [
        ("cutmix-s2-old", "cutmix-s2"), ("cutmix-s2", "cutmix-s2"), ("metrics_v2", "metrics"),
        ("2026-12-07_mixup", "mixup"), ("mixup-20261207-1530", "mixup"), ("run.bak", "run"),
        ("2026-12-07", ""), ("mixup-s1", "mixup-s1"), ("v2", ""), ("old_metrics_prev", "metrics"),
    ])
    def test_version_stem(self, name, stem):
        assert version_stem(name) == stem

    def test_newer_versions(self, tmp_path):
        a = write(tmp_path / "runs" / "x-old" / "m.json", '{"v": 1}')
        b = write(tmp_path / "runs" / "x" / "m.json", '{"v": 2}')
        c = write(tmp_path / "runs" / "x-2026-12-08" / "m.json", '{"v": 3}')
        d = write(tmp_path / "runs" / "y" / "m.json", '{"v": 4}')
        for path, t in ((a, 300), (b, 100), (c, 200), (d, 50)):
            os.utime(path, ns=(t * 10**9, t * 10**9))
        idx = ArtifactIndex.build([tmp_path / "runs"])
        p = lambda name: f"{(tmp_path / 'runs').as_posix()}/{name}/m.json"
        # x-old is marked old, so it is the oldest despite its later time.
        assert [f.path for f in idx.newer_versions(p("x-old"))] == [p("x-2026-12-08"), p("x")]
        assert [f.path for f in idx.newer_versions(p("x"))] == [p("x-2026-12-08")]
        assert idx.newer_versions(p("x-2026-12-08")) == []
        assert idx.newer_versions(p("y")) == []

    def test_equal_times_make_nothing_newer(self, tmp_path):
        for name in ("x-v1", "x-v2"):
            os.utime(write(tmp_path / name / "m.json", '{"v": 1}'), ns=(10**18, 10**18))
        idx = ArtifactIndex.build([tmp_path])
        assert all(idx.newer_versions(f.path) == [] for f in idx.files)

    def test_non_ascii_paths(self, tmp_path):
        write(tmp_path / "résultats" / "expé-ü" / "métriques.json", '{"précision": 0.913}')
        idx = ArtifactIndex.build([tmp_path / "résultats"])
        assert idx.leaves[0].key == "/précision"
        assert idx.leaves[0].file.endswith("résultats/expé-ü/métriques.json")


# --- matching ------------------------------------------------------------------

class TestFixture:
    """The fixture report covers every status."""

    def test_statuses(self, project):
        r = scan_report(project / "overnight.md", [project / "runs"], root=project)
        got = {(n.number.line, n.number.text): n.status for n in r.numbers if n.status != "CONTEXT"}
        assert got == {
            (13, "94.2%"): "MATCH", (13, "0.942"): "MATCH", (14, "1.3"): "MATCH", (15, "93.1%"): "STALE",
            (15, "0.947"): "AMBIGUOUS", (16, "1.83"): "NEAR", (16, "0.41"): "NO_SOURCE",
            (22, "94.2"): "MATCH", (22, "0.1"): "MATCH", (22, "3"): "MATCH",
            (23, "92.9"): "MATCH", (23, "0.6"): "MATCH", (23, "3"): "MATCH"}
        assert r.counts == {"MATCH": 9, "AMBIGUOUS": 1, "STALE": 1, "NEAR": 1, "NO_SOURCE": 1, "CONTEXT": 16}
        assert r.exit_code == 1

    def test_context_numbers(self, project):
        r = scan_report(project / "overnight.md", [project / "runs"], root=project)
        reasons = {(n.number.line, n.number.text): n.number.reason for n in r.numbers if n.status == "CONTEXT"}
        assert reasons[(3, "3")] == "a reference to a section, figure, table or equation"
        assert reasons[(8, "2018")] == "looks like a year"
        assert reasons[(8, "4")] == "a citation"
        assert reasons[(7, "3")] == "a count (seeds, runs, samples, ...)"
        assert reasons[(7, "0.1")] == "a setting or sample size, not a result"
        assert reasons[(9, "2")] == "a reference to a section, figure, table or equation"
        assert all(n.note.startswith("Not checked: ") for n in r.numbers if n.status == "CONTEXT")

    def test_contract_shape(self, project):
        d = scan_report("overnight.md", ["runs"], root=project).to_dict()
        assert list(d) == ["report", "against", "counts", "skipped", "numbers"]
        assert list(d["skipped"]) == ["total", "reasons"]
        assert d["report"] == "overnight.md" and d["against"] == ["runs"]
        assert list(d["counts"]) == ["MATCH", "AMBIGUOUS", "STALE", "NEAR", "NO_SOURCE", "CONTEXT"]
        for n in d["numbers"]:
            assert list(n) == ["text", "line", "col", "context", "status", "candidates", "near", "note", "warnings"]
            for c in n["candidates"]:
                assert list(c) == ["file", "key", "value", "scale"] and c["scale"] in (1, 100)
            if n["near"] is not None:
                assert list(n["near"]) == ["file", "key", "value", "relative_error"]
        num = {(n["line"], n["text"]): n for n in d["numbers"]}
        assert num[(13, "94.2%")]["candidates"] == [
            {"file": "runs/summary.csv", "key": "column=acc_mean&row=method:mixup", "value": "0.9422", "scale": 100}]
        assert num[(16, "1.83")]["near"] == {"file": "runs/summary.csv", "key": "column=loss_mean&row=method:mixup",
                                             "value": "1.843", "relative_error": "0.0071"}
        assert json.loads(json.dumps(d)) == d

    def test_notes(self, project):
        r = by_text(scan_report("overnight.md", ["runs"], root=project), line=True)
        assert "newer runs/cutmix-s2/metrics.json has 0.9240" in r[(15, "93.1%")].note
        assert r[(15, "93.1%")].candidates[0].file == "runs/cutmix-s2-old/metrics.json"
        amb = r[(15, "0.947")]
        assert [(c.file, c.key) for c in amb.candidates] == [("runs/cutmix-s1/metrics.json", "/val/acc"),
                                                             ("runs/mixup-s2/metrics.json", "/val/acc")]
        assert "Name the run, split or key" in amb.note
        derived = r[(14, "1.3")]
        assert derived.candidates[0].to_dict() == {
            "file": "runs/summary.csv", "key": "column=acc_mean&row=method:mixup - column=acc_mean&row=method:cutmix",
            "value": "0.0132", "scale": 100}
        assert "Derived:" in derived.note and "candidate only" in derived.note
        assert "Precision warning" in r[(22, "3")].note

    def test_all_numbers_checks_context_too(self, project):
        r = scan_report("overnight.md", ["runs"], root=project, all_numbers=True)
        assert r.counts["CONTEXT"] == 0
        assert len(r.numbers) == 29

    def test_crlf_report_gives_the_same_result(self, project):
        text = (project / "overnight.md").read_text(encoding="utf-8")
        (project / "crlf.md").write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        a = scan_report("overnight.md", ["runs"], root=project).to_dict()
        b = scan_report("crlf.md", ["runs"], root=project).to_dict()
        b["report"] = a["report"]
        assert a == b

    def test_same_result_every_time_and_nothing_written(self, project):
        before = sorted((p.as_posix(), p.stat().st_mtime_ns) for p in project.rglob("*"))
        a = scan_report("overnight.md", ["runs"], root=project).to_dict()
        b = scan_report("overnight.md", ["runs"], root=project).to_dict()
        assert a == b
        assert sorted((p.as_posix(), p.stat().st_mtime_ns) for p in project.rglob("*")) == before

    def test_non_ascii_paths(self, tmp_path):
        root = tmp_path / "projé"
        shutil.copytree(FIXTURE / "runs", root / "résultats ü")
        shutil.copy(FIXTURE / "overnight.md", root / "rapport-é.md")
        r = scan_report("rapport-é.md", ["résultats ü"], root=root)
        assert r.report == "rapport-é.md"
        assert r.counts["MATCH"] == 9
        assert any(c.file.startswith("résultats ü/") for n in r.numbers for c in n.candidates)


def run_scan(tmp_path, report_text, files, **kw):
    write(tmp_path / "r.md", report_text)
    for name, text in files.items():
        write(tmp_path / "runs" / name, text)
    return scan_report("r.md", ["runs"], root=tmp_path, **kw)


class TestMatching:
    def test_rounding_half_up_and_half_even_note(self, tmp_path):
        r = run_scan(tmp_path, "Acc 0.912 and 0.914.", {"a/m.json": '{"x": 0.9125, "y": 0.9135}'})
        a, b = r.numbers
        # 0.9125 gives 0.912 only when halves round to even; 0.9135 gives 0.914 both ways.
        assert a.status == "MATCH" and "halves round to even" in a.note
        assert b.status == "MATCH" and "halves round to even" not in b.note

    def test_truncation_is_not_a_match(self, tmp_path):
        r = run_scan(tmp_path, "Acc 0.913.", {"a/m.json": '{"x": 0.9138}'})
        assert r.numbers[0].status == "NEAR"

    def test_scale_100(self, tmp_path):
        r = run_scan(tmp_path, "Acc 91.3% and 91.3 and 0.913.", {"a/m.json": '{"x": 0.9132}'})
        assert [(n.status, n.candidates[0].scale) for n in r.numbers] == [("MATCH", 100), ("MATCH", 100),
                                                                          ("MATCH", 1)]

    def test_negative_values(self, tmp_path):
        r = run_scan(tmp_path, "Change -0.4 here.", {"a/m.json": '{"x": -0.41, "y": 0.4}'})
        assert r.numbers[0].status == "MATCH" and r.numbers[0].candidates[0].key == "/x"

    def test_precision_of_the_literal_decides(self, tmp_path):
        r = run_scan(tmp_path, "Acc 0.90 and 0.9.", {"a/m.json": '{"x": 0.904}'})
        assert [n.status for n in r.numbers] == ["MATCH", "MATCH"]
        r = run_scan(tmp_path, "Acc 0.910.", {"a/m.json": '{"x": 0.9104}'})
        assert r.numbers[0].status == "MATCH"
        r = run_scan(tmp_path, "Acc 0.910.", {"a/m.json": '{"x": 0.9106}'})
        assert r.numbers[0].status == "NEAR"

    def test_long_and_extreme_numbers(self, tmp_path):
        big = "1234567890" * 7
        r = run_scan(tmp_path, f"# Results\n\nValues {big} and 1e400 and 1e-400 and 0.5.",
                     {"m.json": f'{{"big": {big}, "huge": 1e400, "half": 0.5, "tiny": 1e-9000}}'})
        assert [n.status for n in r.numbers] == ["MATCH", "MATCH", "NO_SOURCE", "MATCH"]

    def test_same_value_under_two_keys_is_ambiguous(self, tmp_path):
        r = run_scan(tmp_path, "Acc 0.913.", {"a/m.json": '{"test": 0.9131}', "b/m.json": '{"val": 0.9134}'})
        n = r.numbers[0]
        assert n.status == "AMBIGUOUS" and len(n.candidates) == 2 and n.total_candidates == 2
        assert r.exit_code == 1

    def test_coincidence_rule_turns_ambiguous_into_a_warning(self, tmp_path):
        # 15 or more values within ten rounding steps: chance matches are expected.
        values = {f"k{i}": i for i in range(-7, 14)}
        r = run_scan(tmp_path, "We won 3 overall.", {"a/m.json": json.dumps(values),
                                                     "b/m.json": '{"other": 3}'})
        n = r.numbers[0]
        assert n.status == "MATCH" and len(n.candidates) == 2
        assert "Precision warning" in n.note

    @pytest.mark.parametrize("fillers, status", [(12, "AMBIGUOUS"), (13, "MATCH")])
    def test_coincidence_threshold_is_fifteen_values_in_the_window(self, tmp_path, fillers, status):
        # The window for 0.913 is 0.9025 to 0.9235: ten steps of 0.001 either side.
        # Two candidates plus `fillers` other values in the window: 14 or 15.
        others = [f"0.{v}" for v in list(range(903, 913)) + list(range(914, 924))][:fillers]
        filler = "{" + ", ".join(f'"k{i}": {v}' for i, v in enumerate(others)) + "}"
        n = run_scan(tmp_path, "Acc 0.913.", {"a/m.json": '{"x": 0.9131}', "b/m.json": '{"x": 0.9132}',
                                              "c/m.json": filler}).numbers[0]
        assert n.status == status
        assert ("Precision warning: 15 artifact values" in n.note) == (status == "MATCH")
        assert scan.COINCIDENCE_COUNT == 15 and scan.COINCIDENCE_STEPS == 10

    def test_single_short_match_carries_the_warning(self, tmp_path):
        # 15 values near 0.5 (0.0 to 1.5) that do not round to it, plus the match: 16 in the window.
        others = [f"{v / 10}" for v in range(16) if v != 5]
        filler = "{" + ", ".join(f'"k{i}": {v}' for i, v in enumerate(others)) + "}"
        n = run_scan(tmp_path, "Acc 0.5.", {"a/m.json": '{"x": 0.5}', "b/m.json": filler}).numbers[0]
        assert n.status == "MATCH" and len(n.candidates) == 1 and "Precision warning" in n.note

    def test_many_candidates_are_listed_up_to_a_limit(self, tmp_path):
        files = {f"r{i:02d}/m.json": '{"x": 0.5}' for i in range(25)}
        n = run_scan(tmp_path, "Acc 0.5.", files).numbers[0]
        assert n.total_candidates == 25 and len(n.candidates) == scan.MAX_LISTED
        assert f"first {scan.MAX_LISTED} of 25" in n.note

    def test_stale_by_modification_time(self, tmp_path):
        r = run_scan(tmp_path, "Acc 0.913.", {"x-2026-12-01/m.json": '{"acc": 0.9131}',
                                              "x-2026-12-02/m.json": '{"acc": 0.9200}'})
        os.utime(tmp_path / "runs/x-2026-12-01/m.json", ns=(10**18, 10**18))
        os.utime(tmp_path / "runs/x-2026-12-02/m.json", ns=(2 * 10**18, 2 * 10**18))
        r = scan_report("r.md", ["runs"], root=tmp_path)
        assert r.numbers[0].status == "STALE"
        # Swap the times: the matching file is now the newest, so it is current.
        os.utime(tmp_path / "runs/x-2026-12-01/m.json", ns=(3 * 10**18, 3 * 10**18))
        assert scan_report("r.md", ["runs"], root=tmp_path).numbers[0].status == "MATCH"

    def test_newer_version_with_the_same_value_is_one_match(self, tmp_path):
        run_scan(tmp_path, "Acc 0.913.", {"x-old/m.json": '{"acc": 0.9131}', "x/m.json": '{"acc": 0.9129}'})
        n = scan_report("r.md", ["runs"], root=tmp_path).numbers[0]
        assert n.status == "MATCH" and [c.file for c in n.candidates] == ["runs/x/m.json"]

    def test_newer_version_without_the_key_is_not_evidence(self, tmp_path):
        n = run_scan(tmp_path, "Acc 0.913.", {"x-old/m.json": '{"acc": 0.9131}', "x/m.json": '{"loss": 2}'}).numbers[0]
        assert n.status == "MATCH"

    def test_fresh_match_wins_over_stale(self, tmp_path):
        n = run_scan(tmp_path, "Acc 0.913.", {"x-old/m.json": '{"acc": 0.9131}', "x/m.json": '{"acc": 0.95}',
                                              "y/m.json": '{"acc": 0.9132}'}).numbers[0]
        assert n.status == "MATCH" and n.candidates[0].file == "runs/y/m.json"
        assert "Older output also has it" in n.note

    def test_near_limit_is_five_percent(self, tmp_path):
        r = run_scan(tmp_path, "Acc 1.00 and 2.00.", {"a/m.json": '{"x": 1.05, "y": 2.11}'})
        assert [n.status for n in r.numbers] == ["NEAR", "NO_SOURCE"]
        assert r.numbers[0].near.to_dict()["relative_error"] == "0.050"

    def test_zero_is_never_near(self, tmp_path):
        assert run_scan(tmp_path, "Diff 0.0 here.", {"a/m.json": '{"x": 0.06}'}).numbers[0].status == "NO_SOURCE"

    def test_derived_differences(self, tmp_path):
        # Across run directories, only values other report numbers match are paired.
        files = {"mixup/m.json": '{"acc": 0.9422}', "cutmix/m.json": '{"acc": 0.9290}'}
        r = run_scan(tmp_path, "# Results\n\nMixup reaches 0.9422 and CutMix 0.9290. "
                               "Mixup improves over CutMix by 1.32 points.", files)
        n = r.numbers[2]
        assert n.status == "MATCH" and n.warnings == ("derived",)
        assert n.candidates[0].to_dict() == {"file": "runs/mixup/m.json - runs/cutmix/m.json", "key": "/acc",
                                             "value": "0.0132", "scale": 100}

    def test_derived_only_with_a_cue(self, tmp_path):
        files = {"m.json": '{"mixup": {"acc": 0.9422}, "cutmix": {"acc": 0.9290}}'}
        assert run_scan(tmp_path, "Mixup reaches 1.32 overall.", files).numbers[0].status == "NO_SOURCE"
        assert run_scan(tmp_path, "Mixup gains 1.32 overall.", files).numbers[0].status == "MATCH"

    def test_derived_within_one_json_file(self, tmp_path):
        r = run_scan(tmp_path, "A gain of 0.013 here.", {"m.json": '{"mixup": {"acc": 0.942}, "cutmix": {"acc": 0.929}}'})
        assert r.numbers[0].status == "MATCH" and r.numbers[0].candidates[0].key == "/mixup/acc - /cutmix/acc"

    def test_derived_search_is_bounded(self, tmp_path, monkeypatch):
        monkeypatch.setattr(scan, "MAX_GROUP", 3)
        files = {"m.json": json.dumps({f"r{i}": {"acc": i / 10} for i in range(5)})}
        r = run_scan(tmp_path, "Mixup improves by 0.37 points.", files)
        assert r.derived_skipped >= 1
        assert "not searched for differences" in " ".join(scan.render_text(r).split())

    def test_errors(self, tmp_path):
        write(tmp_path / "r.md", "0.5")
        with pytest.raises(ScanError, match="is not a file"):
            scan_report(tmp_path / "missing.md", [tmp_path])
        with pytest.raises(ScanError, match="does not exist"):
            scan_report(tmp_path / "r.md", [tmp_path / "nope"])
        with pytest.raises(ScanError, match="at least one"):
            scan_report(tmp_path / "r.md", [])
        write(tmp_path / "r.docx", "0.5")
        with pytest.raises(ScanError, match="LaTeX"):
            scan_report(tmp_path / "r.docx", [tmp_path])

    def test_against_may_be_a_single_path_string(self, tmp_path):
        write(tmp_path / "m.json", '{"x": 0.5}')
        write(tmp_path / "r.md", "Value 0.5.")
        assert scan_report(tmp_path / "r.md", str(tmp_path / "m.json")).numbers[0].status == "MATCH"

    def test_performance(self, tmp_path):
        """300 report numbers against 2,000 artifact files in seconds."""
        runs = tmp_path / "runs"
        for i in range(2000):
            write(runs / f"exp{i // 20:03d}" / f"seed{i % 20:02d}.json",
                  json.dumps({"test": {"acc": round(0.5 + (i * 7919 % 4999) / 10000, 4), "loss": i / 997},
                              "epochs": [{"step": s, "acc": (i + s) / 4001} for s in range(5)]}))
        lines = [f"The variant improves by {(k * 37 % 1000) / 1000:.3f} with acc {(k * 7 % 500) / 1000 + 0.5:.4f}."
                 for k in range(150)]
        write(tmp_path / "r.md", "# Results\n\n" + "\n".join(lines) + "\n")
        start = time.perf_counter()
        r = scan_report("r.md", ["runs"], root=tmp_path)
        elapsed = time.perf_counter() - start
        assert sum(1 for n in r.numbers if n.status != "CONTEXT") == 300
        assert len(r.index.files) == 2000
        assert elapsed < 10, elapsed


# --- the command -------------------------------------------------------------

class TestCommand:
    def test_plain_output(self, project, monkeypatch, capsys):
        monkeypatch.chdir(project)
        assert main(["scan", "overnight.md", "--against", "runs"]) == 1
        out = capsys.readouterr().out
        assert out.startswith("overnight.md: 29 numbers, 13 look like results (others: ")
        assert "Searched 8 files under runs (29 values)." in out
        for heading in ("NO SOURCE (1)", "STALE (1)", "NEAR (1)", "AMBIGUOUS (1)", "MATCH (9)"):
            assert heading in out
        assert out.index("NO SOURCE (1)") < out.index("MATCH (9)")
        assert "... and 4 more MATCH" in out
        assert "MATCH 9  AMBIGUOUS 1  STALE 1  NEAR 1  NO SOURCE 1  (not checked: 16)" in out
        last = out.strip().splitlines()
        assert any(l.startswith("Nothing written. Next: ") for l in last[-3:])

    def test_json_output(self, project, monkeypatch, capsys):
        monkeypatch.chdir(project)
        assert main(["scan", "overnight.md", "--against", "runs", "--json"]) == 1
        d = json.loads(capsys.readouterr().out)
        assert d == scan_report("overnight.md", ["runs"]).to_dict()

    def test_exit_zero_when_everything_matches(self, tmp_path, monkeypatch, capsys):
        write(tmp_path / "r.md", "# Results\n\nAccuracy 94.2% in 2026.\n")
        write(tmp_path / "runs" / "a" / "m.json", '{"acc": 0.9422}')
        monkeypatch.chdir(tmp_path)
        assert main(["scan", "r.md", "--against", "runs"]) == 0
        out = capsys.readouterr().out
        assert "Next: nothing flagged" in out
        assert main(["scan", "r.md", "--against", "runs", "--all"]) == 1  # the year is now checked

    def test_nothing_result_like(self, tmp_path, monkeypatch, capsys):
        write(tmp_path / "r.md", "# Setup\n\nWe ran 3 seeds in 2026.\n")
        write(tmp_path / "runs" / "m.json", "{}")
        monkeypatch.chdir(tmp_path)
        assert main(["scan", "r.md", "--against", "runs"]) == 0
        assert "nothing looked like a result" in capsys.readouterr().out

    def test_several_against_and_skips(self, tmp_path, monkeypatch, capsys):
        write(tmp_path / "r.md", "Acc 0.5 and 0.7.")
        write(tmp_path / "a" / "m.json", '{"x": 0.5}')
        write(tmp_path / "b" / "m.csv", "k,v\nx,0.7\n")
        write(tmp_path / "b" / "model.pt", "weights")
        monkeypatch.chdir(tmp_path)
        assert main(["scan", "r.md", "--against", "a", "--against", "b"]) == 0
        out = capsys.readouterr().out
        assert "Searched 2 files under a, b" in out and "Skipped 1 path: 1 not a format scan reads." in out
        assert main(["scan", "r.md", "--against", "a", "--against", "b", "--json"]) == 0
        captured = capsys.readouterr()
        assert json.loads(captured.out)["against"] == ["a", "b"]
        assert "1 artifact path(s) were skipped" in captured.err

    def test_demo_readme_shows_the_real_output(self, monkeypatch, capsys):
        demo = Path(__file__).parent.parent / "examples" / "scan-demo"
        readme = (demo / "README.md").read_text(encoding="utf-8")
        command = "$ cribrate scan mixup-ablation.md --against runs/\n"
        shown = readme[readme.index(command) + len(command):].split("\n```", 1)[0]
        monkeypatch.setenv("COLUMNS", "88")
        monkeypatch.chdir(demo)
        assert main(["scan", "mixup-ablation.md", "--against", "runs/"]) == 1
        assert capsys.readouterr().out.rstrip("\n") == shown

    def test_usage_errors_exit_two(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        assert main(["scan", "missing.md", "--against", "."]) == 2
        assert "is not a file" in capsys.readouterr().err
        write(tmp_path / "r.md", "0.5")
        assert main(["scan", "r.md", "--against", "nope"]) == 2
        with pytest.raises(SystemExit) as e:
            main(["scan", "r.md"])
        assert e.value.code == 2


# --- regressions from the v0.2a review ------------------------------------------

def checked(r):
    return [(n.number.text, n.status) for n in r.numbers if n.status != "CONTEXT"]


class TestReviewTokens:
    @pytest.mark.parametrize("line, want", [
        ("latency 100ms", ["100"]), ("12ms", ["12"]), ("took 45s", ["45"]), ("p50 of 1.5ms", ["1.5"]),
        ("a 13B model", []), ("A100 80GB GPU", ["80"]), ("up to 128K context", []), ("1,234ms", ["1,234"]),
        ("12mx", []), ("3.5GHz", ["3.5"]), ("1.2e-3s", ["1.2"]),
    ])
    def test_glued_unit_never_cuts_the_number_short(self, line, want):
        assert [t.body for t in tokens(line)] == want

    def test_glued_units_do_not_match_a_prefix(self, tmp_path):
        r = run_scan(tmp_path, "# Results\n\np50 latency was 12ms and p99 was 100ms on a 13B model; run took 45s.",
                     {"a/s.json": '{"p50_ms": 99, "runs": 3, "speedup": 4.0}'})
        assert checked(r) == [("12", "NO_SOURCE"), ("100", "NEAR"), ("45", "NO_SOURCE")]


class TestReviewVersions:
    @pytest.mark.parametrize("name, stem", [("v1-old", ""), ("v2-bak", ""), ("v1", ""), ("old-v1", ""),
                                            ("exp-v2-old", "exp"), ("mix-s1-old", "mix-s1")])
    def test_version_stem_strips_until_nothing_changes(self, name, stem):
        assert version_stem(name) == stem

    @pytest.mark.parametrize("old, new", [("v1-old", "v1"), ("v2-bak", "v2")])
    def test_marked_old_version_dir_is_stale(self, tmp_path, old, new):
        r = run_scan(tmp_path, "Accuracy was 0.8731.",
                     {f"{old}/m.json": '{"acc": 0.8731}', f"{new}/m.json": '{"acc": 0.9012}'})
        assert r.numbers[0].status == "STALE"


class TestReviewHeadings:
    BODY = ("\n\n## Setup\n\nWe trained on 4 A100s for 36 hours using 512 tokens of context, top 5 checkpoints, "
            "2 nodes.\n\n## Results\n\nAccuracy 91.3% over 7 races.\n")

    @pytest.mark.parametrize("title", ["Weekly report", "Experiment report", "Evaluation of fastpath",
                                       "Ablation: data augmentation on CIFAR-10", "Benchmark Performance Report"])
    def test_title_does_not_make_the_setup_a_results_section(self, title):
        found = numbers_in(f"# {title}" + self.BODY, result_like=True)
        assert [n.text for n in found] == ["91.3%", "7"]

    def test_results_title_still_counts(self):
        assert [n.text for n in numbers_in("# Results\n\n## Mixup\n\nWon 7 races.\n", result_like=True)] == ["7"]

    def test_setup_subsection_of_results_is_not_results(self):
        text = "# Report\n\n## Results\n\n### Setup\n\nUsed 4 GPUs.\n\n### Mixup\n\nWon 7 races.\n"
        assert [n.text for n in numbers_in(text, result_like=True)] == ["7"]


class TestReviewMath:
    @pytest.mark.parametrize("text", [r"$2.3 \times 10^{-7}$", r"$2.3\times10^{-7}$", "2.3 × 10^-7", "2.3·10^{-7}",
                                      "2.3 x 10^-7", "2.3 × 10⁻⁷", r"$2.3 \cdot 10^{ -7 }$", "2.3 × 10^−7"])
    def test_scientific_notation_is_one_literal(self, text):
        n = one(f"# Results\n\nThe p-value was {text} overall.")
        assert n.value == Decimal("2.3e-7") and n.significant == 2 and n.result_like
        assert n.text == text.strip("$")

    def test_scientific_notation_matches_the_artifact(self, tmp_path):
        r = run_scan(tmp_path, "# Results\n\nRegression p-value was 2.3e-7, or $2.3 \\times 10^{-7}$; "
                               "$p = 3.3 \\times 10^{-4}$.",
                     {"o/r.json": '{"reg": {"p": 2.3e-07}, "t": {"p": 0.000334}}'})
        assert [s for _, s in checked(r)] == ["MATCH", "MATCH", "MATCH"]

    @pytest.mark.parametrize("text", [r"$F_{1} = 0.887$", r"$\chi^2(2) = 7.13$", r"$R^2 = 0.887$",
                                      r"$\eta^2 = 0.887$", "R^2 = 0.887", r"$x_{ij}^{2} = 0.887$"])
    def test_math_indices_are_context(self, text):
        found = numbers_in(f"# Results\n\nWe found {text} here.")
        assert [n.text for n in found if n.result_like] == [n.text for n in found if "." in n.text]
        assert all(n.reason == "a math index" for n in found if not n.result_like)

    @pytest.mark.parametrize("text", ["t(58) = 3.41", "F(1, 58) = 3.41", "t(57.3) = 3.41", "χ2(2) = 3.41"])
    def test_degrees_of_freedom_are_context(self, text):
        found = numbers_in(f"# Results\n\nWe found {text} here.")
        assert [n.text for n in found if n.result_like] == ["3.41"]
        assert {n.reason for n in found if not n.result_like} == {"degrees of freedom"}

    def test_latex_percent_and_plus_minus(self):
        n = one(r"# Results\n\nAccuracy was $8.68\%$ here.".replace(r"\n", "\n"))
        assert n.percent and n.value == Decimal("8.68")
        a, b = numbers_in(r"Accuracy $0.91 \pm 0.02$ here.")
        assert (a.role, b.role, b.value) == ("value", "uncertainty", Decimal("0.02"))


class TestReviewConfidenceLevel:
    @pytest.mark.parametrize("text", ["t(58) = 3.41, d = 0.88, 95% CI [0.12, 0.34]", "(95% CI: 0.12-0.34)",
                                      "a 90 % confidence interval of [0.12, 0.34]", "the 99% credible interval",
                                      "89% HDI of [0.12, 0.34]", "a 0.95 confidence band"])
    def test_confidence_level_is_context(self, text):
        found = numbers_in(f"# Results\n\nWe report {text}.")
        level = [n for n in found if n.value in (95, 90, 99, 89, Decimal("0.95"))][0]
        assert not level.result_like and level.reason == "a confidence level"
        assert all(n.result_like for n in found if n is not level and n.reason != "degrees of freedom")

    def test_other_percentages_stay_results(self):
        assert one("# Results\n\nAccuracy 95% on the test set.").result_like


class TestReviewDecoys:
    def test_counters_are_not_sources(self, tmp_path):
        log = "".join(json.dumps({"iter": i, "step": i, "latency_ms": 12.5}) + "\n" for i in range(100))
        files = {"v1/iters.jsonl": log, "s0/m.json": '{"seed": 2, "acc": 0.9}', "t/log.csv": "loss,step\n0.5,25\n"}
        r = run_scan(tmp_path, "# Results\n\nMemory use fell 25% and the gap was 2.0 points; loss 0.5.", files)
        assert checked(r)[:2] == [("25%", "NO_SOURCE"), ("2.0", "NO_SOURCE")]
        assert all(l.key.rpartition("/")[2] not in ("iter", "step", "seed") for l in r.index.leaves)
        assert r.index.counters == 202
        assert "202 counters (iter, step, seed, ...) not used" in " ".join(scan.render_text(r).split())

    def test_scale_100_only_for_fractions(self, tmp_path):
        r = run_scan(tmp_path, "# Results\n\nThe CI was [0.12, 0.34]; latency 100 ms; accuracy 12%.",
                     {"o/r.json": '{"ttest": {"p": 0.00118, "p_value": 0.0034}, "runs": 1, "acc": 0.1201}'})
        assert checked(r) == [("0.12", "MATCH"), ("0.34", "NO_SOURCE"), ("100", "NO_SOURCE"), ("12%", "MATCH")]
        assert r.numbers[0].candidates[0].key == "/acc"


class TestReviewInequalities:
    REPORT = "# Results\n\nThe effect was significant (p < 0.001).\nAlso significant at p < .05.\n"

    def test_relation_is_read(self):
        found = numbers_in("# Results\n\np < 0.001, p<.05, $p \\leq 0.05$, at least 90%, p = 0.03, a -> 0.7, x ≥ 3.2")
        assert [n.relation for n in found] == ["<", "<", "<=", ">=", "", "", ">="]
        quoted = numbers_in("# Results\n\n> 0.91 accuracy, p > 0.05\n> > 0.5")
        assert [n.relation for n in quoted] == ["", ">", ""]

    def test_violated_bound_is_never_a_match(self, tmp_path):
        r = run_scan(tmp_path, self.REPORT, {"a/s.json": '{"p": 0.0014}'})
        n = r.numbers[0]
        assert n.status == "NO_SOURCE" and "0.0014" in n.note and "not below 0.001" in n.note
        r = run_scan(tmp_path, self.REPORT, {"a/s.json": '{"p": 0.051}'})
        assert r.numbers[1].status == "NO_SOURCE" and "not below .05" in r.numbers[1].note
        assert r.exit_code == 1

    def test_satisfied_bound_is_a_candidate(self, tmp_path):
        r = run_scan(tmp_path, self.REPORT, {"a/s.json": '{"p": 0.0002, "q": 0.011}'})
        a, b = r.numbers
        assert a.status == "MATCH" and a.candidates[0].key == "/p" and "is below 0.001" in a.note
        assert b.status == "MATCH" and b.candidates[0].key == "/q"

    def test_several_satisfying_values_are_ambiguous(self, tmp_path):
        r = run_scan(tmp_path, self.REPORT, {"a/s.json": '{"p": 0.0002, "p2": 0.0005}'})
        assert r.numbers[0].status == "AMBIGUOUS"

    def test_greater_than(self, tmp_path):
        r = run_scan(tmp_path, "# Results\n\nAccuracy above 90% and at least 0.95.", {"a/s.json": '{"acc": 0.9412}'})
        assert [s for _, s in checked(r)] == ["MATCH", "NO_SOURCE"]


RUNS = {f"{m}-s{s}/metrics.json": json.dumps({"seed": s, "test": {"acc": acc, "loss": loss}})
        for m, accs, losses in (("base", (0.8812, 0.8790, 0.8834), (0.41, 0.43, 0.40)),
                                ("aug", (0.9041, 0.9077, 0.9010), (0.36, 0.32, 0.37)))
        for s, (acc, loss) in enumerate(zip(accs, losses))}


class TestReviewDerived:
    @pytest.mark.parametrize("v", ["2.1", "2.2", "2.4", "2.5", "2.7", "0.4"])
    def test_seed_by_seed_differences_are_not_sources(self, tmp_path, v):
        r = run_scan(tmp_path, f"# Notes\n\n## Results\n\nAugmentation improves test accuracy by {v} points.", RUNS)
        assert r.numbers[0].status != "MATCH" and r.exit_code == 1

    def test_differences_of_matched_values_across_runs(self, tmp_path):
        r = run_scan(tmp_path, "# Results\n\nbase-s0 reached 0.8812 and aug-s0 0.9041, a gain of 2.29 points.", RUNS)
        n = r.numbers[2]
        assert n.status == "MATCH" and n.candidates[0].file == "runs/aug-s0/metrics.json - runs/base-s0/metrics.json"
        assert "derived" in n.warnings

    def test_crowded_derived_match_is_flagged(self, tmp_path):
        values = {f"m{i}": {"acc": round(0.6 + i * 0.0017, 4)} for i in range(30)}
        r = run_scan(tmp_path, "# Results\n\nMixup improves by 0.5 points.", {"a/s.json": json.dumps(values)})
        n = r.numbers[0]
        assert n.status == "AMBIGUOUS" and "Precision warning" in n.note and r.exit_code == 1

    def test_sign_of_a_derived_delta(self, tmp_path):
        files = {"a/summary.csv": "method,acc\nbaseline,0.8812\naugment,0.9043\n"}
        wrong = run_scan(tmp_path, "# Results\n\nAugmentation vs baseline: Δ = -2.31 points (augmentation hurts).",
                         files).numbers[0]
        assert wrong.status == "NO_SOURCE" and "sign" in wrong.note
        right = run_scan(tmp_path, "# Results\n\nAugmentation vs baseline: Δ = +2.31 points.", files).numbers[0]
        assert right.status == "MATCH"
        flipped = run_scan(tmp_path, "# Results\n\nBaseline vs augmentation: Δ = -2.31 points.", files).numbers[0]
        assert flipped.status == "MATCH"
        unknown = run_scan(tmp_path, "# Results\n\nThe delta was -2.31 points.", files).numbers[0]
        assert unknown.status == "AMBIGUOUS" and "sign" in unknown.note
        unsigned = run_scan(tmp_path, "# Results\n\nThe delta was 2.31 points.", files).numbers[0]
        assert unsigned.status == "MATCH"


class TestReviewWarnings:
    def test_warned_matches_are_listed_and_in_the_json(self, tmp_path):
        log = "".join(json.dumps({"lat": round(10 + (i * 37 % 50) / 10, 1)}) + "\n" for i in range(300))
        lines = "\n".join(f"The loss of model {c} was 0.{k}{k}{k}{k}." for k, c in enumerate("abcdefg", 1))
        losses = json.dumps({f"l{k}": float(f"0.{k}{k}{k}{k}") for k in range(1, 8)})
        r = run_scan(tmp_path, f"# Results\n\n{lines}\nMedian latency was 12.3 ms.\n",
                     {"b/iters.jsonl": log, "b/m.json": losses})
        lat = [n for n in r.numbers if n.number.text == "12.3"][0]
        assert lat.status == "MATCH" and lat.warnings == ("chance",)
        assert lat.to_dict()["warnings"] == ["chance"]
        text = scan.render_text(r)
        assert "Median latency was 12.3 ms." in text  # listed with its sentence, not folded away
        assert "1 of 8 MATCH carries a precision warning" in " ".join(text.split())


class TestReviewDerivedBudget:
    def test_skip_reasons_are_counted_apart(self, tmp_path, monkeypatch):
        monkeypatch.setattr(scan, "MAX_GROUP", 3)
        monkeypatch.setattr(scan, "MAX_DIFFERENCES", 2)
        files = {"a/s.json": json.dumps({f"m{i}": {"acc": i / 10} for i in range(4)}),
                 "b/s.json": json.dumps({f"m{i}": {"acc": i / 7} for i in range(3)}),
                 "c/s.json": json.dumps({f"m{i}": {"acc": i / 9} for i in range(2)})}
        r = run_scan(tmp_path, "# Results\n\nMixup improves by 0.37 points.", files)
        assert (r.derived_too_large, r.derived_over_budget) == (1, 1)
        text = " ".join(scan.render_text(r).split())
        assert "1 group of more than 3 values was not searched for differences" in text
        assert "1 group was left out once the limit of 2 differences was reached" in text
