# Scene vocabulary (format `construct-scene` version 2)

Metres, **Y up, the front faces +Z** (a viewer's yaw 0 looks at the front). Angles in
degrees. Rotations apply X, then Y, then Z, about the part's own origin. Unknown keys are
errors: the closed vocabulary is the safety boundary.

## Skeleton

```json
{
  "format": "construct-scene", "version": 2,
  "id": "lowercase-id", "title": "Human title",
  "subject": {"category": "object", "summary": "one or two sentences", "accuracy": "generic", "synthetic": false},
  "units": "m", "seed": 7,
  "sources": [{"id": "request", "kind": "user_request", "title": "The user's request", "rights": "user_private"}],
  "facts":   [{"key": "height", "value": 0.42, "unit": "m", "certainty": "inferred", "source": "request", "note": "why"}],
  "assets":  [],
  "parts":   [ ... ],
  "articulations": [ ... ], "labels": [ ... ], "anchors": { ... },
  "annotations": [ ... ],
  "presentation": { ... },
  "animation": { ... }
}
```

- `subject.category`: `architecture, object, machine, vehicle, organism, fictional, cd, book, artwork-carrier, other`.
- `subject.accuracy`: `generic` (a typical example), `approximate` (based on this particular thing, imprecise), `documented` (its key parts cite evidence; the audit enforces it), `original` (a new design: nothing real to reconstruct; the caption says ORIGINAL DESIGN), `recorded` (a run of a model, drawn from its recording: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py netlogo` sets it; the caption says RECORDED RUN). `check` prints "evidence-backed key parts: n of m": how many key parts (mass and identity) are themselves verified or user-supplied; 0 is normal for a generic reconstruction.
- `subject.synthetic`: `true` only for examples and demonstrations; a real request is `false`, its `request` source `user_private`.
- Facts hold known values only. **An unknown fact is absent**: never `null`, never a guess.
- A `verified` fact carries `"quote"`, the exact sentence or table row of its source's saved
  snapshot (`fetch`), and `"as_written"` when the figure is written otherwise ("25.5 in");
  `check` warns `fact-unquoted`, `quote-missing` and `number-not-in-quote`.
- `"requirement": true` marks a fact as something the thing must have or do: the user's ("two seats",
  citing the request) or its documentation's ("a 64-slot modulation matrix", citing the manual). It
  needs a `source`. A designed part that realises it names it in `basis` and stays `inferred`: the
  provenance view counts it as designed to a requirement, apart from free design, and lists the
  requirements' sources; `check` warns `requirement-unmet` when no part names one.
- A part's real colour (a car's paint, a stall's red wood) goes in `look.color` (`#rrggbb`): it shows in the solid view and in every export, while the light view keeps the house palette. Only what is light (a bulb, a neon tube, a screen: `look.glow` from 0.5) keeps its own colour in the light view too; a sign's lettering is artwork and keeps its colours.
- Colour is the renderer's: every construct renders in one house palette. Never write `presentation.style_hint` (it is ignored, with a warning). If the person explicitly asks for a colour, the host applies it: `build --palette amber` (palettes `violet, cyan, amber, green, ice, rose`; `--identity` tints `none, warm-wood, stone, steel, brass, bio, ember, ice, paper`).

## Parts

```json
{"id": "tower", "label": "Tower", "role": "mass", "certainty": "inferred", "stage": 1,
 "basis": ["tower.height"], "source": null,
 "shape": {"type": "lathe", "profile": [[3.6, 0], [2.8, 20]]},
 "at": [0, 0, 0], "rotate": [0, 0, 0], "scale": 1,
 "look": {"fill": "glass"}, "repeat": null, "mirror": null, "motion": null, "floating": false}
```

| field | values |
|---|---|
| `role` | `mass` silhouette/primary volume · `structure` supporting construction · `detail` small/repeated (fades first) · `identity` the recognisable features (identity tint, glow) · `data` emphasised point/light (accent, strong glow) · `ornament` atmosphere (motes, sparkle) · `ground` survey/base lines · `artwork` a face carrying an image |
| `certainty` | `verified` (needs `source` or a verified basis fact) · `user_supplied` · `traced` (fitted to an orthographic reference cited as `source`) · `inferred` · `decorative`; or `{"size": .., "shape": ..}` when they differ (a body whose length is verified and whose outline is traced). A feature the user asked for whose size you chose: a `user_supplied` fact ("three blades") as `basis`, the part `inferred` |
| `stage` | 0–7, assembly order (foundation first); a then-and-now building assembles structurally instead ([animation](animation.md)) |
| `basis` | fact keys the part's dimensions come from; an entry may instead be `{"kind": "trace", "file": "traces/body.json"}`, the trace its outline was read into (a traced outline, a shape drawn from points (a profile, a path, a curve, a loft's sections), needs one: `check` warns `traced-no-trace`; a traced box or cylinder sized from a drawing needs none); in a new design also `{"kind": "measured", "fact", "scale"?}`, `{"kind": "principle", "source", "note", "quote"}` or `{"kind": "decision", "note"}` (provenance: what a design rests on) |
| `look` | `tone` (`accent, bright, hairline, structure, dust, identity, data, faint`), `line` (`auto, solid, dashed, dotted, none`), `fill` (`auto, none, glass, dark`), `glow` 0–1, `weight` 0.25–3, `alpha` 0.05–1 — use sparingly: role and certainty already set the look. `fill: glass` is only how the light draws a part: real glass (a pane, a window, a crystal) also says glass, glazing or window in its id (`hood-door-glass`), which the solid view, exports, prints and kits go by |
| `floating` | `true` for things that truly hover (a beam of light, a halo, a creature's bell, motes); everything else must rest on something |
| `data_line` | `true` on a line a generator drew from recorded data (`python3 ${HERMES_SKILL_DIR}/scripts/cli.py netlogo` marks its tracks, fronts and axes): it is the data's drawing, not an object, and `no-surface` does not ask it for a surface. It holds only on a part from the recording's own `dataset` source under an intact data lock; written by hand, it excuses nothing |
| `opening` | `door`, `window`, `arcade`, `vent`, `hatch` or `court` (open to the sky: only sight lines from above pass): the part frames a real opening the outside may see in through (its jambs, its frame, its arcade). Shell closure (`check`) lists what is seen in through it apart, as declared, never as a `shell-leak`: the sight lines through its box (and the box round declared parts that touch), or a gap with it at its mouth; a gap beside it is still a `shell-leak`. A part on a joint and a facade's own openings are declared already. Do not declare a slot between two walls that should meet: close it |
| `reference` | `true` for survey or GIS geometry kept as evidence (a city's roof planes, a cadastral footprint, a scanned outline): it stays in the scene for the checks and the provenance, is drawn only as a faint line, and is left out of the solid view and exports once the modelled parts cover it (60% of its surface within 3 m of a modelled surface). `presentation.references`: `auto` (that rule, the default), `show` or `hide` |
| `anchor` (box, sphere) | `center` (default) or `base` (sits on `at`) |
| `artwork` | `{"slot": "cover-front", "asset": "cover", "face": "front", "mask": "rect"}` — see Artwork |

### Shapes

| type | parameters | use for |
|---|---|---|
| `box` | `size [w,h,d]`, `ribs` 0–32 (panel lines), `anchor` | plinths, cases, rooms, boards |
| `cylinder` | `radius, height`, `segments` 6–96, `ribs` (vertical lines), `rings` (horizontal), `caps` | columns, feet, platters, knobs (base at `at`, along +Y) |
| `cone` | `radius_bottom, radius_top, height` (+ cylinder options) | lampshades, spires, beams, funnels |
| `sphere` | `radius` or `radii [x,y,z]`, `lat` 2–24, `lon` 3–48, `anchor` | heads, domes, bodies, ellipsoids |
| `torus` | `major, minor`, `segments, sides, rings` | rails, rims, tyres, rings |
| `lathe` | `profile [[radius, y], ...]` revolved about Y, `segments`, `meridians` | towers, bottles, vases, lamps, bells, records (flat profile = grooves) |
| `tower` | `radius, height`, `sides` (0 round, 3+ polygonal), `roof` cone · pyramid · spire · onion · flat · none, `roof_height`, `taper`, `profile` straight · parabolic (narrowing ever faster: the Sagrada Família's bell towers), `eave`, `windows [rows, per_row]` | castle towers, turrets, minarets, lighthouses, silos |
| `roof` | `size [w, d], height`, `style` gable · hip, `ridge` x · z, `overhang`, `courses` | pitched roofs on a block (stands on its eaves) |
| `dormer` | `width, height, depth, roof_height` (faces +Z, back at z = 0) | windows in a roof (with `repeat`) |
| `facade` | `size [w, h], rows, cols, opening [w, h]`, `arch` round · pointed · flat · none, `kind` windows · arcade, `outline` | a wall's windows or an arcade, facing +Z; `outline: false` on a box face |
| `battlements` | `radius` or `path [[x, z], ...]`, `height, merlon, gap, thickness` | crenellated wall tops and tower tops |
| `shell` | `span, height, reach, bulge, ribs, rows`: a sail from a base edge (on y = 0, `span` wide) up to an apex `height` high and `reach` behind, bulging forward, ribbed | the Sydney Opera House's roofs; pair them with `rotate [0, 180, 0]` and a podium |
| `buttress` | `width, depth, height, steps` (against z = 0, out along +Z) | cathedral and castle walls (with `repeat`) |
| `loft` | `sections [[z, half_width, y_bottom, y_top(, half_width_top)], ...]` back to front along +Z, `round` 0–1 | car bodies and glasshouses, hulls, fuselages: the plan (half-widths) and side profile (bottoms, tops) together |
| `extrude` | `profile [[u,v], ...]` (simple polygon), `height`, `axis` `y` (footprint in XZ, rises) · `z` (front elevation in XY, runs back) · `x`, `ribs` | building plans, gabled houses, book spines, brackets |
| `tube` | `path [[x,y,z], ...]` (Catmull-Rom smoothed), `corners` (indices of path points it keeps as corners: a ridge, an elbow, a pointed arch), `radius` or one per point (taper), `sides` 3–24, `samples`, `longitudinal`, `ring_every`, `caps` | limbs, tentacles, tonearms, pipes, cables, branches |
| `curve` | `points`, `smooth`, `closed` | edges, paths, outlines, shine strokes |
| `paths` | `paths` (up to 4,000 polylines of `[x, y, z]` points, 30,000 points in all), `detail` | many lines in one part: agent tracks, network edges, measured curves (the NetLogo bridge writes them) |
| `mesh` | `vertices [[x, y, z], ...]` (up to 20,000), `triangles [[i, j, k], ...]` (up to 20,000; indices from 0, counterclockwise seen from outside), `edges [[i, j], ...]` (the lines to draw; without it every edge, rims and creases strongest) | a surface a program computed or a scan gave, drawn exactly as written: nothing is welded, smoothed, filled or closed, so an open surface stays open. Its certainty is the whole part's: split it where the evidence changes |
| `plane` | `size [w,h]` facing +Z, `divisions` | doors, windows, signs, artwork faces |
| `grid` | `size [w,d]`, `divisions` | ground plans, decks |
| `points` | `count` ≤ 2000, `region` `{"box":[w,h,d]}` · `{"sphere": r}` · `{"shell": r}`, `sprite` `disc, ring, square, soft`, `size_px` | dust, spores, stars, sparks |
| `marker` | `sprite`, `size_px` | one emphasised point |

### Repeat and mirror

- `"repeat": {"count": 2-64, "step": {"at": [dx,dy,dz], "rotate": [rx,ry,rz]}}` — copies
  stepped from the first (rotate is about each copy's own `at`). **`at` is the FIRST copy, not the group's middle:**
  three lancets 1.2 m apart centred on a gable at x = 0 start at x = -1.2 (`"at": [-1.2, y, z]`, `"step": {"at":
  [1.2, 0, 0]}`); with `"at": [0, y, z]` they run 0 to 2.4 and sit 1.2 m off the gable's axis. To centre `count`
  copies on a point, subtract (count - 1) / 2 x step from it, or say so: `"anchor": "centre"` makes `at` the middle
  of the run (`"repeat": {"count": 3, "anchor": "centre", "step": {"at": [1.2, 0, 0]}}` at the gable's axis gives
  -1.2, 0 and 1.2). The default, `"first"`, is how every scene so far reads. The audit names the slip
  (`repeat-anchor`) and gives the corrected `at`.
- `"repeat": {"count": n, "radial": {"axis": "y", "center": [x,y,z], "span": 360}}` —
  copies around an axis (railings, petals, spokes, tentacles).
- `"phase_step": 0.083` — offsets each copy's motion phase (a ripple).
- `"mirror": "x"` — adds the reflection across the plane x = 0 (bilateral symmetry).

### Motion (object-relative)

The pivot is a **world point** and the axis a **world direction** for the first copy
(default pivot: the part's `at`); repeat and mirror copies carry them along.

| type | fields | example |
|---|---|---|
| `spin` | `axis, rpm` (±120), `pivot` | platter 33.33, fan, rotating beam |
| `swing` | `axis, degrees` (≤ 90), `period`, `pivot`, `phase` | hinge, tonearm drift, tentacle sway, pendulum |
| `bob` | `axis` (direction), `distance`, `period`, `phase` | floating, piston, breathing body |
| `pulse` | `period, amount` (0–1) | heart, lamp, glowing core |

## Articulations (one-shot opening)

Lids, boards, doors, drawers, a disc lifted from its tray: things that open once and hold.

```json
"articulations": [
  {"id": "lid-open", "type": "hinge", "parts": ["lid", "booklet"], "axis": [0, -1, 0], "pivot": [-0.071, 0.0625, 0.0052], "amount": 108, "order": 0},
  {"id": "booklet-out", "type": "slide", "parts": ["booklet"], "axis": [1, 0, 0], "amount": 0.07, "order": 1},
  {"id": "disc-lift", "type": "lift", "parts": ["disc"], "axis": [0, 0, 1], "amount": 0.03, "order": 1},
  {"id": "disc-turn", "type": "turn", "parts": ["disc"], "axis": [0, 0, 1], "pivot": [0.003, 0.0625, 0.0004], "amount": 360, "order": 2}
]
```

`hinge` (degrees, ±180, needs `pivot`), `turn` (degrees, ±1080, needs `pivot`), `slide` and
`lift` (metres along `axis`; lift defaults to up). Axes and pivots are world values in the
**closed** pose. List every part that moves with it: a booklet inside a lid is in the lid's
hinge too. Later `order`s ride on earlier ones (the booklet slides out of the opened lid).
Positive rotation follows the right-hand rule about `axis`: a lid hinged on its left edge
(front +Z) opens towards the viewer with `axis [0, -1, 0]` and a positive amount.
`presentation.still_pose`: `open` (default) or `closed` for the still frame.
`presentation.labels`: `true` opens the page with the labels showing (a reading the construct
needs, such as a NetLogo run's legend); otherwise they wait for **L**.
`reading` (optional, top level): `how`, up to 8 short lines on how to read the construct, shown
in a panel (**H**); for a construct whose height is time, `clock` (`label`, `from`, `to`, `top` in
metres, `scale` linear or sqrt) and `series` (up to 6, each a `name` and up to 400 `[time, value]`
pairs) add a replay bar that draws it up to a moment, with the counts at that moment.
A number with a unit in `how` or an annotation that clearly names a fact (every telling word of its
key in the same clause) must agree with it: when the scene changes, the audit's `stale-number`
names a line still giving the old value. Better: say each number once, from the fact.

## Labels (text the renderer sets from facts)

```json
"labels": [
  {"id": "spine-title", "part": "tray", "face": "left", "field": "title", "role": "title",
   "orientation": "vertical-down", "region": [0, 0.04, 1, 0.58]}
]
```

`field` names a fact (the label shows its value and inherits its certainty); `text` is
decorative literal text instead. `face` (box: `front back left right top bottom`; plane:
`front back`; cylinder/lathe: `top bottom`; default front/top), `region [u0, v0, u1, v1]`
(0..1 across the face, v downwards), `orientation` `horizontal | vertical-down` (spines,
reading top to bottom) `| vertical-up`, `role` `title | creator | meta | catalog | body |
decorative`, `align` `left | center | right`. Never put text in geometry; never label a fact
you do not know (the compiler refuses a label whose fact is missing).

## Anchors

`"anchors": {"front": {"part": "lid", "face": "front"}, "spine": {"part": "tray", "face": "left"},
"grip": {"part": "handle"}, "base": {"point": [0, 0, 0], "up": [0, 1, 0]}}` — all optional. They
tell a host which face to show face-out, which face a rack shows, where it rests and where it
is held. Unstated ones come from the bounds (front +Z, spine −X, base bottom centre). Give
`front` and `spine` for every CD, book and other shelved object.

## Annotations

`{"id": "lantern", "text": "Lantern room", "part": "lantern", "offset": [0, 1, 0]}` — short
review labels with a leader line. The anchor is the **top centre of the part's first copy's
box**, plus `offset` (metres); it follows the part when it opens. Shown with `labels=1` or
the L key. Mark inferred or decorative content in the text ("Beam (decorative)").

## Presentation

```json
"presentation": {
  "framing": {"yaw": 30, "pitch": 18, "fit": 1.0, "target": null},
  "views": [{"id": "detail", "label": "Detail", "yaw": 20, "pitch": 8, "distance": 1.5, "target": "lantern"}],
  "atmosphere": {"haze": 0.7, "scanlines": true, "vignette": true, "grid": true, "projector": false, "motes": 0.4},
  "occlusion": "xray", "certainty_style": "subtle", "background": "deep", "float": 0
}
```

Built-in views: `hero, front, side, back, top, three-quarter`. A view with `target` frames
that part alone; `distance` multiplies the distance fitted to that target (or to the whole
object without one), so a small target with `distance: 1` is already a close-up — raise it
(1.5–3) to keep context. In the solid view a close view cuts away what stands in front of its
target (a wall in front of a room); `"cutaway": false` keeps it. `review` captures each of your views as `view-<id>.png`. A view named
`open` is the one that best shows the opened pose; give one whenever the object has
articulations. A view's `fov` is its lens, the vertical field of view in degrees (more than 0,
less than 180); without it every view has the page's 34. A camera given as where the eye
stands, what it looks at and its lens is a view of its own: `{"id": "door", "eye": [0, 1.7, 6],
"target": [0, 1.2, 0], "fov": 60}` (points in metres; it takes no yaw, pitch, distance or fit,
and the eye stays within 88 degrees of the horizon). `projector` draws an emitter with
light rays and rising motes under small objects; `float` drops the survey ground below a
hovering subject; `certainty_style: "explicit"` dashes everything inferred.

## Animation

```json
"animation": {
  "assembly": {"style": "ceremony", "seconds": 6, "interference": true, "order": "build"},
  "idle": {"life": "alive", "events": ["scan", "sweep", "shimmer"], "cadence": [5, 11], "strength": 0.6},
  "camera": {"drift": 6, "breathe": 0.03, "tour": [{"view": "detail", "at": 14, "fly": 3}, {"view": "hero", "at": 22, "fly": 3.5}]},
  "reduced_motion": "still"
}
```

Details and choices: [animation](animation.md).

## Artwork

```json
"assets": [{"id": "cover", "path": "assets/cover.png", "sha256": "<64 hex>", "media_type": "image/png",
            "rights": "user_private", "provenance": "authentic", "source": "user-photo"}]
```

and on a part with a face (box, plane, cylinder, lathe):
`"artwork": {"slot": "cover-front", "asset": "cover"}`. Slots name the place an image belongs:
`cover-front, cover-back, inlay, disc, label, booklet-page-1 … 64`, each once. Leave `asset`
out for an empty slot a host fills later. `face` as for labels; `mask` `rect` or `circle`
(with `inner_radius` in metres for a disc's hole); `region` a part of the face.
`provenance`: `authentic` (the real artwork: needs `permitted`/`user_private` rights and a
cited source), `user_photo`, `synthetic`, `generated-decorative`. Paths are relative to the scene's folder. The build
embeds only bytes whose hash matches; anything else is an empty slot. Compute the hash
with `shasum -a 256 file` (or Python's `hashlib`).

## Budgets

1,024 parts, 8,192 copies, 32 moving copies, 16 articulations, 48 labels, 48,000 lines,
64,000 triangles, 6,000 points, coordinates within ±500 m.

What costs on the page is lines and triangles: a copy (`repeat`, `mirror`) draws the same lines as a part of its own,
and costs almost nothing beyond them. So at the part limit, never make each window, baluster or tile its own part: a
row of like elements is one part with `repeat` (a row of windows, a balustrade, a tile course; a grid is a few such
rows), a symmetric front uses `mirror`, and elements never seen apart are one part (a window frame and its sill as
one extrude). Over the line or triangle budget: lower `segments`, `meridians`, `ribs`, `lat/lon`, draw small elements
lighter (a tile as one stroke in `paths`, not a box), drop fills (`"fill": "none"`) on thin parts, and leave out backs
and insides nobody sees; past that, the subject is a world of constructs (WORLDS.md).
