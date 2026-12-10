# Experiment Log

| Run | Date/Time | Query | Embedder | Rerank | recall@5 | MRR | Answer correct | Refusal | Median latency | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| E0 | 2026-12-10 14:29 | original language | local Qwen3-Embedding-0.6B (dense+BM25, SPLADE off) | off | 0.15 | 0.092 | – | – | – | baseline: question sent to AutoRAG as typed |
| E1 | 2026-12-10 14:29 | Korean translation (qwen3.8-flash) | same | off | 0.50 | 0.364 | 0.85 | 1.00 (5/5) | 11.7 s | production path; same-language 100%, community relevance 0.80, privacy leaks 0 (run results/20261210-142941) |

Note: recall@5 uses a strict rule (gold file AND exact key phrase inside one of the top-5 official
excerpts), so it under-counts; answer correctness (LLM judge, qwen3.8-max) is 0.85. Target recall
0.80 (SC-001) is not met yet.

## 2026-12-10 16:40 — Manual cleaning attempt (reverted)

- Hypothesis: the two HiKorea manuals (85% of official text) hurt ranking: 20% HTML tags, "목차" sidebar ×405,
  56 lines over 1,500 chars, table cells cut off from their headers.
- Diagnosis on the 20 gold questions (ko query, hybrid retrieval): recall@5 0.50, @8 0.60, @16 0.80 —
  gold is usually retrieved but ranked low. Multi-query RRF (ko/raw/en/HyDE): @5 0.45 (no gain).
  Qwen listwise rerank of top-16: qwen3.7-plus @5 0.60 (+2.4 s), qwen3.8-flash @5 0.65 (+6.7 s).
- Cleaned Markdown versions (tags removed, tables flattened, ≤700-char lines, duplicates removed):
  v1 @5 0.45 / @16 0.65, v2 @5 0.45 / @8 0.50 / @16 0.75 — worse than the original parse. Reverted;
  recall back to 0.50 / 0.60 / 0.80. Likely cause: AutoRAG's own chunking uses the table/heading structure
  that flattening removed. Next: keep the original parse and add a reranker instead.
