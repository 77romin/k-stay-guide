"""Semi-automatic collection (US5): propose candidates → user approves → archive → re-index.

Nothing reaches data/archive/ without an explicit approve() call. Official boards are fetched
politely (robots.txt, delay, public pages only). X/Threads/Reddit are never fetched: users get
search shortcuts and paste what they chose to keep.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import subprocess
import threading
import time
import http.cookiejar
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote_plus, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import yaml

from . import guard
from .community import clean as clean_community
from .community import parse_front_matter, pseudonymize
from .config import ROOT, get_settings
from .qwen import chat

ARCHIVE = ROOT / "data" / "archive"
STAGING = ROOT / "data" / "collect_inbox"  # outside AutoRAG searchPaths: unapproved items are never indexed
INBOX = STAGING / "inbox.json"
PENDING = STAGING / "pending"
UA = "KStayGuideCollector/0.1 (public official notices; human-approved archive)"
_lock = threading.RLock()
_robots: dict[str, RobotFileParser | None] = {}
_reindex = {"state": "idle", "finished_at": None, "error": None}


# ---------- storage ----------

def _config() -> dict:
    return yaml.safe_load((ROOT / "data" / "collect_sources.yaml").read_text(encoding="utf-8"))


def _load() -> dict:
    if INBOX.exists():
        return json.loads(INBOX.read_text(encoding="utf-8"))
    return {"candidates": [], "rejected": [], "last_scan": None}


def _save(state: dict) -> None:
    STAGING.mkdir(parents=True, exist_ok=True)
    INBOX.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def _cid(url_or_text: str) -> str:
    return hashlib.sha256(url_or_text.encode("utf-8")).hexdigest()[:12]


def archived_ids() -> set[str]:
    ids = set()
    for f in ARCHIVE.rglob("*.md"):
        m = re.search(r"^id: (\w+)$", f.read_text(encoding="utf-8")[:600], re.MULTILINE)
        if m:
            ids.add(m.group(1))
    return ids


def inbox() -> dict:
    with _lock:
        st = _load()
    return {"candidates": st["candidates"], "last_scan": st["last_scan"], "reindex": dict(_reindex)}


# ---------- polite fetching ----------

def _allowed(url: str) -> bool:
    host = urlsplit(url).netloc
    if host not in _robots:
        rp = None
        try:
            req = urllib.request.Request(f"{urlsplit(url).scheme}://{host}/robots.txt", headers={"User-Agent": UA})
            body = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "replace")
            rp = RobotFileParser()
            rp.parse(body.splitlines())
        except Exception:
            rp = None  # no robots.txt → allowed
        _robots[host] = rp
    rp = _robots[host]
    return rp is None or rp.can_fetch(UA, url)


def fetch_text(url: str, timeout: int = 20) -> str:
    if not _allowed(url):
        raise PermissionError(f"robots.txt disallows {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    raw = urllib.request.urlopen(req, timeout=timeout).read()
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def _strip(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def page_text(doc: str) -> str:
    doc = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", doc)
    doc = re.sub(r"(?i)<(br|/p|/div|/tr|/li|/h\d)[^>]*>", "\n", doc)
    text = html.unescape(re.sub(r"<[^>]+>", " ", doc))
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if len(ln) > 1)


# ---------- attachments (the actual rules usually live in the attached PDF/HWP) ----------

DOC_EXT = (".pdf", ".hwp", ".hwpx", ".docx")


def find_attachments(url: str, doc: str) -> list[dict]:
    """Attachment descriptors from a notice detail page (HiKorea JS downloads, plain download links)."""
    out: list[dict] = []
    for args in re.findall(r"fnNewFileDownLoad\(([^)]*)\)", doc):
        a = [x.strip().strip("'\"") for x in args.split(",")]
        if len(a) >= 9 and a[3].lower().endswith(DOC_EXT):
            out.append({"name": a[3], "method": "POST", "url": urljoin(url, "/fileNewExistsChkAjax.pt"),
                        "data": {"spec": a[0], "dir": a[1], "apndFileNm": a[2], "oriFileNm": a[3],
                                 "NTCCTT_SEQ": a[4], "BBS_SEQ": a[5], "BBS_GB_CD": a[6], "APND_SEQ": a[7],
                                 "BBS_SKIN": a[8]}})
    for href, label in re.findall(r'<a[^>]+href="([^"]*(?:download|fileDown|atchFile)[^"]*)"[^>]*>(.*?)</a>', doc, re.I | re.S):
        name = _strip(label)
        if name.lower().endswith(DOC_EXT):
            out.append({"name": name, "method": "GET", "url": urljoin(url, html.unescape(href)), "data": None})
    pdf_stems = {Path(a["name"]).stem for a in out if a["name"].lower().endswith(".pdf")}
    out = [a for a in out if a["name"].lower().endswith(".pdf") or Path(a["name"]).stem not in pdf_stems]
    seen, uniq = set(), []
    for a in out:
        if a["name"] not in seen:
            seen.add(a["name"])
            uniq.append(a)
    return uniq[:3]


def download_attachment(att: dict, referer: str, dest: Path, timeout: int = 300) -> Path:
    """Download with the notice page's session cookie and referer (the boards refuse bare requests)."""
    if not (_allowed(referer) and _allowed(att["url"])):
        raise PermissionError("robots.txt disallows attachment download")
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    opener.addheaders = [("User-Agent", UA)]
    opener.open(referer, timeout=30).read()
    data = urllib.parse.urlencode(att["data"]).encode() if att.get("data") else None
    req = urllib.request.Request(att["url"], data=data, headers={"Referer": referer})
    raw = opener.open(req, timeout=timeout).read()
    ext = Path(att["name"]).suffix.lower()
    if ext == ".pdf" and not raw.startswith(b"%PDF"):
        raise ValueError("server did not return the file")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(raw)
    tmp.replace(dest)
    return dest


