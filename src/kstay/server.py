"""FastAPI app: demo page + /api/ask + /api/health (contracts/http-api.md)."""

import asyncio
import os
import re
from urllib.parse import quote
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import collector, pipeline
from .config import ROOT
from .retriever import RetrievalUnavailable


async def _daily_scan():
    """Propose (never save) new official notices every morning at KSTAY_SCAN_TIME (default 08:00)."""
    hh, mm = (int(x) for x in os.environ.get("KSTAY_SCAN_TIME", "08:00").split(":"))
    while True:
        now = datetime.now()
        nxt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        await asyncio.sleep((nxt - now).total_seconds())
        try:
            await asyncio.to_thread(collector.scan)
        except Exception:  # keep the loop alive; the next morning retries
            pass


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(_daily_scan()) if os.environ.get("KSTAY_DAILY_SCAN", "1") == "1" else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="K-Stay Guide", lifespan=lifespan)
WEB = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=WEB), name="static")
if (WEB / "landing" / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB / "landing" / "assets"), name="landing-assets")


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    visa_type: Literal["E-9", "D-2"] | None = None
    with_community: bool = True
    mode: Literal["fast", "agent"] = "fast"

    @field_validator("question")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question is empty")
        return v


@app.get("/")
def landing():
    page = WEB / "landing" / "index.html"
    return FileResponse(page if page.exists() else WEB / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(WEB / "brand" / "icon-32.png", media_type="image/png")


@app.get("/app")
def qa_app():
    return FileResponse(WEB / "index.html")


@app.post("/api/ask")
def ask(req: AskRequest):
    try:
        return pipeline.ask(req.question, req.visa_type, req.with_community, req.mode)
    except RetrievalUnavailable:
        return JSONResponse(status_code=503, content={"error": "retrieval_unavailable"})


@app.post("/api/ask/stream")
def ask_stream(req: AskRequest):
    """Fast answer first (event: draft), then AutoRAG Agent progress, then the refined answer (event: final)."""
    import json as _json
    import queue
    import threading

    q: queue.Queue = queue.Queue()

    def emit(kind: str, data) -> None:
        q.put(f"event: {kind}\ndata: {_json.dumps(data, ensure_ascii=False)}\n\n")

    def work() -> None:
        try:
            draft = pipeline.ask(req.question, req.visa_type, req.with_community, "fast",
                                 defer_community=req.mode != "fast")  # fast-only: summarize community now
            emit("draft", draft)
            if draft.get("status") in ("answered", "not_found") and req.mode != "fast":
                final = pipeline.refine(req.question, req.visa_type, draft,
                                        on_event=lambda k, t: emit("progress", {"kind": k, "text": t}))
                emit("final", final)
        except RetrievalUnavailable:
            emit("error", {"error": "retrieval_unavailable"})
        except Exception as err:  # the fast answer is already on screen; report, do not crash the stream
            emit("error", {"error": str(err)[:200]})
        finally:
            q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def gen():
        while (item := q.get()) is not None:
            yield item

    from fastapi.responses import StreamingResponse

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


class PasteRequest(BaseModel):
    text: str = Field(min_length=20, max_length=20000)
    url: str | None = Field(default=None, max_length=500)
    source_type: Literal["community", "official"] = "community"


class UploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content_b64: str
    source_type: Literal["community", "official"] = "official"
    title: str = Field(default="", max_length=200)
    url: str | None = Field(default=None, max_length=500)


class IdsRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)


@app.get("/collect")
def collect_page():
    return FileResponse(WEB / "collect.html")


@app.get("/api/collect/inbox")
def collect_inbox():
    return collector.inbox()


@app.post("/api/collect/scan")
def collect_scan():
    return collector.scan()


@app.get("/api/collect/shortcuts")
def collect_shortcuts():
    return collector.shortcuts()


@app.post("/api/collect/paste")
def collect_paste(req: PasteRequest):
    return collector.preview_paste(req.text, req.url, req.source_type)


@app.post("/api/collect/upload")
def collect_upload(req: UploadRequest):
    try:
        return collector.preview_upload(req.filename, req.content_b64, req.source_type, req.title, req.url)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/collect/approve")
