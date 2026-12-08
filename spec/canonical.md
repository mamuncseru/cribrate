# Canonical encoding, artifact digests and stored paths

Status: draft for schema 2 (cribrate 0.2). Normative. Frozen together with
schema 2 at the end of v0.2b (design-v2, section 4.4).

This document is enough to write a verifier in any language. Two
implementations exist and must agree on every vector in `spec/vectors/`:
the Python reference (`src/cribrate/canonical.py`) and an independent
JavaScript one (`tools/js-verify/verify.mjs`, no dependencies). CI runs
both.

The key words MUST, MUST NOT and SHOULD are used as in RFC 2119.

## 1. Scope and the two encodings

cribrate hashes three kinds of things: records (results, answers,
signatures), the files a result depends on (artifacts), and sets of files.
Every digest is SHA-256, written as 64 lower-case hex characters.

There are two canonical JSON encodings. Which one applies is decided by the
record's `schema` field and nothing else.

| Schema | Encoding | Status |
|---|---|---|
| 1 (cribrate 0.1.x) | section 5, "legacy" | Frozen. Kept so that every existing record id stays valid. |
| 2 and later | section 2, JCS with NFC | This specification. |

A record's id is `sha256(canonical(record without "sig"))`, where the
fields hashed are `schema, kind, claim, subject, actor, at, supersedes,
body` (those present).

## 2. Canonical JSON (schema 2)

The canonical form of a JSON value is its RFC 8785 (JSON Canonicalization
Scheme, JCS) serialisation, with three restrictions and one addition.

### 2.1 Allowed values

- `null`, `true`, `false`.
- Strings, which MUST be valid Unicode: a lone surrogate (from an escape
  such as `"\ud800"`) is an error, code `lone-surrogate`.
- Integers in the range −(2^53 − 1) to 2^53 − 1 inclusive. Outside it:
  error `integer-range`, however many digits the integer has (an
  implementation must not fail differently on very long ones). `-0` is
  the integer 0.
- Arrays and objects of allowed values. Object keys are strings.

**Rejected:**

- Any number written with a fraction or an exponent (`1.0`, `0.5`,
  `1e3`): error `float`. This is decided on the JSON text, not on the
  value, so `1.0` is rejected even though it equals 1. Measured values are
  stored as decimal strings (`"0.9132"`), never as JSON numbers.
- `NaN`, `Infinity`, `-Infinity` (some parsers accept them): error
  `non-finite`.
- An object with two equal keys, either as written or after NFC
  normalisation (2.2): error `duplicate-key`.
- Text that is not JSON (RFC 8259): error `invalid-json`. This includes
  trailing commas, leading zeros, single quotes and raw control characters
  inside strings.

### 2.2 NFC normalisation (the addition)

Before serialisation, every string and every object key is normalised to
Unicode Normalization Form C. So `"café"` and `"café"` have the
same canonical form. If two keys of one object become equal, that is a
`duplicate-key` error (they are not merged).

### 2.3 Serialisation

As RFC 8785:

- No whitespace outside strings.
- `null`, `true`, `false` as such. Integers in plain decimal notation
  without a sign for zero or positive values and without leading zeros.
