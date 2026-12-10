"""Language detection + query translation (one fast-model JSON call)."""

from .config import get_settings
from .qwen import chat

SYSTEM = (
    "You prepare search queries for a Korean immigration-rules search engine. "
    "Given a user question, return JSON {\"lang\": ISO-639-1 code of the question language "
    "(ko, en, vi, zh, ...), \"ko\": a concise Korean search query, \"en\": a concise English "
    "search query}. Keep visa codes (D-2, D-4, D-10, E-7, E-9, F-2 ...) and numbers verbatim. "
    "Use Korean administrative terms (시간제취업, 근무처 변경, 체류기간 연장허가, 외국인등록)."
)


def prepare(question: str) -> dict:
    out = chat(
        get_settings().fast_model,
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
        json_mode=True,
    )
    lang = str(out.get("lang") or "en").lower()[:5]
    if lang.startswith("zh"):
        lang = "zh"
    return {"lang": lang, "ko": out.get("ko") or question, "en": out.get("en") or question}
