"""Playwright UI check: screenshots of both screens at desktop and phone widths, plus one real question.

Usage: uv run python tests/e2e/ui_shots.py [--ask]   (server must be running on :8000)
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "results" / "ui"
BASE = "http://127.0.0.1:8000"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for w, h, tag in ((1440, 900, "desktop"), (390, 844, "phone")):
            page = browser.new_page(viewport={"width": w, "height": h})
            page.on("console", lambda m: errors.append(f"{tag}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"{tag}: {e}"))
            for path, name in (("/app", "qa"), ("/collect", "collect")):
                page.goto(BASE + path, wait_until="domcontentloaded")
                page.wait_for_timeout(2500)
                page.screenshot(path=str(OUT / f"{name}-{tag}.png"), full_page=True)
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                if overflow:
                    errors.append(f"{tag} {path}: horizontal overflow")
            if "--ask" in sys.argv and tag == "desktop":
                page.goto(BASE + "/app", wait_until="domcontentloaded")
                page.locator(".chip").first.click()
                page.get_by_role("button", name="D-2 유학생").click()
                page.locator("#go").click()
                page.wait_for_timeout(1500)
                page.screenshot(path=str(OUT / "qa-loading.png"))
                page.wait_for_selector(".answer-text", timeout=90_000)
                page.wait_for_timeout(500)
                page.screenshot(path=str(OUT / "qa-answer.png"), full_page=True)
                page.locator(".cite[data-mirror]").first.click()
                page.wait_for_selector(".viewer .ln.hit", timeout=10_000)
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / "qa-evidence.png"))
            if tag == "desktop":
                page.goto(BASE + "/collect", wait_until="domcontentloaded")
                page.wait_for_selector("[data-cand], button[data-path]", timeout=15_000)
                first = page.locator("[data-cand]").first if page.locator("[data-cand]").count() else page.locator("button[data-path]").first
                first.click()
                page.wait_for_selector(".viewer .ln", timeout=10_000)
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / "collect-preview.png"))
                page.keyboard.press("Escape")
                page.locator("button[data-path]").nth(1).click()
                page.wait_for_selector(".viewer .ln", timeout=10_000)
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / "archive-preview.png"))
            page.close()
        browser.close()
    print("\n".join(errors) or "no console errors, no overflow")
    print(OUT)


if __name__ == "__main__":
    main()
