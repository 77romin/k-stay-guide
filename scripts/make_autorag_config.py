"""Generate the project-local AutoRAG Agent config (.autorag/kstay.config.json, git-ignored).

Uses the Qwen OpenAI-compatible endpoint as chat + Jev (sllm) model. Only the *name* of the key
variable goes into the config, never the key. The user's personal ~/.autorag/config.json is untouched.
"""

import json
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def qwen_model(model_id: str) -> dict:
    return {
        "provider": "qwen",
        "id": model_id,
        "name": model_id,
        "api": "openai-completions",
        "baseUrl": os.environ["QWEN_BASE_URL"],
        "apiKeyEnv": "QWEN_API_KEY",
        "reasoning": False,
        "input": ["text"],
        "contextWindow": 131072,
        "maxTokens": 8192,
    }


def main() -> None:
    if not os.environ.get("QWEN_BASE_URL"):
        sys.exit("QWEN_BASE_URL missing in .env")
    agent_model = os.environ.get("AUTORAG_AGENT_MODEL", os.environ.get("QWEN_FAST_MODEL", "qwen3.8-flash"))
    embedder = os.environ.get("AUTORAG_EMBEDDER", "local")  # local | remote
    cfg: dict = {
        "searchPaths": [str(ROOT / "data" / "corpus" / "official"), str(ROOT / "data" / "community"),
                        # approved archive only (US5); the unapproved inbox lives in data/collect_inbox/
                        str(ROOT / "data" / "archive" / "official"), str(ROOT / "data" / "archive" / "community")],
        "workspacePath": str(ROOT),
        "memoryPath": str(ROOT / ".autorag" / "memory.json"),
        "languages": ["ko", "en"],
        "model": qwen_model(agent_model),
        "jev": {"backend": "sllm", "sllm": {"model": qwen_model(agent_model)}},
        "queryDecomposition": False,
        # Answers must come from the indexed official corpus/community snapshots, not the open web.
        "webSearch": {"enabled": False},
        # SPLADE sparse encoder fails its Apple Neural Engine self-test on this machine
        # (cosine 0.48 < 0.995), so run dense + BM25 only. AUTORAG_SPARSE=auto re-enables it.
        "minSync": {"enabled": True, "autoInstall": True},
    }
    if os.environ.get("AUTORAG_SPARSE", "none") == "none":
        cfg["minSync"]["sparse"] = {"id": "none"}
    if embedder == "remote":
        cfg["minSync"]["embedder"] = {
            "id": os.environ.get("QWEN_EMBEDDING_MODEL", "text-embedding-v4"),
            "baseUrl": os.environ["QWEN_BASE_URL"],
            "apiKeyEnv": "QWEN_API_KEY",
            "dimension": 1024,
        }
    community = ROOT / "data" / "community.yaml"
    if community.exists():
        for src in (yaml.safe_load(community.read_text()) or {}).get("sources", []):
            if src.get("platform") == "discord" and src.get("rules_checked") is True:
                cfg.setdefault("datasources", {})["discord"] = {
                    "type": "discord",
                    "instanceId": "community",
                    "description": src.get("name", "public community"),
                    "connector": {
                        "defaultMode": "hybrid",
                        "downloadAttachments": False,
                        "guildId": str(src["guild_id"]),
                        "channels": {"ids": [str(c) for c in src["channel_ids"]]},
                    },
                }
    out = ROOT / ".autorag" / "kstay.config.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    print(f"wrote {out.relative_to(ROOT)} (agent model={agent_model}, embedder={embedder})")


if __name__ == "__main__":
    main()