def collect_approve(req: IdsRequest):
    return collector.approve(req.ids)


@app.post("/api/collect/reject")
def collect_reject(req: IdsRequest):
    return collector.reject(req.ids)


@app.get("/api/collect/archive")
def collect_archive():
    return collector.archive_list()


def _kind(name: str) -> str | None:
    ext = name.rsplit(".", 1)[-1].lower()
    return ext if ext in ("pdf", "hwp") else None


@app.get("/api/evidence")
def evidence(mirror: str, start: int, end: int):
    from .retriever import evidence_window

    if not mirror.split("/", 1)[0].startswith("official") or ".." in mirror:
        raise HTTPException(status_code=403, detail="only official evidence can be previewed")
    try:
        out = evidence_window(mirror, start, max(start, end))
    except FileNotFoundError as err:
        raise HTTPException(status_code=404, detail="evidence not found") from err
    # link the original document we hold: the PDF itself, or the attachment saved with an archived notice
    name = mirror.rsplit("/", 1)[-1].removesuffix(".md")
    cands = []
    for folder in ("data/corpus/official", "data/archive/official"):
        d = ROOT / folder
        if (d / name).is_file() and name.lower().endswith(collector.DOC_EXT):
            cands.append(f"{folder}/{name}")
        m = re.search(r"-([0-9a-f]{12})\.md$", name)
        if m and d.is_dir():
            cands += [f"{folder}/{f.name}" for f in sorted(d.glob(f"*-{m.group(1)}.*"))
                      if f.suffix.lower() in collector.DOC_EXT]
    out["files"] = [{"name": c.rsplit("/", 1)[-1], "href": f"/api/file?path={quote(c)}",
                     "kind": _kind(c)} for c in dict.fromkeys(cands)]
    return out


@app.get("/api/preview")
def preview(path: str, start: int | None = None, end: int | None = None, hint: str = ""):
    from . import preview as pv

    try:
        return pv.preview_path(path, start, end, hint[:2000])
    except PermissionError as err:
        raise HTTPException(status_code=403, detail="not previewable") from err
    except (FileNotFoundError, OSError) as err:
        raise HTTPException(status_code=404, detail="not found") from err


@app.get("/api/collect/preview/{cid}")
def collect_preview(cid: str):
    from . import preview as pv

    cand = next((c for c in collector.inbox()["candidates"] if c["id"] == cid), None)
    if not cand:
        raise HTTPException(status_code=404, detail="candidate not found")
    if cand.get("attachments") and not cand.get("files"):
        collector.start_fetch_files([cid])
    return pv.preview_candidate(cand, collector.candidate_status(cid) == "downloading")


@app.get("/api/collect/file/{cid}")
def collect_file(cid: str, n: int | None = None):
    cand = next((c for c in collector.inbox()["candidates"] if c["id"] == cid), None)
    files = (cand or {}).get("files") or []
    name = files[n]["file"] if (cand and n is not None and 0 <= n < len(files)) else (cand or {}).get("file")
    if not name or not (collector.PENDING / name).exists():
        raise HTTPException(status_code=404, detail="file not found")
    return FileResponse(collector.PENDING / name, content_disposition_type="inline")


@app.get("/api/file")
def stored_file(path: str):
    """Serve a stored official document inline (corpus or approved archive), never community files."""
    rel = path.lstrip("/")
    if ".." in rel or not rel.startswith(("data/corpus/official/", "data/archive/official/")):
        raise HTTPException(status_code=403, detail="not served")
    f = ROOT / rel
    if not f.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(f, content_disposition_type="inline")


@app.get("/api/health")
def health():
    from .config import ROOT, get_settings

    s = get_settings()
    docs = len(list(s.official_dir.glob("*"))) if s.official_dir.exists() else 0
    snaps = len(list(s.community_dir.rglob("*.md"))) if s.community_dir.exists() else 0
    archive = len(list((collector.ARCHIVE).glob("*/*.md"))) + len(list(collector.ARCHIVE.glob("*/*.meta.yaml")))
    return {"ok": docs > 0, "documents": docs, "community_snapshots": snaps, "archive": archive,
            "qwen": "configured" if s.qwen_api_key else "missing"}
