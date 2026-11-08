"""Drive the running app in headless Chrome through every page and save screenshots.

Hard assertions, so this is a check and not only pictures:
  - every page's canvas (map) has real size: a collapsed map passes every text check;
  - picking a lot shows its zoning; starting a study lands on Rules with limits listed;
  - reload restores the same study, page and option (pid and page are in the URL);
  - an explore pick never inherits locks or edits;
  - changing the storeys or the floor height keeps the verbs, and they follow;
  - recipe settings preview until Regenerate; several passages and lowered sides at once;
  - the wheel only ever zooms; rotation has no stop; Home steps back; nothing covers a view title;
  - dragging an object moves it; Draw keeps the massing, and it can be modelled on and regenerated;
  - the mouse works: gumball drags land on the grid, drawn corners too, a right click repeats;
  - an edit answers within a second, with the sun study following by itself;
  - no console errors anywhere.

  uv run python scripts/screenshot.py [url] [outdir]
"""
# ruff: noqa: E501 -- long lines here are JavaScript run in the page, kept whole to stay readable.

import math
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
out = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screens")
out.mkdir(parents=True, exist_ok=True)
LOT = "3044460100"  # 1090 Ashford Street, the L-shaped demo lot


def canvas_size(page):
    return page.evaluate("() => { const m = document.querySelector('.canvas .map');"
                         " return m ? [m.clientWidth, m.clientHeight] : [0, 0] }")


def assert_map(page, where):
    size = canvas_size(page)
    assert size[0] > 300 and size[1] > 300, f"{where}: map is not visible: {size}"


def check_undo_inside_commands(page, url):
    """v1.0.1, as in Rhino: Undo inside a command takes back the last input only, never the
    change made before the command (the user's own example: a polyline point)."""
    pid = page.evaluate(
        "async (lot) => (await fetch('/api/projects', {method: 'POST', headers: {'Content-Type':"
        " 'application/json'}, body: JSON.stringify({name: 'undo inside', site_bbl: lot})})"
        ".then((r) => r.json())).id", LOT)
    page.goto(f"{url}?pid={pid}#design")
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(1200)
    cmd = page.locator("input.vp-cmd")
    masses = ("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) =>"
              " j.project.selected ? j.project.options[j.project.selected].masses.length : 0)")

    def typed(*words):
        for t in words:
            cmd.fill(t)
            cmd.press("Enter")
            page.wait_for_timeout(120)

    def prompt():
        return page.locator(".vp-line label").inner_text()

    typed("Box", "2,2", "@8,8", "6")
    page.wait_for_function(f"() => ({masses})('{pid}').then((n) => n === 1)", timeout=30000)
    # Polyline: three points, then Ctrl+Z leaves two; the box made before is untouched.
    typed("Polyline", "30,0", "40,0", "40,10")
    assert "(3 so far)" in prompt(), prompt()
    assert page.locator(".vp-line .vp-opt", has_text="Undo").count() == 1, "no Undo option shown"
    cmd.focus()
    page.keyboard.press("Control+z")
    page.wait_for_timeout(150)
    assert "(2 so far)" in prompt(), f"Ctrl+Z did not remove only the last point: {prompt()}"
    typed("Undo")
    assert "(1 so far)" in prompt(), f"typed Undo did not remove the last point: {prompt()}"
    page.locator(".vp-line .vp-opt", has_text="Undo").click()
    page.wait_for_timeout(150)
    assert "Start of polyline" in prompt(), prompt()
    page.keyboard.press("Control+z")  # nothing left to take back: the model must not change
    page.wait_for_timeout(400)
    assert page.evaluate(masses, pid) == 1, "Undo inside a command stepped the model back"
    page.keyboard.press("Escape")
    # Copy: two copies placed, Undo inside the command takes back only the second.
    typed("SelAll", "Copy", "0,0", "@20,0", "@40,0")
    page.wait_for_function(f"() => ({masses})('{pid}').then((n) => n === 3)", timeout=30000)
    cmd.focus()
    page.keyboard.press("Control+z")
    page.wait_for_function(f"() => ({masses})('{pid}').then((n) => n === 2)", timeout=30000)
    assert "copy to" in prompt().lower(), f"Copy ended after Undo: {prompt()}"
    typed("")  # Enter finishes Copy
    page.wait_for_timeout(600)
    assert page.evaluate(masses, pid) == 2, "finishing Copy changed the count"
    print("Undo inside a command takes back only its last input (Polyline, Copy)")


def check_curves(page, url):
    """v1.0.1, as in Rhino: drawing commands make curves that stay in the model; ExtrudeCrv makes
    a mass from a closed curve and keeps the curve; transforms and Delete act on curves."""
    pid = page.evaluate(
        "async (lot) => (await fetch('/api/projects', {method: 'POST', headers: {'Content-Type':"
        " 'application/json'}, body: JSON.stringify({name: 'curves', site_bbl: lot})})"
        ".then((r) => r.json())).id", LOT)
    page.goto(f"{url}?pid={pid}#design")
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(1200)
    cmd = page.locator("input.vp-cmd")
    model = ("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => {"
             " const o = j.project.selected ? j.project.options[j.project.selected] : null;"
             " return o ? {masses: o.masses.map((m) => [m.id, m.floors, m.base_m]),"
             " curves: o.curves.map((c) => [c.id, c.closed, c.points.length, !!c.circle])}"
             " : {masses: [], curves: []} })")

    def typed(*words):
        for t in words:
            cmd.fill(t)
            cmd.press("Enter")
            page.wait_for_timeout(120)

    def wait_for(test, what):
        for _ in range(100):
            m = page.evaluate(model, pid)
            if test(m):
                return m
            page.wait_for_timeout(150)
        raise AssertionError(f"{what}: {page.evaluate(model, pid)}")

    typed("SelNone", "ExtrudeCrv")
    assert "Select closed curves" in page.locator(".vp-line label").inner_text()
    page.keyboard.press("Escape")
    typed("Polyline", "0,0", "12,0", "12,10", "0,10")
    page.locator(".vp-line .vp-opt", has_text="Close").click()
    m = wait_for(lambda m: len(m["curves"]) == 1, "Polyline with Close did not make a curve")
    assert m["curves"][0][1:3] == [True, 4] and m["masses"] == [], m
    typed("ExtrudeCrv", "9")  # the new curve is selected, as in Rhino; 9 m is 3 storeys
    m = wait_for(lambda m: len(m["masses"]) == 1, "ExtrudeCrv did not make a mass")
    assert m["masses"][0][1:] == [3, 0.0] and len(m["curves"]) == 1, f"curve not kept: {m}"
    typed("Line", "20,0", "30,0")
    typed("Polyline", "20,5", "30,5", "30,9", "")  # Enter ends an open polyline
    typed("Rectangle", "40,0", "@6,4")
    typed("Circle", "60,5", "3")
    m = wait_for(lambda m: len(m["curves"]) == 5, "Line, Polyline, Rectangle, Circle")
    kinds = [c[1:] for c in m["curves"]]
    assert kinds[1] == [False, 2, False] and kinds[2] == [False, 3, False], kinds
    assert kinds[3] == [True, 4, False] and kinds[4] == [True, 32, True], kinds
    typed("SelCrv", "Delete")
    wait_for(lambda m: m["curves"] == [] and len(m["masses"]) == 1, "Delete did not remove the curves")
    print("curves are objects: Line, Polyline, Rectangle, Circle, ExtrudeCrv, SelCrv, Delete")


def check_cplanes(page, url):
    """v1.0.1, as in Rhino: each view has its own construction plane; drawing and typed points use
    the active view's plane; CPlane Elevation, 3Point and Previous change it."""
    pid = page.evaluate(
        "async (lot) => (await fetch('/api/projects', {method: 'POST', headers: {'Content-Type':"
        " 'application/json'}, body: JSON.stringify({name: 'cplanes', site_bbl: lot})})"
        ".then((r) => r.json())).id", LOT)
    page.goto(f"{url}?pid={pid}#design")
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(1200)
    cmd = page.locator("input.vp-cmd")
    last_z = ("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => {"
              " const o = j.project.selected ? j.project.options[j.project.selected] : null;"
              " const c = o?.curves.at(-1); return c ? [o.curves.length,"
              " Math.min(...c.points.map((q) => q[2])), Math.max(...c.points.map((q) => q[2]))] : [0] })")

    def typed(*words):
        for t in words:
            cmd.fill(t)
            cmd.press("Enter")
            page.wait_for_timeout(150)

    def rect_z(n):
        for _ in range(100):
            r = page.evaluate(last_z, pid)
            if r[0] == n:
                return [round(r[1], 6), round(r[2], 6)]
            page.wait_for_timeout(150)
        raise AssertionError(f"curve {n} never arrived: {page.evaluate(last_z, pid)}")

    def plane():
        return page.locator(".vp-status button", has_text="CPlane:").inner_text()

    typed("Top", "Rectangle", "0,0", "@6,4")
    assert rect_z(1) == [0, 0], "Top view: the rectangle should lie flat at 0"
    typed("Front", "Rectangle", "0,0", "@6,4")
    assert rect_z(2) == [0, 4], "Front view: the rectangle should stand up 4 m"
    assert "Front" in plane(), plane()
    typed("Top", "CPlane", "Elevation", "3", "Rectangle", "0,0", "@5,5")
    assert rect_z(3) == [3, 3], "CPlane Elevation 3: the rectangle should lie at 3 m"
    assert "raised 3" in plane(), plane()
    typed("CPlane", "Previous", "Rectangle", "0,0", "@5,5")
    assert rect_z(4) == [0, 0], "CPlane Previous: back on the ground"
    typed("CPlane", "3Point", "0,0", "10,0", "0,0,10", "Rectangle", "0,0", "@4,3")
    assert rect_z(5) == [0, 3], "CPlane 3Point upright: the rectangle should stand 3 m"
    assert "3Point" in plane(), plane()
    typed("CPlane", "Lot", "4View")
    print("construction planes per view: Top, Front, Elevation, Previous, 3Point, Lot")


