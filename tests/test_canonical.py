"""Canonical encoding, artifact digests, stored paths, and record compatibility.

The vectors in spec/vectors/ are the contract; the JavaScript verifier in
tools/js-verify/ checks the same files.  The tests below the vectors cover
edge cases of the Python API and prove that schema-1 records written by
cribrate 0.1 keep their ids.
"""

import base64
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from cribrate import canonical as C
from cribrate import store
from cribrate.store import Store, payload, record_id

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "spec" / "vectors"


def load(name):
    return json.loads((VECTORS / name).read_text(encoding="utf-8"))


def outcome(fn):
    try:
        return fn()
    except C.CanonicalError as e:
        return {"error": e.code}


# --------------------------------- vectors ---------------------------------

@pytest.mark.parametrize("case", load("jcs.json")["cases"], ids=lambda c: c["name"])
def test_jcs_vectors(case):
    def run():
        text = C.canonicalize(C.loads(case["input"]))
        return {"canonical": text.decode("utf-8"), "sha256": hashlib.sha256(text).hexdigest()}
    want = {"error": case["error"]} if "error" in case else {"canonical": case["canonical"], "sha256": case["sha256"]}
    assert outcome(run) == want


@pytest.mark.parametrize("case", load("artifacts.json")["cases"], ids=lambda c: c["name"])
def test_artifact_vectors(case):
    def run():
        d = C.artifact_digest(case["path"], base64.b64decode(case["content_b64"]), case.get("overrides"))
        return {"rule": d.rule, "sha256": d.sha256}
    want = {"error": case["error"]} if "error" in case else {"rule": case["rule"], "sha256": case["sha256"]}
    assert outcome(run) == want


@pytest.mark.parametrize("case", load("artifacts.json")["trees"], ids=lambda c: c["name"])
def test_tree_vectors(case):
    want = {"error": case["error"]} if "error" in case else case["sha256"]
    assert outcome(lambda: C.tree_digest(case["files"])) == want


@pytest.mark.parametrize("case", load("paths.json")["normalise"], ids=lambda c: repr(c["input"]))
def test_path_vectors(case):
    want = {"error": case["error"]} if "error" in case else case["output"]
    assert outcome(lambda: C.normalize_path(case["input"])) == want


@pytest.mark.parametrize("case", load("paths.json")["collisions"], ids=lambda c: " ".join(c["paths"]))
def test_collision_vectors(case):
    assert C.case_collisions(case["paths"]) == case["groups"]


@pytest.mark.parametrize("case", load("paths.json")["windows"], ids=lambda c: c["path"])
def test_windows_name_vectors(case):
    assert bool(C.windows_problems(case["path"])) is case["problem"]


def test_checkout_digests_match_the_committed_values():
    """Run on Linux and on a Windows checkout with core.autocrlf=true (see the CI workflow):
    both must give the digests committed in spec/vectors/checkout.json."""
    co = load("checkout.json")
    got = {p: str(C.file_digest(VECTORS / "checkout", p)) for p in co["files"]}
    assert got == co["files"]
    assert C.tree_digest(got) == co["tree"]


def test_vectors_cover_what_the_design_requires():
    names = " ".join(c["name"] for f in ("jcs.json", "artifacts.json") for c in load(f)["cases"])
    for topic in ("non-ASCII", "float", "decimal strings", "CRLF", "BOM", "after the first 8 KiB", "NFD", "UTF-16"):
        assert topic in names, topic
    assert any(c["groups"] for c in load("paths.json")["collisions"])


# ------------------------------ JCS edge cases ------------------------------

def test_keys_sort_by_utf16_code_units_not_code_points():
    astral, private = "\U0001F600", ""      # D83D DE00 versus E000
    assert ord(astral) > ord(private)              # code-point order would put the emoji last
    out = C.canonicalize({private: 1, astral: 2, "a": 3}).decode("utf-8")
    assert out == '{"a":3,"%s":2,"%s":1}' % (astral, private)


def test_python_floats_are_rejected_in_every_position():
    for bad in (0.5, 1.0, float("nan"), float("inf"), [1, 2.5], {"a": {"b": 0.1}}):
        with pytest.raises(C.CanonicalError) as e:
            C.canonicalize(bad)
        assert e.value.code in ("float", "non-finite")


