# Data Model: K-Stay Guide

No database. Entities live as files (sources, eval set, results) or as in-memory request
objects.

## SourceDocument — `data/sources.yaml` (committed)

| Field | Type | Rule |
|---|---|---|
| `file` | string | Filename under `data/raw/`; must exist at index time |
| `title` | string | Korean official title |
| `publisher` | string | e.g. 법무부, 고용노동부 |
| `url` | string | Public download page |
| `reference_date` | date (YYYY-MM-DD) | Shown in every answer (FR-005) |
| `visa_types` | list of `E-9` \| `D-2` \| `common` | Used for visa-priority (FR-006) |

## Passage — from AutoRAG Agent result evidence (runtime)

| Field | Type | Source |
|---|---|---|
| `number` | int ≥ 1 | `results[].number` |
| `title` | string | `results[].title` (document) |
| `excerpt` | string (Korean) | `results[].evidence[].excerpt` |
| `page_start` / `page_end` | int? | `evidence[].pageStart/pageEnd` |
| `section` | string? | `evidence[].section` |
| `source_file` | string? | matched to `SourceDocument.file` for reference date |

## Query (request)

| Field | Type | Rule |
|---|---|---|
| `question` | string | 1–1000 chars after trim; empty → example prompts |
| `visa_type` | `E-9` \| `D-2` \| `null` | optional (FR-006) |
| `detected_lang` | `ko` \| `en` \| `vi` \| `zh` \| other | set by service |
| `search_query_ko` | string | translated query actually sent to AutoRAG |
| `masked` | bool | true if PII was masked before external calls (FR-010) |

## Answer (response)

| Field | Type | Rule |
|---|---|---|
| `status` | `answered` \| `not_found` \| `refused` | `refused` for illegal requests (FR-009) |
| `lang` | string | equals `Query.detected_lang` (SC-004) |
| `answer` | string | same language as question |
| `citations` | list of Passage | ≥ 1 when `status = answered` (FR-003) |
| `disclaimer` | string | always present, in user's language (FR-005) |
| `reference_dates` | list of date | from cited documents' `reference_date` |
| `contact` | string | 1345 / HiKorea, always present for `not_found`/`refused` |
| `trace` | object | AutoRAG `sessionId`, AutoRAG raw `answer`, models used, timings (for demo) |

State: a request moves `received → guarded → translated → retrieved → answered | not_found |
refused`. No persistence.

## EvalItem — `data/eval/qa.jsonl` (committed, team-authored)

| Field | Type | Rule |
|---|---|---|
| `id` | string | unique |
| `lang` | `ko` \| `en` \| `vi` \| `zh` | ≥ 20 in-scope items covering all 4 |
| `visa_type` | `E-9` \| `D-2` \| `null` | |
| `question` | string | |
| `in_scope` | bool | ≥ 5 items `false` (SC-003) |
| `expected_answer` | string (Korean) | key facts for the judge |
| `gold` | list of `{file, page?, phrase?}` | a retrieved passage is a hit if file matches and (page overlaps or phrase is contained) |

## RunResult — `results/<run_id>/` (git-ignored) + `experiments/LOG.md` (committed)

`config.json` (models, embedder, rerank, translation on/off, git sha), `items.jsonl`
(per-item hits, rank, judge verdict, latency), `metrics.json` (`recall_at_5`, `mrr`,
`answer_correct_rate`, `refusal_rate`, `median_latency_s`).
