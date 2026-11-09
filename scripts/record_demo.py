"""Record the product demo: a short, edited walk through the real app.

  uv run --with pillow --with imageio-ffmpeg python scripts/record_demo.py          # both steps
  uv run --with pillow --with imageio-ffmpeg python scripts/record_demo.py capture  # drive the app
  uv run --with pillow --with imageio-ffmpeg python scripts/record_demo.py render   # edit again

Capture starts its own server on a throwaway project folder (your projects are not touched),
drives the app in Chrome on the GPU, and keeps every painted frame with its time, plus a shot list:
what each shot shows, its caption, how fast it plays and where the camera looks. Waits for the
server are cut out of the shot list, not sped up.

Render edits those frames into docs/demo/multitude-demo.mp4 (1920 x 1080, 30 fps, H.264): the app
filling the frame, a gentle push in only where the page holds still, a short caption on each shot
labelled with its step in the story, a title card at each end. Render alone can be rerun to change
the edit without driving the app again.

Everything shown is the real app doing real work; only the waiting is removed.
"""

from __future__ import annotations

import base64
import bisect
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo"
WORK = Path(os.environ.get("DEMO_WORK", Path(tempfile.gettempdir()) / "multitude-demo-work"))
PORT = 8790
URL = f"http://127.0.0.1:{PORT}/"
LOT = "1016280057"  # 1578 Lexington Avenue, Manhattan (R7-2, C1-5 overlay)
LOT_NAME = "1578 LEXINGTON"
# The app fills the video frame (1920 x 1080), as in the user's reference, the Bonobo demo. Chrome's
# screencast sends frames at the window's size even at DPR 2, so zoomed shots are enlarged.
VIEW = {"width": 1920, "height": 1080}
DPR = 2

# A visible pointer: headless Chrome draws none, and a demo without one is hard to follow.
POINTER = """
(() => {
  const add = () => {
    if (document.getElementById('demo-pointer')) return;
    const p = document.createElement('div');
    p.id = 'demo-pointer';
    p.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2l14 8.2-6.3 1.4L7.4 18z"'
      + ' fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    p.style.cssText = 'position:fixed;left:-40px;top:-40px;z-index:2147483647;pointer-events:none;'
      + 'transform:translate(-3px,-2px);filter:drop-shadow(0 1px 2px #0008)';
    const ring = document.createElement('div');
    ring.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;width:34px;height:34px;'
      + 'margin:-17px 0 0 -17px;border-radius:50%;border:2px solid #ff7a3d;opacity:0;transform:scale(.4)';
    document.body.append(p, ring);
    const move = (e) => { p.style.left = e.clientX + 'px'; p.style.top = e.clientY + 'px'; };
    addEventListener('pointermove', move, true);
    addEventListener('mousemove', move, true);
    addEventListener('pointerdown', (e) => {
      ring.style.left = e.clientX + 'px'; ring.style.top = e.clientY + 'px';
      ring.animate([{opacity: .9, transform: 'scale(.4)'}, {opacity: 0, transform: 'scale(1.2)'}],
                   {duration: 420, easing: 'ease-out'});
    }, true);
  };
  if (document.body) add(); else addEventListener('DOMContentLoaded', add);
})();
"""


# ------------------------------------------------------------------------------------- capture


