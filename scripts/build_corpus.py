"""Copy the license-clear official files listed in data/sources.yaml into data/corpus/official/."""

import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "official"
OUT = ROOT / "data" / "corpus" / "official"


def main() -> None:
    sources = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text())["sources"]
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = {s["file"] for s in sources}
    for stale in OUT.iterdir():
        if stale.name not in wanted:
            stale.unlink()
    for s in sources:
        src = RAW / s["file"]
        if not src.exists():
            print(f"MISSING {s['file']}")
            continue
        shutil.copy2(src, OUT / s["file"])
        print(f"ok {s['file']}")


if __name__ == "__main__":
    main()
