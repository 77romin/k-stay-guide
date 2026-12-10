"""ask(): guard → translate → AutoRAG (official + community, parallel) → grounded answer."""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from functools import lru_cache

import yaml

from . import community, guard, messages, retriever
from . import lang as lang_mod
from .answer import grounded_answer
from .qwen import chat
from .config import ROOT, get_settings


@lru_cache(maxsize=1)
def _sources() -> dict[str, dict]:
    data = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))
    return {s["file"]: s for s in data["sources"]}


ARCHIVE_OFFICIAL = "data/archive/official/"


def _archive_meta(source: str) -> dict:
    """Front matter (or sidecar .meta.yaml) of an approved archive item."""
    path = ROOT / source
    side = path.with_name(path.name + ".meta.yaml")
    try:
        if side.exists():
            meta = yaml.safe_load(side.read_text(encoding="utf-8")) or {}
        else:
            meta = community.parse_front_matter(path.read_text(encoding="utf-8"))
    except OSError:
        return {}
    ref = meta.get("effective_date") or meta.get("date") or meta.get("collected_at")
    by = "AI 자동 수집·사용자 승인" if meta.get("collected_by") == "ai" else "사용자 수집"
    return {"title": f"{meta.get('title', '')} ({meta.get('publisher') or by})", "url": meta.get("url"),
            "reference_date": str(ref or ""), "visa_types": meta.get("visa_types") or []}


def _source_meta(source: str) -> dict:
    if source.startswith(ARCHIVE_OFFICIAL):
        return _archive_meta(source)
    return _sources().get(source.rsplit("/", 1)[-1], {})


def _is_official(source: str) -> bool:
    return source.startswith(("data/corpus/official/", ARCHIVE_OFFICIAL))


def _visa_rank(passages, visa_type):
    if not visa_type:
        return passages
    def key(p):
        types = _source_meta(p.source).get("visa_types", [])
        return 0 if visa_type in types or visa_type in p.excerpt else 1
    return sorted(passages, key=key)


def _brief(p) -> dict:
    meta = _source_meta(p.source)
    return {"title": meta.get("title", p.title), "page": p.page_start, "section": p.section,
            "excerpt": " ".join(p.excerpt.split())[:160], "key": f"{p.source}:{p.page_start}"}


def _comparison(baseline, ours: list, cited: list, raw_q: str, ko_q: str) -> dict | None:
    """Baseline RAG (question as typed) vs K-Stay (Qwen Korean query) on the same AutoRAG index."""
    if baseline is None:
        return None
    base_off = [p for p in baseline.passages if _is_official(p.source)][:3]
    cited_keys = {f"{p.source}:{p.page_start}" for p in cited}
    base_rows = [{**_brief(p), "is_evidence": f"{p.source}:{p.page_start}" in cited_keys} for p in base_off]
    our_rows = [{**_brief(p), "is_evidence": p in cited} for p in ours[:3]]
    return {"baseline_query": raw_q, "kstay_query": ko_q, "baseline": base_rows, "kstay": our_rows,
            "baseline_hit": any(r["is_evidence"] for r in base_rows),
            "baseline_official": len([p for p in baseline.passages if _is_official(p.source)]),
            "baseline_community": len([p for p in baseline.passages if not _is_official(p.source)])}


_READABLE = re.compile(r"[가-힣A-Za-z\u00C0-\u024F\u1E00-\u1EFF\u4e00-\u9fff0-9]")
_OTHER = re.compile(r"[\s!-/:-@\[-`{-~·•|#*>\-]")


def _readable(text: str) -> float:
    """Share of characters in scripts our answer languages use (ko/en/vi/zh). Multilingual leaflets
    otherwise flood the top-k with Khmer/Burmese/Sinhala pages of the same document."""
    body = re.sub(r"files/\S+", "", text or "")
    total = len(body) - len(_OTHER.findall(body))
    return 1.0 if total <= 0 else len(_READABLE.findall(body)) / total


def _retrieve(query: str, mode: str):
    if mode == "agent":
        return retriever.search(query, 5)
    result = retriever.lite_retrieve(query, 16)
    keep = [p for p in result.passages if _readable(p.excerpt) >= 0.6]
    result.passages = (keep or result.passages)[:8]
    return result