- Strings in double quotes. Escaped are exactly: `"` as `\"`, `\` as
  `\\`, U+0008 as `\b`, U+0009 as `\t`, U+000A as `\n`, U+000C as `\f`,
  U+000D as `\r`, and the other characters below U+0020 as `\u00xx` with
  **lower-case** hex digits. Every other character, including `/`,
  U+007F, U+2028, U+2029 and all non-ASCII characters, is written as
  itself.
- Object members sorted by key, comparing keys as sequences of **UTF-16
  code units** (not code points, not UTF-8 bytes). The difference shows
  for characters above U+FFFF: U+1F600 (surrogates D83D DE00) sorts before
  U+E000.
- Array elements in their given order.

The result is encoded as UTF-8 without a BOM. The digest of a value is
the SHA-256 of these bytes.

### 2.4 Measured values

A measured value is a decimal string in plain notation: an optional `-`,
digits, optionally `.` and digits; no exponent, no `+`, no surrounding
space. The digits are kept as measured (`"0.9130"` is not `"0.913"`), and
a negative zero is written without its sign. The Python helper is
`cribrate.canonical.decimal_text`. Values are compared as exact decimals,
never as binary floating point.

## 3. Artifact digests

An artifact digest depends only on the file's stored path (section 4) and
its bytes. It does **not** depend on git, `.gitattributes`, the platform,
the locale or the file system.

### 3.1 The text list

    .py .r .jl .lean .md .tex .bib .txt .yml .yaml .toml .cfg .ini .sh .ps1 .ipynb .json

The extension of a path is taken from its last segment: from the last
`.` to the end, lower-cased (ASCII), provided that `.` is not the first
character of the segment. `README.MD` has extension `.md`; `Makefile` and
`.bashrc` have none.

### 3.2 The rule

Let `body` be the file's bytes with one leading UTF-8 BOM (`EF BB BF`)
removed, if there is one.

A file is hashed as **text** when

1. its extension is in the text list, or an override (3.4) says `text`,
   and no override says `raw`; **and**
2. `body` is valid UTF-8 as a whole (RFC 3629: no overlong forms, no
   encoded surrogates, nothing above U+10FFFF) **and** contains no NUL
   byte.

Validity is decided on the **whole** file. An implementation that sniffs
only the first few kilobytes is wrong (vector: "invalid UTF-8 after the
first 8 KiB").

Every other file is hashed as **raw**: CSV, TSV and other data files, by
default, are raw.

### 3.3 What is hashed

- **text** (`sha256-text`): `body` with every CR LF pair (`0D 0A`) replaced
  by LF (`0A`), scanning left to right without overlap. A lone CR is kept;
  `CR CR LF` becomes `CR LF`. Nothing else changes: no Unicode
  normalisation of content, no trailing-whitespace or final-newline
  handling. Only one BOM is removed.
- **raw** (`sha256-raw`): the file's bytes exactly, BOM included.

The digest is written `<rule>:<hex>`, for example
`sha256-text:9ab9de...`. The rule is part of the digest: a reader always
knows which one applied.

Consequence, by design: a line-ending-only change to a source or prose
file does not change its digest; the same change to a data file does.
`cribrate doctor` warns when a raw-hashed file is tracked by git without
`-text` in `.gitattributes`, because `core.autocrlf` would rewrite it on
Windows checkouts.

### 3.4 Per-path overrides

A project may give overrides in `cribrate.yml`:

    digest:
      "data/*.csv": text
      "assets/**": raw

Each key is a pattern (section 4.3) matched against the stored path; each
value is `text` or `raw` (anything else: error `override`). If patterns
that match a path disagree, that is an error, code `override`: the result
never depends on the order in which overrides are written. An override
`text` does not make a binary file text: rule 3.2(2) still applies. The
override mapping is itself part of the subject of every result that
depends on it.

### 3.5 A set of files

The digest of a set of files is the SHA-256 of the canonical JSON
(section 2) of the object that maps each stored path to its `<rule>:<hex>`
digest. The paths given are normalised first (4.1); if two of them
normalise to the same stored path (for example an NFC and an NFD
spelling, or `a/b.py` and `a//b.py`), that is an error, code
`duplicate-key`, as for object keys in 2.2: otherwise one of the files
would silently be left out of the digest.

### 3.6 Cross-checkout stability

The files in `spec/vectors/checkout/` and their expected digests in
`spec/vectors/checkout.json` are checked in CI on Linux (`core.autocrlf`
false) and on Windows with `core.autocrlf=true`. Both checkouts MUST give
the committed digests. The directory's `.gitattributes` marks the CSV file
`-text`, as section 3.3 recommends.

## 4. Stored paths

### 4.1 Normal form

A path stored in a record is relative to the project root, uses `/` as
separator and is NFC-normalised. To normalise a path string:

