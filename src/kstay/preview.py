"""Local previews of stored evidence (official mirrors, archive items, community snapshots, inbox candidates).

Every title in the UI opens the copy we hold, never the live website, with the relevant lines highlighted:
an explicit line span (AutoRAG evidence) or lines that match a hint text (matched passage, summary).
Community text is pseudonymized and PII-masked before it is shown.
"""

from __future__ import annotations

import html
import re
from urllib.parse import quote
from pathlib import Path

from . import retriever
from .community import clean as clean_community
from .community import pseudonymize
from .community import parse_front_matter
from .config import ROOT

ALLOWED = ("data/corpus/official/", "data/archive/official/", "data/archive/community/", "data/community/")
_TOKEN = re.compile(r"[0-9A-Za-z가-힣À-ỹ一-鿿]{2,}")


def _strip_markup(raw: str) -> str:
    text = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", "  ·  ", raw)
    text = re.sub(r"<br\s*/?>|</tr>", "\n", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN.findall(text)}


def build(lines: list[str], start: int | None = None, end: int | None = None, hint: str = "",
          max_lines: int = 500) -> dict:
    """Number lines, mark hits, and cut a window around them for long documents."""
    rows = []
    hint_tokens = _tokens(hint)
    for n, raw in enumerate(lines, start=1):
        text = _strip_markup(raw)
        if not text or text == "목차":
            continue
        hit = bool(start and start <= n <= (end or start))
        if not hit and hint_tokens and len(text) >= 12:
            toks = _tokens(text)
            overlap = len(toks & hint_tokens)
            hit = overlap >= 2 and (overlap / max(1, len(toks)) >= 0.4 or overlap / len(hint_tokens) >= 0.3)
        rows.append({"n": n, "text": text[:2000], "hit": hit})
    hits = [i for i, r in enumerate(rows) if r["hit"]]
    if len(rows) > max_lines:
        centre = hits[0] if hits else 0
        a = max(0, centre - 40)
        rows = rows[a:a + max_lines // 4] if hits else rows[:max_lines // 4]
    return {"lines": rows, "hits": len(hits)}


def preview_path(path: str, start: int | None = None, end: int | None = None, hint: str = "") -> dict:
    rel = path.lstrip("/")
    if ".." in rel or not rel.startswith(ALLOWED):
        raise PermissionError(rel)
    file = ROOT / rel
    meta: dict = {}
    if rel.startswith("data/corpus/official/") or file.suffix.lower() in (".pdf", ".hwp", ".hwpx", ".docx"):
        mirror = retriever._mirror_rel(rel)
        lines = retriever._mirror_lines(mirror) if mirror else []
        if not lines:
            from .collector import file_lines

            lines = file_lines(file)
        side = file.with_name(file.name + ".meta.yaml")
        if side.exists():
            import yaml
            meta = yaml.safe_load(side.read_text(encoding="utf-8")) or {}
    else:
        text = file.read_text(encoding="utf-8")
        meta = parse_front_matter(text)
        text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
        if "community" in rel:
            text = clean_community(text)
        lines = text.splitlines()
        start = end = None  # front matter removed: line numbers of the source no longer apply
    if not lines:
        raise FileNotFoundError(rel)
    out = build(lines, start, end, hint)
    heading = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), "")
    title = str(meta.get("title") or heading or Path(rel).stem)
    if "community" in rel:
        title = pseudonymize(title)  # titles carry dates, not contact data: masking would eat them
    if not hint:
        summary = next((ln for ln in lines if ln.startswith("> 요약:")), "")
        if summary:
            out = build(lines, start, end, summary)
    raw = f"/api/file?path={quote(rel)}" if file.suffix.lower() in (".pdf", ".hwp") else None
    return {"title": title, "path": rel, "platform": meta.get("platform"), "date": str(meta.get("date") or ""),
            "url": None if meta.get("platform") in ("x", "threads") else meta.get("url"), "raw": raw, **out}


def preview_candidate(cand: dict, downloading: bool = False) -> dict:
    """Unapproved candidate: show the attached document (the real rules) when we have it, else the notice text."""
    from .collector import PENDING, file_lines

    hint = " ".join([cand.get("title") or "", cand.get("summary") or "", cand.get("topic") or ""])
    lines: list[str] = []
    files = cand.get("files") or []
    for f in files:
        lines.append(f"📎 {f['name']}")
        lines.extend(file_lines(PENDING / f["file"]))
    note = None
    if not lines:
        body = cand.get("body") or ""
        if cand.get("source_type") == "community":
            body = clean_community(body)
        lines = body.splitlines() or [cand.get("summary") or ""]
        if downloading:
            note = "첨부 문서를 내려받는 중입니다. 잠시 뒤 다시 열면 첨부 본문이 보입니다."
        elif cand.get("attachments") and not files:
            note = "첨부 문서를 아직 받지 못해 게시글 본문을 보여 줍니다."
    out = build(lines, hint=hint)
    raw = [{"name": f["name"], "href": f"/api/collect/file/{cand['id']}?n={i}",
            "kind": f["file"].rsplit(".", 1)[-1] if f["file"].endswith((".pdf", ".hwp")) else None}
           for i, f in enumerate(files)]
    if cand.get("file"):
        raw.append({"name": cand.get("title"), "href": f"/api/collect/file/{cand['id']}"})
    return {"title": cand.get("title"), "path": None, "platform": cand.get("platform"), "date": cand.get("date"),
            "url": None if cand.get("platform") in ("x", "threads") else cand.get("url"),
            "files": raw, "note": note, **out}
