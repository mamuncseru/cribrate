"""Lean 4: the project builds, nothing in it sidesteps the kernel, and the
named theorems rest only on allowed axioms."""

from __future__ import annotations

import os
import re

from .. import proc
from ..model import CribrateError
from .deterministic import read, sh, tail

STANDARD = ["propext", "Classical.choice", "Quot.sound"]
# Constructs that let a statement look proved, or mean something else, without the kernel objecting.
FORBIDDEN = {
    "sorry": r"\bsorry\b",
    "axiom": r"^\s*(private\s+)?axiom\b",
    "native_decide": r"\bnative_decide\b",
    "implemented_by": r"implemented_by",
    "unsafe": r"^\s*unsafe\b",
    "opaque": r"^\s*opaque\b",
    "debug option": r"set_option\s+debug\.",
    "autoImplicit": r"autoImplicit\s+true",
}
# Conventions under which a Lean term is well-typed but may not mean what the paper means.
JUNK = {
    "subtraction (truncated on ℕ)": r"(?<=\s)-(?=\s)",
    "division (x/0 = 0; rounds down on ℕ and ℤ)": r"(?<=\s)/(?=\s)",
    "sqrt or log (0 outside the domain)": r"\b(Real\.)?(sqrt|log)\b",
    "infinite sum or integral (0 when it does not converge)": r"∑'|∫|\btsum\b",
    "sSup or sInf (0 when empty or unbounded)": r"\bs(Sup|Inf)\b|⨆|⨅",
    "partial accessor (default value on failure)": r"\b(get!|head!|getD|default)\b|\[[^\]\n]+\]!",
    "coercion": r"↑",
}


