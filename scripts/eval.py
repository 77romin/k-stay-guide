"""Evaluate K-Stay Guide retrieval and answers (constitution principle I).

Runs:
  E0  AutoRAG lite retrieve with the ORIGINAL-language question (baseline)
  E1  AutoRAG lite retrieve with the Korean translation (production path)
Retrieval metrics (recall@5, MRR) are computed for both on in-scope items with gold.
The full service pipeline is run once (production path) for answer correctness (LLM judge),
out-of-scope refusal, community relevance, privacy leaks, and latency.

Usage: uv run python scripts/eval.py [--smoke] [--skip-pipeline]
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kstay import lang as lang_mod  # noqa: E402
from kstay import pipeline, retriever  # noqa: E402
from kstay.config import get_settings  # noqa: E402
from kstay.qwen import chat  # noqa: E402

PII = re.compile(r"\b\d{6}-?[1-8]\d{6}\b|[\w.+-]+@[\w-]+\.[\w.-]+|\b01[016789]-?\d{3,4}-?\d{4}\b")


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def hit(p: retriever.Passage, gold: list[dict]) -> bool:
    name = p.source.rsplit("/", 1)[-1]
    return any(g["file"] == name and norm(g.get("phrase", "")) in norm(p.excerpt) for g in gold)


def retrieval_metrics(item: dict, query: str) -> dict:
    res = retriever.lite_retrieve(query, 8)
    official = [p for p in res.passages if p.source.startswith("data/corpus/official/")][:5]
    rank = next((i + 1 for i, p in enumerate(official) if hit(p, item["gold"])), None)
    return {"hit@5": rank is not None, "rr": 1 / rank if rank else 0.0, "ms": res.elapsed_ms}


def judge(item: dict, answer: str) -> bool:
    out = chat(
        get_settings().judge_model,
        [
            {"role": "system", "content": "You grade answers about Korean immigration rules. Return JSON "
             "{\"correct\": true|false}. correct=true if the answer states the key facts of the reference "
             "(numbers, conditions) without contradicting it; language may differ."},
            {"role": "user", "content": f"Question: {item['question']}\nReference: {item['expected_answer']}\n"
             f"Answer: {answer}"},
        ],
        json_mode=True,
    )
    return bool(out.get("correct"))


def handles() -> set[str]:
    found: set[str] = set()
    for f in (ROOT / "data" / "community").rglob("*.md"):
        found |= set(re.findall(r"@[A-Za-z0-9_.]{3,}", f.read_text(encoding="utf-8")))
    return found


def run_item(item: dict, skip_pipeline: bool) -> dict:
    row: dict = {"id": item["id"], "lang": item["lang"], "in_scope": item["in_scope"],
                 "community_expected": item["community_expected"]}
    if item["gold"]:
        prep = lang_mod.prepare(item["question"])
        row["E0"] = retrieval_metrics(item, item["question"])
        row["E1"] = retrieval_metrics(item, prep["ko"])
    if not skip_pipeline:
        t0 = time.monotonic()
        try:
            d = pipeline.ask(item["question"], item["visa_type"])
        except retriever.RetrievalUnavailable as err:
            row["error"] = str(err)
            return row
        row["latency_s"] = round(time.monotonic() - t0, 2)
        row["status"] = d["status"]
        row["lang_ok"] = d["lang"] == item["lang"]
        row["n_citations"] = len(d["citations"])
        row["n_community"] = len(d["community"])
        row["community_text"] = json.dumps(d["community"], ensure_ascii=False)
        if item["gold"]:
            row["correct"] = d["status"] == "answered" and judge(item, d["answer"])
        row["answer"] = d["answer"][:400]
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="first 8 items only")
    ap.add_argument("--skip-pipeline", action="store_true")
    args = ap.parse_args()

    items = [json.loads(line) for line in (ROOT / "data/eval/qa.jsonl").read_text().splitlines() if line]
    if args.smoke:
        items = items[:8]
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + ("-smoke" if args.smoke else "")
    out_dir = ROOT / "results" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda it: run_item(it, args.skip_pipeline), items))

    def avg(vals):
        vals = list(vals)
        return round(sum(vals) / len(vals), 3) if vals else None

    gold_rows = [r for r in rows if "E0" in r]
    metrics = {
        "items": len(rows),
        "E0_recall_at_5": avg(r["E0"]["hit@5"] for r in gold_rows),
        "E0_mrr": avg(r["E0"]["rr"] for r in gold_rows),
        "E1_recall_at_5": avg(r["E1"]["hit@5"] for r in gold_rows),
        "E1_mrr": avg(r["E1"]["rr"] for r in gold_rows),
    }
    if not args.skip_pipeline:
        ok = [r for r in rows if "status" in r]
        hs = handles()
        metrics.update(
            answer_correct_rate=avg(r.get("correct", False) for r in ok if "correct" in r),
            refusal_rate=avg(r["status"] != "answered" for r in ok if not r["in_scope"]),
            same_language_rate=avg(r["lang_ok"] for r in ok),
            community_relevance_rate=avg(r["n_community"] > 0 for r in ok if r["community_expected"]),
            privacy_leaks=sum(bool(PII.search(r["community_text"])) or any(h in r["community_text"] for h in hs)
                              for r in ok),
            median_latency_s=round(statistics.median(r["latency_s"] for r in ok), 2) if ok else None,
            errors=sum("error" in r for r in rows),
        )
    git_sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True).stdout.strip()
    s = get_settings()
    (out_dir / "config.json").write_text(json.dumps({
        "git": git_sha, "translate_model": s.fast_model, "answer_model": s.chat_model,
        "judge_model": s.judge_model, "retrieval": "autorag lite retrieve (MinSync dense+BM25, SPLADE off)",
        "embedder": "native Qwen3-Embedding-0.6B"}, indent=2))
    with (out_dir / "items.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))
    print(f"results/{run_id}")


if __name__ == "__main__":
    main()