def ask(question: str, visa_type: str | None = None, with_community: bool = True,
        mode: str = "fast", defer_community: bool = False) -> dict:
    t0 = time.monotonic()
    timings: dict[str, int] = {}
    question = (question or "").strip()
    masked_q, was_masked = guard.mask_pii(question)
    s = get_settings()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_prep = pool.submit(lang_mod.prepare, masked_q)
        f_ill = pool.submit(guard.is_illegal_request, masked_q)
        prep, illegal = f_prep.result(), f_ill.result()
    lang = prep["lang"]
    timings["translate"] = int((time.monotonic() - t0) * 1000)
    trace = {
        "search_query_ko": prep["ko"],
        "search_query_en": prep["en"],
        "engine": "AutoRAG Agent · " + ("librarian agent loop (autorag search)" if mode == "agent"
                                         else "hybrid retrieval (autorag lite retrieve)"),
        "models": {"agent": s.fast_model if mode == "agent" else None, "translate": s.fast_model,
                   "answer": s.chat_model},
        "masked": was_masked,
    }
    base = {
        "lang": lang,
        "disclaimer": messages.text(lang, "disclaimer"),
        "contact": messages.CONTACT,
        "citations": [],
        "community": [],
        "community_status": "none",
    }

    if illegal:
        timings["total"] = int((time.monotonic() - t0) * 1000)
        return {**base, "status": "refused", "answer": messages.text(lang, "refused"),
                "trace": {**trace, "timings_ms": timings}}

    ko_query = f"{visa_type} {prep['ko']}" if visa_type and visa_type not in prep["ko"] else prep["ko"]
    t1 = time.monotonic()
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_off = pool.submit(_retrieve, ko_query, mode)
        # Baseline for the side-by-side view: the same AutoRAG index searched with the question as typed.
        f_base = pool.submit(retriever.lite_retrieve, masked_q, 8) if prep["lang"] != "ko" else None
        f_com = pool.submit(retriever.lite_retrieve, prep["en"], 16) if with_community else None
        official = f_off.result()  # RetrievalUnavailable propagates → 503
        com_result, com_error = None, False
        if f_com is not None:
            try:
                com_result = f_com.result()
            except retriever.RetrievalUnavailable:
                com_error = True
        try:
            baseline = f_base.result() if f_base is not None else None
        except retriever.RetrievalUnavailable:
            baseline = None
    timings["retrieve"] = int((time.monotonic() - t1) * 1000)

    off_list = [p for p in official.passages if _is_official(p.source)]
    if com_result is not None:  # English query also hits translated pages of multilingual official leaflets
        seen = {(p.source, p.line_start) for p in off_list}
        extra = [p for p in com_result.passages if _is_official(p.source) and _readable(p.excerpt) >= 0.6
                 and (p.source, p.line_start) not in seen]
        off_list = off_list[:5] + extra[:3] + off_list[5:]
    off_passages = _visa_rank(off_list, visa_type)
    for n, p in enumerate(off_passages, start=1):
        p.number = n
    trace.update(
        search_query_ko_full=ko_query,
        autorag_session_id=official.session_id,
        autorag_progress=official.progress[-8:],
        autorag_answer=official.agent_answer[:600],
        sources_searched=["documents", "community"] if with_community else ["documents"],
    )

    t2 = time.monotonic()
    ans = grounded_answer(masked_q, lang, off_passages, visa_type)
    timings["answer"] = int((time.monotonic() - t2) * 1000)

    cited = [p for p in off_passages if p.number in ans["citations"]]
    citations = []
    for p in cited:
        meta = _source_meta(p.source)
        d = asdict(p)
        d.update(title=meta.get("title", p.title), reference_date=str(meta.get("reference_date", "")),
                 url=meta.get("url"))
        citations.append(d)

    if com_error:
        base["community_status"] = "unavailable"
    elif com_result is not None and defer_community:
        base["community_status"] = "pending"  # summarized by refine() after the fast answer is shown
    elif com_result is not None:
        pool_passages = [p for p in com_result.passages + official.passages if community.is_community(p.source)]
        t3 = time.monotonic()
        snippets = community.summarize(pool_passages, masked_q, lang, ans["answer"]) if pool_passages else []
        timings["community"] = int((time.monotonic() - t3) * 1000)
        base["community"] = snippets
        base["community_status"] = "ok" if snippets else "none"

    base["comparison"] = _comparison(baseline, off_passages, cited, masked_q, ko_query)
    base["key_fact"] = ans.get("key_fact", "")
    timings["total"] = int((time.monotonic() - t0) * 1000)
    trace["timings_ms"] = timings
    if not ans["found"]:
        return {**base, "status": "not_found", "answer": messages.text(lang, "not_found"), "trace": trace}
    return {**base, "status": "answered", "answer": ans["answer"], "citations": citations,
            "reference_dates": sorted({c["reference_date"] for c in citations if c["reference_date"]}),
            "trace": trace}


RERANK = ("Rank Korean immigration-manual excerpts by how directly they answer the question (the rule, "
          "number, condition). Ignore tables of contents, form fields, addresses. Return JSON "
          "{\"order\": [ids best first]} with the 10 best ids.")