def file_lines(path: Path) -> list[str]:
    """Plain text lines of a stored document, with page markers for PDFs."""
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        lines: list[str] = []
        for i, page in enumerate(PdfReader(str(path)).pages, start=1):
            lines.append(f"── p.{i} ──")
            lines.extend(ln.strip() for ln in (page.extract_text() or "").splitlines() if ln.strip())
        return lines
    if path.suffix.lower() == ".hwpx":
        import zipfile

        lines = []
        with zipfile.ZipFile(path) as z:
            for name in sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)):
                xml = z.read(name).decode("utf-8", "replace")
                for para in re.findall(r"<hp:p\b.*?</hp:p>", xml, re.S):
                    text = "".join(re.findall(r"<hp:t[^>]*>(.*?)</hp:t>", para, re.S))
                    text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
                    if text:
                        lines.append(text)
        return lines
    if path.suffix.lower() in (".md", ".txt"):
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    return []


_READABLE = re.compile(r"[가-힣A-Za-z\u00C0-\u024F\u1E00-\u1EFF\u4e00-\u9fff0-9]")


def attachment_excerpt(c: dict, max_lines: int = 160) -> str:
    """Verbatim text of a candidate's attachments, keeping pages in scripts our users read (ko/en/vi/zh)."""
    out: list[str] = []
    for f in c.get("files") or []:
        try:
            lines = file_lines(PENDING / f["file"])
        except Exception:
            continue
        out.append(f"## 첨부: {f['name']}")
        for ln in lines:
            body = re.sub(r"[\s\W_]", "", ln)
            if ln.startswith("── p.") or (body and len(_READABLE.findall(ln)) / len(body) >= 0.9):
                out.append(ln.replace("── p.", "### p.").replace(" ──", ""))
    return "\n".join(out[:max_lines]) if len(out) > 1 else ""


_downloading: set[str] = set()


