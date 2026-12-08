"""Canonical encoding, artifact digests and portable paths.

This module is the reference implementation of `spec/canonical.md`.  Every
function here depends only on its arguments: not on the platform, the
locale, the file system or git.  A second implementation (JavaScript, in
`tools/js-verify/`) checks the same vectors in `spec/vectors/`.

Two canonical encodings exist, and they are never mixed:

* `canonical_v1` is the encoding of schema-1 records (cribrate 0.1.x).  It
  is frozen: changing a single byte would change the id of every record
  already in users' repositories.  Schema-1 records contain floats, so it
  cannot simply be replaced by JCS.
* `canonicalize` is RFC 8785 (JCS) with NFC-normalised strings and without
  floats.  It is used for schema 2 and for every new digest.

Artifact digests (`artifact_digest`) follow one rule, stated in full in
the spec: a file is hashed as text (BOM removed, CRLF turned into LF) when
its extension is in `TEXT_EXTENSIONS` and the whole file is valid UTF-8
without a NUL byte; every other file is hashed as raw bytes.  The digest
names the rule that applied.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePath
from typing import Iterable, Mapping

# The largest integer every JSON implementation can represent exactly (2**53 - 1).
MAX_SAFE_INTEGER = 9007199254740991

TEXT_EXTENSIONS = frozenset({
    ".py", ".r", ".jl", ".lean", ".md", ".tex", ".bib", ".txt", ".yml", ".yaml",
    ".toml", ".cfg", ".ini", ".sh", ".ps1", ".ipynb", ".json",
})
TEXT, RAW = "sha256-text", "sha256-raw"
BOM = b"\xef\xbb\xbf"

# The device names of Microsoft's file naming documentation: COM and LPT take the digits 1-9 and the
# superscript digits (U+00B9, U+00B2, U+00B3); CONIN$ and CONOUT$ are the console devices.
WINDOWS_RESERVED = frozenset({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
                              *(f"{dev}{d}" for dev in ("COM", "LPT") for d in "123456789\u00b9\u00b2\u00b3")})
WINDOWS_FORBIDDEN_CHARS = set('<>:"|?*\\') | {chr(c) for c in range(32)}


class CanonicalError(ValueError):
    """A value that has no canonical encoding.  `code` is one of the error
    codes of the spec: float, non-finite, integer-range, duplicate-key,
    lone-surrogate, type, invalid-json, path, override."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ----------------------------- schema 1 (frozen) -----------------------------