def test_decimal_values_must_be_written_as_strings():
    with pytest.raises(C.CanonicalError, match="decimal_text"):
        C.canonicalize({"acc": Decimal("0.9132")})
    assert C.canonicalize({"acc": C.decimal_text(Decimal("0.9132"))}) == b'{"acc":"0.9132"}'


def test_booleans_are_not_integers_and_tuples_are_arrays():
    assert C.canonicalize([True, 1, False, 0, (1, 2)]) == b"[true,1,false,0,[1,2]]"


def test_integer_range_boundaries():
    assert C.canonicalize([2**53 - 1, -(2**53 - 1)]) == b"[9007199254740991,-9007199254740991]"
    for n in (2**53, -(2**53), 10**30):
        with pytest.raises(C.CanonicalError, match="outside"):
            C.canonicalize(n)


def test_non_string_keys_and_unknown_types_are_rejected():
    with pytest.raises(C.CanonicalError):
        C.canonicalize({1: "a"})
    with pytest.raises(C.CanonicalError):
        C.canonicalize({"a": {1, 2}})


def test_nfc_normalisation_of_strings_and_keys():
    assert C.canonicalize({"café": "café"}) == C.canonicalize({"café": "café"})
    with pytest.raises(C.CanonicalError) as e:
        C.canonicalize({"café": 1, "café": 2})
    assert e.value.code == "duplicate-key"


def test_lone_surrogates_are_rejected():
    for bad in ("\ud800", {"\udfff": 1}, ["a\udc00b"]):
        with pytest.raises(C.CanonicalError) as e:
            C.canonicalize(bad)
        assert e.value.code == "lone-surrogate"


def test_surrogate_pairs_from_json_escapes_are_one_character():
    assert C.loads('"\\ud83d\\ude00"') == "\U0001F600"
    assert C.canonicalize(C.loads('"\\ud83d\\ude00"')) == "\"\U0001F600\"".encode("utf-8")


def test_canonical_form_is_a_fixed_point():
    for case in load("jcs.json")["cases"]:
        if "canonical" in case:
            again = C.canonicalize(C.loads(case["canonical"])).decode("utf-8")
            assert again == case["canonical"], case["name"]


@pytest.mark.parametrize("given,text", [
    ("0.9130", "0.9130"), (Decimal("1E+3"), "1000"), ("-0.00", "0.00"), (12, "12"),
    (" 2.50 ", "2.50"), (Decimal("-1.5"), "-1.5"), ("1e-3", "0.001"),
])
def test_decimal_text(given, text):
    assert C.decimal_text(given) == text


@pytest.mark.parametrize("bad", [0.5, True, "NaN", "Infinity", "abc", ""])
def test_decimal_text_rejects(bad):
    with pytest.raises(C.CanonicalError):
        C.decimal_text(bad)


# ----------------------------- artifact digests -----------------------------

def test_text_rule_ignores_line_endings_and_bom_but_raw_does_not():
    lf, crlf = b"a = 1\nb = 2\n", b"\xef\xbb\xbfa = 1\r\nb = 2\r\n"
    assert C.artifact_digest("m.py", lf) == C.artifact_digest("m.py", crlf)
    assert C.artifact_digest("m.py", lf).rule == C.TEXT
    assert C.artifact_digest("d.csv", lf) != C.artifact_digest("d.csv", crlf)
    assert str(C.artifact_digest("d.csv", lf)) == "sha256-raw:" + hashlib.sha256(lf).hexdigest()


def test_whole_file_is_checked_for_utf8_not_a_prefix():
    data = b"x" * 100_000 + b"\xff"
    assert C.artifact_digest("big.txt", data).rule == C.RAW
    assert C.artifact_digest("big.txt", data[:-1]).rule == C.TEXT


def test_file_digest_reads_bytes_and_stores_a_normal_path(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "n.md").write_bytes(b"x\r\n")
    assert C.file_digest(tmp_path, "sub/n.md") == C.artifact_digest("sub/n.md", b"x\n")
    assert C.file_digest(tmp_path, tmp_path / "sub" / "n.md") == C.file_digest(tmp_path, Path("sub", "n.md"))