class Recorder:
    """Keeps painted frames and the shot list. Times are wall-clock seconds, as Chrome stamps
    its frames."""

    def __init__(self, page, cdp, frames_dir: Path):
        self.page, self.cdp, self.dir = page, cdp, frames_dir
        self.frames: list[tuple[float, str]] = []
        self.shots: list[dict] = []
        self.cur: dict | None = None
        self.step: list = [0, ""]  # the story's chapter: number and name
        cdp.on("Page.screencastFrame", self._frame)

    def _frame(self, f):
        name = f"{len(self.frames):05d}.jpg"
        (self.dir / name).write_bytes(base64.b64decode(f["data"]))
        self.frames.append((f["metadata"]["timestamp"], name))
        self.cdp.send("Page.screencastFrameAck", {"sessionId": f["sessionId"]})

    def start(self):
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 95,
                                               "maxWidth": VIEW["width"] * DPR,
                                               "maxHeight": VIEW["height"] * DPR})

    def stop(self):
        self.end()
        self.cdp.send("Page.stopScreencast")

    def rect(self, *targets, pad=16):
        """The box around some elements (selectors or locators), in page pixels."""
        boxes = []
        for t in targets:
            loc = self.page.locator(t) if isinstance(t, str) else t
            b = loc.first.bounding_box()
            if b:
                boxes.append(b)
        if not boxes:
            return None
        x0 = min(b["x"] for b in boxes) - pad
        y0 = min(b["y"] for b in boxes) - pad
        x1 = max(b["x"] + b["width"] for b in boxes) + pad
        y1 = max(b["y"] + b["height"] for b in boxes) + pad
        return [max(0, x0), max(0, y0), min(VIEW["width"], x1), min(VIEW["height"], y1)]

    def chapter(self, name: str):
        """The next step of the story; its number and name sit beside each caption."""
        self.step = [self.step[0] + 1, name]

    def shot(self, caption: str, look=None, speed: float = 1.0, settle: int = 150):
        """Start a shot. `look` is a page rectangle, or None for the whole window."""
        self.page.wait_for_timeout(settle)
        self.end()
        self.cur = {"t0": time.time(), "caption": caption, "speed": speed,
                    "looks": [[time.time(), look]], "step": list(self.step)}

    def look(self, rect):
        if self.cur:
            self.cur["looks"].append([time.time(), rect])

    def faster(self, speed: float):
        """Same shot and caption, played faster from here."""
        if not self.cur:
            return
        c = self.cur
        self.end()
        self.cur = {"t0": time.time(), "caption": c["caption"], "speed": speed,
                    "looks": [], "same": True, "step": c.get("step")}

    def end(self):
        """End the shot: what follows until the next shot is cut out."""
        self.page.wait_for_timeout(1)  # let the last frames arrive
        if self.cur:
            self.cur["t1"] = time.time()
            self.shots.append(self.cur)
            self.cur = None

    def card(self, title: str, sub: str, seconds: float):
        self.end()
        self.shots.append({"card": True, "title": title, "sub": sub, "seconds": seconds})

    def wait(self, ms: int):
        self.page.wait_for_timeout(ms)


def _serve(projects: Path):
    code = ("import sys, uvicorn\nfrom pathlib import Path\nimport multitude.service as s\n"
            f"s.PROJECTS_DIR = Path({str(projects)!r})\n"
            f"uvicorn.run('multitude.api:app', port={PORT}, log_level='warning')\n")
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT)
    import urllib.request
    for _ in range(120):
        try:
            urllib.request.urlopen(URL + "api/health", timeout=1)
            return proc
        except OSError:
            time.sleep(0.5)
    proc.kill()
    raise SystemExit("the server did not start")


def capture() -> None:
    from playwright.sync_api import sync_playwright

    if WORK.exists():
        for f in WORK.glob("frames/*.jpg"):
            f.unlink()
    (WORK / "frames").mkdir(parents=True, exist_ok=True)
    projects = Path(tempfile.mkdtemp(prefix="multitude-demo-projects-"))
    server = _serve(projects)
    try:
        with sync_playwright() as p:
            # Headless Chrome on a Mac draws WebGL with Metal: about 30 painted frames a second.
            b = p.chromium.launch(channel="chrome", headless=True)
            ctx = b.new_context(viewport=VIEW, device_scale_factor=DPR)
            ctx.add_init_script(POINTER)
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            rec = Recorder(page, cdp, WORK / "frames")
            try:
                script(page, rec)
            except Exception:
                page.screenshot(path=WORK / "failed.png")
                print("failed; the page at that moment:", WORK / "failed.png")
                raise
            rec.stop()
            b.close()
            (WORK / "shots.json").write_text(json.dumps({"frames": rec.frames, "shots": rec.shots,
                                                         "view": VIEW, "dpr": DPR}))
            print(f"captured {len(rec.frames)} frames, {len(rec.shots)} shots")
    finally:
        server.kill()


