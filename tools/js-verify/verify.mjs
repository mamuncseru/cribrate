// An independent implementation of spec/canonical.md, checked against spec/vectors/.
// No dependencies: Node 18 or later.  Usage: node tools/js-verify/verify.mjs [spec/vectors]
// It deliberately shares no code with the Python reference; if both pass the vectors, the spec
// is precise enough for a third party to implement.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";

class Fail extends Error { constructor(code, msg) { super(msg || code); this.code = code; } }
const MAX_SAFE = 9007199254740991n;
const LONE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;

// ---- strict JSON parsing: numbers are kept as their source text, so 1.0 can be told from 1 ----
function parse(text) {
  let i = 0;
  const ws = () => { while (" \t\n\r".includes(text[i]) && i < text.length) i++; };
  const bad = (m) => { throw new Fail("invalid-json", `${m} at ${i}`); };
  function value() {
    ws();
    const c = text[i];
    if (c === "{") {
      i++; const obj = new Map(); ws();
      if (text[i] === "}") { i++; return obj; }
      for (;;) {
        ws(); if (text[i] !== '"') bad("expected a key");
        const k = string(); ws(); if (text[i++] !== ":") bad("expected :");
        if (obj.has(k)) throw new Fail("duplicate-key");
        obj.set(k, value()); ws();
        if (text[i] === ",") { i++; continue; }
        if (text[i] === "}") { i++; return obj; }
        bad("expected , or }");
      }
    }
    if (c === "[") {
      i++; const arr = []; ws();
      if (text[i] === "]") { i++; return arr; }
      for (;;) {
        arr.push(value()); ws();
        if (text[i] === ",") { i++; continue; }
        if (text[i] === "]") { i++; return arr; }
        bad("expected , or ]");
      }
    }
    if (c === '"') return string();
    for (const [word, v] of [["true", true], ["false", false], ["null", null]])
      if (text.startsWith(word, i)) { i += word.length; return v; }
    for (const word of ["NaN", "Infinity", "-Infinity"])
      if (text.startsWith(word, i)) throw new Fail("non-finite");
    const m = /^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?/.exec(text.slice(i));
    if (!m) bad("unexpected character");
    if (/^\d/.test(text.slice(i + m[0].length))) bad("leading zero");
    i += m[0].length;
    if (m[2] || m[3]) throw new Fail("float");
    const n = BigInt(m[0]);
    if (n > MAX_SAFE || n < -MAX_SAFE) throw new Fail("integer-range");
    return { int: n };
  }
  function string() {
    i++; let out = "";
    for (;;) {
      const c = text[i++];
      if (c === undefined) bad("unterminated string");
      if (c === '"') return out;
      if (c < " ") bad("raw control character");
      if (c !== "\\") { out += c; continue; }
      const e = text[i++];
      const simple = { '"': '"', "\\": "\\", "/": "/", b: "\b", f: "\f", n: "\n", r: "\r", t: "\t" };
      if (e in simple) out += simple[e];
      else if (e === "u" && /^[0-9a-fA-F]{4}$/.test(text.slice(i, i + 4))) {
        out += String.fromCharCode(parseInt(text.slice(i, i + 4), 16)); i += 4;
      } else bad("bad escape");
    }
  }
  const v = value(); ws();
  if (i !== text.length) bad("trailing characters");
  return v;
}

// ---- canonical JSON: RFC 8785 with NFC strings ----
function str(s) {
  if (LONE.test(s)) throw new Fail("lone-surrogate");
  let out = '"';
  for (const ch of s.normalize("NFC")) {
    const o = ch.codePointAt(0);
    const esc = { 8: "\\b", 9: "\\t", 10: "\\n", 12: "\\f", 13: "\\r", 34: '\\"', 92: "\\\\" }[o];
    out += esc ?? (o < 0x20 ? "\\u" + o.toString(16).padStart(4, "0") : ch);
  }
  return out + '"';
}
function canon(v) {
  if (v === null) return "null";
  if (v === true || v === false) return String(v);
  if (typeof v === "string") return str(v);
  if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
  if (v && typeof v.int === "bigint") return v.int.toString();     // -0 parses to 0n, printed "0"
  if (v instanceof Map) {
    const m = new Map();
    for (const [k, x] of v) {
      if (LONE.test(k)) throw new Fail("lone-surrogate");
      const nk = k.normalize("NFC");
      if (m.has(nk)) throw new Fail("duplicate-key");
      m.set(nk, x);
    }
    // JavaScript compares strings by UTF-16 code units, which is exactly what JCS asks for.
    const keys = [...m.keys()].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
    return "{" + keys.map((k) => str(k) + ":" + canon(m.get(k))).join(",") + "}";
  }
  throw new Fail("type");
}
const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");

// ---- paths ----
function normalisePath(p) {
  if (p.includes("\\") || p.includes("\0") || p.startsWith("/") || /^[A-Za-z]:/.test(p)) throw new Fail("path");
  const parts = p.normalize("NFC").split("/").filter((s) => s !== "" && s !== ".");
  if (parts.includes("..") || parts.length === 0) throw new Fail("path");
  return parts.join("/");
}
const segRe = (s) => new RegExp("^" + [...s].map((c) => c === "*" ? "[^/]*" : c === "?" ? "[^/]"
  : c.replace(/[.+^${}()|[\]\\]/g, "\\$&")).join("") + "$", "su");
