"""Drive the running app in headless Chrome through every page and save screenshots.

Hard assertions, so this is a check and not only pictures:
  - every page's canvas (map) has real size: a collapsed map passes every text check;
  - picking a lot shows its zoning; starting a study lands on Rules with limits listed;
  - reload restores the same study, page and option (pid and page are in the URL);
  - an explore pick never inherits locks from development mode;
  - no console errors anywhere.

  uv run python scripts/screenshot.py [url] [outdir]
"""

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

    # 4 Design: generate, repair, lock and develop.
    # The fill recipe: envelope filled to the brief's target, then the Design page.
    page.get_by_role("button", name="Fill the envelope to this target →").click()
    page.wait_for_selector(".verdict", timeout=60000)
    page.locator("summary", has_text="Operations").click()
    assert "recipe:fill_envelope" in page.locator(".trace").inner_text(), "fill did not run"
    page.wait_for_timeout(1500)
    page.screenshot(path=out / "04-fill.png")
    page.locator("summary", has_text="Operations").click()
    page.get_by_role("button", name="Add to comparison").click()  # exported later: it has a court
    page.get_by_role("button", name="New option", exact=True).click()
    page.get_by_role("button", name="Generate", exact=True).click()
    page.wait_for_selector(".verdict", timeout=60000)
    page.wait_for_timeout(2500)
    vp = page.locator(".vp-canvas").bounding_box()
    assert vp and vp["width"] > 300 and vp["height"] > 300, f"design: viewport is not visible: {vp}"
    page.screenshot(path=out / "04-design.png")
    if page.get_by_role("button", name="Find the smallest change that passes").count():
        page.get_by_role("button", name="Find the smallest change that passes").click()
        page.wait_for_selector(".repair .link-row", timeout=60000)
        page.screenshot(path=out / "04b-repair.png")
        page.locator(".repair .link-row").first.click()
        page.wait_for_timeout(3500)
    page.get_by_role("button", name="Add to comparison").click()
    # Rhino-like viewport: four views must be drawn; draw a mass by typed commands.
    assert page.locator(".vp-title").count() == 4, "viewport did not show four views"
    vp = page.locator(".vp-canvas").bounding_box()
    assert vp["width"] > 300 and vp["height"] > 300, f"viewport is not visible: {vp}"
    page.screenshot(path=out / "04a-viewport.png")
    before_box = page.locator(".panel h2").filter(has_text="OPT").first.inner_text()
    cmd = page.locator("input.vp-cmd")
    for t in ["Box", "-25,-45", "@8,8", "6"]:
        cmd.fill(t)
        cmd.press("Enter")
        page.wait_for_timeout(150)
    gone = f"() => !document.querySelector('.panel').innerText.includes('{before_box}')"
    page.wait_for_function(gone, timeout=30000)
    assert "Add h" in page.locator(".vp-log").inner_text(), "Box command did not add a mass"
    page.wait_for_timeout(800)
    page.screenshot(path=out / "04d-viewport-box.png")
    page.locator("input.vp-cmd").fill("Undo")
    page.locator("input.vp-cmd").press("Enter")
    page.wait_for_timeout(2500)
    # A spatial verb typed at the command line, on everything selected.
    before_verb = page.locator(".panel h2").filter(has_text="OPT").first.inner_text()
    for t in ["SelAll", "Notch NE 6 6 2"]:
        cmd.fill(t)
        cmd.press("Enter")
        page.wait_for_timeout(200)
    gone = f"() => !document.querySelector('.panel').innerText.includes('{before_verb}')"
    page.wait_for_function(gone, timeout=30000)
    page.locator("summary", has_text="Operations").click()
    assert "verb:notch" in page.locator(".trace").inner_text(), "notch verb did not run"
    page.wait_for_timeout(800)
    page.screenshot(path=out / "04e-verb-notch.png")
    page.locator("summary", has_text="Operations").click()
    cmd.fill("Undo")
    cmd.press("Enter")
    back = f"() => document.querySelector('.panel').innerText.includes('{before_verb}')"
    page.wait_for_function(back, timeout=30000)  # Undo steps back over a server verb
    page.locator("summary", has_text="Masses and locks").click()
    page.locator(".lock").first.click()
    page.get_by_role("button", name="parallel bars", exact=True).click()
    page.get_by_role("button", name="Regenerate, keep locks").click()
    page.wait_for_timeout(3500)
    page.get_by_role("button", name="Add to comparison").click()
    page.screenshot(path=out / "04c-develop-locked.png")

    # Reload restores the study, the page and the shown option.
    shown = lambda: page.locator(".panel h2").filter(has_text="OPT").first.inner_text()  # noqa: E731
    before = shown()
    page.reload()
    page.wait_for_selector(".verdict", timeout=60000)
    after = shown()
    print("reload restores option:", before == after, "|", after)
    assert before == after, "reload did not restore the shown option"

    # An explore pick made while developing must not inherit locks.
    page.get_by_role("button", name="Explore 40").click()
    page.wait_for_selector("details.more .link-row", timeout=60000)
    page.locator("details.more .link-row").first.click()
    page.wait_for_timeout(3000)
    page.locator("summary", has_text="Masses and locks").click()
    locked = page.locator(".lock.on").count()
    print("explore pick locked masses:", locked)
    assert locked == 0, "an explore pick inherited locks from development mode"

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
    page.wait_for_selector(".verdict", timeout=30000)

    # 5 Evaluate: three tabs.
    page.get_by_role("button", name="Evaluate →").click()
    page.wait_for_selector(".tabs", timeout=10000)
    page.wait_for_timeout(2500)
    assert_map(page, "evaluate")
    assert "Heating degree days" in page.locator(".panel").inner_text(), "climate summary missing"
    page.screenshot(path=out / "05-evaluate-climate.png")
    page.locator(".tabs button", has_text="facade").click()
    page.wait_for_timeout(800)
    page.screenshot(path=out / "05b-evaluate-facade.png")
    page.locator(".tabs button", has_text="structure").click()
    page.wait_for_timeout(800)
    assert "Clear height" in page.locator(".panel").inner_text(), "structure study missing"
    page.screenshot(path=out / "05c-evaluate-structure.png")

    # 6 Decide: comparison and the decision sheet.
    page.get_by_role("button", name="Decide →").click()
    page.wait_for_selector("table.compare", timeout=10000)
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
    print("console errors:", errors or "none")
    assert not errors, errors
    b.close()
