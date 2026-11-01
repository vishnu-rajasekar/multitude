# Multitude logo

A lowercase m drawn like a massing plan: three bars on a shared top, with one leg in the app's accent
orange, the piece of a design being changed.

| File | Use |
|---|---|
| `multitude-mark.svg` | The icon, on its dark rounded square. The one drawing everything else comes from |
| `multitude-mark-flat.svg` | The mark alone, no background; white parts follow the text colour |
| `multitude-logo-on-light.svg`, `multitude-logo-on-dark.svg` | Mark with the name, for a website or PDF header |
| `png/` | The icon at 16 to 512 px |

The name in the two logo files is live text in the visitor's sans font, so it can look slightly different
from one machine to another. Use a PNG or export it as outlines where that matters.

To change it, edit the two mark files and the `LogoMark` drawing in `web/src/ui.tsx`, then run
`uv run --with pillow python scripts/build_logo.py`. Rebuild the Rhino plug-in to pick up its icon.
