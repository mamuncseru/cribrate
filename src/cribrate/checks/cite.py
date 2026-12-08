"""Citations: the work exists, has the title given, and says what is quoted."""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from ..model import CribrateError, norm, question, sha

AGENT = {"User-Agent": "cribrate-citation-check/0.2"}


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as r:
        return r.read()


def fetch(project, ident: str, get=_get) -> dict:
    """{title, abstract, url} for `arXiv:2401.01234` or `doi:10.1000/x`, cached."""
    cache = project.work / "sources" / f"{sha(ident)[:16]}.json"
    if cache.exists():
        hit = json.loads(cache.read_text(encoding="utf-8"))
        # "not found" is only believed for a week: registries have outages and new entries
        if not hit.get("missing") or time.time() - cache.stat().st_mtime < 7 * 86400:
            return hit
    kind, _, key = ident.partition(":")
    if kind.lower() == "arxiv":
        root = ET.fromstring(get("https://export.arxiv.org/api/query?id_list=" + urllib.parse.quote(key)))
        ns = {"a": "http://www.w3.org/2005/Atom"}
        e = root.find("a:entry", ns)
        if e is None or e.find("a:title", ns) is None or e.find("a:id", ns) is None:
            meta = None
        else:
            meta = dict(title=norm(e.findtext("a:title", "", ns)), abstract=norm(e.findtext("a:summary", "", ns)),
                        url=f"https://arxiv.org/abs/{key}")
    elif kind.lower() == "doi":
        try:
            m = json.loads(get("https://api.crossref.org/works/" + urllib.parse.quote(key)))["message"]
            meta = dict(title=norm(" ".join(m.get("title") or [])),
                        abstract=norm(re.sub(r"<[^>]+>", " ", m.get("abstract", ""))), url=f"https://doi.org/{key}")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            meta = None
    else:
        raise CribrateError(f"`{ident}`: use arXiv:<id> or doi:<doi>")
    if meta is None or not meta["title"] or meta["title"].lower() == "error":
        meta = dict(missing=True)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(meta), encoding="utf-8", newline="\n")
    return meta


def _words(s: str) -> set:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def title_match(a: str, b: str) -> float:
    A, B = _words(a), _words(b)
    return len(A & B) / max(1, len(A | B))


def citation(project, claim, spec, get=_get):
    """sources: [{id, title, says, quote, text}].  For each source: the
    identifier resolves in the registry (arXiv, Crossref), the registered
    title matches the one cited, and `quote` occurs word for word in the
    registry's abstract (or in `text`, a local copy of the full text, which
    is flagged because the author's side supplied it).

    What no lookup can decide, whether the quotation supports what is
    attributed (`says`), is put to a person as one short item per source:
    the quotation and the attribution side by side."""
    bad, questions, lines, notes = [], [], [], []
    for s in spec["sources"]:
        meta = fetch(project, s["id"], get)
        if meta.get("missing"):
            bad.append(f"{s['id']} does not exist")
            continue
        if title_match(s["title"], meta["title"]) < float(spec.get("title_threshold", 0.8)):
            bad.append(f"{s['id']} is “{meta['title']}”, not “{s['title']}”")
            continue
        q, says = s.get("quote"), s.get("says")
        in_abstract = bool(q) and norm(q).lower() in meta["abstract"].lower()
        in_text = bool(q) and bool(s.get("text")) and norm(q).lower() in norm((project.root / s["text"]).read_text(encoding="utf-8")).lower()
        if q and len(norm(q).split()) < 5:
            bad.append(f"{s['id']}: the quotation is under five words")
        elif in_abstract or in_text:
            lines.append(f"{s['id']}: exists, title matches, quotation found in the "
                         + ("registry abstract" if in_abstract else "supplied full text")
                         + f" (registry title “{meta['title']}”, abstract sha256 {sha(meta['abstract'])[:12]})")
            if not in_abstract:
                notes.append(f"{s['id']}: the quotation was matched against a file supplied by the author's side.")
            if says:
                questions.append(question(
                    f"{s['id']}|{says}|{q}",
                    f"Does this quotation from {s['id']} support what is attributed to it?",
                    f"attributed: {says}\nquotation:  “{norm(q)}”", 0.5,
                    answers=("supports", "does not")))
        else:
            lines.append(f"{s['id']}: exists, title matches, content not confirmed")
            questions.append(question(
                f"{s['id']}|{says}|unverified",
                f"{s['id']} (“{meta['title']}”) exists, but " + ("the quotation is not in its abstract" if q else "no quotation was given")
                + ". Open it: does it say what is attributed?", f"attributed: {says or q}\n{meta['url']}", 4,
                answers=("supports", "does not")))
    if bad:
        return dict(status="fail", summary="; ".join(bad), details="\n".join(lines))
    return dict(status="ask" if questions else "pass",
                summary=f"{len(spec['sources'])} source(s) exist with the stated titles", details="\n".join(lines),
                questions=questions, notes=notes)

citation.inputs = lambda spec: [s["text"] for s in spec["sources"] if s.get("text")]
