---
description: "Task list for K-Stay Guide (001-visa-stay-assistant)"
---

# Tasks: K-Stay Guide — 외국인 근로자·유학생 비자 체류 도우미

**Input**: Design documents from `specs/001-visa-stay-assistant/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/http-api.md, quickstart.md

**Tests**: Lightweight pytest unit + smoke tests are included because constitution
"Development Workflow & Quality Gates" requires `pytest` smoke tests before merge. No TDD.

**Organization**: grouped by user story (spec priorities: US1 P1, US2 P2, US4 P3, US3 P4).

**Plan deviation (2026-12-10 14:05)**: Reddit RSS/API is closed (research R10 risk realized).
Community = (a) user-approved snapshots in `data/community/{reddit,x,threads}/*.md` (git-ignored,
collected by a separate session) indexed by AutoRAG as a second local search path, and
(b) Discord via `discrawl` if installable. Community results are classified by path prefix
`data/community/` or source id `/discord/`. The `rss` datasource is dropped.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependencies)
- **[Story]**: US1, US2, US3, US4 (from spec.md)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: project initialization

- [X] T001 Create `pyproject.toml` (Python >=3.12, src layout package `kstay`, deps: fastapi, uvicorn, openai, pydantic, python-dotenv, pyyaml; dev: pytest, ruff) and run `uv sync` at repo root
- [X] T002 [P] Create package skeleton `src/kstay/__init__.py`, `tests/unit/__init__.py`, `tests/smoke/__init__.py`, `experiments/LOG.md` (header only)
- [X] T003 [P] Create `data/sources.yaml` with entries per data-model.md `SourceDocument.file/title/publisher/url/reference_date/visa_types` for the PDFs placed in `data/raw/` (leave `reference_date` as download date)
- [X] T004 [P] Update `.gitignore` to also ignore `.autorag/` and `results/`; confirm `data/raw/` and `data/community/` stay ignored

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: config, Qwen client, AutoRAG config + index. No user story work before this.

- [X] T005 Implement env config in `src/kstay/config.py` (QWEN_API_KEY, QWEN_BASE_URL, QWEN_CHAT_MODEL=qwen3.7-plus, QWEN_FAST_MODEL=qwen3.8-flash, QWEN_JUDGE_MODEL=qwen3.8-max, AUTORAG_CONFIG default `.autorag/kstay.config.json`, AUTORAG_BIN default `autorag`); never log the key
- [X] T006 [P] Implement Qwen wrapper in `src/kstay/qwen.py`: `chat(model, messages, json_mode=False, timeout)` via `openai.OpenAI(base_url, api_key)`, returns text or parsed JSON, retries once on JSON parse failure
- [X] T007 Implement `scripts/make_autorag_config.py`: write `.autorag/kstay.config.json` with `searchPaths` = `data/raw,data/community`, `workspacePath` = repo root, `languages` = `ko,en`, `model` = {provider `qwen`, id QWEN_FAST_MODEL, api `openai-completions`, baseUrl QWEN_BASE_URL, apiKeyEnv `QWEN_API_KEY`}, `jev` = {backend `sllm`, sllm.model same as `model`}, `queryDecomposition` false, minSync embedder default (native Qwen3-Embedding-0.6B); optional `datasources.discord` block only when `data/community.yaml` has a Discord entry with `rules_checked: true` (data-model.md `CommunitySource.guild_id`, `CommunitySource.channel_ids`, `CommunitySource.rules_checked`)
- [X] T008 Verify AutoRAG with the generated config: `AUTORAG_CONFIG=.autorag/kstay.config.json autorag health --json` then `autorag refresh --json`; if Jev sllm with Qwen fails, record the error in `experiments/LOG.md` and switch `jev` to the Dazzi fallback per research R3 (user signs in)
- [X] T009 Implement AutoRAG CLI adapter in `src/kstay/retriever.py`: `search(query, top_k=5, scope=None) -> SearchResult` running `autorag search <q> --json --top-k 5 --fast-thinking minimal --final-thinking low` with `AUTORAG_CONFIG`, parsing JSON lines (progress lines → trace, last envelope → `answer`, `sessionId`, `results`), mapping each result to data-model.md `Passage.number/title/excerpt/page_start/page_end/section/source_file`; raise `RetrievalUnavailable` on exit codes 1/2/3 without echoing paths or keys
- [X] T010 [P] Unit test parsing of a captured AutoRAG JSON sample in `tests/unit/test_retriever_parse.py` (save one real envelope from T008 as `tests/fixtures/autorag_search.jsonl`, with paths replaced)

**Checkpoint**: `autorag search` returns page-cited passages from `data/raw` via the Python adapter.

---

## Phase 3: User Story 1 — 모국어로 질문하고 근거 있는 답 받기 (Priority: P1) 🎯 MVP

**Goal**: question in ko/en/vi/zh → same-language answer with ≥1 cited Korean official passage + page.

**Independent Test**: quickstart scenarios 1–3 via `POST /api/ask` and the page.

- [X] T011 [P] [US1] Implement `src/kstay/lang.py`: one `qwen3.8-flash` JSON call returning `{lang, ko, en}` for a question (keep visa codes like D-2/E-9 verbatim); populates data-model.md `Query.detected_lang`, `Query.search_query_ko`, `Query.search_query_en`
- [X] T012 [P] [US1] Implement `src/kstay/answer.py` `grounded_answer(question, lang, passages)`: `qwen3.7-plus` JSON `{found, answer, citations}` using only given excerpts, answer in `lang`, `[n]` refers to passage numbers; post-validate that every `[n]` exists and `citations` non-empty when found (data-model.md `Answer.status`, `Answer.citations`, `Answer.lang`)
- [X] T013 [US1] Implement `src/kstay/pipeline.py` `ask(question, visa_type)`: validate data-model.md `Query.question` (trim, 1–1000 chars) → lang → `retriever.search(ko query)` over official docs → keep only passages whose source is under `data/raw/` → answer → attach `reference_date` from `data/sources.yaml` (data-model.md `Answer.reference_dates`) → build response per contracts/http-api.md including `trace` (session id, queries, models, timings_ms)
- [X] T014 [US1] Implement `src/kstay/server.py` FastAPI app: `GET /` serves `src/kstay/web/index.html`, `POST /api/ask` (pydantic request/response per contracts/http-api.md, 422 on invalid body, 503 `retrieval_unavailable`), `GET /api/health`
- [X] T015 [US1] Build `src/kstay/web/index.html` (vanilla JS): question box, visa selector, answer card with numbered citation cards (excerpt, document, page, reference date), collapsible "AutoRAG Agent trace" panel showing session id, ko/en queries, models, timings
- [X] T016 [P] [US1] Smoke test `tests/smoke/test_api_ask.py`: monkeypatch `retriever.search` and `qwen.chat`, assert `answered` response has same `lang`, ≥1 citation, valid `[n]`
- [X] T017 [US1] Run quickstart scenarios 1–3 manually against the real stack; commit and push (`feat: US1 multilingual grounded answers`)

**Checkpoint**: MVP demoable.

---

## Phase 4: User Story 2 — 근거가 없으면 모른다고 말하기 (Priority: P2)

**Goal**: not-found/refusal behavior, disclaimer + reference date on every answer, PII not echoed.

**Independent Test**: quickstart scenarios 4, 5, 7.

- [X] T018 [P] [US2] Implement `src/kstay/guard.py`: `mask_pii(text)` (phone KR/VN/CN/intl, email, alien registration/resident numbers, passport-like ids, account-like digit runs) returning masked text + flag (data-model.md `Query.masked`); `is_illegal_request(question)` keyword rules + `qwen3.8-flash` JSON classifier for evasion/forgery/broker requests
- [X] T019 [P] [US2] Add localized fixed texts in `src/kstay/messages.py` for ko/en/vi/zh: disclaimer, not-found, refusal, contact "1345 / www.hikorea.go.kr" (data-model.md `Answer.disclaimer`, `Answer.contact`); other languages fall back to English with a note
- [X] T020 [US2] Wire guard + messages into `src/kstay/pipeline.py`: mask before any Qwen/AutoRAG call; `refused` path skips retrieval; `found=false` or no valid citation → `not_found`; always attach disclaimer and reference dates
- [X] T021 [P] [US2] Unit tests `tests/unit/test_guard.py` for masking patterns and refusal keywords
- [X] T022 [US2] Render `not_found` / `refused` states and disclaimer in `src/kstay/web/index.html`; run quickstart 4, 5, 7; commit and push

---

## Phase 5: Evaluation harness (constitution I — required before tuning)

**Goal**: E0/E1 numbers for README and video.

- [X] T023 Create `data/eval/qa.jsonl` with ≥20 in-scope items across ko/en/vi/zh and ≥5 out-of-scope items and ≥5 `community_expected` items, per data-model.md `EvalItem.id/lang/visa_type/question/in_scope/community_expected/expected_answer/gold`
- [X] T024 Implement `scripts/eval.py --run <E0|E1|E2> [--smoke]`: E0 searches with the original-language question, E1 with the Korean translation, E2 regenerates config with remote `text-embedding-v4` embedder; computes recall@5 and MRR (gold match rule in data-model.md `EvalItem.gold`), answer correctness via `qwen3.8-max` judge, refusal rate, community relevance, median latency; writes `results/<run_id>/{config.json,items.jsonl,metrics.json}` per data-model.md RunResult; runs items with 4 workers
- [X] T025 Run E0 (smoke then full) and E1; append results table to `experiments/LOG.md`; commit and push

---

## Phase 6: User Story 4 — 커뮤니티 경험담을 비공식 참고로 함께 보기 (Priority: P3)

**Goal**: separate "커뮤니티 경험담 (비공식)" list from community snapshots (+ Discord), masked and pseudonymized.

**Independent Test**: quickstart scenarios 8–10.

**Depends on**: snapshot files in `data/community/` from the collection session (format: front matter `platform,url,channel,date,topic,lang,approved_by_user` + body + `## Replies`).

- [X] T026 [P] [US4] Implement `src/kstay/community.py`: `classify(result)` → official vs community (path under `data/community/` or source id `/discord/`); parse snapshot front matter for platform/channel/date/url (data-model.md `CommunitySnippet.platform/channel/date/link`); `pseudonymize(text)` replacing `u/…`, `@…`, and front-matter authors with "참여자 A/B…" (data-model.md `CommunitySnippet.author`); then `guard.mask_pii`
- [X] T027 [US4] In `src/kstay/community.py` add `summarize(snippets, question, lang)`: one `qwen3.8-flash` JSON call per snippet on masked excerpt (≤1,500 chars) returning `{relevant, reveals_status_violation, promotes_illegal, conflicts_official, summary}`; drop risky/irrelevant ones (data-model.md `CommunitySnippet.summary`, `CommunitySnippet.conflicts_official`)
- [X] T028 [US4] Extend `src/kstay/pipeline.py`: run official (ko query) and community (en query, plus original question if not ko/en) searches in parallel threads; community failure → `community_status: "unavailable"` without affecting the official answer (data-model.md `Answer.community`, `Answer.community_status`); add `sources_searched` to trace
- [X] T029 [US4] Render community cards in `src/kstay/web/index.html` (platform badge, channel, date, pseudonym, summary, "비공식" badge, "공식 규정 우선" note, link for Reddit/X/Threads)
- [X] T030 [P] [US4] Implement `scripts/privacy_check.py`: scan `results/<run_id>/items.jsonl` community outputs for PII regexes and original handles from snapshot files; print leak count (SC-007 target 0)
- [X] T031 [P] [US4] Unit tests `tests/unit/test_community.py` for pseudonymization, masking, classification
- [ ] T032 [US4] Optional, only if `discrawl` installed and `data/community.yaml` has an allow-listed public server: enable Discord datasource via T007, `autorag refresh --method datasources`, verify `/discord/` results appear; else skip and note in README
- [X] T033 [US4] Run quickstart 8–10 and `scripts/privacy_check.py` on an eval run; commit and push

---

## Phase 7: User Story 3 — 내 체류자격에 맞춘 답변 (Priority: P4)

**Goal**: visa selection prioritizes that visa's rules.

**Independent Test**: quickstart scenario 6.

- [X] T034 [US3] In `src/kstay/pipeline.py` prepend the selected visa code to the Korean query and rerank passages whose source has matching data-model.md `SourceDocument.visa_types` first (`Query.visa_type`); when none selected and the answer depends on visa, instruct `answer.py` to split by visa
- [X] T035 [US3] Run quickstart 6; commit and push

---

## Phase 8: Polish & Submission (freeze 16:30)

- [X] T036 [P] Write `README.md`: problem, target users, demo GIF/screens, how to run (quickstart), models + one-line purpose each, **where AutoRAG Agent is used** (`src/kstay/retriever.py`, config generator, community federation), eval table E0→E1(→E2), privacy design, Reddit API/RSS closure note and user-approved snapshot policy (snapshots not redistributed), disclaimer
- [ ] T037 [P] Run `uv run ruff format . && uv run ruff check . && uv run pytest -q`; fix failures
- [ ] T038 Secret scan before final push: `git grep -nE "sk-ws-[A-Za-z0-9]{6,}|maas\.aliyuncs" -- . ':!*.example'` must be empty; confirm `data/raw`, `data/community`, `.autorag`, `results` untracked
- [X] T039 Demo video script (≤3 min) in `specs/001-visa-stay-assistant/demo-script.md`: problem → vi question → citations → trace panel (AutoRAG Agent + Qwen calls) → community cards → out-of-scope refusal → eval numbers
- [ ] T040 Final commit/push before 17:20; submit form by 17:40 (manual, user)

---

## Dependencies & Execution Order

- Setup (T001–T004) → Foundational (T005–T010) → US1 (T011–T017) = MVP.
- US2 (T018–T022) depends on US1 pipeline; eval (T023–T025) depends on US1; US4 (T026–T033) depends on US1 + snapshot files; US3 (T034–T035) depends on US1.
- Polish after the stories that made the 16:30 freeze.

## Parallel Opportunities

- T002, T003, T004 together; T006 alongside T007.
- US1: T011 and T012 in parallel, then T013→T014→T015; T016 anytime after T013.
- US2: T018, T019, T021 in parallel.
- Eval set authoring (T023) can be written by a teammate while US2 is coded.
- US4: T026, T030, T031 in parallel; snapshot collection runs in a separate session meanwhile.

## Implementation Strategy

1. MVP = Phases 1–3 (target 15:00). Commit + push.
2. Add US2 and eval (target 15:40) → first accuracy numbers.
3. Add US4 community (target 16:15), Discord only if ready.
4. US3 only if time remains; freeze 16:30; video and submission.

## Phase 8: User Story 5 - 반자동 수집함 (Priority: P5)

**Goal**: 공식 공지 자동 후보 + 커뮤니티 바로가기·붙여넣기 + 파일 업로드 → 사용자 승인 → 아카이브 → 재색인.
**Independent Test**: "지금 찾기" → 후보 승인 → 아카이브 목록 → 재색인 후 질문에서 인용.

- [X] T041 [P] [US5] Official board and shortcut config in data/collect_sources.yaml
- [X] T042 [US5] Candidate scan (robots, Qwen triage + summary), paste/upload preview, approve/reject, archive writer, background re-index in src/kstay/collector.py
- [X] T043 [US5] Collect endpoints + daily scan loop in src/kstay/server.py
- [X] T044 [US5] Collect page (candidate table with approve/reject, paste, upload, archive list) in src/kstay/web/collect.html
- [X] T045 [US5] Archive wiring: data/archive in searchPaths (scripts/make_autorag_config.py); archive official → citations, archive community → experience cards (src/kstay/pipeline.py, src/kstay/community.py)
- [X] T046 [P] [US5] Unit tests for board parsing, approve/reject, PII masking on save in tests/unit/test_collector.py
- [X] T047 [US5] README section "데이터 수집 (반자동)" and demo-script update
