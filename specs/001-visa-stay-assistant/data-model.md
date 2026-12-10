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

## CommunitySource — `data/community.yaml` (committed)

| Field | Type | Rule |
|---|---|---|
| `platform` | `reddit` \| `discord` | |
| `name` | string | subreddit (`r/...`) or `server#channel` label for display |
| `feeds` | list of URL | Reddit only: search/new RSS URLs |
| `guild_id`, `channel_ids` | string, list | Discord only; **required** allowlist |
| `rules_checked` | bool | must be `true` (channel rules allow use) before enabling |

## CommunitySnippet — from AutoRAG datasource results (runtime)

| Field | Type | Rule |
|---|---|---|
| `platform` | `reddit` \| `discord` | from source id prefix `/rss/` or `/discord/` |
| `channel` | string | subreddit or channel label |
| `date` | date? | item/message time |
| `author` | string | pseudonym only ("참여자 A") |
| `summary` | string | user's language, produced from masked text only |
| `conflicts_official` | bool | shows "공식 규정 우선" note (FR-017) |
| `link` | string? | post permalink for Reddit; omitted for Discord |

Dropped (never returned): items flagged `reveals_status_violation` or `promotes_illegal`.

## Query (request)

| Field | Type | Rule |
|---|---|---|
| `question` | string | 1–1000 chars after trim; empty → example prompts |
| `visa_type` | `E-9` \| `D-2` \| `null` | optional (FR-006) |
| `detected_lang` | `ko` \| `en` \| `vi` \| `zh` \| other | set by service |
| `search_query_ko` | string | translated query for official documents |
| `search_query_en` | string | English query for community sources |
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
| `community` | list of CommunitySnippet | 0+; never used as rule citations (FR-007) |
| `community_status` | `ok` \| `none` \| `unavailable` | `unavailable` when a datasource failed (FR-018) |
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
| `community_expected` | bool | ≥ 5 items `true` for SC-008 relevance |
| `expected_answer` | string (Korean) | key facts for the judge |
| `gold` | list of `{file, page?, phrase?}` | a retrieved passage is a hit if file matches and (page overlaps or phrase is contained) |

## RunResult — `results/<run_id>/` (git-ignored) + `experiments/LOG.md` (committed)

`config.json` (models, embedder, rerank, translation on/off, git sha), `items.jsonl`
(per-item hits, rank, judge verdict, latency), `metrics.json` (`recall_at_5`, `mrr`,
`answer_correct_rate`, `refusal_rate`, `community_relevance_rate`, `privacy_leaks`,
`median_latency_s`).