def check_option_letters(page, url):
    """v1.0.1, as in Rhino: each prompt option has an underlined letter; typing it and pressing
    Enter chooses the option. Planar starts off. Puncture takes an alignment and an angle."""
    pid = page.evaluate(
        "async (lot) => (await fetch('/api/projects', {method: 'POST', headers: {'Content-Type':"
        " 'application/json'}, body: JSON.stringify({name: 'letters', site_bbl: lot})})"
        ".then((r) => r.json())).id", LOT)
    page.goto(f"{url}?pid={pid}#design")
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(1200)
    cmd = page.locator("input.vp-cmd")
    last = ("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => {"
            " const o = j.project.selected ? j.project.options[j.project.selected] : null;"
            " return o ? {edit: o.edits.at(-1), curves: o.curves.map((c) => c.closed)} : null })")

    def typed(*words):
        for t in words:
            cmd.fill(t)
            cmd.press("Enter")
            page.wait_for_timeout(120)

    def wait_for(test, what):
        for _ in range(100):
            m = page.evaluate(last, pid)
            if m and test(m):
                return m
            page.wait_for_timeout(150)
        raise AssertionError(f"{what}: {page.evaluate(last, pid)}")

    planar = page.locator(".vp-status button", has_text="Planar")
    assert "on" not in (planar.get_attribute("class") or ""), "Planar should start off, as in Rhino"
    typed("Polyline", "0,0", "12,0", "12,10")
    close = page.locator(".vp-line .vp-opt", has_text="Close")
    assert close.locator("u").inner_text() == "C", close.inner_html()
    assert page.locator(".vp-line .vp-opt", has_text="Undo").locator("u").inner_text() == "U"
    typed("c")
    wait_for(lambda m: m["curves"] == [True], "typing C did not close the polyline")
    typed("Box", "0,20", "@20,12", "9", "Puncture")
    align = page.locator(".vp-line .vp-opt", has_text="align")
    key = align.locator("u").inner_text()
    assert key.lower() == "l", f"align should be chosen with L (A is angle's): {align.inner_html()}"
    typed("l")  # world -> mass
    shown = page.locator(".vp-line label").inner_text()
    assert "align=mass" in shown.lower(), shown
    typed("a", "10", "")  # 8 m turned 10 degrees still fits 12 m with 1 m spare
    m = wait_for(lambda m: m["edit"]["kind"] == "verb", "Puncture was not placed")
    got = m["edit"]["params"]
    assert got["verb"] == "puncture" and got["align"] == "mass" and got["angle"] == 10, got
    print("underlined option letters: C closes a polyline, U undoes; Puncture align and angle; Planar off")


