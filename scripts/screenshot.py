"""Drive the running app in headless Chrome and save screenshots. Used to check the UI.

  uv run python scripts/screenshot.py [url] [outdir]
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
out = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screens")
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True,
                          args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    page = b.new_page(viewport={"width": 1600, "height": 960})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector(".site", timeout=30000)
    page.wait_for_timeout(2500)
    page.screenshot(path=out / "01-start.png")
    page.get_by_role("button", name="Generate", exact=True).click()
    page.wait_for_selector(".finding", timeout=60000)
    page.wait_for_timeout(2500)
    page.screenshot(path=out / "02-court.png")
    page.get_by_role("button", name="Repair: nearest passing variant, keep locks").click()
    page.wait_for_selector(".repair .pick", timeout=60000)
    page.wait_for_timeout(500)
    page.screenshot(path=out / "02b-repair.png")
    page.locator(".repair .pick").first.click()
    page.wait_for_timeout(4000)
    page.screenshot(path=out / "02c-repaired.png")
    page.get_by_role("button", name="Add to compare").click()
    page.locator(".lock").first.click()
    page.get_by_role("button", name="parallel bars", exact=True).first.click()
    page.get_by_role("button", name="Regenerate, keep locks").click()
    page.wait_for_timeout(4000)
    page.screenshot(path=out / "03-develop-locked.png")
    page.get_by_role("button", name="Add to compare").click()
    page.wait_for_timeout(1500)
    page.screenshot(path=out / "04-compare.png")
    print("console errors:", errors or "none")
    b.close()
