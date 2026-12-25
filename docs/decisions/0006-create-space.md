# 6. The Create space keeps its objects in Core and follows hands in the window

Create is a page where ARAI and the user build 3D objects together. It is its own module:
`core/arai/create`, `app/src/create`, and one line each where the app registers it.

**Core owns the objects.** Every change, from a brain, a hand, the mouse or a typed number, goes
through `Space`, which checks it, saves it and makes it undoable. While something is held, the window
moves it alone and sends one change when it is let go, so a gesture is one undo step.

**The tools are Safe.** They only touch ARAI's own space and can be undone, so ARAI doesn't ask first.
They still go through the gate and the activity log. Undo steps last until ARAI closes.

**Hands are found in the window.** MediaPipe's hand model runs in the web view on the graphics card,
or on the processor if that fails. This keeps the camera picture out of Core and saves copying
30 pictures a second. It adds about 22 MB to the app. `hands.ts` finds hands, `gestures.ts` makes them
steady pointers, and `manipulate.ts` decides what they do. The last two know nothing about MediaPipe
or 3D drawing, so either can be replaced and both are tested without a camera.

**Shapes are numbers, never code.** An object is a named shape, an outline of up to 160 corners
(pushed out from the front or the top, or spun around the upright axis), or a model of up to 60 such
parts. A brain can look something up on the web and describe it this way. Core checks every number,
refuses outlines that cross themselves, and nothing from a brain or a page is ever run. We considered
downloading ready 3D files instead. They would be more detailed, but they bring licences, large
downloads and a file parser that has to be safe with files from strangers.

`forms.py` holds the rules, `forms.ts` the outlines of the ready shapes and `geometry.ts` the drawing.
Outlines are kept as parts of the object's own box, so stretching works the same for every shape. A
model is one object, so moving, copying and undoing it needed nothing new.

**Grain is removed first.** In dim light the model found no hands at all, even still ones, because of
the grain in the picture. Darkness alone matters little. The window now gives the model a copy
640 pixels wide with a 1.5 pixel blur. Measured on 72 simulated frames for each light, with photos of
three hands moving over a cluttered background:

| Light | Full picture | Cleaned copy |
|---|---|---|
| Good | 68 of 72 | 70 of 72 |
| Dim, with grain | 0 of 72 | 71 of 72 |
| Dark, with grain and a bright window | 0 of 72 | 72 of 72 |

Brightening the picture added nothing. Lower confidence limits invented extra hands. Mixing in the
previous frame made moving hands harder to find. The grain was simulated, so real cameras will differ.

**What it costs.** The content policy now allows WebAssembly and files from the app itself. MediaPipe
contains code that reports usage statistics to Google. The policy blocks it, so `connect-src` must not
be widened to outside addresses.

**Licences.** `app/public/hands/hand_landmarker.task` is Google's MediaPipe hand model (float16,
version 1), and the MediaPipe library is Apache 2.0 too. three.js is MIT.