def fetch_candidate_files(cid: str) -> None:
    """Download a candidate's attachments into the staging area (not indexed until approved)."""
    with _lock:
        cand = next((c for c in _load()["candidates"] if c["id"] == cid), None)
        if not cand or not cand.get("attachments") or cid in _downloading:
            return
        _downloading.add(cid)
    files, errors = [], []
    try:
        for n, att in enumerate(cand["attachments"]):
            dest = PENDING / f"{cid}-{n}{Path(att['name']).suffix.lower()}"
            try:
                if not dest.exists():
                    download_attachment(att, cand["url"], dest)
                files.append({"name": att["name"], "file": dest.name})
            except Exception as err:
                errors.append(f"{att['name']}: {str(err)[:80]}")
    finally:
        _downloading.discard(cid)
    with _lock:
        st = _load()
        for c in st["candidates"]:
            if c["id"] == cid:
                c["files"] = files
                c["file_errors"] = errors
        _save(st)


def start_fetch_files(cids: list[str]) -> None:
    def run():
        for cid in cids:
            fetch_candidate_files(cid)
    threading.Thread(target=run, daemon=True).start()


def candidate_status(cid: str) -> str:
    return "downloading" if cid in _downloading else "idle"


# ---------- board parsers ----------

def parse_board(board: dict, doc: str) -> list[dict]:
    items = []
    if board["parser"] == "hikorea":
        for m in re.finditer(r"<tr class=\"board_line\">(.*?)</tr>", doc, re.DOTALL):
            row = m.group(1)
            a = re.search(r"boardDetailR\('(\d+)'\)\">(.*?)</a>", row, re.DOTALL)
            d = re.search(r"(20\d\d-\d\d-\d\d)", row)
            if a:
                items.append({"title": _strip(a.group(2)), "url": board["detail_url"].format(id=a.group(1)),
                              "date": d.group(1) if d else None})
    elif board["parser"] == "kcms":
        for m in re.finditer(r"<a[^>]+href=\"([^\"]*artclView\.do[^\"]*)\"[^>]*>(.*?)</a>(.*?)</tr>", doc, re.DOTALL):
            d = re.search(r"(20\d\d\.\d\d\.\d\d)", m.group(3))
            title = re.sub(r"\s*새글작성\s*$", "", _strip(m.group(2)))
            items.append({"title": title, "url": urljoin(board["list_url"], m.group(1)),
                          "date": d.group(1).replace(".", "-") if d else None})
    elif board["parser"] == "mofa":
        for m in re.finditer(r"<a[^>]+href=\"([^\"]*view\.do[^\"]*)\"[^>]*>(.*?)</a>", doc, re.DOTALL):
            items.append({"title": _strip(m.group(2)), "url": urljoin(board["list_url"], m.group(1)), "date": None})
    seen, out = set(), []
    for it in items:
        if it["title"] and it["url"] not in seen:
            seen.add(it["url"])
            out.append(it)
    return out


# ---------- Qwen triage ----------

TRIAGE = """You screen Korean government notices for a service that helps E-9 migrant workers and D-2
international students with stay/visa rules. For each numbered title decide if it is relevant
(visa/stay status, registration, part-time work, workplace change, extension, re-entry, fees,
office procedures affecting foreigners in Korea). Notices that only list named individuals
(공시송달, 출석요구, 면접 대상자 명단) are NOT relevant. Return JSON
{"items":[{"n":1,"relevant":true,"topic":"short Korean topic","visa_types":["E-9","D-2"]}]}"""

SUMMARIZE = """Summarize this official Korean notice for E-9/D-2 foreigners in Korean, 2 sentences, facts only
(what changes, who, from when). Return JSON {"summary":"...","effective_date":"YYYY-MM-DD or null"}"""

PREVIEW = """You prepare a community post for a human reviewer before it is archived. Return JSON:
{"platform":"x|threads|reddit|discord|blog|other","date":"YYYY-MM-DD or null","title":"short Korean title",
"topic":"short Korean topic","visa_types":["E-9"|"D-2"],"summary":"2 sentences in Korean, experience only, no names",
"relevant":true|false,"risks":["contains personal data"|"reveals status violation"|"promotes illegal act"|
"unverified claim"]} Relevant = about Korean visa/stay procedures for workers or students."""


