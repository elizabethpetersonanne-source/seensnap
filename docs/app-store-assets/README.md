# SeenSnap App Store artwork kit

**Draft design tools and brand artwork. Actual release-native screenshots are not included. Nothing in this kit is ready to upload as a product screenshot without those captures and review.**

1. Unzip the entire folder. Keep the folder structure intact.
2. From this folder, run `python3 -m http.server 8765 --bind 127.0.0.1`.
3. Open `http://localhost:8765/composition.html` in a current browser.
4. Review the six frames, then choose genuine iPhone/iPad release screenshots. All processing stays on your computer. No account or external upload is required.
5. Follow `APP_STORE_ASSETS.md`. Export buttons stay disabled until the native captures and operator review are present. Downloaded PNGs have exact App Store canvas dimensions and no alpha channel.

The preview always shows a draft watermark; exported artwork omits it only after capture/review requirements are met. The exporter does not verify content rights or certify Apple compliance. Inspect each exported file before upload.

## Included

- `composition.html` — local storyboard and optional screenshot export.
- `render-native-captures.cjs` — batch composition of actual native workflow captures, with input validation, contact sheets and provenance hashes. See `RENDER_NATIVE_CAPTURES.md`.
- `APP_STORE_ASSETS.md` — sequence/copy, capture instructions, Apple source links and dimensions.
- `branding/seensnap-mark-gold.png` — existing approved mark, unmodified bytes.
- `fonts/` — exact Instrument Sans fonts used by the app, with licenses.
- `artwork/scenedna-background.png` — generated decorative background; not app UI.
- `artwork/brand-hero-concept.png` — generated brand concept for marketing exploration; not a substitute for actual App Store screenshots.

Do not submit the blank layouts, draft watermark, generated concept art alone, or screenshots showing features unavailable in the selected build. Keep actual captures private if they contain personal account information.
