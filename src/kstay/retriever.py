"""AutoRAG Agent adapter: runs `autorag search --json` and maps results to passages.

The CLI streams JSON lines: progress events, a preliminary envelope, revisions, and a final
envelope. We keep progress text for the demo trace and use the last envelope that has results.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .config import ROOT, get_settings


class RetrievalUnavailable(RuntimeError):
    """AutoRAG could not answer (config, model or runtime failure). Message is path/key free."""


@dataclass
class Passage:
    number: int
    title: str
    excerpt: str
    source: str = ""  # path relative to repo or datasource id (/discord/...)
    page_start: int | None = None
    page_end: int | None = None
    section: str | None = None
    summary: str = ""
    mirror: str | None = None  # MinSync mirror path (relative to MIRROR) for the evidence viewer
    line_start: int | None = None
    line_end: int | None = None


@dataclass
class SearchResult:
    passages: list[Passage]
    session_id: str = ""
    agent_answer: str = ""
    progress: list[str] = field(default_factory=list)
    elapsed_ms: int = 0


def _rel_source(src: str | None) -> str:
    if not src:
        return ""
    try:
        return str(Path(src).resolve().relative_to(ROOT))
    except (ValueError, OSError):
        return src


def _first(*vals):
    for v in vals:
        if v not in (None, ""):
            return v
    return None


_DEC = json.JSONDecoder()
MIRROR = ROOT / ".autorag" / "minsync" / "files"
PAGES = ROOT / ".autorag" / "parsed" / "pages"


def iter_objects(text: str):
    """Yield JSON objects from a stream of (pretty-printed) concatenated JSON values."""
    i = 0
    while True:
        j = text.find("{", i)
        if j < 0:
            return
        try:
            obj, end = _DEC.raw_decode(text, j)
        except json.JSONDecodeError:
            i = j + 1
            continue
        yield obj, end
        i = end


@lru_cache(maxsize=64)
def _mirror_lines(rel: str) -> list[str]:
    path = MIRROR / rel
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


@lru_cache(maxsize=1)
def _page_maps() -> dict[str, list[dict]]:
    """markdown sha256 -> page spans (PDF only)."""
    out: dict[str, list[dict]] = {}
    for f in PAGES.glob("*.json"):
        try:
            d = json.loads(f.read_text())
            out[d["markdownSha256"]] = d["pages"]["spans"]
        except (OSError, KeyError, ValueError):
            continue
    return out


def _page_of(rel: str, line: int) -> int | None:
    path = MIRROR / rel
    try:
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None
    for span in _page_maps().get(sha, []):
        if span["lineStart"] <= line <= span["lineEnd"]:
            return span["page"]
    return None


def _mirror_rel(source: str) -> str | None:
    """Map an indexed source path to its MinSync mirror path (relative to MIRROR)."""
    for root in ("data/corpus/", "data/"):
        if source.startswith(root):
            rest = source[len(root):]
            return rest + ".md"
    return None


def _excerpt(source: str, loc: dict) -> tuple[str, int | None]:
    rel = _mirror_rel(source)
    if not rel:
        return "", None
    lines = _mirror_lines(rel)
    if not lines:
        return "", None
    a = max(1, int(loc.get("lineStart", 1)) - 1)
    b = min(len(lines), int(loc.get("lineEnd", a)) + 1)
    text = "\n".join(l.rstrip() for l in lines[a - 1 : b] if l.strip())
    return text[:900], _page_of(rel, a)


def to_result(envelope: dict, progress: list[str]) -> SearchResult:
    passages: list[Passage] = []
    for r in envelope.get("results") or []:
        source = _rel_source(r.get("source"))
        locs = r.get("locations") or []
        evidence = r.get("evidence") or []
        if evidence:
            for e in evidence[:2]:
                passages.append(Passage(0, str(r.get("title") or ""), str(e.get("excerpt") or "").strip(),
                                        source, e.get("pageStart"), e.get("pageEnd"), e.get("section"),
                                        str(r.get("summary") or "")))
        elif locs:
            for loc in locs[:2]:
                text, page = _excerpt(source, loc)
                if text:
                    passages.append(Passage(0, str(r.get("title") or ""), text, source, page, page,
                                            loc.get("section"), str(r.get("summary") or ""),
                                            _mirror_rel(source), int(loc.get("lineStart", 0)) or None,
                                            int(loc.get("lineEnd", 0)) or None))
        elif r.get("summary"):
            passages.append(Passage(0, str(r.get("title") or ""), str(r["summary"]), source,
                                    summary=str(r["summary"])))
    for n, p in enumerate(passages, start=1):
        p.number = n
    return SearchResult(passages=passages, session_id=str(envelope.get("sessionId") or ""),
                        agent_answer=str(envelope.get("answer") or ""), progress=progress)


def parse_lines(lines: list[str]) -> SearchResult:
    progress: list[str] = []
    envelope: dict | None = None
    for obj, _ in iter_objects("\n".join(lines)):
        kind = obj.get("type")
        if kind == "progress":
            progress.append(str(obj.get("text", ""))[:200])
            continue
        body = obj.get("response") if isinstance(obj.get("response"), dict) else obj
        if isinstance(body, dict) and "results" in body and (body.get("results") or envelope is None):
            envelope = body
    return to_result(envelope or {}, progress)


def search(query: str, top_k: int = 5, scope: str | None = None, timeout: int = 90,
           wait_final: bool = False, on_event=None) -> SearchResult:
    """Run AutoRAG Agent search. Returns as soon as the preliminary (fast) envelope with results
    arrives unless wait_final is set; the agent's verification phase is then stopped."""
    s = get_settings()
    cmd = [s.autorag_bin, "search", query, "--json", "--top-k", str(top_k),
           "--fast-thinking", "minimal", "--final-thinking", "low"]
    if scope:
        cmd += ["--scope", scope]
    env = {**os.environ, "AUTORAG_CONFIG": str(s.autorag_config)}
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, bufsize=1)
    except FileNotFoundError as err:
        raise RetrievalUnavailable("autorag CLI not found") from err
    chunk: list[str] = []
    progress: list[str] = []
    envelope = None
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if time.monotonic() - t0 > timeout:
                break
            stripped = line.rstrip("\n")
            if not chunk and stripped.startswith("{") and stripped.endswith("}"):
                text = stripped
            elif not chunk and stripped == "{":
                chunk = [line]
                continue
            elif chunk:
                chunk.append(line)
                if stripped != "}":
                    continue
                text, chunk = "".join(chunk), []
            else:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError:
                continue
            kind = obj.get("type")
            if kind == "progress":
                progress.append(str(obj.get("text", ""))[:200])
                if on_event:
                    on_event("progress", progress[-1])
            elif isinstance(obj.get("response"), dict) and obj["response"].get("results"):
                envelope = obj["response"]
                if on_event:
                    on_event(kind or "result", f"{len(envelope.get('results') or [])} results")
                if kind == "preliminary" and not wait_final:
                    break
            elif obj.get("results"):
                envelope = obj
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    if envelope is None:
        if proc.returncode not in (0, None, -15):
            raise RetrievalUnavailable(f"autorag search failed (exit {proc.returncode})")
        envelope = {}
    result = to_result(envelope, progress)
    result.elapsed_ms = int((time.monotonic() - t0) * 1000)
    return result