function globMatch(pats, segs) {
  if (pats.length === 0) return segs.length === 0;
  if (pats[0] === "**") return segs.some((_, k) => globMatch(pats.slice(1), segs.slice(k))) || globMatch(pats.slice(1), []);
  return segs.length > 0 && segRe(pats[0]).test(segs[0]) && globMatch(pats.slice(1), segs.slice(1));
}
const cmpCP = (a, b) => { const x = [...a].map((c) => c.codePointAt(0)), y = [...b].map((c) => c.codePointAt(0));
  for (let k = 0; k < Math.min(x.length, y.length); k++) if (x[k] !== y[k]) return x[k] - y[k];
  return x.length - y.length; };
function collisions(paths) {
  const g = new Map();
  for (const p of paths) { const k = p.normalize("NFC").toLowerCase(); g.set(k, new Set([...(g.get(k) || []), p])); }
  return [...g.values()].filter((s) => s.size > 1).map((s) => [...s].sort(cmpCP)).sort((a, b) => cmpCP(a[0], b[0]));
}
const RESERVED = new Set(["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
  ..."123456789\u00b9\u00b2\u00b3".split("").flatMap((d) => ["COM" + d, "LPT" + d])]);
const windowsProblem = (p) => p.split("/").some((s) => RESERVED.has(s.split(".")[0].replace(/ +$/, "").toUpperCase())
  || /[<>:"|?*\\\x00-\x1f]/.test(s) || (/[. ]$/.test(s) && s !== "." && s !== ".."));

// ---- artifact digests ----
const TEXT_EXT = new Set(".py .r .jl .lean .md .tex .bib .txt .yml .yaml .toml .cfg .ini .sh .ps1 .ipynb .json".split(" "));
function extension(p) { const name = p.split("/").pop(); const d = name.lastIndexOf("."); return d > 0 ? name.slice(d).toLowerCase() : ""; }
function isUtf8NoNul(b) {
  if (b.includes(0)) return false;
  try { new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(b); return true; } catch { return false; }
}
function artifact(path, bytes, overrides) {
  path = normalisePath(path);
  const hits = new Set(Object.entries(overrides || {}).filter(([pat]) =>
    globMatch(pat.normalize("NFC").split("/"), path.split("/"))).map(([, r]) => r));
  if ([...hits].some((r) => r !== "text" && r !== "raw") || hits.size > 1) throw new Fail("override");
  const body = bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf ? bytes.subarray(3) : bytes;
  const text = !hits.has("raw") && (hits.has("text") || TEXT_EXT.has(extension(path))) && isUtf8NoNul(body);
  if (!text) return { rule: "sha256-raw", sha256: sha256(bytes) };
  const out = Buffer.from(Buffer.from(body).toString("latin1").replaceAll("\r\n", "\n"), "latin1");
  return { rule: "sha256-text", sha256: sha256(out) };
}
// `entries` in the order the vector file gives them.  Two paths that are one stored path are refused:
// otherwise which file counts would depend on that order.
function tree(entries) {
  const m = new Map();
  for (const [p, d] of entries) {
    const n = normalisePath(p);
    if (m.has(n)) throw new Fail("duplicate-key");
    m.set(n, d);
  }
  return sha256(Buffer.from(canon(m), "utf8"));
}

// ---- run the vectors ----
const dir = process.argv[2] || "spec/vectors";
const load = (f) => JSON.parse(readFileSync(join(dir, f), "utf8"));
let passed = 0, failed = 0;
function check(name, fn, want) {
  let got;
  try { got = fn(); } catch (e) { if (!(e instanceof Fail)) throw e; got = { error: e.code }; }
  if (JSON.stringify(got) === JSON.stringify(want)) passed++;
  else { failed++; console.log(`FAIL ${name}\n  want ${JSON.stringify(want)}\n  got  ${JSON.stringify(got)}`); }
}
for (const c of load("jcs.json").cases)
  check("jcs: " + c.name, () => { const t = canon(parse(c.input)); return { canonical: t, sha256: sha256(Buffer.from(t, "utf8")) }; },
    c.error ? { error: c.error } : { canonical: c.canonical, sha256: c.sha256 });
const art = load("artifacts.json");
for (const c of art.cases)
  check("artifact: " + c.name, () => artifact(c.path, Buffer.from(c.content_b64, "base64"), c.overrides),
    c.error ? { error: c.error } : { rule: c.rule, sha256: c.sha256 });
// Parsed again with the strict parser, which keeps keys in source order (JSON.parse puts keys such as "5" first).
for (const t of parse(readFileSync(join(dir, "artifacts.json"), "utf8")).get("trees")) {
  const error = t.get("error");
  check("tree: " + t.get("name"), () => tree([...t.get("files").entries()]), error ? { error } : t.get("sha256"));
}
const paths = load("paths.json");
for (const c of paths.normalise) check("path: " + JSON.stringify(c.input), () => normalisePath(c.input), c.error ? { error: c.error } : c.output);
for (const c of paths.collisions) check("collisions: " + c.paths.join(" "), () => collisions(c.paths), c.groups);
for (const c of paths.windows) check("windows: " + c.path, () => windowsProblem(c.path), c.problem);
const co = load("checkout.json");
const digests = {};
for (const [p, want] of Object.entries(co.files)) {
  check("checkout: " + p, () => { const d = artifact(p, readFileSync(join(dir, "checkout", p))); return `${d.rule}:${d.sha256}`; }, want);
  digests[p] = want;
}
check("checkout: tree", () => tree(Object.entries(digests)), co.tree);
console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
