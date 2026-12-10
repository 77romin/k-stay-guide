# Research: K-Stay Guide (001-visa-stay-assistant)

**Date**: 2026-12-10 | **Inputs**: spec.md, constitution v1.1.1, AutoRAG repo README and
docs (`docs/reference/cli.md`, `docs/guide/models.md`, `docs/reference/typescript-api.md`),
local environment probe. Revised 2026-12-10 for community search (Reddit + Discord).

## R1. What is "AutoRAG Agent" and how does a service call it?

- **Decision**: Use the installed AutoRAG Agent CLI (`autorag` 2.17.2, Bun/Node) as the
  retrieval engine, invoked from the Python service as a subprocess:
  `autorag search "<query>" --json --top-k 5 --config <project config>`.
  The final JSON envelope gives `answer`, `sessionId`, and numbered `results[]`, each with
  `title`, `summary`, `evidence[].excerpt` and optional `pageStart`/`pageEnd`/`section`.
- **Rationale**: AutoRAG 2.0 ("AutoRAG Agent", personal librarian) is a TypeScript package
  (`@autorag/librarian`); the original Python AutoML lives in `legacy/` and **does not count**
  for the +10 bonus ("기존 AutoRAG 1.x만 사용은 불인정"). The CLI exposes stable JSON output
  and exit codes (0 ok, 1 runtime, 2 config, 3 decision model unavailable), which is the
  thinnest boundary from Python. It already does hybrid keyword + semantic search, optional
  rerank, and returns passage-level evidence with page numbers — exactly what FR-003 needs.
- **Alternatives considered**:
  - TypeScript API (`AutoRAGAgent.searchDocuments`) behind a Bun server: more code, second
    web server; kept as fallback if subprocess latency is too high.
  - AutoRAG Lite MCP server: model-free retrieval, but MCP client plumbing from Python costs
    time and it is a weaker demo of "the agent".
  - Legacy Python AutoRAG (AutoML): heavy dependencies, Python-version constraints, and no
    bonus; rejected for the 4h40m window.

## R2. Isolating the project's AutoRAG config from the user's personal config

- **Decision**: Generate a project-local config `.autorag/kstay.config.json` (git-ignored) from
  `.env` with `scripts/make_autorag_config.py`, and always pass it via `--config` /
  `AUTORAG_CONFIG`. Workspace = repo root, `searchPaths` = `data/raw`.
- **Rationale**: `~/.autorag/config.json` on this machine is the user's personal Dazzi /
  Anthropic setup and indexes personal folders. Touching it is out of scope and would leak
  personal files into the demo. Generating the config keeps the base URL and key names out of
  committed files (constitution IV).
- **Alternatives**: committing a static `autorag.json` — rejected because it would hard-code
  the team-specific endpoint.

## R3. Models (Qwen API, OpenAI-compatible)

- **Decision**:
  | Role | Model | Where |
  |---|---|---|
  | AutoRAG Agent chat model (retrieval loop, curation) | `qwen3.8-flash` | AutoRAG config `model` (`api: openai-completions`, `baseUrl` = Qwen endpoint, `apiKeyEnv: QWEN_API_KEY`) |
  | AutoRAG Agent decision model (Jev) | `jev.backend: "sllm"` with `qwen3.8-flash` | AutoRAG config `jev` |
  | Query translation → Korean | `qwen3.8-flash` | Python service |
  | Grounded answer in user's language | `qwen3.7-plus` | Python service |
  | Eval judge (answer correctness) | `qwen3.8-max` | eval script only |
  | Embedding | MinSync local `Qwen3-Embedding-0.6B` (default) vs `text-embedding-v4` (variant) | AutoRAG config `minSync.embedder` |
- **Rationale**: all on the organizer's raised-quota list; flash for multi-turn agent loops
  keeps latency and cost down (US$100 cap); plus-tier for the user-visible answer quality.
  Jev is mandatory in AutoRAG search; `sllm` backend needs no extra Jev credential.