_TAG = re.compile(r"<[^>]+>")


def _clean_content(content: str) -> str:
    text = content
    if " > " in text.split("\n", 1)[0]:
        # drop the "files/official/x.md > heading > section" breadcrumb prefix
        head, _, rest = text.partition("\n")
        crumbs = head.split(" > ")
        text = (crumbs[-1] + "\n" + rest) if rest else crumbs[-1]
    text = _TAG.sub(" ", text.replace("<br>", "\n"))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    kept: list[str] = []
    seen: set[str] = set()
    for line in text.split("\n"):
        key = line.strip()
        if not key or key in ("목차",) or key in seen:
            continue
        seen.add(key)
        kept.append(key)
    return "\n".join(kept)


def lite_retrieve(query: str, top_k: int = 8, timeout: int = 30) -> SearchResult:
    """Model-free AutoRAG retrieval (`autorag lite retrieve`): MinSync hybrid over the index."""
    s = get_settings()
    cmd = [s.autorag_bin, "lite", "retrieve", query, "--json", "--top-k", str(top_k)]
    env = {**os.environ, "AUTORAG_CONFIG": str(s.autorag_config)}
    t0 = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as err:
        raise RetrievalUnavailable("autorag lite retrieve timed out") from err
    except FileNotFoundError as err:
        raise RetrievalUnavailable("autorag CLI not found") from err
    if proc.returncode != 0:
        raise RetrievalUnavailable(f"autorag lite retrieve failed (exit {proc.returncode})")
    out = proc.stdout
    try:
        data = json.loads(out[out.find("{"):])
    except (json.JSONDecodeError, ValueError) as err:
        raise RetrievalUnavailable("autorag lite retrieve returned invalid JSON") from err
    passages: list[Passage] = []
    for r in data.get("results") or []:
        meta = r.get("metadata") or {}
        source = _rel_source(r.get("source"))
        text = _clean_content(str(r.get("content") or ""))
        if not text:
            continue
        page = None
        mpath = meta.get("minsyncPath")
        if mpath and meta.get("lineNumber"):
            page = _page_of(mpath.removeprefix("files/"), int(meta["lineNumber"]))
        line_start = int(meta["lineNumber"]) if meta.get("lineNumber") else None
        passages.append(Passage(0, Path(source).name, text[:900], source, page, page, meta.get("section"), "",
                                mpath.removeprefix("files/") if mpath else None, line_start,
                                int(meta.get("lineEnd") or line_start or 0) or None))
    for n, p in enumerate(passages, start=1):
        p.number = n
    methods = sorted({m for r in data.get("results") or [] for m in (r.get("metadata") or {}).get("retrievalMethods", [])})
    return SearchResult(passages=passages, session_id="lite",
                        progress=[f"autorag lite retrieve · methods={','.join(methods) or 'n/a'} · "
                                  f"{len(passages)} chunks"],
                        elapsed_ms=int((time.monotonic() - t0) * 1000))


def evidence_window(mirror: str, start: int, end: int, context: int = 25) -> dict:
    """Lines around an evidence span in the parsed mirror, for the citation preview (highlighted)."""
    path = (MIRROR / mirror).resolve()
    if MIRROR.resolve() not in path.parents or not path.is_file():
        raise FileNotFoundError(mirror)
    lines = _mirror_lines(mirror)
    a, b = max(1, start - context), min(len(lines), end + context)
    out = []
    for n in range(a, b + 1):
        raw = lines[n - 1]
        text = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", "  ·  ", raw)
        text = re.sub(r"<br\s*/?>|</tr>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if text:
            out.append({"n": n, "text": text[:2000], "hit": start <= n <= end})
    return {"mirror": mirror, "start": start, "end": end, "page": _page_of(mirror, start), "lines": out}
