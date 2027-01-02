# How the images are made

One plastic chair, modelled in code, rendered in flat tones and traced to SVG.
No dependencies beyond Node 22. The first run downloads the fonts from Google
Fonts into `.fonts/`, which git ignores.

```bash
node assets/src/build.js            # everything, under a minute on a laptop
node assets/src/build.js headers    # demo, banner, social, headers, quote or brand
```

| File | What it holds |
|---|---|
| `scenes.js` | where every chair stands, and the camera. Start here for a new pose |
| `chair.js`, `props.js` | the chair, the dust sheet, the bin and the cooler |
| `render.js`, `trace.js`, `trace-scene.js` | 3D to flat tones to SVG paths |
| `text.js`, `font.js` | text as outlines, because GitHub loads no web fonts inside an image |
| `demo.js` | the README's argument strip. Its quotes are real: change them only with `docs/demo.md` |
| `shapes.js` | the finished mark and wordmark. Do not redraw |

`social` writes `.tmp/social-card.svg`. Open it in Chrome at 1280×640 and save
it as `assets/social-card.png`. GitHub takes that file only by hand: Settings,
General, Social preview.

What the chairs mean and what would ruin them: [BRAND.md](../brand/BRAND.md).