- **Risk / fallback**: if a custom-provider `jev.sllm.model` is rejected or tool calling via
  `openai-completions` fails on Qwen, sign in to Dazzi Models (promo code from organizers) and
  use `jev.backend: "dazzi"` while keeping Qwen as the chat model. Verify first with
  `autorag health --json`.

## R4. Multilingual retrieval over Korean-only manuals

- **Decision**: Before calling AutoRAG Agent, translate non-Korean questions into Korean with
  `qwen3.8-flash` (keeping visa codes like D-2/E-9 verbatim); search with the Korean query;
  generate the final answer in the user's original language.
- **Rationale**: the keyword half of hybrid search cannot match Vietnamese/English tokens
  against Korean text. Translation is cheap and measurable (experiment E1 vs E0).
- **Alternatives**: rely on multilingual embeddings only (E0 baseline, kept for comparison).

## R5. Grounded answer + refusal (FR-003, FR-004, FR-009)

- **Decision**: The Python service builds the final answer itself from AutoRAG's evidence
  excerpts with `qwen3.7-plus` under a strict JSON response format:
  `{found: bool, answer: str, citations: [int]}`. If `found=false`, or no citation refers to a
  returned result, the service returns the fixed "not found + 1345 / HiKorea" message in the
  user's language. Disclaimer and document reference date are appended by the service, not
  the model.
- **Rationale**: AutoRAG's own `answer` is useful but its language/format is not guaranteed;
  controlling the last step guarantees same-language output, citations, and refusal behavior
  required by SC-003/SC-004. AutoRAG's `answer` is still shown in the demo "agent trace" panel.
- **Illegal-request / PII guard**: a cheap rule + flash-model classifier before retrieval;
  regex masking for passport / alien registration numbers before anything is sent out.

## R6. "AutoRAG로 검색 정확도를 높였다" — how to evidence it

- **Decision**: Run an evaluation matrix over AutoRAG Agent configurations with our eval set
  and report the table in README and video:
  | Run | Query | Embedder | Rerank |
  |---|---|---|---|
  | E0 baseline | original language | local Qwen3-Embedding-0.6B | off |
  | E1 | translated to Korean | local | off |
  | E2 | translated | `text-embedding-v4` (remote) | off |
  | E3 (if Dazzi login available) | translated | best of E1/E2 | on |
  Metrics: recall@5 and MRR (gold passage matched by page or key phrase), answer correctness
  (LLM judge), out-of-scope refusal rate, median latency.
- **Rationale**: matches constitution I and spec SC-001..SC-005; gives the "62% → 85%" style
  number for the pitch. Pitch wording should say "AutoRAG Agent + 평가 기반 튜닝" rather than
  "AutoML 자동 최적화", since the AutoML is the legacy tool we are not using.

## R7. Latency (SC-005: 15 s)

- **Decision**: `--fast-thinking minimal --final-thinking low`, `--top-k 5`, flash chat model.
  Measure median latency in every eval run. If > 15 s, the UI shows AutoRAG progress lines
  (streamed `progress` events) and the preliminary result as it arrives.
- **Fallback**: switch to the TypeScript API server (R1 alternative) or lower thinking to
  `off`.

## R8. Service shape and runtime

- **Decision**: Python 3.12 (uv-managed; system Python is 3.9) + FastAPI serving one static
  HTML page and `POST /api/ask`. No database: answers are not persisted (spec: no history).
- **Rationale**: simplest thing that can be demoed in a browser; Python matches constitution.

## R9. Source documents

- **Decision**: Korean official PDFs placed manually in `data/raw/` (git-ignored):
  법무부 「외국인체류 안내매뉴얼」(체류자격별), 하이코리아 D-2 시간제취업 안내, 고용허가제(EPS)
  E-9 근무처 변경 안내. A `data/sources.yaml` (committed) records title, publisher, URL,
  reference date, and target visa type for each file.
