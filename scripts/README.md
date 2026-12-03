# Regenerating the demo video

The site's video is a scripted, silent recording of the demo app with closed captions timed from the recording itself.

```bash
python -m onehealth build && python -m onehealth serve --port 8765 &   # fresh data, app on :8765
(cd site && python -m http.server 8766 &)                           # static site (owner lookup scene)
mkdir -p out && node scripts/record_demo.js out                       # needs Node + Playwright with Chromium
cd out
ffmpeg -y -i raw.webm -an -c:v libx264 -pix_fmt yuv420p -crf 27 -preset slow -movflags +faststart -r 25 demo.mp4
ffmpeg -y -i raw.webm -an -c:v libvpx-vp9 -b:v 0 -crf 40 -row-mt 1 -r 25 demo.webm
ffmpeg -y -ss 2 -i demo.mp4 -frames:v 1 -vf "drawbox=x=0:y=0:w=24:h=24:color=0xfdfdfd:t=fill" -q:v 3 poster.jpg   # title card
cp demo.mp4 demo.webm poster.jpg captions.en.vtt ../site/media/
```

Rebuild the data before each recording: the walkthrough confirms a case, which changes the database.