def _triage(items: list[dict]) -> list[dict]:
    s = get_settings()
    listing = "\n".join(f"{i + 1}. {it['title']}" for i, it in enumerate(items))
    out = chat(s.fast_model, [{"role": "system", "content": TRIAGE}, {"role": "user", "content": listing}],
               json_mode=True)
    verdicts = {v.get("n"): v for v in out.get("items", []) if isinstance(v, dict)}
    kept = []
    for i, it in enumerate(items):
        v = verdicts.get(i + 1)
        if v and v.get("relevant"):
            kept.append({**it, "topic": v.get("topic", ""), "visa_types": v.get("visa_types", [])})
    return kept


def _summarize_official(item: dict) -> dict:
    try:
        doc = fetch_text(item["url"])
        body = page_text(doc)[:6000]
        atts = find_attachments(item["url"], doc)
    except Exception as err:  # keep the candidate; reviewer can still open the link
        return {**item, "summary": "", "body": "", "fetch_error": str(err)[:120]}
    item = {**item, "attachments": atts}
    s = get_settings()
    out = chat(s.fast_model, [{"role": "system", "content": SUMMARIZE},
                              {"role": "user", "content": f"제목: {item['title']}\n\n{body[:4000]}"}], json_mode=True)
    return {**item, "summary": out.get("summary", ""), "effective_date": out.get("effective_date"), "body": body}


def scan(limit_per_board: int = 15) -> dict:
    """Find NEW relevant official notices and add them to the inbox as candidates (no saving)."""
    cfg = _config()
    with _lock:
        st = _load()
    known = archived_ids() | set(st["rejected"]) | {c["id"] for c in st["candidates"]}
    report = []
    fresh: list[dict] = []
    for board in cfg["official_boards"]:
        if not board.get("enabled"):
            report.append({"board": board["name"], "status": "disabled"})
            continue
        try:
            items = parse_board(board, fetch_text(board["list_url"]))[:limit_per_board]
        except Exception as err:
            report.append({"board": board["name"], "status": "error", "error": str(err)[:120]})
            continue
        new = [dict(it, id=_cid(it["url"]), board=board["name"], publisher=board["publisher"]) for it in items]
        new = [it for it in new if it["id"] not in known]
        kept = _triage(new) if new else []
        report.append({"board": board["name"], "status": "ok", "listed": len(items), "new": len(new),
                       "relevant": len(kept)})
        fresh.extend(kept)
        time.sleep(0.5)
    with ThreadPoolExecutor(max_workers=4) as pool:
        fresh = list(pool.map(_summarize_official, fresh))
    now = datetime.now().isoformat(timespec="seconds")
    cands = [{"id": it["id"], "source_type": "official", "collected_by": "ai", "platform": "official",
              "board": it["board"], "publisher": it["publisher"], "title": it["title"], "url": it["url"],
              "date": it["date"], "effective_date": it.get("effective_date"), "topic": it["topic"],
              "visa_types": it["visa_types"], "summary": it["summary"], "risks": [],
              "body": it.get("body", ""), "fetch_error": it.get("fetch_error"), "proposed_at": now,
              "attachments": it.get("attachments", [])}
             for it in fresh]
    with _lock:
        st = _load()
        st["candidates"] = cands + st["candidates"]
        st["last_scan"] = {"at": now, "boards": report}
        _save(st)
    start_fetch_files([c["id"] for c in cands if c["attachments"]])
    return {"added": len(cands), "boards": report}


def shortcuts() -> list[dict]:
    cfg = _config()
    rows = []
    for t in cfg["community_topics"]:
        links = {p: tpl.format(q=quote_plus(t["ko"] if p == "threads" else t["en"]))
                 for p, tpl in cfg["community_platforms"].items()}
        rows.append({"topic": t["topic"], "links": links})
    return rows


# ---------- manual candidates ----------