def canonical_v1(obj) -> bytes:
    """The schema-1 encoding, exactly as cribrate 0.1.x computed it:
    `json.dumps` with sorted keys, no spaces, non-ASCII kept, UTF-8.
    Frozen: record ids of schema 1 are sha256 of these bytes."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# ------------------------------- JCS (schema 2) -------------------------------

def _reject_float(text: str):
    raise CanonicalError("float", f"the number {text} has a fraction or exponent; "
                                  "write measured values as decimal strings, such as \"0.9132\"")


def _reject_constant(text: str):
    raise CanonicalError("non-finite", f"{text} is not allowed in canonical JSON")


def _pairs(pairs: list) -> dict:
    out: dict = {}
    for k, v in pairs:
        if k in out:
            raise CanonicalError("duplicate-key", f"the key {k!r} occurs twice in one object")
        out[k] = v
    return out


def _parse_int(text: str) -> int:
    # Checked on the digits, before int(): Python refuses to convert more than 4300 digits with a
    # plain ValueError, and nothing that long is in range anyway.
    if len(text.lstrip("-")) > len(str(MAX_SAFE_INTEGER)) or abs(int(text)) > MAX_SAFE_INTEGER:
        raise CanonicalError("integer-range", f"the integer {text[:20]}{'...' if len(text) > 20 else ''} "
                                              "is outside \u00b1(2**53 - 1); write it as a string")
    return int(text)


def loads(text: str):
    """Parse JSON text for canonicalisation.  Stricter than `json.loads`:
    numbers with a fraction or exponent, NaN and Infinity, integers outside
    ±(2**53 - 1) and duplicate keys are rejected (CanonicalError), because
    they have no single canonical form."""
    try:
        return json.loads(text, parse_float=_reject_float, parse_constant=_reject_constant,
                          parse_int=_parse_int, object_pairs_hook=_pairs)
    except CanonicalError:
        raise
    except (json.JSONDecodeError, RecursionError) as e:
        raise CanonicalError("invalid-json", f"not valid JSON: {e}") from None


def _string(s: str) -> str:
    """NFC-normalise and encode one string as JCS (ECMAScript JSON.stringify) does."""
    if re.search("[\ud800-\udfff]", s):
        raise CanonicalError("lone-surrogate", "a string contains a lone surrogate, which is not valid Unicode")
    s = unicodedata.normalize("NFC", s)
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif o < 0x20:
            out.append({8: "\\b", 9: "\\t", 10: "\\n", 12: "\\f", 13: "\\r"}.get(o, f"\\u{o:04x}"))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _utf16_key(s: str) -> bytes:
    # Big-endian UTF-16 bytes compare exactly as the sequence of UTF-16 code units does.
    return s.encode("utf-16-be")


def _encode(value, out: list) -> None:
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        if abs(value) > MAX_SAFE_INTEGER:
            raise CanonicalError("integer-range", f"the integer {value} is outside ±(2**53 - 1); write it as a string")
        out.append(str(value))
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise CanonicalError("non-finite", f"{value} is not allowed in canonical JSON")
        raise CanonicalError("float", f"the float {value!r} is not allowed in canonical JSON; "
                                      "write measured values as decimal strings (see decimal_text)")
    elif isinstance(value, str):
        out.append(_string(value))
    elif isinstance(value, (list, tuple)):
        out.append("[")
        for i, item in enumerate(value):
            if i:
                out.append(",")
            _encode(item, out)
        out.append("]")
    elif isinstance(value, Mapping):
        keys: dict[str, object] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise CanonicalError("type", f"object keys must be strings, not {type(k).__name__}")
            if re.search("[\ud800-\udfff]", k):
                raise CanonicalError("lone-surrogate", "a key contains a lone surrogate, which is not valid Unicode")
            nk = unicodedata.normalize("NFC", k)
            if nk in keys:
                raise CanonicalError("duplicate-key", f"the keys {k!r} and another one are equal after NFC normalisation")
            keys[nk] = v
        out.append("{")
        for i, k in enumerate(sorted(keys, key=_utf16_key)):
            if i:
                out.append(",")
            out.append(_string(k))
            out.append(":")
            _encode(keys[k], out)
        out.append("}")
    else:
        hint = " (use decimal_text)" if isinstance(value, Decimal) else ""
        raise CanonicalError("type", f"{type(value).__name__} has no canonical JSON form{hint}")


def canonicalize(obj) -> bytes:
    """RFC 8785 (JCS) canonical JSON of `obj`, as UTF-8 bytes, with every
    string and key NFC-normalised.  Allowed: None, bool, int within
    ±(2**53 - 1), str, list/tuple, mappings with string keys.  Floats,
    NaN, Infinity, Decimal and anything else raise CanonicalError."""
    out: list[str] = []
    _encode(obj, out)
    return "".join(out).encode("utf-8")


def canonical_sha256(obj) -> str:
    """Hex sha256 of `canonicalize(obj)`: the id of a schema-2 value."""
    return hashlib.sha256(canonicalize(obj)).hexdigest()


def decimal_text(value) -> str:
    """A measured value as the decimal string stored in records: plain
    notation, no exponent, digits as given (`Decimal("0.9130")` gives
    "0.9130", `"1E+3"` gives "1000").  Accepts Decimal, int or str; rejects
    float, because a float has already lost the digits that were measured."""
    if isinstance(value, bool) or isinstance(value, float):
        raise CanonicalError("float", "pass a Decimal or a string, not a float: the measured digits are already lost")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except InvalidOperation:
        raise CanonicalError("type", f"{value!r} is not a decimal number") from None
    if not d.is_finite():
        raise CanonicalError("non-finite", f"{value!r} is not a finite number")
    if d.is_zero():
        d = d.copy_abs()                    # -0.00 and 0.00 are the same measurement
    return format(d, "f")


# ------------------------------ artifact digests ------------------------------

@dataclass(frozen=True)
class ArtifactDigest:
    """The digest of one file and the rule (`sha256-text` or `sha256-raw`) that produced it."""
    rule: str
    sha256: str

    def __str__(self) -> str:
        return f"{self.rule}:{self.sha256}"


def extension(path: str) -> str:
    """The lower-cased extension of the last path segment, with its dot, or
    "" (a leading dot, as in `.bashrc`, does not start an extension)."""
    name = path.rsplit("/", 1)[-1]
    dot = name.rfind(".")
    return name[dot:].lower() if dot > 0 else ""


def _is_text(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def override_for(path: str, overrides: Mapping[str, str] | None) -> str | None:
    """The rule ("text" or "raw") the per-path overrides give `path`, or None.
    Patterns that match the same path and disagree are an error, so the
    result never depends on the order in which overrides are written."""
    if not overrides:
        return None
    hits = {rule for pattern, rule in overrides.items() if glob_match(pattern, path)}
    bad = hits - {"text", "raw"}
    if bad:
        raise CanonicalError("override", f"a digest override must be `text` or `raw`, not {sorted(bad)[0]!r}")
    if len(hits) > 1:
        raise CanonicalError("override", f"digest overrides disagree about {path}: one says text, another raw")
    return next(iter(hits), None)


def digest_rule(path: str, data: bytes, overrides: Mapping[str, str] | None = None) -> str:
    """Which rule applies to the file at project-relative `path` with content `data`."""
    wanted = override_for(path, overrides)
    if wanted == "raw":
        return RAW
    if wanted == "text" or extension(path) in TEXT_EXTENSIONS:
        body = data[len(BOM):] if data.startswith(BOM) else data
        return TEXT if _is_text(body) else RAW
    return RAW


def text_bytes(data: bytes) -> bytes:
    """The bytes hashed under `sha256-text`: one leading BOM removed, CRLF turned into LF."""
    if data.startswith(BOM):
        data = data[len(BOM):]
    return data.replace(b"\r\n", b"\n")


def artifact_digest(path: str, data: bytes, overrides: Mapping[str, str] | None = None) -> ArtifactDigest:
    """The digest of a file, given its project-relative `/`-separated path and
    its bytes.  Nothing else (git, `.gitattributes`, the platform) matters."""
    path = normalize_path(path)
    rule = digest_rule(path, data, overrides)
    hashed = text_bytes(data) if rule == TEXT else data
    return ArtifactDigest(rule, hashlib.sha256(hashed).hexdigest())


def file_digest(root: Path, path: Path | str, overrides: Mapping[str, str] | None = None) -> ArtifactDigest:
    """`artifact_digest` of a file on disk.  `path` is absolute or relative to `root`."""
    full = Path(root) / path
    return artifact_digest(relative_path(full, root), full.read_bytes(), overrides)


def tree_digest(digests: Mapping[str, ArtifactDigest | str]) -> str:
    """One digest for a set of files: sha256 of the canonical JSON object
    mapping each normalised path to its `rule:hex` digest.  Two paths that
    normalise to the same stored path (NFC and NFD, `a//b` and `a/b`) are
    an error, code duplicate-key: otherwise one file would be left out."""
    out: dict[str, str] = {}
    for p, d in digests.items():
        n = normalize_path(p)
        if n in out:
            raise CanonicalError("duplicate-key", f"the paths {p!r} and another one are the same stored path {n!r}")
        out[n] = str(d)
    return canonical_sha256(out)


# ----------------------------------- paths -----------------------------------

_DRIVE = re.compile(r"^[A-Za-z]:")


def normalize_path(text: str) -> str:
    """A stored path: NFC, `/`-separated, relative to the project.  Empty and
    `.` segments are dropped; absolute paths, drive letters, backslashes,
    NUL and `..` are refused (CanonicalError with code "path")."""
    if not isinstance(text, str):
        raise CanonicalError("path", "a path must be a string")
    if "\\" in text:
        raise CanonicalError("path", f"{text!r} contains a backslash; stored paths use /")
    if "\x00" in text:
        raise CanonicalError("path", "a path cannot contain NUL")
    if text.startswith("/") or _DRIVE.match(text):
        raise CanonicalError("path", f"{text!r} is absolute; stored paths are relative to the project")
    parts = [p for p in unicodedata.normalize("NFC", text).split("/") if p not in ("", ".")]
    if ".." in parts:
        raise CanonicalError("path", f"{text!r} leaves the project")
    if not parts:
        raise CanonicalError("path", f"{text!r} names no file")
    return "/".join(parts)


def relative_path(path: Path | str, root: Path | str) -> str:
    """`path` as a stored path relative to `root`, on any platform.  The two
    are compared as given (not resolved), so pass both absolute or both relative."""
    try:
        rel = PurePath(path).relative_to(PurePath(root))
    except ValueError:
        raise CanonicalError("path", f"{path} is outside {root}") from None
    return normalize_path(rel.as_posix())


def _segment_regex(segment: str) -> str:
    out = []
    for ch in segment:
        out.append("[^/]*" if ch == "*" else "[^/]" if ch == "?" else re.escape(ch))
    return "".join(out)


def _glob(pats: list[str], segs: list[str]) -> bool:
    if not pats:
        return not segs
    if pats[0] == "**":
        return any(_glob(pats[1:], segs[i:]) for i in range(len(segs) + 1))
    return (bool(segs) and re.fullmatch(_segment_regex(pats[0]), segs[0], re.S) is not None
            and _glob(pats[1:], segs[1:]))


def glob_match(pattern: str, path: str) -> bool:
    """Case-sensitive glob on stored paths.  `*` matches any run of
    characters within one segment, `?` one character within a segment, a
    whole segment `**` zero or more segments; everything else is literal.
    Both sides are NFC-normalised first."""
    pats = unicodedata.normalize("NFC", pattern).split("/")
    segs = unicodedata.normalize("NFC", path).split("/")
    return _glob(pats, segs)


def windows_problems(path: str) -> list[str]:
    """Why `path` cannot be created on Windows, one plain sentence per
    problem; empty when it can.  Checks reserved device names (`con`, `nul`,
    `com1`, `com¹`, `conin$`, ... with any extension), forbidden characters and segments that
    end in a dot or a space."""
    out = []
    for seg in path.split("/"):
        stem = seg.split(".", 1)[0].rstrip(" ").upper()
        if stem in WINDOWS_RESERVED:
            out.append(f"`{seg}` is a reserved device name on Windows")
        bad = sorted({c for c in seg if c in WINDOWS_FORBIDDEN_CHARS})
        if bad:
            out.append(f"`{seg}` contains {', '.join(repr(c) for c in bad)}, not allowed on Windows")
        if seg.endswith((".", " ")) and seg not in (".", ".."):
            out.append(f"`{seg}` ends in a dot or a space, which Windows drops")
    return out


def _code_points(s: str) -> list[int]:
    return [ord(c) for c in s]


def case_collisions(paths: Iterable[str]) -> list[list[str]]:
    """Groups of two or more distinct paths that may be one file on another
    file system: equal after NFC normalisation and lower-casing (macOS and
    Windows are case-insensitive by default; macOS also equates NFC and
    NFD).  Each group, and the list of groups, is sorted by code point."""
    groups: dict[str, set[str]] = {}
    for p in paths:
        groups.setdefault(unicodedata.normalize("NFC", p).lower(), set()).add(p)
    out = [sorted(g, key=_code_points) for g in groups.values() if len(g) > 1]
    return sorted(out, key=lambda g: _code_points(g[0]))
