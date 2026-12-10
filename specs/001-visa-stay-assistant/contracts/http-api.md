# Contract: K-Stay Guide HTTP API

Base: `http://localhost:8000` (FastAPI). JSON, UTF-8.

## `GET /`
Single demo page: language-agnostic question box, visa selector (E-9 / D-2 / 선택 안 함),
answer card with numbered citations (Korean excerpt + document + page), disclaimer and
reference date, and a collapsible **"AutoRAG Agent trace"** panel (session id, progress lines,
models called) so the video shows the AutoRAG Agent and Qwen API being called. Below the official answer, a
separate **"커뮤니티 경험담 (비공식)"** card list: platform icon (Reddit/Discord), subreddit or
channel, date, pseudonymous author, summary, and a "공식 규정 우선" note when flagged.

## `POST /api/ask`

Request:
```json
{ "question": "Visa D-2 được làm thêm bao nhiêu giờ mỗi tuần?", "visa_type": "D-2" }
```
- `question`: required, 1–1000 chars after trim. `visa_type`: `"E-9" | "D-2" | null`.

Response `200`:
```json
{
  "status": "answered",
  "lang": "vi",
  "answer": "… [1]",
  "citations": [
    { "number": 1, "title": "외국인체류 안내매뉴얼", "excerpt": "…", "page_start": 41,
      "page_end": 41, "section": "D-2 시간제취업", "reference_date": "2026-xx-xx" }
  ],
  "disclaimer": "Đây không phải là tư vấn pháp lý …",
  "contact": "1345 / www.hikorea.go.kr",
  "community_status": "ok",
  "community": [
    { "platform": "reddit", "channel": "r/<subreddit>", "date": "2026-11-02",
      "author": "참여자 A", "summary": "… (in user's language)", "conflicts_official": false,
      "link": "https://www.reddit.com/r/<subreddit>/comments/…" }
  ],
  "trace": {
    "autorag_session_id": "…",
    "search_query_ko": "D-2 비자 시간제 취업 주당 허용 시간",
    "search_query_en": "D-2 visa part-time work hours per week",
    "sources_searched": ["documents", "rss", "discord"],
    "models": { "agent": "qwen3.8-flash", "answer": "qwen3.7-plus" },
    "timings_ms": { "translate": 0, "retrieve": 0, "answer": 0, "total": 0 }
  }
}
```
- `status: "not_found"` → `citations: []`, `answer` = localized not-found text, `contact` set.
- `status: "refused"` → illegal-request refusal, `citations: []`, `contact` set.
- Invariants: `lang` equals detected question language; `answered` ⇒ `citations.length ≥ 1`
  and every `[n]` in `answer` refers to a returned citation; `disclaimer` always non-empty;
  no PII from the question is echoed; `community` items never contain raw handles, phone
  numbers, emails, or ID numbers, and are never referenced by `[n]` citations.

Errors: `422` invalid body; `503` with `{ "error": "retrieval_unavailable" }` when the
AutoRAG CLI exits 1/2/3 for the **official** search (message never contains keys or
filesystem paths). A failing community source does not error: `community_status: "unavailable"`.

## `GET /api/health`
`{ "ok": true, "autorag": "ok|error", "qwen": "ok|error", "documents": 3,
   "community": { "reddit": "ok|error|disabled", "discord": "ok|error|disabled" } }`

## CLI contract (internal): AutoRAG Agent
`autorag search "<ko query>" --json --top-k 5 --fast-thinking minimal --final-thinking low
--config .autorag/kstay.config.json` → JSON lines; the service reads the **last envelope**
(`answer`, `sessionId`, `results[]`) and passes `progress` lines into `trace`. Two calls run
in parallel: official (Korean query, documents scope) and community (English query,
`rss`/`discord` scope); results are classified by source id prefix.