def test_overrides_are_order_independent():
    a = {"data/*.csv": "text", "**/x.csv": "text"}
    b = dict(reversed(list(a.items())))
    assert C.artifact_digest("data/x.csv", b"1\r\n", a) == C.artifact_digest("data/x.csv", b"1\r\n", b)


@pytest.mark.parametrize("pattern,path,hit", [
    ("data/*.csv", "data/a.csv", True), ("data/*.csv", "data/a/b.csv", False),
    ("data/**/*.csv", "data/a.csv", True), ("data/**/*.csv", "data/a/b/c.csv", True),
    ("**", "a/b", True), ("**/b", "b", True), ("a/**", "a", True), ("*", "a/b", False),
    ("?.py", "a.py", True), ("?.py", "ab.py", False), ("a.py", "A.py", False),
    ("[ab].py", "a.py", False), ("[ab].py", "[ab].py", True), ("café/*", "café/x", True),
])
def test_glob_match(pattern, path, hit):
    assert C.glob_match(pattern, path) is hit


def test_relative_path_is_slash_separated_and_confined(tmp_path):
    assert C.relative_path(tmp_path / "a" / "b.txt", tmp_path) == "a/b.txt"
    with pytest.raises(C.CanonicalError):
        C.relative_path(tmp_path.parent / "x", tmp_path)


def test_extension():
    assert C.extension("a/b/README.MD") == ".md"
    assert C.extension(".bashrc") == "" and C.extension("Makefile") == "" and C.extension("a.tar.gz") == ".gz"
    assert C.extension("dir.d/file") == ""


# ---------------------------- record compatibility ----------------------------

# Written by cribrate 0.1.1 (store.Store.add) and copied byte for byte.  The
# NFD "é" in `question` and `reason` must survive: the 0.1 encoding does not
# normalise, and normalising now would change the id.
LEGACY_ANSWER_ID = "6b746eb7757abb7ddbf2ceff691e296fc7697dfd27f2356703a839ea5430f9ef"
LEGACY_ANSWER = (
    '{\n "actor": {\n  "name": "Zoë Ångström 李"\n },\n "at": "2026-01-05T10:00:00Z",\n'
    ' "body": {\n  "answer": "yes",\n  "check": "read",\n  "question": "Does café ≠ café?",\n'
    '  "reason": "NFD é kept: café",\n  "seconds": 12,\n  "word": "it does"\n },\n'
    ' "claim": "müller-bound",\n "kind": "answer",\n "schema": 1,\n'
    ' "subject": "abababababababababababababababababababababababababababababababab",\n "supersedes": []\n}\n')
# A result record: schema 1 holds floats, so it cannot be re-encoded with JCS.
LEGACY_RESULT_ID = "c3fb998d2794611929f2ace1172e68c2e0b561b9dc33b0ae23ace00193e95e09"
LEGACY_RESULT = (
    '{\n "actor": {\n  "name": "cribrate 0.1.1"\n },\n "at": "2026-01-05T10:00:00Z",\n "body": {\n'
    '  "questions": [\n   {\n    "key": "k",\n    "minutes": 1.5\n   }\n  ],\n  "seconds": 0.3,\n'
    '  "status": "pass",\n  "summary": "ok"\n },\n "claim": "c",\n "kind": "result",\n "schema": 1,\n'
    ' "subject": "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd",\n "supersedes": []\n}\n')


def _plant(root: Path, claim: str, rid: str, data: bytes) -> None:
    f = root / claim / rid[:2] / f"{rid}.json"
    f.parent.mkdir(parents=True)
    f.write_bytes(data)


def test_schema1_records_written_by_0_1_still_verify_with_their_ids(tmp_path):
    _plant(tmp_path, "müller-bound", LEGACY_ANSWER_ID, LEGACY_ANSWER.encode("utf-8"))
    _plant(tmp_path, "c", LEGACY_RESULT_ID, LEGACY_RESULT.encode("utf-8"))
    s = Store(tmp_path)
    [answer] = s.all("müller-bound")
    [result] = s.all("c")
    assert not answer.get("corrupt") and answer["id"] == LEGACY_ANSWER_ID
    assert not result.get("corrupt") and result["id"] == LEGACY_RESULT_ID
    assert "café" in answer["body"]["reason"]          # read back unnormalised
    # the frozen encoding is still Python's json.dumps, byte for byte
    rec = json.loads(LEGACY_RESULT)
    assert payload(rec) == json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    with pytest.raises(C.CanonicalError):                    # why schema 1 must keep its own encoding
        C.canonicalize(rec)


