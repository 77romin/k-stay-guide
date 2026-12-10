"""Environment-driven settings. The API key is never logged or returned."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    qwen_api_key: str
    qwen_base_url: str
    chat_model: str
    fast_model: str
    judge_model: str
    autorag_bin: str
    autorag_config: Path
    official_dir: Path
    community_dir: Path


def get_settings() -> Settings:
    return Settings(
        qwen_api_key=os.environ.get("QWEN_API_KEY", ""),
        qwen_base_url=os.environ.get("QWEN_BASE_URL", ""),
        chat_model=os.environ.get("QWEN_CHAT_MODEL", "qwen3.7-plus"),
        fast_model=os.environ.get("QWEN_FAST_MODEL", "qwen3.8-flash"),
        judge_model=os.environ.get("QWEN_JUDGE_MODEL", "qwen3.8-max"),
        autorag_bin=os.environ.get("AUTORAG_BIN", "autorag"),
        autorag_config=ROOT / os.environ.get("AUTORAG_CONFIG", ".autorag/kstay.config.json"),
        official_dir=ROOT / "data" / "corpus" / "official",
        community_dir=ROOT / "data" / "community",
    )