def check_solids(page, url):
    """v1.0.1 step 2, as in Rhino: Twist, Taper, Shear and Bend make sloped solids; Booleans work
    on any shape; Array copies in one step; an upright curve extrudes along its normal; Undo takes
    back a deformation in one step."""
    pid = page.evaluate(
        "async (lot) => (await fetch('/api/projects', {method: 'POST', headers: {'Content-Type':"
        " 'application/json'}, body: JSON.stringify({name: 'solids', site_bbl: lot})})"
        ".then((r) => r.json())).id", LOT)
    page.goto(f"{url}?pid={pid}#design")
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(1200)
    cmd = page.locator("input.vp-cmd")
    state = ("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => {"
             " const o = j.project.selected ? j.project.options[j.project.selected] : null;"
             " return o ? o.masses.map((m) => [m.id, !!m.solid, m.floors, +m.base_m.toFixed(2),"
             " m.footprint[0].length])"
             " : [] })")

    def typed(*words):
        for t in words:
            cmd.fill(t)
            cmd.press("Enter")
            page.wait_for_timeout(150)

    def wait_for(test, what):
        for _ in range(120):
            m = page.evaluate(state, pid)
            if test(m):
                return m
            page.wait_for_timeout(150)
        raise AssertionError(f"{what}: {page.evaluate(state, pid)}")

    typed("Box", "0,0", "@12,10", "18")
    wait_for(lambda m: len(m) == 1 and not m[0][1], "Box")
    typed("SelAll", "Twist", "6,5,0", "6,5,18", "45")
    m = wait_for(lambda m: len(m) == 1 and m[0][1], "Twist did not make a solid")
    assert m[0][2] == 6, m
    page.get_by_role("button", name="Undo", exact=True).click()
    wait_for(lambda m: len(m) == 1 and not m[0][1], "Undo did not take the twist back in one step")
    typed("SelAll", "Taper", "6,5,0", "6,5,18", "5", "2.5")
    wait_for(lambda m: m and m[0][1], "Taper")
    # Shear in an upright view leans the mass (a solid); in plan it only slants the plan.
    typed("Box", "30,0", "@10,10", "12", "SelLast", "Front", "Shear", "30,0", "40,0", "15", "Top", "4View")
    wait_for(lambda m: len(m) == 2 and all(x[1] for x in m), "Shear in Front did not lean the mass")
    # Bend in plan: the plan curves, the walls stay upright, so it stays a straight extrusion.
    typed("Box", "0,30", "@24,6", "9", "SelLast", "Bend", "0,33,0", "24,33,0", "12,40,0")
    m = wait_for(lambda m: len(m) == 3, "Bend")
    assert m[-1][4] > 10 and not m[-1][1], f"the bent plan should have many corners: {m}"
    typed("Box", "60,0", "@8,8", "6", "SelLast", "Array", "3", "", "", "12")
    wait_for(lambda m: len(m) == 6, "Array 3 in x")
    # Booleans are checked on the server (test_solid.py); here only that the command asks.
    typed("SelNone", "BooleanUnion")
    assert "Select objects to join" in page.locator(".vp-line label").inner_text()
    page.keyboard.press("Escape")
    # An upright rectangle in Front, extruded 4 m along its normal: a box lying on its side, so a
    # straight extrusion 6 m high on a 6 x 4 m plan, as Rhino would make it.
    typed("SelNone", "Front", "Rectangle", "100,0", "@6,6", "ExtrudeCrv", "4", "Top", "4View")
    m = wait_for(lambda m: len(m) == 7, "upright ExtrudeCrv did not make a mass")
    assert m[-1][1:3] == [False, 2], m[-1]
    print("solids: Twist (and its Undo), Taper, Shear upright, Bend in plan, Array, upright ExtrudeCrv")


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True,
                          args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    page = b.new_page(viewport={"width": 1600, "height": 960})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    # 1 Site: citywide dark map, pick the demo lot from the list.
    page.goto(url + "#site")
    page.wait_for_selector(".lot-list button", timeout=30000)
    page.wait_for_timeout(3000)
    assert_map(page, "site")
    page.screenshot(path=out / "01-site.png")
    page.evaluate(f"() => fetch('/api/sites/{LOT}/prepare', {{method: 'POST'}})")
    page.locator("input.search").fill("1090 ASHFORD")
    page.locator(".lot-list button", has_text="1090 ASHFORD").first.click()
    page.wait_for_selector(".lot-card", timeout=30000)
    page.wait_for_timeout(2500)
    page.screenshot(path=out / "01b-site-picked.png")
    assert "Max floor area" in page.locator(".lot-card").inner_text()

    # 2 Rules: start the study.
    page.get_by_role("button", name="Study this lot →").click()
    page.wait_for_selector("table.limits", timeout=30000)
    page.wait_for_timeout(2500)
    assert_map(page, "rules")
    assert "ZR 23-22" in page.locator("table.limits").inner_text()
    page.screenshot(path=out / "02-rules.png")

    # 3 Brief: set a target.
    page.get_by_role("button", name="Set the brief →").click()
    page.wait_for_selector(".capacity", timeout=10000)
    page.locator("input.target").fill("5000")
    page.get_by_role("button", name="Save brief").click()
    page.wait_for_timeout(1000)
    page.screenshot(path=out / "03-brief.png")

    # 4 Design. The fill recipe: envelope filled to the brief's target, then the Design page.
    page.get_by_role("button", name="Fill the envelope to this target →").click()
    page.wait_for_selector(".verdict", timeout=60000)
    page.locator("[data-tray=log] .tray-head").click()
    assert "fill:result" in page.locator(".trace").inner_text(), "fill did not run"
    page.wait_for_timeout(1500)
    page.screenshot(path=out / "04-fill.png")
    page.locator("[data-tray=log] .tray-head").click()
    page.get_by_role("button", name="Add to comparison").click()  # exported later: it has a court
    page.wait_for_function("() => document.querySelector('.panel-foot').innerText.includes('In comparison')", timeout=30000)
    shown = lambda: page.locator(".option-id").inner_text()  # noqa: E731
    changed = lambda was: page.wait_for_function(  # noqa: E731
        f"() => document.querySelector('.option-id')?.innerText !== {was!r}", timeout=30000)
    # A court recipe, whose first version fails: repair it.
    regen = lambda: page.get_by_role("button", name="Regenerate").click()  # noqa: E731
    was = shown()
    page.locator(".seg.big button", has_text="Court").click()
    regen()
    changed(was)
    page.wait_for_timeout(1500)
    vp = page.locator(".vp-canvas").bounding_box()
    assert vp and vp["width"] > 300 and vp["height"] > 300, f"design: viewport is not visible: {vp}"
    page.screenshot(path=out / "04-design.png")
    if page.get_by_role("button", name="Find the smallest change that passes").count():
        page.get_by_role("button", name="Find the smallest change that passes").click()
        page.wait_for_selector(".repair .link-row", timeout=60000)
        page.screenshot(path=out / "04b-repair.png")
        was = shown()
        page.locator(".repair .link-row").first.click()
        changed(was)
    page.get_by_role("button", name="Add to comparison").click()
    page.wait_for_function("() => document.querySelector('.panel-foot').innerText.includes('In comparison')", timeout=30000)
    # Four views, drawn.
    assert page.locator(".vp-title").count() == 4, "viewport did not show four views"
    page.screenshot(path=out / "04a-viewport.png")

    cmd = page.locator("input.vp-cmd")
    edits = lambda: page.locator(".edit:not(.base)").count()  # noqa: E731
    pid = page.evaluate("() => new URLSearchParams(location.search).get('pid')")
    option = lambda: page.evaluate(  # noqa: E731
        "async ([p, o]) => (await (await fetch(`/api/projects/${p}/options/${o}?lazy=true`)).json()).option",
        [pid, shown().lower()])
    typed = lambda *ts: [(cmd.fill(t), cmd.press("Enter"), page.wait_for_timeout(120)) for t in ts]  # noqa: E731
    settled = lambda: page.wait_for_function(  # noqa: E731
        "() => !document.querySelector('.vp-hud').innerText.includes('saving')", timeout=30000)

    # The command line: typing anywhere lands in it, and it offers matching commands.
    page.locator(".vp-canvas").click(position={"x": 8, "y": 8})
    page.keyboard.type("bo")
    assert page.evaluate("document.activeElement.className") == "vp-cmd", "typing did not reach it"
    assert "Box" in page.locator(".vp-complete").inner_text(), "no list of matching commands"
    page.screenshot(path=out / "04f-command-list.png")
    page.keyboard.press("Tab")
    assert cmd.input_value() == "Box", "Tab did not complete the command"
    cmd.fill("")
    page.keyboard.press("Escape")

    # Draw a box by typing. It joins the history; Undo and Redo walk it exactly.
    start, before = shown(), edits()
    typed("Box", "2,2", "@8,8", "6")
    page.wait_for_function(f"() => document.querySelectorAll('.edit:not(.base)').length === {before + 1}", timeout=30000)
    assert page.locator(".edit[data-edit=draw]").count() == 1, "Box did not add a mass"
    settled()
    page.screenshot(path=out / "04d-viewport-box.png")
    typed("Undo")
    page.wait_for_function(f"() => document.querySelector('.option-id').innerText === {start!r}", timeout=30000)
    typed("Redo")
    page.wait_for_function(f"() => document.querySelector('.option-id').innerText !== {start!r}", timeout=30000)
    typed("Undo")
    page.wait_for_function(f"() => document.querySelector('.option-id').innerText === {start!r}", timeout=30000)

    # A verb typed in full, then the regression the designer reported: changing the storeys or
    # the floor height must keep the verbs, and they must follow.
    was = shown()
    typed("SelAll", "Notch NE 6 6 2")
    changed(was)
    assert page.locator(".edit[data-edit=notch]").count() == 1, "the notch is not in the history"
    page.wait_for_timeout(600)
    page.screenshot(path=out / "04e-verb-notch.png")
    typed("SelNone")
    opt = option()
    notched = [m["id"] for m in opt["masses"] if ".n" in m["id"]]
    assert notched, "the notch made no new masses"
    was = shown()
    floors = opt["params"]["floors"]
    slider = page.get_by_label("Storeys", exact=True)
    slider.focus()
    page.keyboard.press("ArrowLeft")  # one storey fewer
    page.wait_for_function("() => document.querySelector('.actions.regen').innerText.includes('Preview')", timeout=10000)
    assert shown() == was, "moving a slider saved an option before Regenerate"
    regen()
    changed(was)
    settled()
    opt2 = option()
    assert opt2["params"]["floors"] == floors - 1, "the storeys slider did not rebuild"
    assert [e["kind"] for e in opt2["edits"]] == ["verb"], "regenerating threw the verb away"
    assert set(notched) <= {m["id"] for m in opt2["masses"]}, "the notch is gone from the model"
    assert not page.locator(".edit.skipped").count(), "the notch was skipped after the rebuild"
    was = shown()
    ftf = page.get_by_label("Floor height", exact=True)
    ftf.focus()
    page.keyboard.press("ArrowRight")  # 3.0 to 3.1 m
    changed(was)
    settled()
    opt3 = option()
    assert [e["kind"] for e in opt3["edits"]] == ["verb"], "a new floor height threw the verb away"
    assert all(abs(m["height_m"] / m["floors"] - 3.1) < 1e-6 for m in opt3["masses"]), "floor height"
    print("verbs survive a rebuild:", notched[:2])

    # An edit answers quickly: the sun study does not hold it up, and follows by itself.
    import time as _time

    was = shown()
    typed("SelAll")
    t0 = _time.perf_counter()
    cmd.fill("Lift 1")
    cmd.press("Enter")
    changed(was)
    took = _time.perf_counter() - t0
    print(f"edit to answer: {took * 1000:.0f} ms")
    assert took < 1.0, f"an edit took {took:.2f} s"
    assert "studies" in page.locator(".vp-hud").inner_text(), "the slow studies did not follow"
    page.wait_for_function("() => !document.querySelector('.vp-hud').innerText.includes('studies')",
                           timeout=30000)
    typed("Undo", "SelNone")
    page.wait_for_timeout(500)

    # A verb one question at a time: the prompt offers its values, Enter applies.
    typed("SelAll", "Carve")
    assert "Side=" in page.locator(".vp-line label").inner_text(), "the verb did not ask"
    typed("Depth=3")
    assert "Depth=3" in page.locator(".vp-line label").inner_text(), "the option did not change"
    page.screenshot(path=out / "04g-verb-prompt.png")
    was = shown()
    cmd.press("Enter")
    changed(was)
    assert page.locator(".edit[data-edit=carve]").count() == 1, "carve did not apply"
    settled()
    # In the history: change a value, switch it off and on, take it out.
    was = shown()
    page.locator(".edit[data-edit=carve] .edit-name").click()
    field = page.locator(".edit[data-edit=carve] .edit-form label", has_text="depth").locator("input")
    assert field.input_value() == "3"
    field.fill("2")
    field.press("Enter")
    changed(was)
    settled()
    was = shown()
    page.get_by_role("button", name="Switch carve off").click(force=True)
    changed(was)
    settled()
    assert page.locator(".edit.off").count() == 1, "switching off did not show"
    was = shown()
    page.get_by_role("button", name="Take out carve").click(force=True)
    changed(was)
    settled()
    assert page.locator(".edit[data-edit=carve]").count() == 0
    typed("SelNone")

    # Review round 9: a history change queued behind an edit still on its way must keep that edit.
    typed("SelAll", "Lift 1")
    page.wait_for_function("() => document.querySelector('.edit[data-edit=move]')", timeout=30000)
    settled()
    page.route("**/edits?oid=*", lambda r: (page.wait_for_timeout(500), r.continue_()))
    typed("Storeys 2")
    page.get_by_role("button", name="Switch move off").click(force=True)
    page.wait_for_function("() => document.querySelector('.edit.off')", timeout=30000)
    settled()
    page.unroute("**/edits?oid=*")
    assert [(e["kind"], e["enabled"]) for e in option()["edits"]][-2:] == [("move", False), ("storeys", True)], \
        f"an edit was lost: {option()['edits']}"
    for _ in range(3):
        typed("Undo")
        page.wait_for_timeout(350)
    typed("SelNone")
    assert not page.locator(".edit[data-edit=move]").count(), "undo did not walk back the three steps"

    # The mouse, in the Top view on its own: a gumball drag moves by whole grid steps.
    engine = "window.__multitude"
    typed("Top", "SelAll")
    page.wait_for_timeout(300)
    box = page.locator(".vp-canvas").bounding_box()
    at = lambda h, along=0.75: page.evaluate(  # noqa: E731
        f"([h, a]) => {engine}.probe('top', h, a)", [h, along])
    x, y = at("x")
    was = shown()
    page.mouse.move(box["x"] + x, box["y"] + y)
    page.mouse.down()
    for i in range(1, 6):
        page.mouse.move(box["x"] + x + i * 11, box["y"] + y)
        page.wait_for_timeout(16)
    assert "~" in page.locator(".vp-hud").inner_text(), "numbers do not follow during a drag"
    page.mouse.up()
    changed(was)
    settled()
    moved = option()["edits"][-1]
    assert moved["kind"] == "move", f"the drag made {moved['kind']}"
    dist = (moved["params"]["dx"] ** 2 + moved["params"]["dy"] ** 2) ** 0.5
    assert dist > 0.5 and abs(dist - round(dist)) < 1e-6, f"not on the 1 m grid: {dist}"
    # Clicking a handle instead of dragging it asks for a value.
    was = shown()
    x, y = at("x")
    page.mouse.click(box["x"] + x, box["y"] + y)
    page.wait_for_timeout(120)
    assert "Distance along X" in page.locator(".vp-line label").inner_text(), "handle did not ask"
    typed("3")
    changed(was)
    settled()
    typed("Undo")
    page.wait_for_timeout(600)
    typed("Undo", "SelNone")
    page.wait_for_timeout(600)

    # Drawing with the mouse: corners land on the grid of the construction plane, and a right
    # click repeats the command.
    typed("Box")
    lot = page.evaluate(f"() => {{ const e = {engine}; const p = e.fromCP(3.3, 3.3); return e.probe('top', [p.x, p.y, 0]) }}")
    far = page.evaluate(f"() => {{ const e = {engine}; const p = e.fromCP(11.4, 9.2); return e.probe('top', [p.x, p.y, 0]) }}")
    page.mouse.move(box["x"] + lot[0], box["y"] + lot[1])
    page.mouse.click(box["x"] + lot[0], box["y"] + lot[1])
    page.mouse.move(box["x"] + far[0], box["y"] + far[1])
    page.mouse.click(box["x"] + far[0], box["y"] + far[1])
    was = shown()
    typed("6")
    changed(was)
    settled()
    drawn = option()["edits"][-1]
    assert drawn["kind"] == "add"
    ring = drawn["params"]["footprint"][0]
    corners = page.evaluate(
        "(ring) => ring.map(([x, y]) => { const e = window.__multitude;"
        " const d = e.fromCP(0, 0); const a = Math.atan2(e.fromCP(1, 0).y - d.y, e.fromCP(1, 0).x - d.x);"
        " const u = (x - d.x) * Math.cos(a) + (y - d.y) * Math.sin(a);"
        " const v = -(x - d.x) * Math.sin(a) + (y - d.y) * Math.cos(a); return [u, v] })", ring)
    off = max(abs(c - round(c)) for pt in corners for c in pt)
    assert off < 1e-3, f"drawn corners are not on the grid: {corners}"
    box_right = page.evaluate(f"() => {{ const e = {engine}; const p = e.fromCP(20, 20); return e.probe('top', [p.x, p.y, 0]) }}")
    page.mouse.click(box["x"] + box_right[0], box["y"] + box_right[1], button="right")
    page.wait_for_timeout(120)
    assert "First corner" in page.locator(".vp-line label").inner_text(), "right click did not repeat"
    page.keyboard.press("Escape")
    typed("Undo", "SelNone")
    page.wait_for_timeout(500)

    # Push one wall: Ctrl+Shift+click picks a face in Perspective, the arrow pushes it.
    typed("Perspective")
    page.wait_for_timeout(300)
    candidates = page.evaluate(
        "(ms) => ms.flatMap((m) => m.footprint[0].slice(0, -1).map((a, i) => {"
        " const b = m.footprint[0][i + 1];"
        " return window.__multitude.probe('perspective', [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, m.base_m + m.height_m / 2]) }))",
        option()["masses"])
    was = shown()
    pushed = False
    for cx, cy in candidates:
        page.keyboard.down("Control")
        page.keyboard.down("Shift")
        page.mouse.click(box["x"] + cx, box["y"] + cy)
        page.keyboard.up("Shift")
        page.keyboard.up("Control")
        page.wait_for_timeout(60)
        if "Wall of" in page.locator(".vp-line label").inner_text():
            pushed = True
            break
    assert pushed, "no wall could be picked"
    page.wait_for_timeout(150)
    page.screenshot(path=out / "04h-push-wall.png")
    hx, hy = page.evaluate(f"() => {engine}.probe('perspective', 'sub', 0.6)")
    ox, oy = page.evaluate(f"() => {engine}.probe('perspective', 'sub', 0.1)")

    def drag_wall():
        page.mouse.move(box["x"] + hx, box["y"] + hy)
        page.mouse.down()
        for i in range(1, 7):
            page.mouse.move(box["x"] + hx + (hx - ox) * i * 0.4, box["y"] + hy + (hy - oy) * i * 0.4)
            page.wait_for_timeout(16)
        page.mouse.up()

    # Review round 10: if the server refuses a push, the picked face stays where it was.
    face = page.evaluate(f"() => {engine}.probe('perspective', 'origin')")
    page.route("**/edits?oid=*", lambda r: r.fulfill(status=422, content_type="application/json",
                                                     body='{"detail":"refused for the test"}'))
    drag_wall()
    page.wait_for_selector(".error", timeout=10000)
    assert "refused for the test" in page.locator(".error").inner_text()
    page.locator(".error").click()
    page.unroute("**/edits?oid=*")
    errors[:] = [e for e in errors if "422" not in e]
    page.wait_for_timeout(300)
    assert shown() == was, "a refused push changed the option"
    after_face = page.evaluate(f"() => {engine}.probe('perspective', 'origin')")
    assert after_face == face, f"a refused push moved the picked face: {face} to {after_face}"
    drag_wall()
    changed(was)
    settled()
    wall = option()["edits"][-1]
    assert wall["kind"] == "wall" and abs(wall["params"]["distance"]) >= 1, f"wall push: {wall}"
    print(f"wall pushed {wall['params']['distance']} m")
    page.wait_for_timeout(300)
    moved_face = page.evaluate(f"() => {engine}.probe('perspective', 'origin')")
    assert moved_face != face, "the picked face did not follow an accepted push"
    page.keyboard.press("Escape")
    typed("Undo", "4View", "SelNone")
    page.wait_for_timeout(600)

    # Rhino's commands, by typing points. Each one, and what it did in the model.
    def did(kind, *cmds):
        was = shown()
        typed(*cmds)
        changed(was)
        settled()
        last = option()["edits"][-1]
        assert last["kind"] == kind, f"{cmds[0]} made {last['kind']}"
        return last

    first = option()["masses"][0]["id"]
    select_first = lambda: page.evaluate(f"(i) => {engine}.select([i])", first)  # noqa: E731
    select_first()
    m = did("move", "Move", "0,0", "@2,1")
    assert abs((m["params"]["dx"] ** 2 + m["params"]["dy"] ** 2) ** 0.5 - 5 ** 0.5) < 1e-6
    select_first()
    was = shown()
    typed("Copy", "0,0", "@40,0")
    changed(was)
    settled()
    typed("")  # Enter ends Copy
    c = option()["edits"][-1]
    assert c["kind"] == "copy" and len(c["params"]["new_ids"]) == 1, c
    select_first()
    r = did("rotate", "Rotate", "0,0", "15")
    assert r["params"]["angle"] == 15
    select_first()
    sc = did("scale", "Scale", "0,0", "1.1")
    assert sc["params"]["fu"] == 1.1 and sc["params"]["fv"] == 1.1
    select_first()
    mi = did("mirror", "Mirror", "0,0", "@0,10")
    assert mi["params"]["copy"] is True, "Mirror keeps the original by default, as in Rhino"
    select_first()
    st = did("storeys", "Storeys 1")
    assert st["params"]["floors"] == 1
    # Grid size from the command line changes where a drag lands.
    typed("SnapSize 0.5", "SnapSize 1")
    # What the viewport shows at once must match what the server then builds, to the centimetre.
    agree = page.evaluate(
        "async ([p, oid]) => {"
        " const opt = (await (await fetch(`/api/projects/${p}/options/${oid}?lazy=true`)).json()).option;"
        " const e = window.__multitude, ftf = opt.masses[0].height_m / opt.masses[0].floors;"
        " const base = opt.masses.filter((m) => m.floors >= 1); const t = [base[0].id];"
        " const r0 = base[0].footprint[0], a = r0[0], b = r0[1];"
        " const L = Math.hypot(b[0] - a[0], b[1] - a[1]);"
        " const nx = (b[1] - a[1]) / L, ny = -(b[0] - a[0]) / L;"
        " const tests = ["
        "  ['move', {dx: 3.25, dy: -1.5, dstoreys: 1}], ['copy', {dx: 3, dy: 3, dstoreys: 0, new_ids: ['hz']}],"
        "  ['rotate', {angle: 33, ox: 5, oy: 7}], ['scale', {fu: 1.2, fv: 0.8, ox: 4, oy: 2, angle: 27}],"
        "  ['mirror', {ax: 1, ay: 2, bx: 9, by: 5}], ['mirror', {ax: 1, ay: 2, bx: 9, by: 5, copy: true, new_ids: ['hy']}],"
        "  ['storeys', {delta: 1}], ['storeys', {floors: 2}], ['delete', {}],"
        "  ['wall', {mx: (a[0] + b[0]) / 2, my: (a[1] + b[1]) / 2, nx, ny, distance: 1.5}],"
        " ]; const out = [];"
        " for (const [kind, params] of tests) {"
        "  const edit = {id: 'x', kind, targets: t, params, note: '', enabled: true};"
        "  const local = e.localResult(opt.masses, edit, ftf);"
        "  const r = await fetch(`/api/projects/${p}/preview?metrics=false`, {method: 'POST', headers: {'Content-Type': 'application/json'},"
        "   body: JSON.stringify({params: opt.params, locks: [], parent_id: oid, edits: [...opt.edits, edit]})});"
        "  const server = (await r.json()).masses;"
        "  const area = (m) => { let s = 0; for (const [ri, q] of m.footprint.entries()) { let k = 0;"
        "   for (let i = 0; i < q.length - 1; i++) k += q[i][0] * q[i+1][1] - q[i+1][0] * q[i][1]; s += (ri ? -1 : 1) * Math.abs(k) / 2 } return s };"
        "  const box = (m) => { const f = m.footprint[0].flat(); const xs = m.footprint[0].map((q) => q[0]), ys = m.footprint[0].map((q) => q[1]);"
        "   return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };"
        "  const key = (m) => [m.id, m.floors, m.base_m.toFixed(2), m.height_m.toFixed(2), area(m).toFixed(1), ...box(m).map((v) => v.toFixed(2))].join(' ');"
        "  const A = local.map(key).sort(), B = server.map(key).sort();"
        "  const bad = A.filter((x, i) => x !== B[i]).concat(A.length === B.length ? [] : ['count']);"
        "  if (bad.length) out.push(kind + ': ' + bad[0] + ' vs ' + B[A.indexOf(bad[0])]);"
        " } return out }", [pid, shown().lower()])
    assert not agree, f"the viewport's quick sums differ from the server: {agree}"
    print("viewport and server agree on every edit")
    for _ in range(7):
        typed("Undo")
        page.wait_for_timeout(250)
    typed("SelNone")
    page.wait_for_timeout(500)

    # Trays fold with one button, and the panel as a whole too.
    head = page.locator("[data-tray=massing] .tray-head")
    head.click()
    assert page.locator("[data-tray=massing] .tray-body").count() == 0, "tray did not fold"
    head.click()
    page.get_by_role("button", name="Hide design tray").click()
    assert page.locator(".panel").count() == 0, "panel did not fold"
    page.get_by_role("button", name="Show design tray").click()
    # The verbs float over the views, so opening them leaves every view exactly as it was.
    verbs_tray = page.locator(".vp-verbs")
    size = lambda: page.evaluate("() => [document.querySelector('.vp-canvas').clientWidth, document.querySelector('.vp-canvas').clientHeight]")  # noqa: E731
    if "open" not in (verbs_tray.get_attribute("class") or ""):
        page.get_by_role("button", name="Spatial verbs").click()
    verbs_tray.wait_for(state="visible", timeout=5000)
    opened = size()
    page.get_by_role("button", name="Hide the verbs").click()
    verbs_tray.wait_for(state="hidden", timeout=5000)  # the fade takes longer while the page is busy
    assert size() == opened, "the verbs tray resized the views"
    page.get_by_role("button", name="Spatial verbs").click()
    page.wait_for_timeout(250)
    assert size() == opened, "the verbs tray resized the views"

    # Light theme, for those who want it.
    page.locator(".top .theme").click()
    page.wait_for_timeout(500)
    page.screenshot(path=out / "04i-light.png")
    page.locator(".top .theme").click()
    page.wait_for_timeout(300)

    # A lock survives a rebuild.
    was = shown()
    page.locator(".lock").first.click()
    changed(was)
    settled()
    was = shown()
    slider = page.get_by_label("Storeys", exact=True)
    slider.focus()
    page.keyboard.press("ArrowLeft")
    regen()
    changed(was)
    settled()
    assert page.locator(".lock.on").count() == 1, "the lock did not survive a rebuild"
    page.get_by_role("button", name="Add to comparison").click()
    page.wait_for_timeout(1500)
    page.screenshot(path=out / "04c-develop-locked.png")

    # Reload restores the study, the page and the shown option.
    before = shown()
    page.reload()
    page.wait_for_selector(".verdict", timeout=60000)
    after = shown()
    print("reload restores option:", before == after, "|", after)
    assert before == after, "reload did not restore the shown option"

    # An explore pick starts clean: no locks, no edits.
    page.get_by_role("button", name="Try 40 variations").click()
    page.wait_for_selector("details.more .link-row", timeout=60000)
    was = shown()
    page.locator("details.more .link-row").first.click()
    changed(was)
    settled()
    locked = page.locator(".lock.on").count()
    print("explore pick locked masses:", locked)
    assert locked == 0, "an explore pick inherited locks from development mode"
    assert edits() == 0, "an explore pick inherited edits"

    # Report of 31 Oct. Nothing covers a view's title in four views.
    typed("SelNone", "4View")
    page.wait_for_timeout(300)
    covered = page.evaluate("""() => [...document.querySelectorAll('.vp-title')].filter((t) => {
      const r = t.getBoundingClientRect()
      return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) !== t
    }).map((t) => t.textContent)""")
    assert not covered, f"covered view titles: {covered}"
    hud, switch = page.locator(".vp-hud").bounding_box(), page.locator(".canvas-switch").bounding_box()
    assert hud["x"] + hud["width"] <= switch["x"], "the numbers run under Model/Map"
    page.screenshot(path=out / "04h-four-views.png")

    # The wheel zooms however the system reports it: whole steps, fractions, sideways drift.
    cam = lambda k="perspective": page.evaluate(f"(k) => {engine}.cameraState(k)", k)  # noqa: E731

    def wheel(**init):
        page.evaluate("""([view, init]) => {
          const e = window.__multitude, c = document.querySelector('.vp-canvas'), r = c.getBoundingClientRect()
          const [x, y] = e.cameraState(view).centre
          c.dispatchEvent(new WheelEvent('wheel', { clientX: r.left + x, clientY: r.top + y, bubbles: true, cancelable: true, ...init }))
        }""", ["perspective", init])

    def look(c):
        d = [a - b for a, b in zip(c["position"], c["target"], strict=True)]
        n = sum(k * k for k in d) ** 0.5
        return [k / n for k in d], n

    def same_look(a, b):
        return all(abs(p - q) < 1e-4 for p, q in zip(look(a)[0], look(b)[0], strict=True))

    for delta in ({"deltaY": -120}, {"deltaY": -3.5}, {"deltaY": -1.25, "deltaX": 0.5}):
        a = cam()
        wheel(**delta)
        after = cam()
        assert same_look(a, after), f"scrolling rotated the view: {delta}"
        assert look(after)[1] < look(a)[1], f"scrolling did not zoom in: {delta}"
    a = cam()
    wheel(deltaY=40, ctrlKey=True)
    assert look(cam())[1] > look(a)[1], "a pinch did not zoom"
    a = cam()
    wheel(deltaY=40, altKey=True)
    assert not same_look(a, cam()), "Option+scroll did not rotate"
    a = cam()
    wheel(deltaY=40, shiftKey=True)
    assert cam()["target"] != a["target"] and same_look(a, cam()), "Shift+scroll did not pan"

    # Right-drag rotates with no stop at the top, and the same drag back returns; Home steps back.
    box = page.locator(".vp-canvas").bounding_box()
    start = cam()
    cx, cy = start["centre"]
    page.mouse.move(box["x"] + cx, box["y"] + cy)
    page.mouse.down(button="right")
    tops = []
    for i in range(1, 31):
        page.mouse.move(box["x"] + cx, box["y"] + cy + i * 15)
        tops.append(look(cam())[0][2])
    assert max(tops) > 0.995 and tops[-1] < max(tops) - 0.05, f"rotation stopped at the top: {max(tops)}"
    for i in range(29, -1, -1):
        page.mouse.move(box["x"] + cx, box["y"] + cy + i * 15)
    page.mouse.up(button="right")
    assert same_look(start, cam()), "rotating there and back did not return"
    page.mouse.move(box["x"] + cx, box["y"] + cy)
    page.mouse.down(button="right")
    page.mouse.move(box["x"] + cx + 90, box["y"] + cy + 30, steps=4)
    page.mouse.up(button="right")
    assert not same_look(start, cam()), "right-drag did not rotate"
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Home")
    assert same_look(start, cam()), "Home did not step back through the view"
    page.keyboard.press("End")
    assert not same_look(start, cam()), "End did not step forward"
    a = cam()
    page.keyboard.press("ArrowRight")
    assert not same_look(a, cam()), "an arrow key did not rotate Perspective"
    a = cam()
    page.keyboard.press("PageUp")
    assert look(cam())[1] < look(a)[1], "Page Up did not zoom"
    print("view navigation: wheel zooms, rotation has no stop, view keys work")

    # Draw on a generated massing: start from Bars.
    if option()["family"] != "bars":  # the variation picked above may already be bars
        page.locator(".seg.big button", has_text="Bars").click()
        was = shown()
        page.wait_for_function("() => document.querySelector('.actions.regen').innerText.includes('Preview')", timeout=10000)
        regen()
        changed(was)
        settled()
    assert page.get_by_role("button", name="Regenerate").is_disabled(), "Regenerate is live with nothing to do"
    assert "Up to date" in page.locator(".actions.regen").inner_text()
    bars = option()
    assert bars["family"] == "bars" and bars["masses"], "no bars"

    # Dragging an object moves it, on the grid, without touching the gumball.
    typed("Top", "Osnap")
    page.wait_for_timeout(300)
    pts = bars["masses"][0]["footprint"][0][:-1]
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    top = bars["masses"][0]["base_m"] + bars["masses"][0]["height_m"]
    sx, sy = page.evaluate(f"(p) => {engine}.probe('top', p)", [mx, my, top])
    box = page.locator(".vp-canvas").bounding_box()
    was = shown()
    page.mouse.move(box["x"] + sx, box["y"] + sy)
    page.mouse.down()
    for i in range(1, 7):
        page.mouse.move(box["x"] + sx + i * 9, box["y"] + sy + i * 3)
        page.wait_for_timeout(16)
    page.mouse.up()
    changed(was)
    settled()
    moved = option()["edits"][-1]
    assert moved["kind"] == "move" and moved["targets"] == [bars["masses"][0]["id"]], f"object drag made {moved}"
    # The grid lies along the lot, so the steps are whole metres along the lot's own directions.
    ang = page.evaluate(f"() => {engine}.cpAngle")
    du, dv = moved["params"]["dx"], moved["params"]["dy"]
    along = [du * math.cos(ang) + dv * math.sin(ang), -du * math.sin(ang) + dv * math.cos(ang)]
    assert max(abs(k) for k in along) > 0.5 and all(abs(k - round(k)) < 1e-3 for k in along), f"object drag left the grid: {along}"
    assert page.evaluate(f"() => {engine}.snapData().points.length") > 0, "object drag left no snap points"
    # Keys act on the view on screen, not on one a maximise has hidden (review round 12).
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("PageUp")
    for k in ("top", "perspective", "front", "right"):
        assert all(n == n for n in cam(k)["position"] + cam(k)["target"]), f"a view key broke the {k} camera"
    typed("Osnap", "Undo", "SelNone")
    page.wait_for_function(f"() => document.querySelector('.option-id').innerText === {was!r}", timeout=30000)
    settled()
    # A drag from empty space is still a window; a click on an object does not move it.
    page.mouse.move(box["x"] + 6, box["y"] + 34)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] - 6, box["y"] + box["height"] - 6, steps=4)
    page.mouse.up()
    assert page.locator(".mass.on").count() >= 1, "a window from empty space selected nothing"
    typed("SelNone", "4View")
    assert shown() == was, "a window selection changed the model"

    # Model on top of the recipe, then switch to Draw: everything stays.
    typed("Box", "2,2", "@8,8", "6")
    page.wait_for_function("() => document.querySelector('.edit[data-edit=draw]')", timeout=30000)
    settled()
    on_top = option()
    was = shown()
    page.locator(".seg.big button", has_text="Draw").click()
    page.wait_for_function("(w) => document.querySelector('.option-id').innerText !== w", arg=was, timeout=30000)
    settled()
    drawn = option()
    assert drawn["family"] == "manual"
    assert drawn["geometry_hash"] == on_top["geometry_hash"], "Draw changed the massing"
    assert {m["id"] for m in drawn["masses"]} == {m["id"] for m in on_top["masses"]}, "Draw lost masses"
    assert page.locator(".edit[data-edit=draw]").count() == 1, "Draw lost the history"
    assert page.locator(".actions.regen").count() == 0, "Draw has nothing to regenerate"
    typed("Box", "20,2", "@6,6", "3")
    page.wait_for_function("() => document.querySelectorAll('.edit[data-edit=draw]').length === 2", timeout=30000)
    settled()
    page.screenshot(path=out / "04i-draw-on-top.png")
    # And generating again keeps what was drawn, on the new recipe.
    was = shown()
    drew = {e["params"]["mass_id"] for e in option()["edits"] if e["kind"] == "add"}
    page.locator(".seg.big button", has_text="Court").click()
    page.wait_for_function("() => document.querySelector('.actions.regen').innerText.includes('Preview')", timeout=10000)
    assert shown() == was, "picking a recipe saved it before Regenerate"

    # Several passages and lowered sides at once, previewed and then kept together, as one step.
    page.get_by_role("group", name="Passages").get_by_role("button", name="S", exact=True).click()
    page.get_by_role("group", name="Passages").get_by_role("button", name="E", exact=True).click()
    page.get_by_role("group", name="Lower sides").get_by_role("button", name="N", exact=True).click()
    page.get_by_role("group", name="Lower sides").get_by_role("button", name="W", exact=True).click()
    page.wait_for_timeout(600)
    page.screenshot(path=out / "04j-several-sides.png")
    assert shown() == was, "choosing sides saved an option before Regenerate"
    regen()
    changed(was)
    settled()
    court = option()
    assert court["params"]["passage_sides"] == ["E", "S"] and court["params"]["step_sides"] == ["N", "W"], court["params"]
    ids = {m["id"] for m in court["masses"]}
    assert drew <= ids and any(i.startswith("court.") for i in ids) and not any(i.startswith("bars.") for i in ids), ids
    undone = court["id"]
    typed("Undo")
    page.wait_for_function("(w) => document.querySelector('.option-id').innerText.toLowerCase() !== w", arg=undone, timeout=30000)
    assert option()["family"] == "manual", "one Regenerate was more than one undo step"
    typed("Redo")
    page.wait_for_function("(w) => document.querySelector('.option-id').innerText.toLowerCase() === w", arg=undone, timeout=30000)
    settled()

    # Revert and Undo drop a preview; an edit or leaving the page keeps it.
    storeys = page.get_by_label("Storeys", exact=True)
    was = shown()
    before_floors = option()["params"]["floors"]
    storeys.focus()
    page.keyboard.press("ArrowLeft")
    page.get_by_role("button", name="Revert").click()
    assert storeys.input_value() == str(before_floors) and shown() == was, "Revert did not go back"
    storeys.focus()
    page.keyboard.press("ArrowLeft")
    typed("Undo")
    page.wait_for_timeout(200)
    assert storeys.input_value() == str(before_floors) and shown() == was, "Undo did not drop the preview"
    storeys.focus()
    page.keyboard.press("ArrowLeft")
    typed("SelAll", "Lift 1")
    page.wait_for_function("() => [...document.querySelectorAll('.edit')].some((e) => e.dataset.edit === 'move')", timeout=30000)
    settled()
    kept = option()
    assert kept["params"]["floors"] == before_floors - 1 and kept["edits"][-1]["kind"] == "move", "an edit lost the preview"
    typed("SelNone")
    storeys = page.get_by_label("Storeys", exact=True)
    storeys.focus()
    page.keyboard.press("ArrowLeft")
    page.locator(".top nav button", has_text="Evaluate").click()
    page.wait_for_timeout(600)
    page.locator(".top nav button", has_text="Design").click()
    page.wait_for_selector(".vp-canvas", timeout=30000)
    settled()
    assert option()["params"]["floors"] == before_floors - 2, "leaving the page lost the preview"

    # Review round 12. A lock made during a preview locks what the preview shows.
    typed("SelNone")
    settled()
    prior = option()
    held_id = next(m["id"] for m in prior["masses"] if m["id"].startswith(("court.wing.S", "court.wing.E")))
    wanted = prior["params"]["floors"] + 2
    storeys = page.get_by_label("Storeys", exact=True)
    storeys.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    was = shown()
    page.locator(".mass", has_text=held_id).first.locator(".lock").click()
    changed(was)
    page.wait_for_function("() => document.querySelector('.lock.on')", timeout=30000)
    settled()
    after = option()
    locked_mass = next(m for m in after["masses"] if m["id"] == held_id)
    assert after["params"]["floors"] == wanted and held_id in after["locks"], after["params"]
    assert locked_mass["floors"] == wanted, f"the lock kept the storeys from before the preview: {locked_mass['floors']}, not {wanted}"
    # A Regenerate while that lock is still saving must not undo it (review round 13).
    page.locator(".lock.on").first.click()
    page.wait_for_function("() => !document.querySelector('.lock.on')", timeout=30000)
    settled()
    waiting = []

    def hold_lock(route):
        body = route.request.post_data_json if route.request.method == "POST" else None
        if body and body.get("locks") and not waiting:
            waiting.append(route)
        else:
            route.continue_()
    page.route("**/api/projects/*/options", hold_lock)
    storeys.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    page.locator(".mass", has_text=held_id).first.locator(".lock").click()
    for _ in range(50):
        if waiting:
            break
        page.wait_for_timeout(100)
    assert waiting, "the lock save was not held"
    storeys.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    regen()
    page.wait_for_timeout(300)
    assert page.locator(".lock.on").count() == 1, "an earlier answer undid the lock on show"
    waiting[0].continue_()
    wanted += 2
    page.wait_for_function(f"([id, n]) => fetch(`/api/projects/{pid}`).then((r) => r.json()).then((j) => {{ const o = j.project.options[j.project.selected]; return o.params.floors === n && o.locks.includes(id) }})", arg=[held_id, wanted], timeout=30000)
    page.unroute("**/api/projects/*/options", hold_lock)
    settled()
    page.locator(".lock.on").first.click()
    page.wait_for_function("() => !document.querySelector('.lock.on')", timeout=30000)
    settled()
    # Draw during a preview keeps what the preview shows, and leaves undo steps for both.
    storeys.focus()
    page.keyboard.press("ArrowLeft")
    page.wait_for_function("() => document.querySelector('.actions.regen').innerText.includes('Preview')", timeout=10000)
    page.wait_for_timeout(300)
    previewed = page.locator(".vp-hud").inner_text()
    was = shown()
    page.locator(".seg.big button", has_text="Draw").click()
    changed(was)
    settled()
    frozen = option()
    assert frozen["family"] == "manual" and frozen["params"]["floors"] == wanted - 1, f"Draw lost the preview: {frozen['params']}"
    assert max(m["floors"] for m in frozen["masses"]) >= wanted - 1, "Draw lost the preview's storeys"
    assert previewed.split("Area")[1].split("m²")[0] == page.locator(".vp-hud").inner_text().split("Area")[1].split("m²")[0], "Draw changed the area on show"
    print("Draw keeps the massing; several sides; preview until Regenerate")

    # Previewing another lot on the Site page must not change the open study's site.
    page.locator(".top nav button", has_text="Site").click()
    page.wait_for_selector(".lot-list button", timeout=10000)
    page.locator("input.search").fill("")
    page.locator(".lot-list button").nth(3).click()
    page.wait_for_selector(".lot-card", timeout=30000)
    page.locator(".top nav button", has_text="Rules").click()
    page.wait_for_selector("table.limits", timeout=10000)
    lead = page.locator(".panel .lead").first.inner_text()
    assert "1090 ASHFORD" in lead, "previewing a lot changed the open study"
    page.locator(".top nav button", has_text="Design").click()
    page.wait_for_selector(".vp-canvas", timeout=30000)

    # 5 Evaluate: climate diagrams, sun, then the room results.
    page.get_by_role("button", name="Evaluate →").click()
    page.wait_for_selector(".tabs", timeout=10000)
    assert "Heating degree days" in page.locator(".panel").inner_text(), "climate summary missing"
    page.wait_for_selector("[data-chart='sun-path'] svg path", timeout=15000)
    for chart in ("sun-path", "wind-rose", "year", "psychro"):
        assert page.locator(f"[data-chart='{chart}']").count() == 1, f"climate chart {chart} missing"
    page.wait_for_timeout(500)
    page.screenshot(path=out / "05-evaluate-climate.png")
    page.locator(".tabs button", has_text="sun").click()
    page.wait_for_timeout(2500)
    assert_map(page, "evaluate")
    page.screenshot(path=out / "05a-evaluate-sun.png")
    # Rooms follow by themselves: wait for the study, then every tab must draw and read them.
    page.locator(".tabs button", has_text="daylight").click()
    page.wait_for_selector(".rooms-view canvas", timeout=30000)
    page.wait_for_selector("[data-storey-table] td", timeout=30000)
    daylight = page.locator(".panel").inner_text()
    assert "rooms with enough daylight" in daylight and "unknown" not in daylight, "daylight study missing"
    assert int(page.locator(".rooms-view").get_attribute("data-rooms")) > 20, "too few rooms"
    page.wait_for_timeout(500)
    page.screenshot(path=out / "05d-evaluate-daylight.png")
    # Heatmaps: a stepped legend, and a slider that cuts the building at a storey.
    assert page.locator(".rooms-view + [data-legend], [data-legend]").count() >= 1, "no heatmap legend"
    cut = page.get_by_label("Cut at storey")
    if cut.count():
        before = page.locator(".rooms-view canvas").screenshot()
        cut.fill(cut.get_attribute("min"))
        page.wait_for_timeout(400)
        assert page.locator(".rooms-view canvas").screenshot() != before, "the storey cut changed nothing"
        page.screenshot(path=out / "05h-evaluate-cut.png")
        cut.fill(cut.get_attribute("max"))
    # Windows: a layout and a wall-to-window ratio in the brief; changing them reruns the rooms.
    before = page.locator(".hero-row").first.inner_text()
    page.locator("[data-glazing]").get_by_role("button", name="Ribbon").click()
    page.wait_for_function("(b) => document.querySelector('.hero-row')?.innerText !== b", arg=before,
                           timeout=120000)
    page.screenshot(path=out / "05i-evaluate-ribbon.png")
    page.locator("[data-glazing]").get_by_role("button", name="Punched").click()
    page.wait_for_function("(b) => document.querySelector('.hero-row')?.innerText === b", arg=before,
                           timeout=120000)
    # EN 17037's other parts: under the European standard, view out, sunlight and glare each
    # colour the rooms and give a share of rooms meeting them.
    page.get_by_role("button", name="Europe (EN 17037, EN 16798-1)").click()
    page.wait_for_selector("[data-en-parts]", timeout=30000)
    parts = page.locator("[data-en-parts]").inner_text()
    assert "%" in parts and "–" not in parts, f"EN 17037 parts missing: {parts}"
    before = page.locator(".rooms-view canvas").screenshot()
    page.get_by_role("button", name="Sunlight", exact=True).click()
    page.wait_for_timeout(500)
    assert page.locator(".rooms-view canvas").screenshot() != before, "sunlight view changed nothing"
    page.screenshot(path=out / "05j-evaluate-en17037.png")
    page.get_by_role("button", name="Daylight", exact=True).click()
    page.get_by_role("button", name="US (LM-83, ASHRAE 55)").click()
    page.locator(".tabs button", has_text="energy").click()
    page.wait_for_timeout(500)
    assert "kWh/m²" in page.locator(".panel").inner_text(), "energy study missing"
    page.screenshot(path=out / "05e-evaluate-energy.png")
    # Pan as in the Design viewport: middle-drag (or Shift+drag) moves the view, it does not turn it.
    canvas = page.locator(".rooms-view canvas")
    cb = canvas.bounding_box()
    before = canvas.screenshot()
    page.mouse.move(cb["x"] + cb["width"] / 2, cb["y"] + cb["height"] / 2)
    page.mouse.down(button="middle")
    page.mouse.move(cb["x"] + cb["width"] / 2 + 140, cb["y"] + cb["height"] / 2 + 50, steps=8)
    page.mouse.up(button="middle")
    page.wait_for_timeout(200)
    assert canvas.screenshot() != before, "middle-drag did not move the Evaluate view"
    page.screenshot(path=out / "05g-evaluate-panned.png")
    page.locator(".tabs button", has_text="comfort").click()
    page.wait_for_timeout(500)
    assert "no heat or cold stress" in page.locator(".panel").inner_text(), "comfort study missing"
    page.screenshot(path=out / "05f-evaluate-comfort.png")
    page.locator(".tabs button", has_text="facade").click()
    page.wait_for_timeout(800)
    # The facade: a section through one storey, U-values by the ISO methods, surface checks.
    page.wait_for_selector(".facade-section", timeout=30000)
    facade = page.locator("[data-envelope]").inner_text()
    assert "ISO 6946" in facade and "ISO 10077-1" in facade and "fRsi" in facade, "facade working missing"
    page.screenshot(path=out / "05b-evaluate-facade.png")
    page.locator(".tabs button", has_text="structure").click()
    page.wait_for_timeout(800)
    assert "Clear height" in page.locator(".panel").inner_text(), "structure study missing"
    page.screenshot(path=out / "05c-evaluate-structure.png")

    # 6 Decide: comparison and the decision sheet.
    page.get_by_role("button", name="Decide →").click()
    page.wait_for_selector("table.compare", timeout=10000)
    compare = page.locator("table.compare").inner_text()
    assert "These numbers" in compare and "Rooms with enough daylight" in compare, "comparison lost a row"
    assert page.locator(".brand svg").count() == 1, "the logo is missing from the header"
    page.screenshot(path=out / "06-decide.png")
    # Hand over as files written in the browser; read the .3dm back with McNeel's rhino3dm.
    import rhino3dm

    page.locator("table.compare th button.link").first.click()  # the fill option, with a court
    page.wait_for_timeout(2500)
    shown_id = page.locator(".handover h2").inner_text().split()[-1]
    with page.expect_download(timeout=60000) as dl:
        page.get_by_role("button", name="Download .3dm").click()
    path3dm = out.parent / "export-check.3dm"
    dl.value.save_as(path3dm)
    model = rhino3dm.File3dm.Read(str(path3dm))
    layers = {lay.Index: lay.Name for lay in model.Layers}
    masses = [o for o in model.Objects
              if layers[o.Attributes.LayerIndex] in ("Multitude Masses", "Multitude Locked")]
    assert model.Settings.ModelUnitSystem == rhino3dm.UnitSystem.Meters, "3dm not in metres"
    assert masses and all(o.Attributes.GetUserString("floors") for o in masses), "3dm masses"
    # (Document strings are written too, but the Python reader has no getter for them; the
    # per-object option id below proves the file belongs to the option shown.)
    assert all(o.Attributes.GetUserString("option").lower() == shown_id.lower() for o in masses)
    # Geometry, not just labels: each solid spans its stored base to top, meshes are closed,
    # and the court (a plan with a hole) is a mesh (review round 5).
    kinds = set()
    for o in masses:
        g = o.Geometry
        bb = g.GetBoundingBox()
        base = float(o.Attributes.GetUserString("base_m"))
        top = base + float(o.Attributes.GetUserString("height_m"))
        assert abs(bb.Min.Z - base) < 1e-3 and abs(bb.Max.Z - top) < 1e-3, (bb.Min.Z, bb.Max.Z)
        kinds.add(type(g).__name__)
        if isinstance(g, rhino3dm.Mesh):
            assert g.IsClosed, "court mesh is not closed"
    assert "Mesh" in kinds, f"expected the court as a mesh, got {kinds}"
    print("3dm:", len(masses), "masses,", len(model.Objects), "objects, metres")
    with page.expect_download(timeout=60000) as dl:
        page.get_by_role("button", name="Download .glb").click()
    pathglb = out.parent / "export-check.glb"
    dl.value.save_as(pathglb)
    data = pathglb.read_bytes()
    assert data[:4] == b"glTF", "not a binary glTF file"
    import json as _json
    import struct

    n = struct.unpack("<I", data[12:16])[0]
    names = {nd.get("name") for nd in _json.loads(data[20:20 + n])["nodes"]}
    assert {"Masses", "Context", "Site"} <= names, f"glb groups missing: {names}"
    print("glb:", pathglb.stat().st_size, "bytes")
    path3dm.unlink()
    pathglb.unlink()
    with page.context.expect_page() as info:
        page.get_by_role("button", name="Decision sheet").click()
    sheet = info.value
    sheet.set_viewport_size({"width": 1600, "height": 1100})
    sheet.wait_for_selector(".plan", timeout=30000)
    sheet.wait_for_timeout(800)
    sheet.screenshot(path=out / "07-decision-sheet.png", full_page=True)
    # Review round 9: on an empty lot, the first drawing can be undone; and leaving a project with
    # edits on their way must not send them against the next project's option.
    made = page.evaluate(
        "async (lot) => { const j = (u, b) => fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)}).then((r) => r.json());"
        " const a = await j('/api/projects', {name: 'second A', site_bbl: lot});"
        " const b = await j('/api/projects', {name: 'second B', site_bbl: lot});"
        " await j(`/api/projects/${b.id}/options`, {params: {family: 'court', floors: 3, depth_m: 10}});"
        " return [a.id, b.id] }", LOT)
    page.goto(f"{url}?pid={made[0]}#design")
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(1500)
    cmd = page.locator("input.vp-cmd")
    assert page.locator(".option-id").count() == 0, "a new study should show no option"
    for t in ["Box", "2,2", "@8,8", "6"]:
        cmd.fill(t)
        cmd.press("Enter")
        page.wait_for_timeout(120)
    page.wait_for_selector(".option-id", timeout=30000)
    undo = page.get_by_role("button", name="Undo", exact=True)
    page.wait_for_function("() => !document.querySelector('[aria-label=Undo]').disabled", timeout=30000)
    undo.click()
    page.wait_for_function("() => !document.querySelector('.option-id')", timeout=30000)
    page.get_by_role("button", name="Redo", exact=True).click()
    page.wait_for_selector(".option-id", timeout=30000)
    posts = []
    page.on("request", lambda r: posts.append(r.url) if "/edits" in r.url and r.method == "POST" else None)
    page.route("**/edits?oid=*", lambda r: (page.wait_for_timeout(700), r.continue_()))
    for t in ["SelAll", "Lift 1", "Lift 1"]:
        cmd.fill(t)
        cmd.press("Enter")
    page.locator(".top nav button", has_text="Site").click()
    page.wait_for_selector(".lot-list button", timeout=10000)
    page.locator(".float details.saved summary").click()
    page.locator(".float details.saved .link-row", has_text="second B").first.click()
    page.wait_for_function(f"() => location.search.includes('{made[1]}')", timeout=30000)
    page.wait_for_timeout(2500)
    page.unroute("**/edits?oid=*")
    assert all(made[0] in u for u in posts), f"an edit went to the wrong project: {posts}"
    # Reopening A must not revive the edit abandoned in its queue (review round 10).
    sent = len(posts)
    page.route("**/edits?oid=*", lambda r: r.continue_())
    page.locator(".top nav button", has_text="Site").click()
    page.wait_for_selector(".lot-list button", timeout=10000)
    if not page.locator(".float details.saved .link-row").first.is_visible():
        page.locator(".float details.saved summary").click()
    page.locator(".float details.saved .link-row", has_text="second A").first.click()
    page.wait_for_function(f"() => location.search.includes('{made[0]}')", timeout=30000)
    page.wait_for_timeout(1500)
    page.unroute("**/edits?oid=*")
    assert len(posts) == sent, f"reopening revived abandoned edits: {posts[sent:]}"
    # Review round 11: a late studies reply from A must not stop B's studies from running.
    held = []
    studies_of_a = f"**/projects/{made[0]}/options/*/studies"
    page.route(studies_of_a, lambda r: held.append(r))
    page.locator(".top nav button", has_text="Design").click()
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(800)
    for t in ["SelAll", "Lift 1"]:
        page.locator("input.vp-cmd").fill(t)
        page.locator("input.vp-cmd").press("Enter")
        page.wait_for_timeout(150)
    page.wait_for_function("() => !document.querySelector('.vp-hud').innerText.includes('saving')", timeout=30000)
    for _ in range(40):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "A's studies were never asked for"
    page.locator(".top nav button", has_text="Site").click()
    page.wait_for_selector(".lot-list button", timeout=10000)
    if not page.locator(".float details.saved .link-row").first.is_visible():
        page.locator(".float details.saved summary").click()
    page.locator(".float details.saved .link-row", has_text="second B").first.click()
    page.wait_for_function(f"() => location.search.includes('{made[1]}')", timeout=30000)
    page.wait_for_timeout(800)
    page.locator(".top nav button", has_text="Design").click()
    page.wait_for_selector(".vp-canvas", timeout=30000)
    page.wait_for_timeout(800)
    was = page.locator(".option-id").inner_text()
    for t in ["SelAll", "Lift 1"]:
        page.locator("input.vp-cmd").fill(t)
        page.locator("input.vp-cmd").press("Enter")
        page.wait_for_timeout(100)
    page.wait_for_function(f"() => document.querySelector('.option-id')?.innerText !== {was!r}", timeout=30000)
    for r in held:
        r.continue_()
    page.wait_for_function("() => !document.querySelector('.vp-hud').innerText.includes('studies')", timeout=30000)
    page.unroute(studies_of_a)
    print("a late reply from another project does not stall the studies")
    # A preview kept on leaving the page survives opening another project straight after, even
    # behind a slow save (review round 12).
    page.wait_for_function("() => !document.querySelector('.vp-hud').innerText.includes('saving')", timeout=30000)
    slow = []
    letgo = [False]

    def hold_saves(route):
        if letgo[0] or route.request.method != "POST":
            route.continue_()
        else:
            slow.append(route)
    selected = "(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => j.project.options[j.project.selected].params.floors)"
    floors = page.evaluate(selected, made[1])
    page.route("**/api/projects/*/options", hold_saves)
    level = page.get_by_label("Storeys", exact=True)
    level.focus()
    page.keyboard.press("ArrowRight")
    page.get_by_role("button", name="Regenerate").click()
    page.wait_for_timeout(300)
    assert slow, "the save was not held"
    level.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(200)
    page.locator(".top nav button", has_text="Site").click()
    page.wait_for_selector(".lot-list button", timeout=10000)
    if not page.locator(".float details.saved .link-row").first.is_visible():
        page.locator(".float details.saved summary").click()
    page.locator(".float details.saved .link-row", has_text="second A").first.click()
    page.wait_for_timeout(500)
    letgo[0] = True
    for r in slow:
        r.continue_()
    page.wait_for_function(f"() => location.search.includes('{made[0]}')", timeout=30000)
    page.unroute("**/api/projects/*/options", hold_saves)
    assert page.evaluate(selected, made[1]) == floors + 2, "the kept preview was lost on opening another project"
    print("a preview kept on leaving survives opening another project")
    b_opts = page.evaluate("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => Object.keys(j.project.options))", made[1])
    a_opts = set(page.evaluate("(p) => fetch(`/api/projects/${p}`).then((r) => r.json()).then((j) => Object.keys(j.project.options))", made[0]))
    wrong = [u for u in posts[:sent] if "oid=" in u and u.split("oid=")[1] not in a_opts]
    assert not wrong, f"project A's edit used an option from elsewhere: {wrong}, B has {b_opts}"
    check_undo_inside_commands(page, url)
    check_curves(page, url)
    check_cplanes(page, url)
    check_solids(page, url)
    check_option_letters(page, url)
    print("console errors:", errors or "none")
    assert not errors, errors
    b.close()

