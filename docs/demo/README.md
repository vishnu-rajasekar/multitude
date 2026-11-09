# The demo video

`multitude-demo.mp4`: about 2 minutes, 1920 x 1080, 30 fps, captions in the picture, no sound.
The app fills the whole frame, as in the Bonobo demo: the browser window is 1920 x 1080 and each
frame is used pixel for pixel. The page runs at double density, but Chrome's screen stream sends
frames at the window's own size (1920 wide), so the camera stays at full frame except for a gentle
push in (at most 1.25x) on the brief and the comparison table, where the page holds still. About
9 MB. `poster.png` is one frame of it (daylight on the building). `embed.html` is the snippet for
a website.

It is the real app on 1578 Lexington Avenue, Manhattan (R7-2 with a C1-5 overlay), driven by
`scripts/record_demo.py`, then edited in code: waits for the server are cut out and each shot has
a short caption with its step in the story. Nothing is faked; only the waiting is removed. Say so
if asked.

It tells one story, in eight steps, each caption labelled with its step:

1. **Find a lot.** The city map of vacant R6 and R7 lots; search, pick the corner lot. The map's
   flight to the lot is cut out.
2. **Read the rules.** The zoning limits with their sections, then the affordable housing bonus.
3. **Set the brief.** 5,000 m², about 57 homes, under the legal maximum.
4. **First massing.** The fill recipe meets the target and every check passes; kept as option A.
5. **Shape it.** A courtyard instead; too big, so the app names the broken rules and finds the
   smallest change that passes; Notch opens the corner, typed like a Rhino command; one storey
   lower, the notch is kept; kept as option B.
6. **Test it.** Annual daylight in every room, in an isometric view of the whole building; ribbon
   windows and the light following; EN 17037's view out, sunlight and glare; a masonry cavity wall
   with its section, U-values and cold-surface checks; heating and cooling with it.
7. **Decide.** A and B side by side on the same numbers (both studied again with the new windows
   and wall, off camera), then the .3dm for Rhino.
8. **Or model it yourself.** On a fresh project on the same lot: a closed polyline, ExtrudeCrv,
   Twist, Box and Bend, all inside the lot and under the base height, every check passing.

## Make it again

```sh
uv run --with pillow --with imageio-ffmpeg python scripts/record_demo.py          # about 10 minutes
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