def script(page, rec: Recorder) -> None:
    """The demo itself: what is shown, in order."""
    page.goto(URL + "#site")
    page.wait_for_selector(".lot-list button", timeout=60000)
    page.evaluate(f"() => fetch('/api/sites/{LOT}/prepare', {{method: 'POST'}})")
    page.wait_for_timeout(3000)
    mouse = page.mouse

    def glide(target, steps=28, click=False):
        loc = page.locator(target) if isinstance(target, str) else target
        # To the middle: the panel's footer would cover something scrolled only just into view.
        loc.first.evaluate("e => { const r = e.getBoundingClientRect();"
                           " if (r.top < 60 || r.bottom > innerHeight - 90)"
                           " e.scrollIntoView({block: 'center'}) }")
        page.wait_for_timeout(250)
        b = loc.first.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        mouse.move(x, y, steps=steps)
        if click:
            page.wait_for_timeout(120)
            mouse.click(x, y)
        return x, y

    def drag_slider(label, values):
        slider = page.get_by_label(label, exact=True) if isinstance(label, str) else label
        sb = slider.bounding_box()
        lo, hi = (float(slider.get_attribute(k) or d) for k, d in (("min", 1), ("max", 12)))
        at = lambda v: sb["x"] + 8 + (sb["width"] - 16) * (v - lo) / (hi - lo)  # noqa: E731
        y = sb["y"] + sb["height"] / 2
        now = float(slider.input_value())
        mouse.move(at(now), y, steps=20)
        mouse.down()
        for v in values:
            n = max(6, min(30, round(abs(v - now) * 5)))
            for i in range(1, n + 1):
                mouse.move(at(now + (v - now) * i / n), y, steps=1)
                page.wait_for_timeout(40)
            now = v
        mouse.up()

    def typed(text, delay=45):
        cmd = page.locator("input.vp-cmd")
        cmd.focus()
        page.keyboard.type(text, delay=delay)
        page.wait_for_timeout(120)
        page.keyboard.press("Enter")
        page.wait_for_timeout(160)
        # Let the model catch up, as a person would watch it do.
        page.wait_for_function("() => !document.body.innerText.includes('saving…')", timeout=30000)
        if os.environ.get("DEMO_DEBUG"):
            print(f"{text:>16} | {page.locator('.vp-line label').inner_text()!r}"
                  f" | {page.locator('.vp-last').inner_text()!r}")

    rec.start()
    mouse.move(700, 450)
    shown = lambda: page.locator(".option-id").inner_text()  # noqa: E731

    def changed(was, timeout=60000):
        page.wait_for_function(f"() => document.querySelector('.option-id')?.innerText !== {was!r}",
                               timeout=timeout)

    def pin():
        """Add the shown option to the comparison; it joins with its studies run (cut out)."""
        glide(page.get_by_role("button", name="Add to comparison"), click=True)
        rec.end()
        page.wait_for_function(
            "() => document.querySelector('.panel-foot').innerText.includes('In comparison')",
            timeout=180000)

    rec.card("1578 Lexington Avenue", "What can we build on this corner lot, and how good is it?", 3.2)

    # 1. Find a lot. The map's flight to the lot is cut out.
    rec.chapter("Find a lot")
    rec.shot("Every vacant R6 and R7 lot in New York")
    rec.wait(1000)
    glide("input.search", click=True)
    page.keyboard.type(LOT_NAME, delay=60)
    rec.wait(600)
    glide(page.locator(".lot-list button", has_text=LOT_NAME), click=True)
    rec.end()
    page.wait_for_selector(".lot-card", timeout=30000)
    page.wait_for_timeout(3500)
    rec.shot("A corner lot on Lexington Avenue: 1,909 m², zoned R7-2")
    rec.wait(2600)

    # 2. Read the rules.
    glide(page.get_by_role("button", name="Study this lot →"), click=True)
    rec.end()
    page.wait_for_selector("table.limits", timeout=60000)
    page.wait_for_timeout(3000)
    rec.chapter("Read the rules")
    rec.shot("What the zoning allows, each limit cited to the law")
    rec.wait(2800)
    uap = page.get_by_role("button", name="With affordable housing (UAP)")
    if uap.count():
        rec.shot("With affordable homes: more floor area, a taller envelope")
        glide(uap, click=True)
        rec.wait(2400)
        glide(page.get_by_role("button", name="Standard"), click=True)
        rec.wait(700)

    # 3. Set the brief.
    glide(page.get_by_role("button", name="Set the brief →"), click=True)
    rec.end()
    page.wait_for_selector(".capacity", timeout=10000)
    page.wait_for_timeout(600)
    rec.chapter("Set the brief")
    rec.shot("Aim for 5,000 m², about 57 homes, under the legal maximum",
             look=rec.rect(".capacity", "input.target", pad=60))
    drag_slider(page.locator("input.target"), [5000])
    glide(page.get_by_role("button", name="Save brief"), click=True)
    rec.wait(500)
    glide(page.get_by_role("button", name="Fill the envelope to this target →"), click=True)
    rec.end()
    page.wait_for_selector(".verdict", timeout=120000)
    page.wait_for_timeout(2500)

    # 4. A first massing.
    rec.chapter("First massing")
    rec.shot("The envelope filled to the target: every check passes")
    rec.wait(2600)
    rec.shot("Keep it as option A")
    pin()

    # 5. Shape it: a court, too big, the smallest fix, a verb, a recipe change.
    rec.chapter("Shape it")
    rec.shot("Try a courtyard instead, for light and air")
    glide(page.locator(".seg.big button", has_text="Court"), click=True)
    rec.wait(900)
    drag_slider("Depth", [9])  # 9 m wings leave a court wider than the 12 m minimum
    drag_slider("Storeys", [10, 8])
    rec.wait(400)
    was = shown()
    glide(page.get_by_role("button", name="Regenerate"), click=True)
    rec.end()
    changed(was)
    page.wait_for_timeout(1800)
    repair = page.get_by_role("button", name="Find the smallest change that passes")
    if repair.count():
        rec.shot("Too big: it names the broken rules and finds the smallest fix")
        rec.wait(1800)
        glide(repair, click=True)
        rec.end()
        page.wait_for_selector(".repair .note", timeout=120000)
        page.wait_for_timeout(800)
        rec.shot("Too big: it names the broken rules and finds the smallest fix")
        rec.wait(1600)
        if page.locator(".repair .link-row").count():
            was = shown()
            glide(page.locator(".repair .link-row").first, click=True)
            rec.end()
            changed(was)
            page.wait_for_timeout(1500)
            rec.shot("Too big: it names the broken rules and finds the smallest fix")
            rec.wait(1500)
    rec.shot("Open the corner with an operative verb, typed like a Rhino command")
    wing = page.locator(".mass", has_text="court.wing.E1").first
    if not wing.count():
        wing = page.locator(".mass").first
    glide(wing, click=True)
    rec.wait(500)
    typed("Notch")
    top = page.locator(".vp-host").bounding_box()
    # Point around the plan in the Top view: the ghost follows the corner pointed at.
    cx, cy = top["x"] + top["width"] * 0.25, top["y"] + top["height"] * 0.27
    for dx, dy in [(0.1, -0.1), (-0.1, -0.1), (-0.1, 0.1), (0.1, 0.1)]:
        mouse.move(cx + dx * top["width"], cy + dy * top["height"], steps=24)
        rec.wait(450)
    was = shown()
    typed("NE")  # the corner by name, as Rhino takes an option typed at the prompt
    page.keyboard.press("Enter")
    rec.end()
    changed(was)
    typed("SelNone")
    page.wait_for_timeout(1200)
    rec.shot("Open the corner with an operative verb, typed like a Rhino command")
    rec.wait(1400)
    rec.shot("Change the recipe, one storey lower: the notch is kept")
    now = float(page.get_by_label("Storeys", exact=True).input_value())
    drag_slider("Storeys", [now - 1])
    rec.wait(400)
    was = shown()
    glide(page.get_by_role("button", name="Regenerate"), click=True)
    rec.end()
    changed(was)
    page.wait_for_timeout(1500)
    rec.shot("Change the recipe, one storey lower: the notch is kept")
    rec.wait(1800)
    rec.shot("Keep it as option B")
    pin()

    # 6. Test it: daylight, windows, the European standard, the wall, heating.
    page.get_by_role("button", name="Evaluate →").click()
    page.wait_for_selector(".tabs", timeout=60000)
    page.locator(".tabs button", has_text="daylight").click()
    page.wait_for_selector("[data-storey-table] td", timeout=180000)
    page.wait_for_selector(".rooms-view canvas", timeout=60000)
    page.wait_for_timeout(1500)
    rec.chapter("Test it")
    rec.shot("Annual daylight in every room, close to a full Radiance run")
    rec.wait(2000)
    cut = page.get_by_label("Cut at storey")
    if cut.count():
        lo, hi = float(cut.get_attribute("min")), float(cut.get_attribute("max"))
        drag_slider(cut, [lo + 1, hi])
    rec.wait(600)
    hero = page.locator(".hero-row").first
    before = hero.inner_text()
    rec.shot("Ribbon windows instead: the light follows")
    glide(page.locator("[data-glazing]").get_by_role("button", name="Ribbon"), click=True)
    rec.end()
    page.wait_for_function("(b) => document.querySelector('.hero-row')?.innerText !== b",
                           arg=before, timeout=180000)
    page.wait_for_timeout(1500)
    rec.shot("Ribbon windows instead: the light follows")
    rec.wait(2200)
    rec.shot("The European standard too: view out, sunlight and glare, room by room")
    glide(page.get_by_role("button", name="Europe (EN 17037, EN 16798-1)"), click=True)
    page.wait_for_selector("[data-en-parts]", timeout=60000)
    for name in ("View out", "Sunlight", "Glare"):
        glide(page.get_by_role("button", name=name, exact=True), click=True)
        rec.wait(1500)
    rec.end()
    glide(page.locator(".tabs button", has_text="facade"), click=True)
    rec.end()
    page.wait_for_selector(".facade-section", timeout=60000)
    page.wait_for_timeout(1200)
    rec.shot("Choose the wall: a masonry cavity, its U-values and cold-spot checks")
    rec.wait(1200)
    glide(page.locator("[data-envelope]").get_by_role("button", name="Masonry cavity"), click=True)
    rec.end()
    page.wait_for_function(
        "() => document.querySelector('.facade-section')?.textContent.includes('Masonry cavity')",
        timeout=180000)
    page.wait_for_function("() => !document.body.innerText.includes('updating')", timeout=180000)
    page.wait_for_timeout(800)
    rec.shot("Choose the wall: a masonry cavity, its U-values and cold-spot checks")
    rec.wait(2400)
    glide(page.locator(".tabs button", has_text="energy"), click=True)
    rec.end()
    page.wait_for_function("() => !document.body.innerText.includes('updating')", timeout=180000)
    page.wait_for_timeout(2000)
    rec.shot("Heating and cooling with that wall and those windows, room by room")
    rec.wait(2600)

    # 7. Decide. The new windows and wall changed the brief, so both options are studied again
    # with them; the app does that on opening the comparison (cut out).
    page.get_by_role("button", name="Decide →").click()
    rec.end()
    page.wait_for_selector("table.compare", timeout=30000)
    page.reload()
    page.wait_for_function("() => document.querySelectorAll('table.compare th a, table.compare"
                           " thead th').length >= 2 && document.querySelector('table.compare')"
                           ".innerText.includes('kWh')", timeout=300000)
    page.wait_for_timeout(1500)
    rec.chapter("Decide")
    rec.shot("A and B on the same numbers: area, homes, sun, daylight, heating",
             look=rec.rect("table.compare", pad=40))
    rec.wait(3400)
    rec.shot("Hand over to Rhino as a .3dm, or a decision sheet with every source")
    with page.expect_download(timeout=60000):
        glide(page.get_by_role("button", name="Download .3dm"), click=True)
    rec.wait(2200)

    # 8. Or model it yourself, as in Rhino, on a fresh project on the same lot. Lot
    # coordinates: x along the lot's long side, 0 to 60.4 m; y across it, 0 to 31.6 m. Both
    # shapes stay inside the lot and under the 18.6 m base height.
    rec.end()
    pid = page.evaluate(
        "async (lot) => (await fetch('/api/projects', {method: 'POST', headers: {'Content-Type':"
        " 'application/json'}, body: JSON.stringify({name: 'model', site_bbl: lot})})"
        ".then((r) => r.json())).id", LOT)
    page.goto(f"{URL}?pid={pid}#design")
    page.wait_for_selector(".vp-canvas", timeout=60000)
    page.wait_for_timeout(2500)
    typed("Perspective")
    typed("ZE")  # the lot fills the view
    page.wait_for_timeout(800)
    rec.chapter("Or model it yourself")
    rec.shot("Model as in Rhino, on the lot: command line, snaps, construction planes")
    # Right-drag down, as in Rhino: the view tilts to look more from above, over the neighbours.
    host = page.locator(".vp-host").bounding_box()
    hx, hy = host["x"] + host["width"] * 0.45, host["y"] + host["height"] * 0.4
    mouse.move(hx, hy, steps=20)
    mouse.down(button="right")
    for i in range(1, 25):
        mouse.move(hx + i * 0.6, hy + i * 2.2, steps=1)
        page.wait_for_timeout(30)
    mouse.up(button="right")
    rec.wait(500)
    typed("Polyline")
    for q in ["6,9", "26,9", "26,23", "6,23"]:
        typed(q, delay=35)
    rec.wait(400)
    typed("c")  # the underlined letter of Close
    typed("ExtrudeCrv")
    typed("18")
    page.wait_for_timeout(800)
    rec.shot("Real solids: twist and bend, with exact floor areas and checks")
    typed("SelLast")
    typed("Twist")
    typed("16,16,0", delay=30)
    typed("16,16,18", delay=30)
    typed("25")
    page.wait_for_timeout(1500)
    typed("SelNone")
    typed("Box")
    for q in ["38,7", "@12,18", "15"]:
        typed(q, delay=30)
    page.wait_for_function("() => document.querySelectorAll('.mass').length >= 2", timeout=30000)
    page.wait_for_timeout(600)
    glide(page.locator(".mass").last, click=True)
    page.wait_for_timeout(400)
    typed("Bend")
    page.wait_for_timeout(300)
    typed("44,16,0", delay=30)  # an upright spine through the slab
    typed("44,16,15", delay=30)
    typed("47,16,10", delay=30)  # bent away from the twisted block, toward the lot's far side
    page.wait_for_timeout(1500)
    typed("SelNone")
    typed("ZE")  # both shapes on the whole lot
    rec.wait(2600)
    rec.card("Multitude", "From a vacant lot to a tested design. Every number cited.", 3.0)


