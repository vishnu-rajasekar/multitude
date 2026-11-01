"""Make every logo file from the one drawing, docs/brand/multitude-mark.svg.

  uv run --with pillow python scripts/build_logo.py

Writes web/public (favicon, touch icon), docs/brand (PNGs and a logo with the name, for a website
or a PDF) and rhino/MultitudePanel/Resources/multitude.ico (plug-in and panel icon).
"""

from __future__ import annotations

import io
import shutil
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "docs" / "brand"
MARK = (BRAND / "multitude-mark.svg").read_text()
FLAT = (BRAND / "multitude-mark-flat.svg").read_text()
SIZES = (16, 24, 32, 48, 64, 128, 180, 256, 512)
NAME_FONT = "'Geist Sans', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"


def lockup(ink: str) -> str:
    """The mark beside the name. The name stays as text, so it needs a sans font where shown."""
    inner = FLAT.split(">", 1)[1].rsplit("</svg>", 1)[0].replace("currentColor", ink)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 168 32" role="img" '
        f'aria-label="Multitude">{inner}<text x="34" y="23.2" font-family="{NAME_FONT}" '
        f'font-size="22" font-weight="600" letter-spacing="-0.5" fill="{ink}">Multitude</text>'
        "</svg>\n"
    )


def main() -> None:
    (BRAND / "multitude-logo-on-light.svg").write_text(lockup("#16161a"))
    (BRAND / "multitude-logo-on-dark.svg").write_text(lockup("#ffffff"))
    shutil.copy(BRAND / "multitude-mark.svg", ROOT / "web" / "public" / "favicon.svg")
    png_dir = BRAND / "png"
    png_dir.mkdir(exist_ok=True)
    images = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        for size in SIZES:
            page = b.new_page(viewport={"width": size, "height": size})
            page.set_content(
                f"<style>html,body{{margin:0;background:transparent}}svg{{display:block;width:{size}px;"
                f"height:{size}px}}</style>{MARK}"
            )
            data = page.screenshot(omit_background=True)
            images[size] = Image.open(io.BytesIO(data)).convert("RGBA")
            images[size].save(png_dir / f"multitude-{size}.png")
            page.close()
        b.close()
    # A square, flat icon for a phone's home screen: the system rounds the corners itself.
    touch = Image.new("RGBA", (180, 180), "#16161a")
    touch.alpha_composite(images[180])
    touch.convert("RGB").save(ROOT / "web" / "public" / "apple-touch-icon.png")
    # Bitmap entries rather than PNG ones: some icon readers on the Rhino side only know bitmaps.
    ico = ROOT / "rhino" / "MultitudePanel" / "Resources" / "multitude.ico"
    images[256].save(ico, format="ICO", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 256)],
                     bitmap_format="bmp")
    print("wrote", ico.stat().st_size, "bytes of icon")


if __name__ == "__main__":
    main()
