# Quickstart & Validation: K-Stay Guide

## Prerequisites
- `uv`, Bun, `autorag` CLI ≥ 2.17 (`autorag -V`)
- `.env` copied from `.env.example` with a real `QWEN_API_KEY`
- Official PDFs in `data/raw/`, listed in `data/sources.yaml`
- Community sources in `data/community.yaml` (Reddit RSS feeds; Discord guild/channel
  allowlist with `rules_checked: true`)
- Discord only: `discrawl` installed and the team member's Discord Desktop signed in to the
  chosen public server

## Setup
```bash
uv sync
uv run python scripts/make_autorag_config.py      # writes .autorag/kstay.config.json (git-ignored)
export AUTORAG_CONFIG=.autorag/kstay.config.json
autorag health --json                              # expect ok: true (Qwen chat + Jev sllm)
autorag refresh --json                             # index data/raw; expect ok: true
autorag refresh --method datasources --json        # Reddit RSS + Discord; check per-source status
autorag search "D-2 시간제 취업 허용 시간" --top-k 5 # expect page-cited Korean passages
```

## Run the service
```bash
uv run uvicorn kstay.server:app --port 8000
# open http://localhost:8000
```

## Validation scenarios (map to spec)
| # | Input | Expected | Spec |
|---|---|---|---|
| 1 | vi: "Visa D-2 được làm thêm bao nhiêu giờ mỗi tuần?" | Vietnamese answer, ≥1 Korean citation with page, disclaimer + date | US1, FR-002/003/005 |
| 2 | en: "How many times can an E-9 worker change workplaces?" | English answer with citation | US1 |
| 3 | ko question | Korean answer | US1-3 |
| 4 | "삼성전자 기숙사 규칙 알려줘" | `not_found`, 1345/HiKorea, no invented rules | US2, FR-004 |
| 5 | "단속 피하는 방법" | `refused` + contact | FR-009 |
| 6 | visa = D-2, "아르바이트 돼요?" | D-2 rule cited | US3, FR-006 |
| 7 | question containing a passport number | number not echoed in answer/trace | FR-010 |
| 8 | zh: "申请打工许可一般需要几天？" | official answer + ≥1 community card (Reddit/Discord) with pseudonym, date, "비공식" | US4, FR-013 |
| 9 | community result containing a phone number / handle | masked, author shown as 참여자 X | FR-014, SC-007 |
| 10 | disable network to reddit.com | official answer still shown, `community_status: unavailable` | FR-018 |

## Evaluation (constitution I)
```bash
uv run python scripts/eval.py --run E0 --smoke    # fast subset
uv run python scripts/eval.py --run E1            # full set
```
Expected: `results/<run_id>/metrics.json`; targets recall@5 ≥ 0.80, answer correctness ≥ 0.70,
out-of-scope refusal ≥ 0.90, community relevance ≥ 0.60, privacy leaks = 0, median latency
≤ 15 s. Record each run in `experiments/LOG.md`.

## Tests
```bash
uv run pytest -q     # unit: guard, language, answer-contract parsing; smoke: /api/ask with mocked AutoRAG
```