# --------------------------------------------------------------------------------------- render

W, H, FPS = 1920, 1080, 30
WIN_W, WIN_H = W, H  # the app fills the frame; captions sit over its foot
WIN_X, WIN_Y = 0, 0
RADIUS = 0
EASE = 0.9  # seconds for the camera to move
ZOOM = 1.25  # the closest the camera goes
FONT_DIR = ROOT / "web" / "node_modules" / "@fontsource" / "geist-sans" / "files"
BG_TOP, BG_BOTTOM = (22, 22, 27), (11, 11, 14)
ACCENT = (255, 106, 51)


def _font(weight: int, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONT_DIR / f"geist-sans-latin-{weight}-normal.woff"), size)


def _smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


def _stage():
    """The ground and the window's shadow, drawn once."""
    from PIL import Image, ImageDraw, ImageFilter
    g = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(g)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM, strict=True)))
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rounded_rectangle([WIN_X, WIN_Y + 14, WIN_X + WIN_W, WIN_Y + WIN_H + 14],
                                         RADIUS, fill=150)
    sh = sh.filter(ImageFilter.GaussianBlur(28))
    g.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), sh)
    return g


def _region(look, view) -> tuple[float, float, float, float]:
    """The part of the stage the camera shows, 16:9, for a page rectangle (or the whole)."""
    if not look:
        return (0.0, 0.0, float(W), float(H))
    sx = WIN_W / view["width"]
    x0, y0, x1, y1 = look
    x0, x1 = WIN_X + x0 * sx, WIN_X + x1 * sx
    y0, y1 = WIN_Y + y0 * sx, WIN_Y + y1 * sx
    w, h = (x1 - x0) * 1.08, (y1 - y0) * 1.08 + 70  # room for the caption
    w = max(w, h * W / H, W / ZOOM)  # a gentle push in at most: frames are enlarged
    h = w * H / W
    if w >= W:
        return (0.0, 0.0, float(W), float(H))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 30
    cx = min(max(cx, w / 2), W - w / 2)
    cy = min(max(cy, h / 2), H - h / 2)
    return (cx - w / 2, cy - h / 2, w, h)