def strip_comments(text: str) -> str:
    text = re.sub(r"/-.*?-/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"--.*", "", text)


def lean_name(name: str) -> str:
    """A Lean name literal, each component quoted so that any name can be written."""
    return "`" + ".".join(f"«{part}»" for part in str(name).split("."))


# Appended to the probe when there are witnesses.  For each witness it walks the
# constants that its type and proof term refer to, following only constants
# declared in the project's own modules (it stops at Mathlib, Batteries, Lean and
# core), and prints, by index, the listed theorems it never reaches.
REACH = """
open Lean in
partial def cribrateProbeReach (env : Environment) (own : Name → Bool) (root : Name) : NameSet := Id.run do
  let mut seen : NameSet := {{}}
  let mut todo : Array Name := #[root]
  while !todo.isEmpty do
    let n := todo.back!
    todo := todo.pop
    if seen.contains n then continue
    seen := seen.insert n
    if let some ci := env.find? n then
      let vs := match ci.value? (allowOpaque := true) with
        | some v => v.getUsedConstants
        | none => #[]
      for c in ci.type.getUsedConstants ++ vs do
        if !seen.contains c && own c then todo := todo.push c
  return seen

open Lean in
#eval show CoreM Unit from do
  let env ← getEnv
  let mods : Array Name := #[{mods}]
  let roots : Array Name := #[{roots}]
  let own : Name → Bool := fun c => match env.getModuleIdxFor? c with
    | some i => let m := env.header.moduleNames[i.toNat]!
                mods.contains m || roots.contains m.getRoot
    | none => false
  let theorems : Array Name := #[{theorems}]
  let witnesses : Array Name := #[{witnesses}]
  for i in [0:witnesses.size] do
    let seen := cribrateProbeReach env own witnesses[i]!
    let missing := (List.range theorems.size).filter (fun j => !seen.contains theorems[j]!)
    let line := " ".intercalate (missing.map toString)
    IO.println s!"CRIBRATE-REACH {{i}}: {{line}}."
"""


def own_modules(project, d: str) -> list[str]:
    """The modules of the project's own .lean files, named by their path under `dir`."""
    top = project.root / d
    return [".".join(f.relative_to(top).with_suffix("").parts) for f in project.files([f"{d}/**/*.lean"])]


def reach_probe(project, spec) -> str:
    mods = own_modules(project, spec.get("dir", "."))
    roots = sorted({m.split(".")[0] for m in mods} | {str(spec["module"]).split(".")[0]})
    return REACH.format(mods=", ".join(lean_name(m) for m in mods), roots=", ".join(lean_name(r) for r in roots),
                        theorems=", ".join(lean_name(t) for t in spec["theorems"]),
                        witnesses=", ".join(lean_name(w) for w in spec["witnesses"]))


def witness_use(out: str, theorems: list[str], witnesses: list[str]) -> list[str]:
    """From the probe's output, what is wrong with the witnesses: [] when every
    witness uses a listed theorem and every listed theorem is used by a witness."""
    reached: dict[str, list[str]] = {t: [] for t in theorems}
    bad = []
    for i, w in enumerate(witnesses):
        m = re.search(rf"CRIBRATE-REACH {i}: ([0-9 ]*)\.", out)
        if not m:
            bad.append(f"{w}: the probe could not tell which theorems it uses")
            continue
        missing = {theorems[int(j)] for j in m.group(1).split()}
        used = [t for t in theorems if t not in missing]
        for t in used:
            reached[t].append(w)
        if not used:
            bad.append(f"witness {w} does not use {' or '.join(theorems)}, so it shows nothing about "
                       "their hypotheses")
    if any(reached.values()):                   # otherwise every witness was reported above
        bad += [f"no witness uses {t}, so nothing shows that its hypotheses can hold together"
                for t, ws in reached.items() if not ws]
    return bad


def lean(project, claim, spec):
    """dir: the Lean project; module: what to import; theorems: the names
    that state the claim; witnesses: theorems exhibiting a concrete object
    that satisfies the hypotheses (establishes `assumptions`); build: the
    build command (default `lake build`).

    Fails if the build fails, if any project file contains `sorry`, a local
    `axiom`, `native_decide`, `implemented_by`, `unsafe`, `opaque`, a
    `debug.` option or `autoImplicit true`, or if a named theorem depends on
    an axiom outside `allow_axioms` (default: the three standard ones).

    A witness must use the theorems it vouches for: its type or proof term
    must reach, through constants of the project's own modules, at least one
    listed theorem, and every listed theorem must be reached by some witness.
    Otherwise `theorem w : True := trivial` would establish `assumptions`
    while showing nothing."""
    d = spec.get("dir", ".")
    timeout = int(spec.get("timeout", 3600))
    allowed_constructs = set(spec.get("allow_constructs") or [])
    hits, junk = [], {}
    for f in project.files([f"{d}/**/*.lean"]):
        rel = f.relative_to(project.root).as_posix()
        text = strip_comments(read(f))
        for name, pat in FORBIDDEN.items():
            if name not in allowed_constructs:
                for m in re.finditer(pat, text, re.M):
                    hits.append(f"{rel}:{text.count(chr(10), 0, m.start()) + 1}: {name}")
        if rel in (spec.get("statement_files") or []):
            for name, pat in JUNK.items():
                n = len(re.findall(pat, text))
                if n:
                    junk[name] = junk.get(name, 0) + n
    if hits:
        return dict(status="fail", summary=f"{len(hits)} construct(s) that bypass or weaken the kernel check; first: {hits[0]}",
                    details="\n".join(hits[:40]))
    # With `setup:` lines the commands go through bash as in 0.1, so that the lines can put Lean on PATH;
    # otherwise they are run directly, which also works on Windows.
    legacy = bool(project.config.get("setup"))
    build = spec.get("build", "lake build" if legacy else ["lake", "build"])
    shell = spec.get("shell")
    if build:
        r = sh(project, build, d, timeout, shell=shell, spec=spec)
        if r.returncode in (126, 127) or "no default toolchain" in r.stderr + r.stdout:
            # the tools are absent: an error of the run, not a verdict on the proof
            raise CribrateError(f"cannot run `{proc.describe(build)}`: {tail(r, 2) or 'command not found'}. "
                                "Put the Lean tools on PATH (see `setup:` in cribrate.yml).")
        if r.returncode != 0:
            return dict(status="fail", summary="the Lean project does not build", details=tail(r, 12))
    names = list(spec["theorems"]) + list(spec.get("witnesses") or [])
    allowed = set(spec.get("allow_axioms", STANDARD))
    probe = project.root / d / f"CribrateProbe_{os.getpid()}.lean"
    witnesses = list(spec.get("witnesses") or [])
    text = f"import {spec['module']}\n" + ("import Lean.CoreM\n" if witnesses else "") \
        + "".join(f"#print axioms {t}\n" for t in names) + (reach_probe(project, spec) if witnesses else "")
    probe.write_text(text, encoding="utf-8", newline="\n")
    try:
        r = sh(project, f"lake env lean {probe.name}" if legacy else ["lake", "env", "lean", probe.name], d, timeout,
               spec=spec)
    finally:
        probe.unlink(missing_ok=True)
    out = r.stdout + "\n" + r.stderr
    found, bad = {}, []
    for t in names:
        m = re.search(rf"'{re.escape(t)}' depends on axioms: \[(.*?)\]", out, re.S)
        if m:
            found[t] = [a.strip() for a in m.group(1).split(",") if a.strip()]
        elif re.search(rf"'{re.escape(t)}' does not depend on any axioms", out):
            found[t] = []
        else:
            bad.append(f"{t}: not found, or the probe did not compile")
            continue
        extra = sorted(set(found[t]) - allowed)
        if extra:
            bad.append(f"{t}: depends on {', '.join(extra)}")
    if bad:
        return dict(status="fail", summary="; ".join(bad), details=tail(r, 12))
    unused = witness_use(out, list(spec["theorems"]), witnesses) if witnesses else []
    if unused:
        return dict(status="fail",
                    summary="`assumptions` is not established: " + "; ".join(unused)
                            + f" (the theorem(s) build and depend only on {', '.join(sorted(allowed)) or 'no axioms'})",
                    details="\n".join(unused + [tail(r, 6)]))
    notes = ["The kernel checked the statement as formalized. Whether that statement is the paper's "
             "is established only by the `statement` reading.",
             "Not run: an independent kernel replay (lean4checker) and extraction of the statement's "
             "definitional closure; the files to read are listed by the claim file."]
    if not spec.get("witnesses"):
        notes.append("No witness theorem: nothing shows that the hypotheses can hold together.")
    if junk:
        notes.append("In the statement files, check each of these against the paper's meaning: "
                     + "; ".join(f"{k} ×{n}" for k, n in junk.items()))
    return dict(status="pass",
                summary=f"builds; {len(found)} theorem(s) depend only on {', '.join(sorted(allowed)) or 'no axioms'}; "
                        "no sorry, local axiom or kernel bypass in the project",
                details="\n".join(f"{t}: {', '.join(a) or 'no axioms'}" for t, a in found.items()), notes=notes)

def _inputs(spec):
    d = spec.get("dir", ".")
    return [f"{d}/**/*.lean"]


def _env_inputs(spec):
    d = spec.get("dir", ".")
    return [f"{d}/lean-toolchain?", f"{d}/lake-manifest.json?", f"{d}/lakefile.toml?"]


# Results from before witnesses had to use the theorems no longer count (see Project.subject).
lean.extra = lambda project, check: "witness-use:1" if check.get("witnesses") else None
lean.inputs = _inputs
lean.env_inputs = _env_inputs