def test_schema1_records_with_crlf_line_endings_still_verify(tmp_path):
    """0.1 on Windows wrote record files in text mode, so with CRLF; git autocrlf may do the same."""
    _plant(tmp_path, "c", LEGACY_RESULT_ID, LEGACY_RESULT.replace("\n", "\r\n").encode("utf-8"))
    [result] = Store(tmp_path).all("c")
    assert not result.get("corrupt")


def test_schema1_records_written_in_a_legacy_locale_encoding_still_verify(tmp_path, monkeypatch):
    """0.1 wrote records in the locale encoding, cp1252 on most Windows machines."""
    monkeypatch.setattr(store.locale, "getpreferredencoding", lambda do_setlocale=True: "cp1252")
    text = LEGACY_RESULT.replace("cribrate 0.1.1", "Renée")
    rid = record_id(json.loads(text))
    _plant(tmp_path, "c", rid, text.encode("cp1252"))
    [result] = Store(tmp_path).all("c")
    assert not result.get("corrupt") and result["actor"]["name"] == "Renée"


def test_a_tampered_legacy_file_is_still_corrupt_under_the_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(store.locale, "getpreferredencoding", lambda do_setlocale=True: "cp1252")
    text = LEGACY_RESULT.replace("cribrate 0.1.1", "Renée")
    rid = record_id(json.loads(text))
    _plant(tmp_path, "c", rid, text.replace("pass", "fail").encode("cp1252"))
    [result] = Store(tmp_path).all("c")
    assert result.get("corrupt")


def test_new_schema1_records_keep_the_0_1_id_and_are_utf8_with_lf(tmp_path):
    rec = json.loads(LEGACY_ANSWER)
    out = Store(tmp_path).add(rec)
    assert out["id"] == LEGACY_ANSWER_ID
    data = next(tmp_path.glob("*/*/*.json")).read_bytes()
    assert b"\r" not in data and data.decode("utf-8") == LEGACY_ANSWER


def test_schema2_records_are_identified_by_jcs():
    rec = dict(schema=2, kind="claim", claim="c", subject="s", at="t", actor={"name": "café"},
               supersedes=[], body={"acc": "0.9132"}, sig="ignored")
    expected = C.canonical_sha256({k: v for k, v in rec.items() if k != "sig"})
    assert record_id(rec) == expected
    assert record_id(dict(rec, actor={"name": "café"})) == expected      # NFC in schema 2
    with pytest.raises(C.CanonicalError):
        record_id(dict(rec, body={"acc": 0.9132}))


# ------------------------------- atomic writes -------------------------------

def test_write_atomic_is_utf8_lf_and_leaves_no_temporary_file(tmp_path):
    target = tmp_path / "deep" / "f.json"
    store.write_atomic(target, "李\r\nline\n")
    assert target.read_bytes() == "李\r\nline\n".encode("utf-8")
    store.write_atomic(target, "second\n")
    assert target.read_bytes() == b"second\n"
    assert [p.name for p in target.parent.iterdir()] == ["f.json"]


def test_replace_retries_on_windows_when_a_scanner_holds_the_file(tmp_path, monkeypatch):
    calls = []
    real = store.os.replace

    def flaky(a, b):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("held by another process")
        real(a, b)

    monkeypatch.setattr(store, "WINDOWS", True)
    monkeypatch.setattr(store.os, "replace", flaky)
    (tmp_path / "a").write_bytes(b"x")
    store.replace(tmp_path / "a", tmp_path / "b", first_delay=0.001)
    assert len(calls) == 3 and (tmp_path / "b").read_bytes() == b"x"


def test_replace_does_not_retry_off_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "WINDOWS", False)
    monkeypatch.setattr(store.os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("no")))
    with pytest.raises(PermissionError):
        store.replace(tmp_path / "a", tmp_path / "b")