def _lerp(a, b, t):
    return tuple(p + (q - p) * t for p, q in zip(a, b, strict=True))


def render() -> None:
    from imageio_ffmpeg import get_ffmpeg_exe
    from PIL import Image, ImageDraw, ImageFilter

    data = json.loads((WORK / "shots.json").read_text())
    frames = data["frames"]
    view = data["view"]
    times = [t for t, _ in frames]
    stage = _stage()
    cap_font = _font(500, 30)
    step_font = _font(600, 20)
    title_font, sub_font = _font(600, 92), _font(400, 34)

    # Lay the shots end to end, with the camera's keys in output time.
    plan = []  # (out_start, out_end, shot)
    keys = []  # (out_time, region)
    u = 0.0
    for s in data["shots"]:
        if s.get("card"):
            plan.append((u, u + s["seconds"], s))
            keys.append((u, (0.0, 0.0, float(W), float(H))))
            u += s["seconds"]
            continue
        dur = (s["t1"] - s["t0"]) / s["speed"]
        if dur <= 0.05:
            continue
        for t, look in s["looks"]:
            keys.append((u + max(0.0, t - s["t0"]) / s["speed"], _region(look, view)))
        plan.append((u, u + dur, s))
        u += dur
    total = u
    keys.sort(key=lambda k: k[0])

    def camera(t):
        """Walk the keys: at each one the camera eases from where it is to the new region."""
        pos = keys[0][1]
        for i, (kt, reg) in enumerate(keys):
            if kt > t:
                break
            nxt = keys[i + 1][0] if i + 1 < len(keys) else math.inf
            if t < kt + EASE and t < nxt:
                return _lerp(pos, reg, _smooth((t - kt) / EASE))
            end_t = min(kt + EASE, nxt)
            pos = _lerp(pos, reg, _smooth((end_t - kt) / EASE))
        return pos

    cache: dict[str, Image.Image] = {}

    def source(name):
        if name not in cache:
            if len(cache) > 6:
                cache.clear()
            cache[name] = Image.open(WORK / "frames" / name).convert("RGB")
        return cache[name]

    def window_frame(s, t_out, out_start):
        src_t = s["t0"] + (t_out - out_start) * s["speed"]
        i = max(0, bisect.bisect_right(times, src_t) - 1)
        return source(frames[i][1])

    def compose(img, region):
        """The stage with the app's frame in its window, seen through the camera."""
        rx, ry, rw, rh = region
        k = W / rw
        out = stage.crop((round(rx), round(ry), round(rx + rw), round(ry + rh))).resize((W, H))
        # The window in output pixels.
        wx0, wy0 = (WIN_X - rx) * k, (WIN_Y - ry) * k
        wx1, wy1 = (WIN_X + WIN_W - rx) * k, (WIN_Y + WIN_H - ry) * k
        vx0, vy0, vx1, vy1 = max(0, wx0), max(0, wy0), min(W, wx1), min(H, wy1)
        if vx1 <= vx0 or vy1 <= vy0:
            return out
        fx = img.width / (wx1 - wx0)
        fy = img.height / (wy1 - wy0)
        crop = img.crop((round((vx0 - wx0) * fx), round((vy0 - wy0) * fy),
                         round((vx1 - wx0) * fx), round((vy1 - wy0) * fy)))
        part = crop.resize((round(vx1 - vx0), round(vy1 - vy0)), Image.LANCZOS)
        mask = Image.new("L", part.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [wx0 - vx0, wy0 - vy0, wx1 - vx0 - 1, wy1 - vy0 - 1], RADIUS * k, fill=255)
        out.paste(part, (round(vx0), round(vy0)), mask if RADIUS else None)
        return out

    def caption(out, text, alpha, step=None):
        if not text or alpha <= 0:
            return out
        d = ImageDraw.Draw(out)
        tag = f"{step[0]}  {step[1].upper()}" if step and step[0] else ""
        tagw = d.textlength(tag, font=step_font) + 28 if tag else 0
        tw = d.textlength(text, font=cap_font) + tagw
        pw, ph = tw + 56, 62
        x0, y0 = (W - pw) / 2, H - ph - 34
        box = (round(x0), round(y0), round(x0 + pw), round(y0 + ph))
        under = out.crop(box).filter(ImageFilter.GaussianBlur(14))
        tint = Image.new("RGB", under.size, (16, 16, 20))
        pill = Image.blend(under, tint, 0.72)
        m = Image.new("L", under.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, under.width - 1, under.height - 1], ph / 2,
                                            fill=round(255 * alpha))
        out.paste(pill, box[:2], m)
        layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.ellipse([x0 + 24, y0 + ph / 2 - 4, x0 + 32, y0 + ph / 2 + 4], fill=(*ACCENT, round(255 * alpha)))
        if tag:
            ld.text((x0 + 42, y0 + ph / 2 + 1), tag, font=step_font, fill=(*ACCENT, round(255 * alpha)),
                    anchor="lm")
        ld.text((x0 + 42 + tagw, y0 + ph / 2), text, font=cap_font,
                fill=(244, 244, 247, round(255 * alpha)), anchor="lm")
        out.paste(layer, (0, 0), layer)
        return out

    def card(s, t):
        out = stage.copy()
        d = ImageDraw.Draw(out)
        a = _smooth(min(t / 0.5, (s["seconds"] - t) / 0.5, 1.0))
        c = lambda v: tuple(round(x * a + y * (1 - a)) for x, y in zip(v, BG_TOP, strict=True))  # noqa: E731
        left = W / 2 - d.textlength(s["title"], font=title_font) / 2
        d.rectangle([left - 4, H / 2 - 112, left + 18, H / 2 - 90], fill=c(ACCENT))
        d.text((W / 2, H / 2 - 30), s["title"], font=title_font, fill=c((246, 246, 248)), anchor="mm")
        d.text((W / 2, H / 2 + 52), s["sub"], font=sub_font, fill=c((160, 160, 170)), anchor="mm")
        return out

    OUT.mkdir(parents=True, exist_ok=True)
    mp4 = OUT / "multitude-demo.mp4"
    ff = subprocess.Popen(
        [get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow",
         "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)],
        stdin=subprocess.PIPE)
    n = math.ceil(total * FPS)
    poster_at = None
    j = 0
    for f in range(n):
        t = f / FPS
        while j + 1 < len(plan) and plan[j][1] <= t:
            j += 1
        a, b, s = plan[j]
        if s.get("card"):
            img = card(s, t - a)
        else:
            img = compose(window_frame(s, t, a), camera(t))
            # Captions fade in at the start of a new caption and out at its end.
            first = not s.get("same")
            last = j + 1 >= len(plan) or not plan[j + 1][2].get("same")
            fade_in = (t - a) / 0.3 if first else 1.0
            fade_out = (b - t) / 0.3 if last else 1.0
            img = caption(img, s["caption"], _smooth(min(fade_in, fade_out, 1.0)), s.get("step"))
            if poster_at is None and "daylight" in s["caption"] and t - a > 1.5:
                poster_at = f
                img.save(OUT / "poster.png")
        ff.stdin.write(img.tobytes())
        if f % (FPS * 10) == 0:
            print(f"  {t:5.1f} s of {total:.1f}")
    ff.stdin.close()
    ff.wait()
    (OUT / "embed.html").write_text(
        '<video controls playsinline preload="metadata" poster="poster.png" width="1920" height="1080"\n'
        '       style="width:100%;height:auto" aria-label="Multitude demo, with captions in the picture">\n'
        '  <source src="multitude-demo.mp4" type="video/mp4">\n'
        '  <a href="multitude-demo.mp4">Download the demo video</a>\n'
        '</video>\n')
    print(f"{mp4.relative_to(ROOT)}: {total:.1f} s, {mp4.stat().st_size // 1024} kB")


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step in ("capture", "all"):
        capture()
    if step in ("render", "all"):
        render()