- **Rationale**: allowed prep (data collection) under constitution VI; `sources.yaml` supplies
  the "document reference date" (FR-005) without committing the PDFs.

## R10. Community sources inside AutoRAG Agent (in-place federation)

- **Decision**: Register two AutoRAG datasources in the generated project config, so one
  `autorag search` call federates official PDFs + communities:
  - **Reddit → builtin `rss` datasource** (no install, no key). Feeds: per-subreddit search RSS
    (`https://www.reddit.com/r/<sub>/search.rss?q=<term>&restrict_sr=1&sort=new&limit=100`)
    for terms such as `visa`, `D-2`, `E-9`, `ARC`, `immigration office`, `part-time` over
    Korea-living/student/work subreddits, listed in committed `data/community.yaml`.
    Retrieval is BM25 only; chunk store under `.autorag/datasources/rss/` (ignored).
  - **Discord → builtin `discord` datasource via `discrawl`** (token-free wiretap import from
    the team member's Discord Desktop cache). `connector.guildId` + `channels.ids` allowlist are
    **mandatory** so personal DMs/other servers are never searched (spec FR-012).
- **Rationale**: both are first-class AutoRAG datasources, results come back with source-native
  ids (`/rss/<instance>/chunks/...`, `/discord/<instance>/chunks/...`), and a failing source
  degrades to a diagnostic instead of failing the search (FR-018). This is the AutoRAG Agent
  differentiator the judges (AutoRAG maintainers) will recognize.
- **Alternatives considered**: X (paid API, no RSS, scraping violates ToS), Threads (keyword
  search API requires Meta app review), KakaoTalk/Facebook/Zalo (no sanctioned connector) —
  out of scope.
- **Risks**: Reddit may return 429/403 to automated fetches → verify on first refresh; keep a
  few feeds only; fall back to fewer subreddits. `discrawl` is **not installed** on this
  machine → install in the first hour; if blocked by 15:30, ship Reddit only (Discord is the
  secondary source).

## R11. Separating official vs community results; queries per source

- **Decision**: The retriever runs **two scoped AutoRAG searches in parallel**:
  1. Official: Korean query, scope = local documents (`data/raw`).
  2. Community: English query (plus the original-language question when it is not ko/en),
     scope = `rss` + `discord` datasources.
  Results are classified by source id prefix (`/rss/`, `/discord/` → community; otherwise
  official). Only official passages can be cited for rules (FR-007). If `--scope` cannot express
  datasource-only narrowing, fall back to one search with both queries joined and classify by
  source id.
- **Rationale**: community text is mostly English and indexed lexically (BM25), so a Korean
  query would miss it; parallel calls keep latency near a single search.
- **Translation**: one `qwen3.8-flash` JSON call returns `{lang, ko, en}` for the question.

## R12. Community privacy pipeline (FR-013..FR-017, SC-007)

- **Decision**: Every community snippet passes, in order, before it leaves the machine or is
  displayed:
  1. **Deterministic masking** (regex): phone numbers (KR/VN/CN/intl), emails, Korean alien
     registration / resident numbers, passport-like ids, bank account-like digit runs, URLs
     with user handles, `u/<name>` and `@mention` tokens.
  2. **Pseudonymization**: author handles → "참여자 A/B/…" (per response), never sent to Qwen.
  3. **Filter + summarize** (`qwen3.8-flash`, JSON): input is only the masked excerpt (≤ 1,500
     chars) + question; output `{relevant, reveals_status_violation, promotes_illegal,
     conflicts_official, summary_in_user_lang}`. Snippets with either risk flag are dropped.
  4. Output display: summary + platform + channel/subreddit + date + "비공식" badge; no raw text.
- **Rationale**: masking before the external call satisfies constitution IV and spec FR-015;
  showing summaries (not verbatim posts) also keeps the demo video free of identifiable text.
- **Eval**: a privacy check script greps the final community output of the eval run for the
  regex patterns and original handles (SC-007 target: 0 leaks); relevance judged on ≥ 5
  community eval items (SC-008).