def preview_paste(text: str, url: str | None = None, source_type: str = "community") -> dict:
    """User pasted a post (or note). Mask PII before Qwen sees it; propose a candidate row."""
    masked, _ = guard.mask_pii(text.strip())
    body = clean_community(masked) if source_type == "community" else masked
    s = get_settings()
    out = chat(s.fast_model, [{"role": "system", "content": PREVIEW},
                              {"role": "user", "content": f"URL: {url or '-'}\n\n{body[:5000]}"}], json_mode=True)
    platform = out.get("platform") or "other"
    if url:
        host = urlsplit(url).netloc
        platform = next((p for p, h in (("x", "x.com"), ("x", "twitter.com"), ("threads", "threads."),
                                         ("reddit", "reddit.com")) if h in host), platform)
    cand = {"id": _cid(url or body), "source_type": source_type, "collected_by": "user", "platform": platform,
            "board": None, "publisher": None, "title": out.get("title") or body[:40], "url": url,
            "date": out.get("date"), "effective_date": None, "topic": out.get("topic", ""),
            "visa_types": out.get("visa_types", []), "summary": out.get("summary", ""),
            "risks": out.get("risks", []), "relevant": bool(out.get("relevant", True)), "body": body,
            "proposed_at": datetime.now().isoformat(timespec="seconds")}
    _add(cand)
    return cand


def preview_upload(filename: str, content_b64: str, source_type: str = "official", title: str = "",
                   url: str | None = None) -> dict:
    """User uploaded a file. Text files are previewed like pastes; PDF/HWP are kept as files."""
    raw = base64.b64decode(content_b64)
    ext = Path(filename).suffix.lower()
    if ext in (".txt", ".md"):
        return preview_paste(raw.decode("utf-8", "replace"), url, source_type)
    if ext not in (".pdf", ".hwp", ".hwpx", ".docx"):
        raise ValueError("unsupported file type")
    if len(raw) > 30_000_000:
        raise ValueError("file too large")
    pending = PENDING
    pending.mkdir(parents=True, exist_ok=True)
    cid = hashlib.sha256(raw).hexdigest()[:12]
    (pending / f"{cid}{ext}").write_bytes(raw)
    cand = {"id": cid, "source_type": source_type, "collected_by": "user", "platform": "file",
            "board": None, "publisher": None, "title": title or Path(filename).stem, "url": url,
            "date": None, "effective_date": None, "topic": "", "visa_types": [], "summary": f"{ext[1:].upper()} 파일 "
            f"{len(raw) // 1024} KB", "risks": [], "body": "", "file": f"{cid}{ext}",
            "proposed_at": datetime.now().isoformat(timespec="seconds")}
    _add(cand)
    return cand


def _add(cand: dict) -> None:
    with _lock:
        st = _load()
        st["candidates"] = [cand] + [c for c in st["candidates"] if c["id"] != cand["id"]]
        _save(st)


# ---------- approve / reject ----------

def _slug(text: str) -> str:
    s = re.sub(r"[^0-9A-Za-z가-힣]+", "-", text).strip("-")
    return s[:40] or "item"


