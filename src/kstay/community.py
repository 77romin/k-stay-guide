"""Community snippets: classify, pseudonymize, mask, risk-filter and summarize (FR-013..FR-017)."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from .config import ROOT, get_settings
from .guard import mask_pii
from .qwen import chat
from .retriever import Passage

COMMUNITY_PREFIX = "data/community/"
_HANDLE = re.compile(r"(?<![\w])(?:u/|@)[A-Za-z0-9_.-]{2,}")  # also inside URLs (threads.com/@handle)


@dataclass
class Snippet:
    platform: str
    channel: str
    date: str
    author: str
    summary: str
    conflicts_official: bool
    link: str | None
    path: str = ""  # local snapshot path: opened in the preview, never an external page
    excerpt: str = ""  # the passage AutoRAG matched, highlighted in the preview


ARCHIVE_COMMUNITY = "data/archive/community/"


def parse_front_matter(text: str) -> dict:
    """YAML front matter, tolerant of hand-written lines that are not valid YAML (key: free text)."""
    m = re.match(r"---\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return {}
    try:
        meta = yaml.safe_load(m.group(1))
        if isinstance(meta, dict):
            return meta
    except yaml.YAMLError:
        pass
    meta = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and re.fullmatch(r"[A-Za-z_][\w-]*", key.strip()):
            meta[key.strip()] = value.strip().strip('"')
    return meta


def is_community(source: str) -> bool:
    return source.startswith((COMMUNITY_PREFIX, ARCHIVE_COMMUNITY, "/discord/"))


def _front_matter(source: str) -> dict:
    if not source.startswith((COMMUNITY_PREFIX, ARCHIVE_COMMUNITY)):
        return {"platform": "discord"}
    path = ROOT / source
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    meta = parse_front_matter(text)
    meta.setdefault("platform", Path(source).parts[2] if len(Path(source).parts) > 2 else "community")
    return meta


def pseudonymize(text: str) -> str:
    names: dict[str, str] = {}

    def repl(m: re.Match) -> str:
        key = m.group(0).lower()
        if key not in names:
            names[key] = f"참여자 {chr(ord('A') + len(names) % 26)}"
        return names[key]

    return _HANDLE.sub(repl, text)


def clean(text: str) -> str:
    return mask_pii(pseudonymize(text))[0]


SYSTEM = """You review one community post excerpt about Korean visas for a foreigner's question.
Return JSON {{"relevant": bool, "reveals_status_violation": bool, "promotes_illegal": bool,
"conflicts_official": bool, "summary": "2 sentences ONLY in {lang_name}, experience only, no names; keep [unverified claim] labels"}}.
reveals_status_violation = the post exposes a specific person's overstay/illegal work.
conflicts_official = it contradicts these official facts: {official}"""


def summarize(passages: list[Passage], question: str, lang: str, official_answer: str) -> list[dict]:
    from .answer import LANG_NAMES

    s = get_settings()

    def one(p: Passage):
        meta = _front_matter(p.source)
        excerpt = clean(p.excerpt)[:1500]
        try:
            out = chat(
                s.fast_model,
                [
                    {
                        "role": "system",
                        "content": SYSTEM.format(
                            lang_name=LANG_NAMES.get(lang, lang), official=official_answer[:600] or "n/a"
                        ),
                    },
                    {"role": "user", "content": f"Question: {question}\n\nPost excerpt:\n{excerpt}"},
                ],
                json_mode=True,
            )
        except Exception:
            return None
        if not out.get("relevant") or out.get("reveals_status_violation") or out.get("promotes_illegal"):
            return None
        platform = str(meta.get("platform", "community"))
        channel = str(meta.get("channel", ""))
        # X/Threads "channels" are personal accounts and their permalinks contain the handle:
        # never display them (FR-014). Subreddit names and Reddit permalinks carry no handle.
        if platform in ("x", "threads") or channel.startswith("@") or "/u/" in channel:
            channel, link = "", None
        else:
            link = meta.get("url") if platform != "discord" else None
        return Snippet(
            platform=platform,
            channel=pseudonymize(channel),
            date=str(meta.get("date", "")),
            author="참여자",
            summary=clean(str(out.get("summary", ""))),
            conflicts_official=bool(out.get("conflicts_official")),
            link=link,
            path=p.source if not p.source.startswith("/discord/") else "",
            excerpt=clean(p.excerpt[:400]),  # pseudonymized + PII-masked like the summary
        )

    seen: set[str] = set()
    unique = []
    for p in passages:
        if p.source not in seen:
            seen.add(p.source)
            unique.append(p)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = [r for r in pool.map(one, unique[:5]) if r]
    for i, r in enumerate(results):
        r.author = f"참여자 {chr(ord('A') + i)}"
    return [asdict(r) for r in results]
