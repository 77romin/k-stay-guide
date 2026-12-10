"""FastAPI app: demo page + /api/ask + /api/health (contracts/http-api.md)."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from . import pipeline
from .retriever import RetrievalUnavailable

app = FastAPI(title="K-Stay Guide")
WEB = Path(__file__).parent / "web"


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
def index():
    return FileResponse(WEB / "index.html")


@app.post("/api/ask")
def ask(req: AskRequest):
    try:
        return pipeline.ask(req.question, req.visa_type, req.with_community, req.mode)
    except RetrievalUnavailable:
        return JSONResponse(status_code=503, content={"error": "retrieval_unavailable"})


@app.get("/api/health")
def health():
    from .config import get_settings

    s = get_settings()
    docs = len(list(s.official_dir.glob("*"))) if s.official_dir.exists() else 0
    snaps = len(list(s.community_dir.rglob("*.md"))) if s.community_dir.exists() else 0
    return {"ok": docs > 0, "documents": docs, "community_snapshots": snaps,
            "qwen": "configured" if s.qwen_api_key else "missing"}