def _write_item(c: dict) -> Path:
    folder = ARCHIVE / c["source_type"]
    folder.mkdir(parents=True, exist_ok=True)
    day = (c.get("date") or date.today().isoformat())[:10]
    meta = {"id": c["id"], "source_type": c["source_type"], "collected_by": c["collected_by"],
            "platform": c["platform"], "title": c["title"], "publisher": c.get("publisher"),
            "url": c.get("url"), "date": c.get("date"), "effective_date": c.get("effective_date"),
            "topic": c.get("topic"), "visa_types": c.get("visa_types", []),
            "collected_at": date.today().isoformat(), "approved": True, "risks": c.get("risks", [])}
    if c.get("file"):
        src = PENDING / c["file"]
        dest = folder / f"{day}-{_slug(c['title'])}-{c['id']}{src.suffix}"
        src.replace(dest)
        (folder / (dest.name + ".meta.yaml")).write_text(yaml.safe_dump(meta, allow_unicode=True), encoding="utf-8")
        return dest
    body = c.get("body") or c.get("summary") or ""
    attached = attachment_excerpt(c)
    if attached:  # the notice page is mostly site chrome; the rules are in the attachment (verbatim text)
        body = attached
    if c["source_type"] == "community":
        body, _ = guard.mask_pii(body)  # stored masked (FR-014)
    dest = folder / f"{day}-{_slug(c['title'])}-{c['id']}.md"
    head = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    summary = f"\n> 요약: {c['summary']}\n" if c.get("summary") else ""
    dest.write_text(f"---\n{head}---\n\n# {c['title']}\n{summary}\n{body}\n", encoding="utf-8")
    for f in c.get("files") or []:  # the attached rules document itself is what AutoRAG must search
        src = PENDING / f["file"]
        if src.exists():
            att = folder / f"{day}-{_slug(Path(f['name']).stem)}-{c['id']}{src.suffix}"
            src.replace(att)
            (folder / (att.name + ".meta.yaml")).write_text(
                yaml.safe_dump({**meta, "title": Path(f["name"]).stem, "notice": dest.name}, allow_unicode=True),
                encoding="utf-8")
    return dest


def approve(ids: list[str]) -> dict:
    with _lock:
        st = _load()
        chosen = [c for c in st["candidates"] if c["id"] in ids]
        saved = [str(_write_item(c).relative_to(ROOT)) for c in chosen]
        st["candidates"] = [c for c in st["candidates"] if c["id"] not in ids]
        _save(st)
    if saved:
        start_reindex()
    return {"saved": saved}


def reject(ids: list[str]) -> dict:
    with _lock:
        st = _load()
        for c in st["candidates"]:
            if c["id"] in ids and c.get("file"):
                (PENDING / c["file"]).unlink(missing_ok=True)
        st["candidates"] = [c for c in st["candidates"] if c["id"] not in ids]
        st["rejected"] = sorted(set(st["rejected"]) | set(ids))
        _save(st)
    return {"rejected": ids}


def archive_list() -> list[dict]:
    rows = []
    for f in sorted(ARCHIVE.glob("*/*"), reverse=True):
        if f.name.endswith(".meta.yaml"):
            continue
        meta_path = f.with_name(f.name + ".meta.yaml")
        if meta_path.exists():
            meta = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
        elif f.suffix == ".md":
            meta = parse_front_matter(f.read_text(encoding="utf-8"))
        else:
            continue
        rows.append({**{k: meta.get(k) for k in ("id", "source_type", "collected_by", "platform", "title", "url",
                                                  "date", "collected_at", "topic", "risks")},
                     "path": str(f.relative_to(ROOT))})
    for f in sorted((ROOT / "data" / "community").rglob("*.md")):
        if f.name == "INDEX.md":
            continue
        text = f.read_text(encoding="utf-8")
        meta = parse_front_matter(text)
        heading = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), "")
        rows.append({"id": f.stem, "source_type": "community", "collected_by": "user",
                     "platform": meta.get("platform"), "title": pseudonymize(str(meta.get("title") or heading or f.stem)),
                     "url": None, "date": str(meta.get("date") or ""), "collected_at": str(meta.get("collected_at") or ""),
                     "topic": meta.get("topic"), "risks": [], "path": str(f.relative_to(ROOT))})
    return rows


# ---------- re-index ----------

def start_reindex() -> None:
    def run():
        _reindex.update(state="running", error=None)
        env = {**os.environ, "AUTORAG_CONFIG": str(get_settings().autorag_config)}
        try:
            p = subprocess.run([get_settings().autorag_bin, "refresh", "--json"], env=env, cwd=ROOT,
                               capture_output=True, text=True, timeout=900)
            _reindex.update(state="done" if p.returncode == 0 else "error",
                            error=None if p.returncode == 0 else p.stderr[-300:])
        except Exception as err:
            _reindex.update(state="error", error=str(err)[:300])
        _reindex["finished_at"] = datetime.now().isoformat(timespec="seconds")

    if _reindex["state"] != "running":
        threading.Thread(target=run, daemon=True).start()
