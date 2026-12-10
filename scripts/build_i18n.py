"""Extract Korean UI strings from the web pages and translate them with Qwen into en/vi/zh.

Writes src/kstay/web/i18n-dict.json: {"<korean>": ["en", "vi", "zh"]}. Template-literal
interpolations become {0}, {1}… so runtime text like "근거 3건 인용" matches "근거 {0}건 인용".
Usage: uv run python scripts/build_i18n.py
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kstay.config import get_settings
from kstay.qwen import chat

WEB = Path(__file__).resolve().parents[1] / "src" / "kstay" / "web"
PAGES = [WEB / "index.html", WEB / "collect.html", WEB / "landing" / "index.html"]
SCRIPTS = [WEB / "viewer.js", WEB / "docview.js"]
OUT = WEB / "i18n-dict.json"
HANGUL = re.compile(r"[가-힣]")
ATTRS = {"placeholder", "aria-label", "title", "alt", "content", "data-label"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


class Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out: set[str] = set()
        self.js: list[str] = []
        self._in = None

    def handle_starttag(self, tag, attrs):
        self._in = tag
        for k, v in attrs:
            if k in ATTRS and v and HANGUL.search(v):
                self.out.add(norm(v))

    def handle_endtag(self, tag):
        self._in = None

    def handle_data(self, data):
        if self._in in ("script",):
            self.js.append(data)
        elif self._in != "style" and HANGUL.search(data):
            self.out.add(norm(data))


def from_js(src: str) -> set[str]:
    out: set[str] = set()
    # strings nested in ${…} of template literals (e.g. ternaries) are missed below; scan them first
    for lit in re.findall(r'"((?:[^"\\\n`]|\\.)*)"|\'((?:[^\'\\\n`]|\\.)*)\'', src):
        s = next((x for x in lit if x), "")
        if HANGUL.search(s) and "${" not in s:
            for frag in re.split(r"<[^>]+>", s):
                if HANGUL.search(frag):
                    out.add(norm(frag))
    for lit in re.findall(r'`((?:[^`\\]|\\.)*)`|"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'', src):
        s = next((x for x in lit if x), "")
        if not HANGUL.search(s):
            continue
        n = iter(range(10))
        s = re.sub(r"\$\{(?:[^{}]|\{[^{}]*\})*\}", lambda _m, n=n: "{" + str(next(n, 9)) + "}", s)
        for frag in re.split(r"<[^>]+>", s):
            frag = norm(frag)
            if HANGUL.search(frag):
                out.add(frag)
    return out


# Strings the server sends (board names, topic labels) or that the pages build by concatenation.
EXTRA = ["하이코리아 공지사항", "법무부 출입국·외국인정책본부 보도자료", "법무부 출입국·외국인정책본부 본부 공지",
         "D-2 시간제취업", "외국인등록증(ARC)", "체류기간 연장", "E-9 사업장 변경", "계절근로자", "근거 {0}건 인용",
         "마지막 탐색 {0} · 하이코리아 공지사항 {1} · 법무부 출입국·외국인정책본부 보도자료 {2}",
         "마지막 탐색 {0} · 하이코리아 공지사항 {1}", "근거 원문 (한국어 공식 문서)", "커뮤니티 근거 (Reddit·X·Threads · 비공식, 공식 규정이 우선)",
         "☎ 1345 (외국인종합안내센터 / Immigration Contact Center) · www.hikorea.go.kr"]


def collect() -> list[str]:
    keys: set[str] = set(EXTRA)
    for p in PAGES:
        c = Collect()
        c.feed(p.read_text(encoding="utf-8"))
        keys |= c.out
        for js in c.js:
            keys |= from_js(js)
    for p in SCRIPTS:
        keys |= from_js(p.read_text(encoding="utf-8"))
    return sorted(k for k in keys if len(k) <= 400)


SYSTEM = ("You localize the UI of K-Stay Guide, a visa/stay Q&A service for foreign workers (E-9) and "
          "students (D-2) in Korea. Translate each Korean UI string into English (en), Vietnamese (vi) and "
          "Simplified Chinese (zh). Keep placeholders like {0} exactly, keep product names (K-Stay, AutoRAG, "
          "Qwen, HiKorea, Reddit, X, Threads), visa codes (E-9, D-2), numbers and symbols (→, ·, ↗, ✓) as is. "
          "Short, natural UI wording. Return JSON {\"items\": [{\"ko\": ..., \"en\": ..., \"vi\": ..., \"zh\": ...}]} "
          "with every input string, in order.")


def translate(batch: list[str]) -> dict:
    out = chat(get_settings().chat_model, [{"role": "system", "content": SYSTEM},
               {"role": "user", "content": json.dumps(batch, ensure_ascii=False)}], json_mode=True)
    return {it["ko"]: [it.get("en", ""), it.get("vi", ""), it.get("zh", "")]
            for it in out.get("items", []) if isinstance(it, dict) and it.get("ko")}


def main():
    keys = collect()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    todo = [k for k in keys if k not in old]
    print(f"{len(keys)} strings, {len(todo)} to translate")
    batches = [todo[i:i + 40] for i in range(0, len(todo), 40)]
    with ThreadPoolExecutor(6) as ex:
        for d in ex.map(translate, batches):
            old.update(d)
    missing = [k for k in todo if k not in old]
    if missing:  # one retry for anything the model dropped
        for d in map(translate, [missing[i:i + 20] for i in range(0, len(missing), 20)]):
            old.update(d)
    final = {k: old[k] for k in keys if k in old}
    OUT.write_text(json.dumps(final, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print(f"wrote {len(final)} / {len(keys)} -> {OUT}")


if __name__ == "__main__":
    main()
