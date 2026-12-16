# VEIL identity

**Video Encryption for Independent Libraries**

![Editable wordmarks, symbols and small tile](preview.svg)

A field of square pixels meets the cut edge of a play triangle. The missing squares continue in the middle bar of the E. The letters and symbols are editable SVG paths. There are no remote fonts, linked images or script dependencies.

| Use | On a light surface | On a dark surface |
| --- | --- | --- |
| Full wordmark, 96 px wide or larger | [Ink](veil-on-light.svg) | [Ivory](veil-on-dark.svg) |
| Standalone mark, 40 px wide or larger | [Warm](mark-on-light.svg) | [Bright](mark-on-dark.svg) |
| One ink | [Wordmark](veil-mono.svg) | [Symbol](mark-mono.svg) |
| Tab icon or compact tile | [16-pixel drawing](app-icon.svg) | [Same tile](app-icon.svg) |

Leave a margin of at least one large pixel from the drawing on each side. Keep the aspect ratio. Give the wordmark the accessible name **VEIL**. Use an empty alternative when adjacent text already supplies that name.

The dark interface uses ink `#14161C`, ivory `#F9F4E9`, coral `#FF6364`, orange `#FF874D` and amber `#FFC262`. The light drawing uses ink with `#DB3548`, `#E95727`, `#EE8819` and `#E96228`. For a single-color print, set the ink in the monochrome SVG.

`static/veil.svg` is the dark-surface wordmark and `static/mark.svg` is the small tile. Keep both copies in sync with their masters when exporting the desktop and Watch builds.
