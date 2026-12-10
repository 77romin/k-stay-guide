"""Grounded answer generation under a strict JSON contract (FR-003, FR-004)."""

import re

from .config import get_settings
from .qwen import chat
from .retriever import Passage

LANG_NAMES = {"ko": "Korean", "en": "English", "vi": "Vietnamese", "zh": "Simplified Chinese"}

SYSTEM = """You answer questions about Korean immigration/stay rules for foreign workers (E-9)
and students (D-2) using ONLY the numbered Korean excerpts provided.
Rules:
- Write the answer ONLY in {lang_name}; never mix in other languages. Quote rule facts (hours, counts, deadlines, fees) exactly.
- Cite every factual sentence with [n] using the excerpt numbers. Never cite numbers not given.
- If the excerpts do not contain the answer, set found=false and answer="".
- No speculation, no advice beyond the excerpts. Keep it under 120 words, short bullet points ok.
- key_fact: the single most important figure or conclusion, at most 6 words, in {lang_name} (e.g. "25 hours/week").
Return JSON: {{"found": true|false, "key_fact": "...", "answer": "...", "citations": [n, ...]}}"""


def _format(passages: list[Passage]) -> str:
    parts = []
    for p in passages:
        page = f" p.{p.page_start}" if p.page_start else ""
        parts.append(f"[{p.number}] ({p.title}{page})\n{p.excerpt[:1200]}")
    return "\n\n".join(parts)


def grounded_answer(question: str, lang: str, passages: list[Passage], visa_type: str | None = None):
    if not passages:
        return {"found": False, "answer": "", "citations": [], "key_fact": ""}
    hint = f"\nThe user's visa type is {visa_type}; prefer rules for it." if visa_type else ""
    out = chat(
        get_settings().chat_model,
        [
            {"role": "system", "content": SYSTEM.format(lang_name=LANG_NAMES.get(lang, lang)) + hint},
            {"role": "user", "content": f"Excerpts:\n{_format(passages)}\n\nQuestion: {question}"},
        ],
        json_mode=True,
    )
    valid = {p.number for p in passages}
    raw = out.get("answer") or ""
    answer = "\n".join(str(x) for x in raw) if isinstance(raw, list) else str(raw)
    used = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    cited = sorted(({int(c) for c in out.get("citations") or [] if str(c).isdigit()} | used) & valid)
    answer = re.sub(r"\[(\d+)\]", lambda m: m.group(0) if int(m.group(1)) in valid else "", answer)
    found = bool(out.get("found")) and bool(answer.strip()) and bool(cited)
    return {"found": found, "answer": answer if found else "", "citations": cited if found else [],
            "key_fact": str(out.get("key_fact") or "")[:60] if found else ""}
