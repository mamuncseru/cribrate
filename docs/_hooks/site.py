"""MkDocs hooks for the cribrate site (registered under `hooks:` in mkdocs.yml).

Two jobs, so that the Markdown files in the repository stay correct when
read on GitHub and the site needs no copies of them:

1. **Including repository files.**  A page whose front matter has
   ``include: ROADMAP.md`` (a path from the repository root) gets that
   file's text appended below its own.  ROADMAP, CHANGELOG, CONTRIBUTING and
   the others therefore exist once, at the root, where GitHub expects them.

2. **Links that leave the site.**  A relative link is resolved from the file
   it was written in.  If it lands on a page of the site (or on a root file
   that a page includes), it is rewritten to point at that page; if it lands
   on another file of the repository (``LICENSE``, ``examples/demo``,
   ``spec/vectors/``), it becomes a link to that file on GitHub.  Links in
   code spans and fenced code are left alone.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

import yaml

REPO = "https://github.com/mamuncseru/cribrate"
BRANCH = "main"

_ROOT: Path | None = None
_DOCS: Path | None = None
_INCLUDED: dict[str, str] = {}          # repository path -> docs-relative page that includes it

_FENCE = re.compile(r"^(\s*)(```|~~~)")
_LINK = re.compile(r"(\]\()([^)\s]+)(\s+\"[^\"]*\")?(\))")
_CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")


def _front_matter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    try:
        meta = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        return {}
    return meta if isinstance(meta, dict) else {}


def on_config(config, **kwargs):
    global _ROOT, _DOCS
    _DOCS = Path(config["docs_dir"]).resolve()
    _ROOT = Path(config["config_file_path"]).resolve().parent
    return config


def on_files(files, config, **kwargs):
    _INCLUDED.clear()
    for f in files.documentation_pages():
        meta = _front_matter(Path(f.abs_src_path).read_text(encoding="utf-8"))
        if meta.get("include"):
            _INCLUDED[posixpath.normpath(str(meta["include"]))] = f.src_uri
    return files


def _rewrite(target: str, written_in: str, page_uri: str) -> str:
    """`target` as written in the repository file `written_in`, for the page `page_uri`."""
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^#|^/", target):
        return target
    path, _, anchor = target.partition("#")
    if not path:
        return target
    repo_path = posixpath.normpath(posixpath.join(posixpath.dirname(written_in), path))
    if repo_path.startswith("../"):
        return target
    page_dir = posixpath.dirname(page_uri)
    suffix = f"#{anchor}" if anchor else ""
    docs_rel = None
    if repo_path in _INCLUDED:
        docs_rel = _INCLUDED[repo_path]
    elif repo_path.startswith("docs/") and (_ROOT / repo_path).is_file():
        docs_rel = repo_path[len("docs/"):]
    if docs_rel is not None:
        return posixpath.relpath(docs_rel, page_dir or ".") + suffix
    full = _ROOT / repo_path
    if full.is_dir():
        return f"{REPO}/tree/{BRANCH}/{repo_path.rstrip('/')}"
    if full.exists():
        return f"{REPO}/blob/{BRANCH}/{repo_path}{suffix}"
    return target                        # missing: left for `mkdocs build --strict` to report


def _rewrite_links(markdown: str, written_in: str, page_uri: str) -> str:
    out, fence = [], None
    for line in markdown.split("\n"):
        m = _FENCE.match(line)
        if m:
            fence = None if fence == m.group(2) else (fence or m.group(2))
            out.append(line)
            continue
        if fence:
            out.append(line)
            continue
        spans = []

        def hide(s):
            spans.append(s.group(0))
            return f"\x00{len(spans) - 1}\x00"

        line = _CODE_SPAN.sub(hide, line)
        line = _LINK.sub(lambda l: l.group(1) + _rewrite(l.group(2), written_in, page_uri)
                         + (l.group(3) or "") + l.group(4), line)
        line = re.sub(r"\x00(\d+)\x00", lambda s: spans[int(s.group(1))], line)
        out.append(line)
    return "\n".join(out)


def on_page_markdown(markdown, page, config, files, **kwargs):
    uri = page.file.src_uri
    markdown = _rewrite_links(markdown, f"docs/{uri}", uri)
    include = page.meta.get("include")
    if include:
        src = posixpath.normpath(str(include))
        text = (_ROOT / src).read_text(encoding="utf-8")
        if page.meta.get("drop_title", True):
            text = re.sub(r"\A\s*# [^\n]*\n", "", text)
        markdown = markdown.rstrip("\n") + "\n\n" + _rewrite_links(text, src, uri) + "\n"
        page.edit_url = f"{REPO}/edit/{BRANCH}/{src}"     # edit the file itself, not the stub
    return markdown
