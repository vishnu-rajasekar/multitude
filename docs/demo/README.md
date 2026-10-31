# The demo recording

`multitude-demo.mp4`: about 2 minutes, 1600 x 960, captions in the picture, no sound. It drives the real
app on 1090 Ashford Street. To record it again after a change:

```sh
uv run uvicorn multitude.api:app --port 8000     # in another terminal
uv run playwright install ffmpeg                 # once
uv run --with imageio-ffmpeg python scripts/record_demo.py
```

## On a website

Copy `multitude-demo.mp4` and `poster.png` next to your page and paste `embed.html`. Plays in every
current browser. No autoplay, so visitors choose to start it.

## In a PDF

Place `poster.png` as the image and link it to the video's web address. Do not embed the video in the
file: PDF video plays in Adobe Acrobat at best, and shows nothing in browsers and Preview, which is how
most people will open an application. A link needs the video online first, for example on your website
or an unlisted video page.

Good to know: this is a scripted walk, so it moves evenly and shows no hesitation. Say so if asked. A
recording of your own hands, following `docs/DEMO.md`, would show the viewport's feel better.
