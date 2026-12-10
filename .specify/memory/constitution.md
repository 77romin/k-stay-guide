# K-Stay Guide Constitution (AutoRAG Hackathon 2026)

## Core Principles

### I. Evaluation-First

Changes to the RAG pipeline (chunking, embedding, retrieval, reranking, prompting, generation)
MUST be judged against a shared evaluation set, sized to fit the hackathon time box.

- A small evaluation set (questions with reference answers and/or relevant source passages)
  MUST exist before pipeline tuning begins; building it before 13:00 is allowed prep work.
- Each pipeline variant MUST report at least one retrieval metric (e.g. recall@k, MRR) and one
  generation metric (e.g. answer correctness, faithfulness) on a fast "smoke" subset.
- A change is adopted only if its metrics are equal or better than the current baseline, or the
  trade-off is written down in the experiment log.

Rationale: judges score whether "retrieval and model configuration fit the problem"; numbers are
the fastest way to show that and to avoid guessing.

### II. Reproducible & Configurable

Any reported result MUST be reproducible from the repository by a single documented command.

- Pipeline configuration, including the LLM base URL, model names, and embedding model, MUST
  live in config files or environment variables, not hard-coded in source.
- Model identifiers and dataset versions MUST be recorded with each result.
- Experiment outputs (metrics, config snapshot) MUST be saved under a results directory with a
  run ID.

Rationale: teammates and judges must be able to re-run the chosen configuration, and model swaps
under rate limits must not require code edits.

### III. Simplicity & Speed (YAGNI)

Start with the simplest pipeline that works end-to-end, then improve only where evaluation shows
a gap.

- A working baseline MUST exist before advanced components are added.
- New dependencies or infrastructure MUST be justified by a concrete requirement or a measured
  metric gain.
- Prefer AutoRAG and well-known libraries over custom implementations.

Rationale: the build window is 13:00–17:40 (4h40m); unmeasured complexity is pure cost.

### IV. Secret & Data Hygiene

- The Qwen API key MUST be loaded from an environment variable or a git-ignored `.env` file and
  MUST NEVER appear in commits, the public repository, logs printed on screen, or the demo video.
- A committed `.env.example` MUST list required variable names with placeholder values only.
- The team key MUST NOT be shared outside the team or used for non-event purposes.
- Source documents MUST respect their licenses; personal or confidential data MUST NOT be sent
  to external APIs unless permitted.
- Large raw data and generated indexes MUST NOT be committed; the repository MUST include a
  script or instructions to fetch/build them.

Rationale: organizers explicitly forbid key exposure in GitHub and demo videos; a leak can stop
the key (US$100 cap) mid-hackathon.

### V. Demo-Video-Ready

The judged demo is the submitted video (≤ 3 minutes); finals presentations replay it.

- The main branch MUST always contain a runnable end-to-end path: ingest → retrieve → answer.
- The demo MUST show the real service working, including a visible call to the provided Qwen
  API (bonus points in both tracks).
- For Track 2, the service MUST call the AutoRAG Agent at runtime and the video MUST show it
  (+10 bonus); using it only as a coding tool or using only AutoRAG 1.x does not count.
- Answers shown in the demo MUST display the retrieved source passages behind them.

Rationale: completeness and demo account for the largest scoring weight; what is not visible in
the video is not scored.

### VI. Hackathon Rule Compliance (NON-NEGOTIABLE)

- Service code MUST NOT be written before 13:00 on 2026-12-10. Allowed earlier: planning and
  design documents, data collection/cleaning, evaluation sets, environment and SDK setup, model
  downloads, indexing and embedding generation.
- The submission repository MUST be created on the event day; finalist commit history after
  13:00 is checked.
- No commits after the 17:40 deadline; pre-written code, post-deadline commits, or others' work
  can lead to disqualification.
- Only one track may be submitted per team; this team submits Track 2 only.

Rationale: violations exclude the team from judging regardless of quality.

## Technology & Constraints

- Language: Python 3.11+; dependency manifest `pyproject.toml` (`uv` preferred); `pytest` for
  tests; `ruff` for format/lint.
- LLM access: the provided Qwen endpoint is OpenAI-compatible; use the `openai` SDK with
  `base_url` and `api_key` from environment variables (e.g. `QWEN_BASE_URL`, `QWEN_API_KEY`).
- Models: prefer the organizer-raised-quota models to avoid rate limits.
  - Text: qwen4-max, qwen3.8-max, qwen3.8-flash, qwen3.7-plus, glm-5.4, glm-5.3,
    glm-5.3-prime, kimi-k3, deepseek-v4-pro, deepseek-v4.1-flash.
  - Embedding: text-embedding-v4, qwen3.7-text-embedding.
- Budget: the team key has a US$100 cap and stops when exhausted. Bulk evaluation and indexing
  SHOULD use flash-tier models and smoke subsets; reserve max-tier models for final runs/demo.
- Other models/APIs are allowed at the team's own cost.
- Deployment location is free; it only needs to run in the demo video.
- Environment: no desk power at the venue; long-running jobs SHOULD be started while charging.

## Submission Requirements

- Deadline: 17:40, via the track's Google Form, once per team, by the team representative.
- Video: required, ≤ 3 minutes, playable without login (YouTube unlisted / Google Drive).
  Upload early; uploads may congest near the deadline.
- Not accepted: slide decks, executables (APK etc.).
- Chosen track: **Track 2 (free idea, RAG service for real-life needs)**. Track 1
  (open-source contribution) is out of scope for this team.
- Track 2 (free idea, 100 + up to 20):
  - Public GitHub repository at deadline. README MUST state: problem, models used, how to run,
    where the AutoRAG Agent is used.
  - Form MUST list each model with a one-line purpose, AutoRAG Agent usage location, video link.
  - Scoring: problem definition & practicality 40, completeness & demo 40, technical design
    explanation 20; bonuses Qwen API +10, AutoRAG Agent +10.

## Development Workflow & Quality Gates

- Work proceeds through Spec Kit: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` →
  `/speckit-implement`. Plans MUST include a Constitution Check against the principles above.
- Timeline gates (2026-12-10):
  - 13:00: build starts; repository commits begin.
  - ~16:30: feature freeze; only fixes needed for the demo after this point.
  - ~17:00: record and upload the demo video; finalize README / PR description.
  - 17:40: form submitted; no further commits.
- Before merge, each change MUST pass: (1) `pytest` smoke tests, (2) the end-to-end demo path,
  (3) an evaluation run when the change touches the pipeline, with results logged.
- Judges walk around during development and progress is scored; keep a runnable state on main.
- Baseline-changing experiment results MUST be recorded in `experiments/LOG.md`.

## Governance

- This constitution supersedes other project practices. Where a plan or task conflicts with it,
  the constitution wins unless amended. Official organizer rules override this constitution.
- Amendments: propose the change in writing, get team agreement, update this file with a Sync
  Impact Report, and bump the version.
- Versioning: MAJOR for removing or redefining a principle; MINOR for adding a principle or
  section or materially expanding guidance; PATCH for clarifications and wording.
- Compliance: every `/speckit-plan` Constitution Check and every merge review MUST verify the
  principles above; any deliberate violation MUST be justified in the plan's Complexity Tracking.

**Version**: 1.1.1 | **Ratified**: 2026-12-10 | **Last Amended**: 2026-12-10
