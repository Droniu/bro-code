# The oligarchy brand

The most powerful models in the world get cheap plastic garden chairs, because here they work for you. Four white chairs are mid-argument; the yellow one, empty and facing them, is yours.

Files here: `mark-*.svg` and `mark-16-*.svg` (the chair), `lockup-*.svg` (chair and
wordmark), `avatar.svg`. Scenes and banners are built from
[`assets/src`](../src/README.md).

## What goes where

**Lead material only** (hero, README banner, social card, campaign):
- burgundy as a full background
- the chair scene and its hard shadows
- the 80px headline
- the yellow button

**UI may use:**
- burgundy for links, the main button, the mark and focus rings
- the blush and white surfaces
- Gabarito for titles and plugin names
- one small yellow seat beside the selected plugin
- one row of four chair marks under "Who sits", nowhere else

## Rules of the joke

- White chairs are models. Yellow is always the user: their chair, their choice, their main action in lead material.
- Nobody ever sits in a chair. No people, faces, crowns or gold thrones.
- Copy stays deadpan. The chairs are funny, so the words do not have to be.

## Colour

| Token | Value | Role |
|---|---|---|
| burgundy | `#6E1A2B` | lead ground; UI links, buttons, mark, focus |
| burgundy deep | `#561222` | UI button hover |
| ground shadow | `#4E101E` | chair shadows, command block on burgundy |
| chair white | `#FAF8F8` | chairs, lead text, UI panel |
| white 2 | `#E6DCDF` | second chair tone, small print on burgundy |
| shade | `#CDBEC3` | third chair tone, strong rules |
| blush | `#EFE9EB` | UI ground, command field in the panel |
| blush 2 | `#E4DBDE` | first-time strip, hairlines |
| plum | `#2B1218` | UI text, text on yellow |
| plum soft | `#644B52` | secondary UI text |
| butter | `#F4D35E` | your chair, lead button (`#FADF80` hover) |
| butter 2, 3 | `#DDB640`, `#BC912C` | yellow chair shading |

Measured contrast: white on burgundy 10.75, plum on butter 11.91, plum on blush 14.57, plum soft on blush 6.56 (the lowest text pair measured). Never set yellow or shade text on a light surface.

## Type

| Use | Face | Size |
|---|---|---|
| Lead headline | Gabarito 700 | 80px / .98, -0.022em, three short lines |
| Lead text | Gabarito 400 | 21px |
| Lead commands | DM Mono 400 | 17px / 1.75 |
| UI plugin title | Gabarito 700 | 48px |
| UI headings, plugin names | Gabarito 700 / 500 (800 when selected) | 20px |
| UI reading text | Instrument Sans 400 | 16 to 17px, secondary 15px |
| UI commands | DM Mono | install 19px 500, examples 16px |

Ligatures off in commands. The wordmark is lowercase Gabarito extra bold as outlines, with letters touching and small joints between l-i and a-r. Use the files; do not retype it.

## Shape and space

- One corner radius, 10px. No card shadows, no gradients.
- Rules: 1px, blush 2; shade for the panel's foot.
- Lead: 72px left margin, 48px top, text left and chairs right.
- UI: 1328px content width, 332px list, 44px gap, 48px panel padding.
- Focus: 3px outline, offset 3 to 4px. Burgundy in the UI, yellow or white on burgundy.

## The mark

A plastic chair seen from the front, one solid silhouette with three fanned slots, arms and two legs. One colour: burgundy on light, white on burgundy.

- 24px and up: `mark-*.svg`.
- 16px: `mark-16-*.svg`, a separate drawing with squared slots. Do not shrink the large one to 16px.
- Avatar: `avatar.svg`, a white chair on a burgundy square.

## How the chairs are drawn

A 3D model of one chair traced to flat SVG: three tones, no outlines, one hard shadow in ground shadow. New poses must come from the same model and light. Hand-drawn chairs next to these will look wrong.

## What would ruin it

- a tasteful designer chair instead of the cheap plastic one
- yellow used as a general accent
- the chair scene or burgundy ground behind the UI
- soft shadows, gradients, textures or outlines on the chairs
- provider logos or colours on individual chairs

## Credits

No photos or third-party images. Fonts from Google Fonts: Gabarito, Instrument Sans, DM Mono.
