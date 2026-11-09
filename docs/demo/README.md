# The demo video

`multitude-demo.mp4`: about 109 seconds, 1920 x 1080, 30 fps, captions in the picture, no sound.
The app fills the whole frame, as in the Bonobo demo: the browser window is 1920 x 1080 and each
frame is used pixel for pixel. The page runs at double density, but Chrome's screen stream sends
frames at the window's own size (1920 wide), so where the camera eases in (up to 2x) the picture is
enlarged and slightly soft. About 12 MB.
`poster.png` is one frame of it. `embed.html` is the snippet for a website.

It is the real app on 1578 Lexington Avenue, Manhattan (R7-2 with a C1-5 overlay), driven by
`scripts/record_demo.py`, then edited in code: waits for the server are cut out, the camera eases in
to the part that matters, and each shot has a short caption. Nothing is faked; only the waiting is
removed. Say so if asked.

Shots, in order: the city map of vacant lots; the zoning limits with their sections, and the
affordable housing bonus; the brief; a recipe filling the envelope; recipes changing live; a rule
broken and repaired; an operative verb typed as a command (Notch, cutting the building's corner);
edits replaying on a new recipe; annual daylight drawn on every floor, cut storey by storey;
windows changed from punched to ribbon and the light following; EN 17037's other parts (view out,
sunlight on 21 March, glare) room by room; the facade section with its
U-values and cold-surface checks, then a masonry cavity wall and its heating; the comparison;
modelling as in Rhino (a closed polyline, ExtrudeCrv, Twist, Box, Bend).

## Make it again

```sh
uv run --with pillow --with imageio-ffmpeg python scripts/record_demo.py          # about 8 minutes
uv run --with pillow --with imageio-ffmpeg python scripts/record_demo.py render   # edit only
```

It starts its own server on a throwaway project folder, so your projects are not touched. It needs
Chrome; on a Mac, headless Chrome draws with the GPU at about 30 frames a second. The captured
frames go to a temporary folder (`DEMO_WORK` to choose another), so `render` alone can change the
edit (captions, timing, camera) without driving the app again. Shots and captions are in `script()`;
the look is in `render()`.

## On a website

Copy `multitude-demo.mp4` and `poster.png` next to your page and paste `embed.html`. It plays in every
current browser. No autoplay, so visitors choose to start it.

## In a PDF

Place `poster.png` as the image and link it to the video's web address. Do not embed the video in the
file: PDF video plays in Adobe Acrobat at best, and shows nothing in browsers and Preview.
