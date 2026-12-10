# Experiment Log

| Run | Date/Time | Query | Embedder | Rerank | recall@5 | MRR | Answer correct | Refusal | Median latency | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| E0 | 2026-12-10 14:29 | original language | local Qwen3-Embedding-0.6B (dense+BM25, SPLADE off) | off | 0.15 | 0.092 | – | – | – | baseline: question sent to AutoRAG as typed |
| E1 | 2026-12-10 14:29 | Korean translation (qwen3.8-flash) | same | off | 0.50 | 0.364 | 0.85 | 1.00 (5/5) | 11.7 s | production path; same-language 100%, community relevance 0.80, privacy leaks 0 (run results/20261210-142941) |

Note: recall@5 uses a strict rule (gold file AND exact key phrase inside one of the top-5 official
excerpts), so it under-counts; answer correctness (LLM judge, qwen3.8-max) is 0.85. Target recall
0.80 (SC-001) is not met yet.
