# Implementation Plan: K-Stay Guide — 외국인 근로자·유학생 비자 체류 도우미

**Branch**: `001-visa-stay-assistant` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-visa-stay-assistant/spec.md`

## Summary

Multilingual (ko/en/vi/zh) Q&A for E-9 workers and D-2 students that answers only from
official Korean stay manuals and cites the passage + page. A Python FastAPI service guards the
input (PII mask, illegal-request refusal), translates the question to Korean with
`qwen3.8-flash`, retrieves evidence through the **AutoRAG Agent CLI** (`autorag search --json`,
Qwen as chat + Jev model, project-local config over `data/raw/`), then writes a grounded
answer in the user's language with `qwen3.7-plus` under a strict JSON contract, falling back
to "not found + 1345/HiKorea". In parallel, the same AutoRAG Agent federates **community
sources in place** — Reddit (builtin `rss` datasource) and an allow-listed public Discord
server (`discrawl`) — with an English query; community snippets are masked, pseudonymized,
risk-filtered and summarized before being shown as a separate "unofficial" list. An eval
harness compares AutoRAG configurations (E0–E3) to show measured retrieval-accuracy gains,
plus community relevance and zero privacy leaks. See [research.md](research.md) (R10–R12).

## Technical Context

**Language/Version**: Python 3.12 (uv-managed) for the service and eval; AutoRAG Agent CLI
2.17.x (Bun/Node, already installed) as an external process

**Primary Dependencies**: FastAPI, uvicorn, `openai` SDK (Qwen OpenAI-compatible endpoint),
pydantic, python-dotenv, PyYAML; `autorag` CLI with builtin `rss` and `discord` datasources;
`discrawl` CLI (to install; Discord only)

**Storage**: Files only — `data/raw/` PDFs (ignored), `data/sources.yaml`, `data/community.yaml`,
community archives stay in their owners' stores (rss chunk store, discrawl SQLite),
`data/eval/qa.jsonl`, AutoRAG index under `.autorag/` (ignored), `results/` (ignored)

**Testing**: pytest (unit: guard, language detection, answer-contract parsing, AutoRAG JSON
parsing, community masking/pseudonymization/source classification; smoke: `/api/ask` with AutoRAG and Qwen mocked)

**Target Platform**: macOS laptop (demo recorded locally); browser UI

**Project Type**: Web service (single backend + one static page)

**Performance Goals**: median answer ≤ 15 s (SC-005); eval smoke run ≤ 5 min

**Constraints**: US$100 Qwen budget (flash for loops, plus for answers, max only for judge);
key only via env; build window 13:00–17:40, feature freeze ~16:30; ≥ 8 GB RAM for AutoRAG

**Scale/Scope**: single demo user; 3–5 source PDFs; ~5–10 Reddit feeds; 1 Discord server
(1–3 channels); 30+ eval items (incl. ≥5 community)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|---|---|---|
| I. Evaluation-First | Eval set (`data/eval/qa.jsonl`, ≥20 in-scope + ≥5 out-of-scope) and `scripts/eval.py` with recall@5, MRR, answer correctness, smoke subset; baseline E0 before tuning | PASS (planned first after skeleton) |
| II. Reproducible & Configurable | Models/base URL/embedder from env; generated AutoRAG config; per-run `results/<run_id>/config.json` | PASS |
| III. Simplicity & Speed | One FastAPI app + one page, no DB; baseline E0 before translation/rerank | PASS (one justified exception below) |
| IV. Secret & Data Hygiene | Key in `.env` only; AutoRAG config uses `apiKeyEnv` name; PDFs, indexes and community archives ignored; question PII and community text masked + pseudonymized **before** any Qwen call; Discord limited by guild/channel allowlist; trace panel never prints key/paths | PASS (community data is public, used only after masking — "permitted" per constitution IV) |
| V. Demo-Video-Ready | Trace panel shows AutoRAG Agent session + sources searched (documents/rss/discord) + Qwen model calls; citations visible; video shows only masked community summaries | PASS |
| VI. Rule Compliance | All service code written after 13:00 in a repo created today; single track (2) | PASS |

Post-design re-check (after Phase 1, community revision): PASS — community sources are AutoRAG
builtin datasources configured in the generated config (no new service, no DB); the only new
external binary is `discrawl`, and the feature degrades to Reddit-only if it is unavailable.

## Project Structure

### Documentation (this feature)

```text
specs/001-visa-stay-assistant/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/http-api.md
└── tasks.md            # /speckit-tasks
```

### Source Code (repository root)

```text
pyproject.toml
src/kstay/
├── config.py           # env loading (QWEN_*, model names, AUTORAG_CONFIG)
├── qwen.py             # OpenAI-compatible client wrapper (chat, JSON mode)
├── guard.py            # PII masking, illegal-request check
├── lang.py             # language detection + translate-to-Korean
├── retriever.py        # AutoRAG Agent CLI subprocess (official + community, parallel) → results + trace
├── community.py        # mask, pseudonymize, risk-filter + summarize community snippets
├── answer.py           # grounded answer JSON contract, not-found/refusal, disclaimer
├── pipeline.py         # ask(question, visa_type) orchestration + timings
├── server.py           # FastAPI: GET /, POST /api/ask, GET /api/health
└── web/index.html      # demo page
scripts/
├── make_autorag_config.py   # .env + sources/community yaml → .autorag/kstay.config.json (documents, rss, discord)
├── privacy_check.py         # scan eval outputs for PII / handle leaks (SC-007)
└── eval.py                  # E0–E3 runs → results/<run_id>/
data/
├── sources.yaml
├── community.yaml           # Reddit feeds, Discord guild/channel allowlist
├── eval/qa.jsonl
└── raw/                     # PDFs (git-ignored)
experiments/LOG.md
tests/
├── unit/                    # guard, lang, answer, retriever parsing
└── smoke/                   # /api/ask with mocks
README.md                    # problem, models + purpose, how to run, where AutoRAG Agent is used
```

**Structure Decision**: single Python project with `src/` layout; the AutoRAG Agent stays an
external CLI configured by a generated file, so no TypeScript code lives in this repo.

## Delivery order (time-boxed)

1. 13:50–14:20 Skeleton: pyproject, config, AutoRAG config generator (documents + rss),
   `autorag health` + `refresh` on real PDFs and Reddit feeds. **In parallel (teammate):**
   install `discrawl`, join the Discord server, check channel rules, fill `community.yaml`.
2. 14:20–15:00 Baseline e2e (P1): retriever → answer → `/api/ask` → page. Commit.
3. 15:00–15:30 P2 not-found/refusal/disclaimer. Eval set + `eval.py`; run E0, E1.
4. 15:30–16:10 P3 community: parallel community search, masking/pseudonym/filter/summary,
   community cards; add Discord if `discrawl` works, else Reddit only. Privacy check.
5. 16:10–16:25 P4 visa priority if time; E2. README, freeze at 16:30.
6. 16:30–17:20 record and upload video. 17:40 submit.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Extra external binary `discrawl` | Builtin AutoRAG Discord datasource requires it; Discord adds non-English community coverage | Reddit-only loses non-English communities; it is optional and the plan falls back to Reddit-only |
| Two runtimes (Python service + Node/Bun AutoRAG CLI) | AutoRAG Agent (2.x) is TypeScript-only and its runtime call is required for the +10 bonus and the project pitch | Pure-Python retrieval loses the bonus; rewriting the service in TypeScript costs more time than a JSON subprocess boundary |