def rerank(query: str, passages: list) -> list:
    """Listwise Qwen rerank (eval: recall@5 0.50 → 0.60 with qwen3.7-plus, +2.4 s). Falls back to input order."""
    if len(passages) < 3:
        return passages
    listing = "\n".join(f"[{i}] {p.excerpt[:350]}" for i, p in enumerate(passages))
    try:
        out = chat(get_settings().chat_model, [{"role": "system", "content": RERANK},
                   {"role": "user", "content": f"Question: {query}\n\nExcerpts:\n{listing}"}], json_mode=True)
        ids = [int(x) for x in out.get("order", []) if str(x).isdigit() and int(x) < len(passages)]
    except Exception:
        return passages
    ids = list(dict.fromkeys(ids)) + [i for i in range(len(passages)) if i not in ids]
    return [passages[i] for i in ids]


def _key(p) -> tuple:
    return (p.source, p.line_start)


def refine(question: str, visa_type: str | None, draft: dict, on_event=None) -> dict:
    """Second pass after the fast answer: the AutoRAG Agent's full search (preliminary → final curated
    results), merged with hybrid hits, then a fresh grounded answer and the community summaries."""
    t0 = time.monotonic()
    masked_q, _ = guard.mask_pii((question or "").strip())
    lang = draft.get("lang", "ko")
    tr = draft.get("trace") or {}
    ko_query = tr.get("search_query_ko_full") or tr.get("search_query_ko") or masked_q
    en_query = tr.get("search_query_en") or masked_q
    timings: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_agent = pool.submit(retriever.search, ko_query, 6, None, 60, True, on_event)
        f_lite = pool.submit(retriever.lite_retrieve, ko_query, 16)
        f_com = pool.submit(retriever.lite_retrieve, en_query, 16)
        try:
            agent = f_agent.result()
            agent_error = None
        except retriever.RetrievalUnavailable as err:
            agent, agent_error = None, str(err)
        lite, com = f_lite.result(), f_com.result()
    timings["agent_search"] = int((time.monotonic() - t0) * 1000)

    merged, seen = [], set()
    pools = [agent.passages if agent else [], lite.passages, com.passages]
    for src in pools:
        for p in src:
            if _is_official(p.source) and _readable(p.excerpt) >= 0.6 and _key(p) not in seen:
                seen.add(_key(p))
                merged.append(p)
    agent_keys = {_key(p) for p in (agent.passages if agent else [])}
    t_r = time.monotonic()
    merged = rerank(masked_q + " / " + ko_query, merged[:16])
    timings["rerank"] = int((time.monotonic() - t_r) * 1000)
    passages = _visa_rank(merged[:10], visa_type)
    for n, p in enumerate(passages, start=1):
        p.number = n

    t1 = time.monotonic()
    com_passages = [p for p in com.passages + lite.passages if community.is_community(p.source)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_ans = pool.submit(grounded_answer, masked_q, lang, passages, visa_type)
        f_snip = pool.submit(community.summarize, com_passages, masked_q, lang, draft.get("answer", "")) \
            if com_passages else None
        ans = f_ans.result()
        snippets = f_snip.result() if f_snip else []
    timings["answer"] = int((time.monotonic() - t1) * 1000)

    cited = [p for p in passages if p.number in ans["citations"]]
    citations = []
    for p in cited:
        meta = _source_meta(p.source)
        d = asdict(p)
        d.update(title=meta.get("title", p.title), reference_date=str(meta.get("reference_date", "")),
                 url=meta.get("url"), via_agent=_key(p) in agent_keys)
        citations.append(d)
    timings["total"] = int((time.monotonic() - t0) * 1000)
    old_src = {(c.get("source"), c.get("line_start")) for c in draft.get("citations") or []}
    new_src = {(c["source"], c.get("line_start")) for c in citations}
    out = {**{k: v for k, v in draft.items() if k not in ("trace",)},
           "community": snippets, "community_status": "ok" if snippets else "none",
           "refine": {"agent_ok": agent is not None, "agent_error": agent_error,
                      "agent_results": len(agent.passages) if agent else 0,
                      "agent_progress": (agent.progress[-8:] if agent else []),
                      "agent_answer": (agent.agent_answer[:600] if agent else ""),
                      "new_evidence": len(new_src - old_src), "kept_evidence": len(new_src & old_src),
                      "timings_ms": timings},
           "trace": {**tr, "refined": True}}
    if ans["found"]:
        out.update(status="answered", answer=ans["answer"], citations=citations,
                   key_fact=ans.get("key_fact") or draft.get("key_fact", ""),
                   reference_dates=sorted({c["reference_date"] for c in citations if c["reference_date"]}))
        out["refine"]["changed"] = draft.get("status") != "answered" or new_src != old_src
    else:
        out["refine"]["changed"] = False  # keep the fast answer when the deep pass finds nothing better
    return out