1. If it contains `\`, NUL, starts with `/`, or starts with an ASCII
   letter followed by `:` (a drive), it is an error, code `path`.
   Implementations convert native paths (for example with
   `PurePath.as_posix()`) before this step.
2. Normalise to NFC.
3. Split on `/`; drop empty segments and `.` segments.
4. If a segment is `..`, or no segment is left, it is an error, code
   `path`.
5. Join with `/`.

### 4.2 Collisions and Windows names

Two different stored paths **collide** when they are equal after NFC
normalisation and lower-casing (Unicode default lower-case mapping): they
may be one file on macOS or Windows. `lint` refuses colliding paths. The
vector output lists groups of two or more distinct input strings; each
group, and the list of groups, is sorted by Unicode code point.

A path **cannot be created on Windows** when a segment

- has a reserved device name before its first `.`, compared without case
  and ignoring trailing spaces: `CON PRN AUX NUL CONIN$ CONOUT$`,
  `COM1`–`COM9`, `LPT1`–`LPT9`, and `COM¹ COM² COM³ LPT¹ LPT² LPT³`
  (superscript digits U+00B9, U+00B2, U+00B3), as Microsoft's file naming
  documentation lists them (`con.txt`, `aux.tar.gz` and `com¹.txt` are
  reserved; `com10`, `com⁴` and `conx.txt` are not);
- contains one of `< > : " | ? * \` or a character below U+0020; or
- ends in `.` or a space (other than the segments `.` and `..`).

### 4.3 Patterns

Patterns are matched against stored paths, case-sensitively, after NFC
normalisation of both. A pattern is split on `/` into segments:

- a segment that is exactly `**` matches zero or more whole path segments;
- in any other segment, `*` matches any run of characters (possibly
  empty) and `?` exactly one character; neither crosses a `/`; every
  other character matches itself (there are no character classes and no
  escapes).

So `data/*.csv` matches `data/runs.csv` but not `data/a/runs.csv`, and
`data/**/*.csv` matches both. Lists of matched paths are sorted by
code point.

## 5. Legacy encoding (schema 1, frozen)

Schema-1 records were hashed over the output of Python's
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
encoded as UTF-8. It differs from section 2: keys are sorted by code
point, strings are not normalised, floats are allowed and written by
Python's `repr` (for example `1e-05`), and non-ASCII characters are kept.
Schema-1 records contain floats (durations, minute estimates), which is
why schema 1 cannot be re-hashed with JCS.

This encoding is frozen and is verified only by the Python reference. A
third-party verifier MAY report schema-1 records as "legacy, not
verified" rather than implement Python's float formatting.

Schema-1 results written by cribrate 0.1 digest artifacts as raw bytes
(`sha256(bytes)`, without a rule prefix). From cribrate 0.2 on, the
subject of a new result digests each file by the rule of section 3, under
its stored path (4.1), and names this in the subject (`files:spec-3`), so
the same commit gives the same subject on every checkout. A result with
a raw-byte subject still counts for as long as the raw bytes are what it
was about, so existing results and signatures do not lapse on upgrade.

Record files are always read and written as UTF-8 with LF line endings.
cribrate 0.1 wrote them in the locale encoding; a reader SHOULD retry a
file that is not valid UTF-8 in the platform's legacy encoding and accept
it if, and only if, the decoded record hashes to its file name.

## 6. Vectors

`spec/vectors/` holds:

| File | Content |
|---|---|
| `jcs.json` | `cases`: `input` (JSON text) and either `canonical` with `sha256`, or `error`. |
| `artifacts.json` | `cases`: `path`, `content_b64`, optional `overrides`, and either `rule` with `sha256`, or `error`. `trees`: `files` (path to digest, in the order given) and either `sha256` or `error` (section 3.5). |
| `paths.json` | `normalise` (input to output or error), `collisions` (paths to groups), `windows` (path to whether it cannot be created on Windows). |
| `checkout.json` | expected digests of the files in `checkout/`, and their set digest. |

Error codes: `float`, `non-finite`, `integer-range`, `duplicate-key`,
`lone-surrogate`, `invalid-json`, `type`, `path`, `override`.

To add a vector, write the input and the expected output by hand, then
check that both implementations agree:

    python -m pytest tests/test_canonical.py
    node tools/js-verify/verify.mjs spec/vectors

A vector on which the two implementations disagree is a defect of the
spec until one of them is shown to be wrong.
