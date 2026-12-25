# 8. Core keeps the choices, the windows work out the colors

The look is its own module: `core/arai/appearance` and, in the app, `theme.ts`, `look.tsx`,
`Backdrop.tsx` and `AppearancePage.tsx`.

**Core stores only what was chosen**, as `Settings.appearance`: three colors, a kind of background and a
few options. Both windows follow it, and a brain can change it with one Safe tool, `change_appearance`.
The tool only touches ARAI's own windows and can be put back, so ARAI doesn't ask first.

**`theme.ts` turns three colors into the whole palette**, as CSS variables. Styles must use those
variables and never a fixed color. Every color used for words or for the microphone and camera lights is
shifted until it has a contrast of at least 4.5 to 1 on every surface (the WCAG guideline for text). The
tests check this over 343 backgrounds. So no choice can hide a recording light or an approval card.

**Words never sit straight on a picture.** The window measures the darkest and brightest parts of the
picture, and panels become as solid as those need. "See-through" is therefore a wish, not a promise.

**Pictures are copied, not linked.** Core shrinks the picture to at most 2560 by 1600, drops details
such as the place it was taken, and keeps it in the data folder. Windows get it over the private
connection, so the content policy stays closed to outside addresses. Copies that no saved look uses are
deleted.

**Limits.** Pictures only, no video. Brains can't choose a picture, because that would mean reading a
file of the user's. Text size zooms the whole window, so large text leaves less room in a small one.
