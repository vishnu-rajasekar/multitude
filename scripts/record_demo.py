"""Record the demo: a captioned walk through the app, as a video for a website and a poster for a PDF.

  uv run uvicorn multitude.api:app --port 8000          # in another terminal
  uv run --with imageio-ffmpeg python scripts/record_demo.py

Writes to docs/demo/:
  multitude-demo.mp4    H.264, plays in every current browser
  poster.png            one frame, to place in a PDF with a link to the video
  embed.html            the snippet for a website

It drives the real app, so rerunning it after a change gives a true new recording. It has no voice:
captions say what is happening.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
LOT = "3044460100"
SIZE = {"width": 1600, "height": 960}

CAPTION = """
(text) => {
  let c = document.getElementById('demo-caption');
  if (!c) {
    c = document.createElement('div');
    c.id = 'demo-caption';
    c.style.cssText = 'position:fixed;left:50%;bottom:26px;transform:translateX(-50%);z-index:9999;'
      + 'max-width:1100px;padding:10px 18px;border-radius:10px;background:#000000d9;color:#fff;'
      + 'font:500 20px/1.35 system-ui,sans-serif;text-align:center;pointer-events:none';
    document.body.appendChild(c);
  }
  c.textContent = text;
  c.style.display = text ? 'block' : 'none';
}
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td, sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True,
                              args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        ctx = b.new_context(viewport=SIZE, record_video_dir=td, record_video_size=SIZE)
        page = ctx.new_page()

        def say(text: str, ms: int = 3200) -> None:
            page.evaluate(CAPTION, text)
            page.wait_for_timeout(ms)
            page.evaluate(CAPTION, "")  # gone before the page changes

        # Open on a clean first screen; downloading the lot's surroundings is not worth watching.
        page.goto(URL + "#site")
        page.wait_for_selector(".lot-list button", timeout=30000)
        page.evaluate(f"() => fetch('/api/sites/{LOT}/prepare', {{method: 'POST'}})")
        page.wait_for_timeout(2500)
        say("Multitude: from a vacant New York lot to massing options you can defend. "
            "585 vacant R6 and R7 lots, on the city's own data.", 4200)
        page.locator("input.search").fill("1090 ASHFORD")
        page.locator(".lot-list button", has_text="1090 ASHFORD").first.click()
        page.wait_for_selector(".lot-card", timeout=30000)
        say("Pick a lot. Its surroundings download, with where each file came from recorded.")

        page.get_by_role("button", name="Study this lot →").click()
        page.wait_for_selector("table.limits", timeout=30000)
        page.wait_for_timeout(1500)
        say("Rules come from the Zoning Resolution, each with its section. The city's data said FAR "
            "2.43; the law as amended in 2024 says 2.20 here.", 4800)

        page.get_by_role("button", name="Set the brief →").click()
        page.wait_for_selector(".capacity", timeout=10000)
        page.locator("input.target").fill("5000")
        page.get_by_role("button", name="Save brief").click()
        say("Set a target under the legal maximum.", 2200)

        page.get_by_role("button", name="Fill the envelope to this target →").click()
        page.wait_for_selector(".verdict", timeout=60000)
        page.wait_for_timeout(1500)
        say("A recipe fills the zoning envelope to the target. The viewport works like Rhino: "
            "four views, gumball, snaps, a command line.", 4800)

        page.get_by_role("button", name="Add to comparison").click()
        page.wait_for_function(
            "() => document.querySelector('.panel-foot').innerText.includes('In comparison')",
            timeout=60000)

        shown = lambda: page.locator(".option-id").inner_text()  # noqa: E731
        changed = lambda was: page.wait_for_function(  # noqa: E731
            f"() => document.querySelector('.option-id')?.innerText !== {was!r}", timeout=30000)
        was = shown()
        page.locator(".seg.big button", has_text="Court").click()
        page.wait_for_timeout(600)
        page.get_by_role("button", name="Regenerate").click()
        changed(was)
        page.wait_for_timeout(2000)
        say("A courtyard recipe at this size breaks the rules. The tool says which, and why.", 4000)
        repair = page.get_by_role("button", name="Find the smallest change that passes")
        if repair.count():
            repair.click()
            page.wait_for_selector(".repair .link-row", timeout=60000)
            say("Repair tries every nearby variant and offers the smallest change that passes.", 3400)
            was = shown()
            page.locator(".repair .link-row").first.click()
            changed(was)
            page.wait_for_timeout(1500)

        # A verb, then a change of recipe setting: the edit plays again on the new massing.
        cmd = page.locator("input.vp-cmd")
        page.locator(".vp-canvas").click(position={"x": 8, "y": 8})
        was = shown()
        cmd.fill("SelAll")
        cmd.press("Enter")
        page.wait_for_timeout(300)
        cmd.fill("Notch NE 6 6 2")
        cmd.press("Enter")
        changed(was)
        cmd.fill("SelNone")
        cmd.press("Enter")
        page.wait_for_timeout(1500)
        say("Spatial verbs are typed or clicked, and every edit goes in a list you can change.", 3800)
        was = shown()
        slider = page.get_by_label("Storeys", exact=True)
        slider.focus()
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(900)
        page.get_by_role("button", name="Regenerate").click()
        changed(was)
        page.wait_for_timeout(1500)
        say("Change the storeys and press Regenerate: the notch plays again on the new massing.", 3800)
        page.get_by_role("button", name="Add to comparison").click()
        page.wait_for_function(
            "() => (document.querySelector('.panel-foot').innerText.match(/In comparison/) ?? []).length",
            timeout=60000)

        page.get_by_role("button", name="Evaluate →").click()
        page.wait_for_selector("[data-chart='sun-path'] svg path", timeout=30000)
        say("Climate from the weather file: sun path coloured by temperature, wind by season, and "
            "the psychrometric chart.", 4600)
        page.locator("[data-chart='year'] .seg button", has_text="Comfort outdoors").click()
        say("Each column a day, each row an hour: when it is comfortable to be outside.", 3200)

        page.locator(".tabs button", has_text="daylight").click()
        page.wait_for_selector("[data-storey-table] td", timeout=60000)
        page.wait_for_timeout(1200)
        page.screenshot(path=OUT / "poster.png")
        say("Annual daylight in seconds, on a laptop: a room table worked out once, a sky mask for "
            "each window, and the year's sky. On average 3.5 points from strict Radiance.", 5400)
        box = page.locator(".rooms-view canvas").bounding_box()
        if box:
            cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(cx, cy)
            page.mouse.down()
            for i in range(30):
                page.mouse.move(cx + i * 10, cy, steps=2)
                page.wait_for_timeout(30)
            page.mouse.up()
        page.locator(".tabs button", has_text="energy").click()
        say("Heating and cooling for the same rooms, shaded by the same neighbours. Compared with "
            "EnergyPlus on test rooms.", 4200)
        page.locator(".tabs button", has_text="comfort").click()
        say("Hours a room would overheat with no cooling, and how the outdoors feels.", 3600)

        page.get_by_role("button", name="Decide →").click()
        page.wait_for_selector("table.compare", timeout=15000)
        page.wait_for_timeout(1000)
        say("Compare options on the same numbers, then hand over: a decision sheet, .3dm, .glb, or a "
            "bake into Rhino.", 4400)
        say("Every number says what kind of number it is, and nothing goes silently out of date.", 3600)

        video = page.video.path()
        ctx.close()
        b.close()
        from imageio_ffmpeg import get_ffmpeg_exe

        subprocess.run([get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24",
                        "-movflags", "+faststart", str(OUT / "multitude-demo.mp4")], check=True)
    (OUT / "embed.html").write_text(
        '<video controls playsinline preload="metadata" poster="poster.png" width="1600" height="960"\n'
        '       style="width:100%;height:auto" aria-label="Multitude demo, with captions in the picture">\n'
        '  <source src="multitude-demo.mp4" type="video/mp4">\n'
        '  <a href="multitude-demo.mp4">Download the demo video</a>\n'
        '</video>\n')
    for f in sorted(OUT.iterdir()):
        print(f.name, f.stat().st_size // 1024, "kB")


if __name__ == "__main__":
    main()
