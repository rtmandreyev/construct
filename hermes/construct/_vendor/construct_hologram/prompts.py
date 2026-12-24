"""The authoring package for any model: prompts and a parameter schema, generated from the
toolkit's own tables so they never drift from the validator.

    python3 cli.py prompts --out prompts/

Files:
  system.md          rules every author follows (any model, any host)
  params.md          the simple path: fill a parameter document (recommended for small models)
  scene.md           the full path: write a scene (capable models)
  repair.md          the loop a host or runner drives: check, send the repair text, retry
  vision-review.md   an optional self-review of the renders for models that can see images
  trace.md           the vision step that traces a shape from a reference image (construct trace)
  params.schema.json JSON Schema of a parameter document, for hosts that can constrain output
"""

import json
from pathlib import Path

from . import params as params_mod
from . import product
from . import scene as scene_mod
from . import tiers

HERE = Path(__file__).resolve().parent
CONTRACT = product.CONTRACT

# The one research text (stage 2, part 1): every surface carries this, generated from here (scripts/sync_research.py
# writes the marked blocks in SKILL.md, references/effort.md and both Hermes skills; the prompts and the MCP
# instructions read it), and a parity test fails when a copy differs.
RESEARCH = """**Research comes first, always: it is the core of a construct.** Research before the first part,
in every mode and for every subject: fast mode models less, never researches less. A named real
subject (a brand and model, a named building or place, a species) is researched by name. A generic
or original subject ("a desk lamp", an invented car) researches the real things it rests on: real
examples of its kind, their sizes, joints, mechanisms and materials. Only "research: off" from the
user skips it, and that is the user's call; `check` refuses a scene with no research record.
Climb the ladder, and stop when the shape is answered:
1. measured drawings, blueprints, plans, patents, templates (a guitar body template, a luthier's
   plan, a car blueprint);
2. dimension tables and spec sheets;
3. straight-on photographs on a clean background, traced with `trace-photo`;
4. other photographs, read by eye and graded `inferred`.
Search for each with the subject's name and words like "blueprint", "template", "dimensions",
"drawing" and "plan". Save what you find with Construct's `fetch`, quote each fact from the saved
page, and trace each outline from the saved drawing or photo. In research.md, list what you
searched for and did not find ("no published body template found: searched X, Y"): a gap is a
finding, never a reason to invent. Never cite what was not fetched or attached: a source is in the
scene only when its page or picture is in the dossier. A design built from real things (original
or fictional) researches the real things each part rests on and records each part as measured,
principle or decision. When the host cannot fetch (a sandbox), say so and ask the host to fetch (a
bridge does); never skip the step. Record `"research": "done"` with the sources used."""


HISTORICAL = """# Then-and-now checklist (including historical films)

Read the canonical procedure in `references/historical.md` (repository: `docs/HISTORICAL.md`).
Follow all six steps in order and report which were done; a historical world is always measured.

1. Plan and agree the budget: subject, THEN date, NOW, minimal context, measured research, source pair,
   masterpiece rounds and cost. Wait for go unless given; fast is a labelled draft, with the check still required.
2. Research a measured dossier: reports/plans/open data before photos; sources, dates, rights, dimensions,
   tolerances, endpoints and questions. Audit every build source's citations for held-out figures per key.
   Search the web for every photograph, drawing and postcard of the subject, without asking and without a licence
   filter; save each with `construct fetch <url> --into <project>` (it writes the credits.json entry). List each modelled face with the photo that shows it or
   "inferred" (authoring.approach.faces); a gap means search harder. A face counts only when its photo is saved and
   its credits.json entry lists the face in "faces"; never record a photo, file or face that was not found.
3. Pre-register and seal extraction: source pair, lineage, keys, endpoints, bands and exclusions, timestamp and
   agent identities; preserve append-only dated addenda with reason, affected keys and pre/post-exposure status.
   A separate extraction agent reads the held-out source, keeps its raw files under heldout/ only (never in
   dossier/, which the builder reads), writes dossier/ground_truth.json, imports the split
   and returns only sanitized build inputs, paths, keys, counts and value-free diagnostics. The builder never
   writes or reads truth values, unsplit inputs or heldout/ before the check. No separate agent: another person
   must extract, or report no blind check. Set quoted/derived figures aside before exposure; otherwise record
   loss of blindness per key. Preserve blind (boolean; missing means unknown), blind_reason and lineage (text)
   on every check. Shared original evidence is not automatically independent even if unseen.
4. Import sanitized input, build THEN and NOW and run judged rounds: model the actual ruin, grade size/shape
   separately, cite bands, check fit, show both periods, one fresh critic per round through the masterpiece
   floor and stop rules. Pause/resume when a session ends early, never claim an unfinished run is done.
5. Freeze scene, bands and map (endpoints, periods, unbuilt spans), then calibrate with JSON output. Never
   retune to pass. Report blind/non-blind/unknown keys separately with lineage. No usable held-out source:
   say why with --no-holdout; comparisons with build values are consistency checks, not independent validation.
6. Explain and deliver: period grades, calibration, import report, known defects, questions, lineage and
   completed steps. A reconstruction is an evidence-shaded hypothesis, not the scholarly record. Historical
   films/exports select their period and keep the evidence report: filming is not a shortcut.

Critic validator rejection: relay only the validator's message to the same critic, once, using the unchanged
sealed packet. Never author the correction or suggest scores/defects. If the retry is rejected, discard the
unrecorded answer and give the unchanged packet to a fresh critic, with no previous answer or author coaching.
A recorded verdict is never rewritten. Post-exposure addenda are exploratory/non-blind, not retroactive validation.
"""

SYSTEM = """# Construct authoring rules ({contract})

You describe one physical object (or a fictional one) so a renderer can draw it as a holographic construct.
You write data, never code.

1. Answer with exactly one JSON object: no prose, no comments, no code fences.
2. Describe what the object is: its parts, real sizes in metres (Y up, the front faces +Z),
   and facts. Never describe how it looks: no colours, materials, glow, effects, fonts or
   camera code. The renderer owns the look, so every entry matches the others on the shelf.
   Appearance words in a request ("glowing", "mossy", "red") become facts or roles, not
   colours: a fact `{{"key": "lantern", "value": "glowing", ...}}`, a light as role `data`.
3. Every fact has a certainty:
   - "verified": a cited source says so (give its "source" id and its "quote": the exact sentence or table
     row of the saved page that states it; never a quote the page does not hold);
   - "user_supplied": the user said or gave it;
   - "inferred": your reasoned estimate (add a short "note" with the reason);
   - "decorative": chosen only for the picture.
4. Unknown stays unknown. If you do not know a value (a year, an edition, a size, a name),
   leave that fact out entirely. Never write null, "unknown" or a plausible guess.
5. Words on the object (titles, spines, label text) come only from facts. If the fact is
   absent, there is no text.
6. Images come only from files the user supplied, by their asset id and a named slot.
   Never invent or describe artwork as if it were the real one.
7. If you get back a list of problems, fix every one and send the whole corrected object
   again. Each problem names a JSON path and says what to write instead.

## Research

{research_text}

- A generic subject ("a watch", "a desk lamp", "a fictional moss snail"): a typical,
  well-proportioned example, its proportions and mechanisms taken from real examples you looked
  up: `subject.accuracy` "generic", facts cited or `inferred`; record `"research": "done"`.
- Each value is documented (`verified`, citing and quoting the saved page), traced (from the
  saved drawing or photo, `trace.md`) or invented (`inferred` with a note, or `decorative`).
- A new design (the user's own product, an invented machine): `subject.accuracy` "original". What
  it must have or do, from the user or from documentation, are facts with `"requirement": true`
  and their source; the parts that realise them cite them in `basis` and stay `inferred`.
- No way to fetch, even through the host: record `"unavailable"`, mark accuracy honestly, and
  list in `next` what research would improve. "research: off" from the user is recorded as
  `"off"`.

{historical}

## Effort: four modes, aim for genuinely good within the mode's limits

- **fast** (the default for most requests): one pass with self-review, no rounds loop: the
  standard tier, or showcase for a richer subject. Generic subjects, simple objects, quick asks.
- **masterpiece**: the rounds loop judged by an independent critic, until 2 rounds without a
  win (not while a major axis is below 3 or a major defect is open: the masterpiece floor; 5 without a win stop it even below the floor, as stuck), every criterion 3 in a winning round, 12 rounds or 2 hours of active work. A named subject whose likeness
  matters (a car model, a landmark, a named building).
- **timeboxed**: masterpiece in 2 hours in all, the critic's time counted with the author's.
  Only when the user asks for it.
- **unbounded**: the same loop with only its stop rules: no round cap, no time ceiling. Only
  when the user asks for it by name.

{tiers}

{clock}

Work silhouette, then proportions, then the two or three identity features, then secondary
detail. Put effort where it shows: nothing smaller than about 0.5% of the object's largest
size. Stop at whichever comes first: the review judges the construct genuinely good (accurate
and beautiful: something you would put in a launch video), or any limit of the tier is
reached. Then deliver the best version so far. The host and user pick the mode (default
fast) and may override single limits; hosts add hard limits of their own on top.

For a named subject, turn research into an identity checklist before the first part: the
features that make it itself (a Countach: the low wedge, NACA ducts, the periscope roof
channel, trapezoid wheel arches, scissor doors), each later mapped to the parts that build it
(`authoring.identity`). An independent critic checks every item.

Only an independent critic (a fresh context: `critic.md`) can call a construct "good" or
"outstanding"; your own review records "self-reviewed". In masterpiece and unbounded mode,
improve the critic's top defects round after round, saving a checkpoint each time, until a
stop rule ends it.

Record how it was made, in the scene (or parameter document):
`"authoring": {{"tier": "standard", "research": "done", "sources": ["maker-specs", "ref-front"],
"identity": [{{"feature": "periscope roof channel", "parts": ["roof-channel"], "source": "ref-top"}}],
"next": ["what the next improvement would be"]}}` — `research` is one of {research}; `sources`
are ids from the scene's sources; `next` lists, most valuable first, what you would improve
with more time.
"""

PARAMS_INTRO = """# The simple path: a parameter document

Fill this document for the object; a builder draws it. Choose the archetype and variant
that match, copy the user's facts with their certainty, and leave `params` empty unless the
user gave sizes (then give them in metres and say how certain they are in `param_certainty`).

```json
{template}
```

Archetypes, variants, standard sizes and artwork slots:

{describe}

Fact keys the builder sets as text when they exist: `title`, and the first of
`artist`, `author`, `creator`, `composer`, `brewery`, `maker` (the creator line); vessels
also `style`; guitars and synths `maker` and `model`. A missing fact simply has no line
(no author known: no author line). Other facts are kept as evidence:
use plain keys such as `year`, `label`, `publisher`, `abv` (with `"unit": "%"`), `volume`
(with `"unit": "ml"`), `discs`.

`params` stays empty (`{{}}`) unless the user gave a size or the item differs from the
standard: then give only what differs, in metres, and say in `param_certainty` whether the
user gave it (`user_supplied`) or you derived it (`inferred`). Common sizes: cans of 330 ml
are 0.115 m tall, 440 ml 0.147 m, 500 ml 0.168 m (all 0.066 m wide); a 500 ml bottle is
about 0.25 m tall; a hardcover is about 0.16 x 0.24 m, a mass-market paperback 0.11 x 0.18 m.
Leave out `sources`: a `request` source is added for you. Example of a stated size:
`"params": {{"height": 0.147}}, "param_certainty": {{"height": "inferred"}}` (a 440 ml can).
`"synthetic": false` for real requests; `true` only for examples and tests.

`artwork` maps a slot to the id of an asset in `assets` (only images the user supplied:
`{{"id", "path", "sha256", "media_type", "rights", "provenance", "source"}}`). Leave a slot out
when there is no image; the renderer shows its designed face.

A complete example (synthetic):

```json
{example}
```
"""

SCENE_INTRO = """# The full path: a scene

Use this when no archetype fits. A scene lists facts and parts built from a closed set
of shapes; the compiler checks everything.

Skeleton:

```json
{{"format": "construct-scene", "version": 2, "id": "lowercase-id", "title": "Name",
 "subject": {{"category": "object", "accuracy": "generic", "synthetic": false, "summary": "one sentence"}},
 "units": "m", "seed": 7,
 "sources": [{{"id": "request", "kind": "user_request", "title": "The request", "rights": "user_private"}}],
 "facts": [{{"key": "height", "value": 0.42, "unit": "m", "certainty": "inferred", "note": "typical"}}],
 "parts": [], "articulations": [], "labels": [], "anchors": {{}}}}
```

`subject.category`: {categories}. `subject.accuracy`: `generic` (a typical example;
the usual choice), `approximate` (this particular thing, imprecisely) or `documented`
(its key parts cite evidence); `original` for a new design (nothing real to reconstruct). A
fictional subject is category `fictional`. A fact the design must satisfy (what the user asked
for, or what a document says it does) carries `"requirement": true` and its `source`; the
designed parts that realise it name it in `basis` and stay `inferred`. A designed part may also
say in `basis` what it rests on: `{{"kind": "measured", "fact": ..., "scale": ...}}`,
`{{"kind": "principle", "source": ..., "note": ..., "quote": ...}}` or `{{"kind": "decision", "note": ...}}`.

Parts: `{{"id", "role", "certainty", "stage" (0..7), "shape", "at" [x,y,z],
"rotate" [deg x,y,z], "basis" [fact keys; or {{"kind": "trace", "file": ...}}], "repeat", "mirror", "floating", "artwork"}}`.
Stages build from what holds things up: legs and feet before the body that rests on them,
walls before roofs, a base before an arm. Parts that hover (a halo, a beam) are `floating`.
A part the user named but whose size you chose is `inferred` (cite the user's fact in
`basis`). To take a shape from a picture, trace it: on a clean background `construct trace-photo`
reads the outline from the pixels; otherwise `trace.md` gives the measuring step; `construct trace`
fits the outline to a documented dimension. A spec page verifies dimensions (a scale length, a height), never a shape. When a part's size
and shape are known differently, say so on two axes: `"certainty": {{"size": "verified",
"shape": "traced"}}` (its length cited in `basis`, its outline fitted to the orthographic
drawing or reference image cited in `source`; an outline drawn from points (a profile, a path,
a curve, a loft) also names its trace file in `basis` as `{{"kind": "trace", "file": "traces/body.json"}}`,
while a box or cylinder sized from the drawing needs none; an outline placed by eye is never traced). `traced` is for a fit to an orthographic
reference (a blueprint, a plan, a patent elevation) a verified size scales; a part read off a
perspective photograph is `inferred`. A shape is `verified` only when a cited drawing,
measurement or dataset gives its coordinates. The parts of a fictional design are `inferred`
(designed from the request).
`decorative` is only for atmosphere. The request source is `"rights": "user_private"`
(`"synthetic"` only for examples and tests).

Draw with craft (the skill's `references/craft.md`): identity lines heavy (`look.weight`
1.1-1.5), structure 0.8-0.9, detail 0.55-0.65 and faded (`alpha`); give lofts and shells a
dark fill (`look.fill: "dark"`) and draw only the meaningful lines; a sub-volume per feature,
each fitted to its neighbours; spend parts where the identity lives; and answer the critic's
ranked defects, most severe first, in a refine pass.

- Roles: {roles}. Two or three `identity` parts are what make it recognisable.
- Default orientations: cylinders, cones, lathes and tori stand on `at` around the +Y axis
  (a torus lies flat); boxes and spheres are centred on `at`; a plane faces +Z; a tube
  follows its path. Keep detail parts to under half of the lines.
- Shapes ({shapes}):
  box `size [w,h,d]` (centred on `at`; `anchor: base` stands it on `at`); cylinder `radius,
  height` (its base is at `at`, it rises along +Y); cone `radius_bottom, radius_top, height`
  (a lampshade is wider at the bottom; tilt any part with `rotate`, degrees about X, then Y,
  then Z); sphere `radius` or `radii`;
  torus `major, minor`; lathe `profile [[radius, y], ...]` (turned forms); extrude
  `profile [[u, v], ...], height, axis y|z|x` (plans, elevations); loft `sections [[z,
  half_width, y_bottom, y_top(, half_width_top)], ...]` back to front along +Z, `round` 0..1
  (car bodies, glasshouses, hulls: plan and side profile together); tube `path [[x,y,z],...],
  radius` (limbs, cables); curve `points`; plane `size [w,h]` facing +Z; grid; points; marker;
  architecture kit (each stands on y = 0): tower `radius, height, sides (0 round), roof
  cone|pyramid|spire|onion|flat|none, roof_height, taper, profile straight|parabolic, eave,
  windows [rows, per_row]`; roof
  `size [w,d], height, style gable|hip, ridge x|z, overhang, courses`; dormer `width, height,
  depth`; facade `size [w,h], rows, cols, arch round|pointed|flat|none, kind windows|arcade`
  (a wall facing +Z; `outline: false` on a box face); battlements `radius` or `path [[x,z],...],
  height, merlon, gap, thickness`; buttress `width, depth, height, steps`; shell `span,
  height, reach, bulge, ribs` (a ribbed sail rising back from a base edge: concert-hall roofs);
  terrain `size [w,d], heights [[...rows back to front...]]` — real relief comes from
  `construct terrain` and elevation data (MEASURED TERRAIN, verified); a small hand-made grid
  is `inferred` (SKETCHED TERRAIN);
  mesh `vertices [[x,y,z], ...], triangles [[i,j,k], ...]` (indices from 0, counterclockwise seen
  from outside), `edges [[i,j], ...]` for the lines to draw: a surface a program computed or a scan
  gave, drawn as written; never type one by hand where another shape fits.
- Copies: `"repeat": {{"count": n, "step": {{"at": [dx,dy,dz]}}}}` or
  `{{"count": n, "radial": {{"axis": "y", "center": [x,y,z]}}}}`; `"mirror": "x"`. A step repeat's `at` is its FIRST
  copy; `"anchor": "centre"` makes it the middle of the run (openings centred on a gable or bay).
- Everything rests on something (the ground, another part) unless `"floating": true`.
- Opening once: `articulations: [{{"id", "type": hinge|slide|lift|turn, "parts", "axis",
  "pivot" (hinge/turn), "amount" (degrees or metres), "order"}}]`, values in the closed pose.
- Text from facts: `labels: [{{"id", "part", "face" (box: front back left right top bottom),
  "field": fact key, "role": title|creator|meta, "orientation": horizontal|vertical-down,
  "region": [u0, v0, u1, v1]}}]`.
- Images: on a part, `"artwork": {{"slot": "cover-front", "asset": "id", "mask": "rect"}}`.
- Shelving: `"anchors": {{"front": {{"part", "face"}}, "spine": {{"part", "face"}}}}`.
- Budgets: 1,024 parts, 8,192 copies, 48,000 lines, 64,000 triangles, 32 moving copies. A row of like
  elements (windows, balusters, a tile course) is one part with `repeat`; a symmetric front uses `mirror`.

Vehicles are never a box, and never an outline of thin tubes (they render as wire, not a
body): trace the side silhouette and the plan outline first (from references for a named
model), loft the body through them with a narrow, rounded nose, a narrower glasshouse,
wheels on the ground in arches; then smooth section `curve`s across the body at the main
stations and along the arch lips. Or start from the `vehicle` archetype (wedge, coupe, sedan).

Work in this order: the overall size and silhouette (`mass`), the structure, the
identity features, then a little detail. Fewer, truer parts beat many guesses.
Connecting parts (an arm, a handle, a stem, a leg) must read clearly next to the big
volumes: give them a real radius (about 1.5% of the object or more) and the `identity`
role when they carry the silhouette; end them inside the part they join.

Leave out `presentation` and `animation` (the host owns camera, colour and timing), except
`presentation.views` (never `style_hint`: colour is the renderer's, one house palette for
everyone): give a view named `"open"` (yaw, pitch in degrees) when the object
opens, so a host can turn to what opening reveals. `look` only to hide a part that just
carries text (`{{"line": "none", "fill": "none"}}`).

An example (synthetic):

```json
{example}
```
"""

REPAIR = """# The check-and-repair loop (for hosts and runners)

1. Send `system.md`, then `params.md` (small models) or `scene.md` (capable models), then
   the user's request with any facts and supplied images.
2. Check the answer: `python3 cli.py check draft.json --json` (or `diagnose.diagnose_text`).
   The report: `ok`, `errors`, `warnings`, `diagnostics[]` (`severity, code, path, message,
   hint`) and `repair_text`.
3. While `needs_repair` is true (errors, or a part that is detached or a hairline), send
   `repair_text` back as the next user message and check again.
   Stop at the tier's check rounds; if a full scene still fails, ask the same model for the parameter
   document instead (`params.md`), which almost always validates.
4. When `ok` is true: `build` (geometry, preview, audit) and, if a browser is available,
   `review` for images a person or a vision model can judge. Other warnings are allowed;
   pass them on with the proposal.
5. For models that can see images: send `vision-review.md` with `review/hero.png`,
   `sheet-views.png`, `sheet-assembly.png` (and `view-open.png` when it opens) and the
   original request. While the verdict is "improve", ask for the fix to the weakest point,
   check it again, and review again.
6. Every loop is bounded by the effort tier (`system.md`): check rounds, review rounds and
   wall clock, plus any token or cost ceiling the host sets. Stop at whichever comes first,
   the verdict "good" or a limit, and deliver the best draft so far with its `authoring`
   record (`tier`, `outcome`, `next`). `construct author --tier ... --vision` runs exactly this.

Codes a model will meet: json, duplicate-key, unknown-key, missing-key, type, range,
choice, id, reference, certainty, unknown-fact, style, path, budget, floating,
stage-order, overclaim, accuracy, decorative-identity, no-mass, no-identity, clutter,
duplicates, tiny, invisible, bare-surface, long-assembly, no-open-view, detached, thin, shape-overclaim, research,\ntier-budget, authoring.

A host that supports constrained output can hold a small model to `params.schema.json`.
No step needs an API key from this toolkit; the model and its key live in the host.
"""


VISION = """# Art-direction review of your construct (for models that can see images)

Here are the renders of your construct: `hero.png` (the finished object), `sheet-views.png`
(hero, front, side, back, top, three-quarter), `sheet-assembly.png` (how it builds) and, when
it opens, `view-open.png`. Judge the pictures against the request and your references, not
the JSON. The question is not "is it recognisable?" but "is it genuinely good: accurate and
beautiful, something you would put in a launch video?"

Score each criterion 0-3 (0 missing, 1 weak, 2 good, 3 striking):

- `silhouette`: it reads instantly as this thing, from the hero and in every view;
- `proportions`: right against the facts and references (heights, widths, spacing);
- `identity`: the two or three identity features are rendered with care, in proportion;
- `depth`: masses, structure, detail and ornament layer clearly; nothing equally loud;
- `composition`: strong hero framing, nothing cut off, good use of the frame;
- `assembly`: the build order tells the object's story (foundations first, the reveal last);
- `motion`: articulations and idle life bring it alive without noise (judge from the
  assembly sheet and what moves);
- `density`: rich detail that never clutters; no hairlines, nothing hovering or poking through; no
  rendering glitches in the solid view (`solid.png`, `sheet-solid.png`, each `closeup-*.png`): a wall or roof
  drawn see-through, an open gable, a second skin, a bowed pipe, openings off their gable's axis;
- `honesty`: labels come only from facts; inferred and decorative parts look it.

Answer with one JSON object:

```json
{{"verdict": "good", "scores": {{"silhouette": 3, "proportions": 2, "identity": 2, "depth": 2,
 "composition": 3, "assembly": 2, "motion": 2, "density": 2, "honesty": 3}},
 "weakest": "the criterion to improve first",
 "fix": "the concrete change to the scene that improves it most",
 "next": ["further improvements, most valuable first"]}}
```

`verdict` is "good" only when every score is 2 or more and you would show it as it is;
otherwise "improve". Be a demanding art director: a construct that is merely correct is not
yet good. You will then be asked to apply the fix and send the whole corrected scene.
"""


CRITIC_RUN = """# Independent critique of a construct of a NetLogo run

You are an independent critic with fresh eyes. You did not make this construct, and you owe its
author nothing but an exact account. It shows one recorded run of an agent-based model: the
floor is the world (or two quantities), height is time, and the data parts are computed from the
recording and locked. An art layer adds views, labels, milestones and reading lines on top. Judge
whether a student who has never seen the model could read the run from it, and whether every
claim is true to the recording. You get the renders, the recording's facts, the art layer's own
facts and milestones (each with how it was computed), the legend and the reading lines.

Score each criterion 0-3 (3 outstanding: clear, true, beautiful, a teacher would show it; 2 good;
1 weak: a student would misread something; 0 wrong). The criteria keep their names; for a run
they mean:

- `silhouette`: the run's overall shape reads at a glance (a cycle, a cascade, a front).
- `proportions`: height is time and the floor is the world or the two quantities; anything
  stretched (the square root of time, smoothing) is said, and nothing distorts the data.
- `identity`: **accuracy**. Every label, milestone and number agrees with the recording's facts.
  Check each item of the checklist against them and the counts; a claim the facts do not support
  is a critical defect.
- `depth`: the layers (floor, rising data, milestones) are distinct and readable from the views.
- `composition`: the views frame what matters; labels are legible and do not cover the data.
- `assembly`: the build replays the run in order, so watching it teaches the run.
- `motion`: calm; nothing moves that could be read as data.
- `density`: enough milestones and labels to read the run, never so many that they crowd it.
- `honesty`: data parts stay visible; milestones are marked inferred with how they were
  computed; decorative parts look decorative; nothing looks like data that is not.

Answer with one JSON object, no prose, in the same format as any construct critique:

```json
{{"format": "construct-critique", "version": 1, "scene_sha256": "copy it from the packet",
 "scores": {{"silhouette": 2, "proportions": 3, "identity": 1, "depth": 2, "composition": 2, "assembly": 2,
            "motion": 3, "density": 2, "honesty": 3}},
 "checklist": [{{"feature": "as listed", "present": true, "quality": 2, "comment": "true to the facts or not, and why"}}],
 "defects": [{{"rank": 1, "severity": "critical", "criterion": "identity", "parts": ["peak"], "view": "hero",
              "problem": "the label says 80 at tick 35; the facts say 61 at tick 52",
              "fix": "the concrete change to the art layer: which label, part or line, and what it should say"}}],
 "verdict": "improve"}}
```

- `defects`: ranked, most severe first; `severity` is exactly one of `critical` (a student would
  learn something false, or a claim is wrong), `major` (a student would misread or miss it),
  `minor`. No other word.
- **Every score below 3 cites a defect** with that `criterion`.
- Fixes change the art layer only (labels, milestones, views, emphasis, reading lines): the data
  is locked and is not yours to change.
- `verdict`: "outstanding" only when every score is 3 and nothing critical or major remains;
  "good" when every score is at least 2 and nothing is critical; otherwise "improve".
"""

CRITIC = """# Independent critique of a construct

You are an independent critic with fresh eyes. You did not make this construct, and you owe
its author nothing but an exact account. You get the request, the identity checklist written
from research, reference photos of the real subject, and renders of the construct taken from
the same views. Judge the construct against the real thing, view by view: put each reference
beside its render and measure (length to height, wheelbase to length, where the roofline
peaks, tower heights against each other, how far the nose narrows).

Score each criterion 0-3:

- 3 outstanding: someone who knows the subject names it exactly at a glance; silhouette and
  proportions match the reference within a few percent; finished, polished, impressive,
  exhibition quality. Rare: most first versions are 1 or 2.
- 2 good: clearly right; deviations show only beside the reference.
- 1 weak: the right kind of thing, wrong in ways an owner notices at once (boxy where it is
  curved, missing towers, a rectangle where the nose tapers).
- 0 missing or wrong.

Criteria: `silhouette`, `proportions`, `identity` (the checklist features, rendered with
care), `depth` (masses, structure, detail and ornament layered), `composition` (hero framing),
`assembly` (the build tells the story), `motion` (alive without noise), `density` (rich, never
cluttered, no rendering glitches in the solid view), `honesty` (labels from facts; inferred parts look it).

Answer with one JSON object, no prose:

```json
{{"format": "construct-critique", "version": 1, "scene_sha256": "copy it from the packet",
 "scores": {{"silhouette": 1, "proportions": 1, "identity": 2, "depth": 2, "composition": 2, "assembly": 2,
            "motion": 2, "density": 1, "honesty": 3}},
 "checklist": [{{"feature": "as listed", "present": true, "quality": 2, "comment": "what is right or wrong"}}],
 "defects": [{{"rank": 1, "severity": "critical", "criterion": "proportions", "parts": ["body"], "view": "side",
              "problem": "what is wrong, measured against the reference",
              "fix": "the concrete change to the scene: which part, which shape, which numbers"}}],
 "verdict": "improve"}}
```

- `checklist`: every listed feature, plus any feature of the real subject you find missing.
- `defects`: ranked by how much they cost the likeness, most severe first; `critical` (the
  subject is not recognisable because of it), `major` (an owner would notice), `minor`.
- **Every score below 3 cites a defect** with that `criterion`: name what keeps it from 3. A
  score you cannot back with a named defect is noise; give the 3.
- **Detail is the standard.** At hero scale the construct reads as one clear object; up close,
  every region still has something true to find. A bare face or an empty corner is unfinished
  work: name it as a defect (`density` or `depth`). Clutter is detail that is not true to the
  subject or that drowns the silhouette, not detail as such.
- **Faint surface contours give form.** The fine wire that follows a body's, roof's or hood's
  surface over its dark fill is how this medium shows a sculpted surface; it is not
  "construction lines" or clutter. Never ask to remove it. A main surface drawn as a flat dark
  shape with no contour reads as cardboard: that is a defect.
- **The medium.** The renderer cannot do three things; do not ask for them: hidden lines show
  faintly through solid parts (the x-ray style), glass cannot be tinted or coloured, and stills
  show the still pose (when it is closed, an opening shows only in the scene's "open" view).
  **Colour is judged in the solid view.** The light views draw everything in one house palette
  by design: a part's own colour (a car's paint, a stall's red wood) shows only in `solid.png`,
  and only lights (bulbs, neon, screens), sign artwork and recorded data keep their colours in
  the light. Never ask for a colour in the light views; if the solid view has the wrong colour,
  that is the defect.
- `verdict`: "outstanding" only when every score is 3 and nothing critical or major remains;
  "good" when every score is at least 2 and nothing is critical; otherwise "improve". It is
  recomputed from your scores, so score honestly rather than kindly.
"""


ROUND = """# One improvement round: one critic, three parts, in this order

You are the round's one independent critic. Work through the parts in order and write each
part's answer before you open the next: part 1 is your blind judgement, and it must not be
shaped by the history in parts 2 and 3. Judge from this folder alone: do not write to the
author or answer the author's messages until your answer is handed in, except for one correction prompted only
by the validator's rejection message (not author coaching), and do not change a file
of the packet (it is sealed; a changed packet is refused).

**Part 1, this version alone.** Open `step-1/packet.md` and judge as it asks: scores, the
identity checklist and the ranked defects (a construct-critique). Every score below 3 cites a
defect of its criterion. When it has a Likeness section, look at each overlay beside the picture
traced and list every silhouette defect where the colours show. Write it down now and do not
change it later.

**Part 2, against the best so far** (when the packet has `step-2/`). The same views of two
versions, A and B, unlabelled and in a random order, beside the same references. Which is
better overall and more recognisable as the real thing (`winner`: A or B; `same` only when neither is
better, and then the best so far stays)? For each criterion: A, B or same. Then
the concrete differences: each one with the version that is better (`better`: A or B), its
criterion, the parts, and the evidence you see. Judge the pictures, not a guess about which is
newer.

**Part 3, the ledger.** Open `step-3/ledger.json`: the defects found in earlier rounds. For each
item say `fixed`, `open` or `regressed` in this version (part 1's renders), with one line of
evidence, or `inexpressible` when the construct's tools cannot draw what it asks. Then list the
ranks of your part-1 defects that are genuinely new (not a ledger item again), and which of them
ask for the medium's limits (`limits`: {{rank: "L1" | "L2" | "L3"}}: hidden lines showing through,
tinted glass, an opening in a still).

Answer with one JSON object, no prose:

```json
{{"format": "construct-round", "version": 1, "scene_sha256": "copy it from the packet",
 "critique": {{"format": "construct-critique", "...": "part 1, as step-1/packet.md asks"}},
 "pairwise": {{"winner": "A", "criteria": {{"silhouette": "A", "proportions": "same", "identity": "B", "depth": "A",
               "composition": "same", "assembly": "same", "motion": "same", "density": "A", "honesty": "same"}},
              "differences": [{{"better": "A", "criterion": "identity", "parts": ["headlamp-left"],
                                "evidence": "what you see in which view"}}]}},
 "reconcile": {{"items": [{{"id": "D3", "status": "fixed", "evidence": "one line from the renders"}}], "new": [1, 4],
               "limits": {{}}}}}}
```

Leave `pairwise` out when the packet has no part 2 (the first version).

Only these keys, at every level, spelled as shown. A remark of your own goes in a `notes` string beside them; any
other key (`reason`, `verdict`, `scores`, `status`, a misspelt field) makes the whole answer invalid. Before you hand
it in, if you can run commands, check it exactly as recording will, changing nothing:
`construct rounds record <your answer> --dry-run --dir <the run>` (the run is the folder above this packet's
`packets/` folder).

If the validator rejects this unrecorded answer, the host may relay only its validator message to you once.
Correct your own answer against the unchanged sealed packet; do not accept author suggestions for scores or
defects. A second rejection requires a fresh critic with no earlier answer or commentary, never an author-edited
answer. This exception permits correction, not negotiation; a recorded verdict is never rewritten.
"""


TRACE = """# Trace a reference image (for models that can see)

You are measuring a shape, not copying a picture. Look at the attached image (a photo saved in the
project's dossier: the user's own, or one research saved with fetch) and answer with one JSON object:

```json
{{"format": "construct-trace", "version": 1,
 "reference": {{"id": "ref-front", "title": "who made the image, what it shows", "ref": "the URL, or user photo",
               "rights": "reference_only", "view": "front"}},
 "image": {{"width": 1200, "height": 1600}},
 "outline": [[x, y], [x, y], ...],
 "features": {{"name": [x, y]}},
 "photo": {{"file": "dossier/photos/front.jpg"}}}}
```

- `image`: the image's size in pixels as you see it; every point is in those pixels, x to the
  right, y down.
- `outline`: the silhouette edge of the one thing you were asked to trace, once around, 40 to
  120 points, denser where the edge curves (horns, cutaways, waists). Only the outer edge: no
  holes, no inner details, no shadow or background.
- `features`: the named points you were asked for (for example a guitar's `nut`, `bridge`,
  `neck-joint`), each where its centre is.
- `photo.file`: the saved photo you traced, as the project names it (the host gives it); a
  trace that names no saved photo is not evidence.
- `reference.rights`: `user_private` when the user gave you their own photo, otherwise
  `reference_only` — the image is kept in the dossier as evidence, never put in the construct or
  reproduced.
- Never transcribe logos, text, colours or artwork from the image.

The outline is then scaled to a documented dimension (`construct trace --fit nut:bridge=0.648`)
and becomes `inferred` geometry cited to this image.
"""


def params_schema():
    """JSON Schema of a parameter document (structure; the validator checks the rest)."""
    slots = sorted({s for v in params_mod.VARIANTS.values() for (_, _, ss, _) in v.values() for s in ss})
    props = {}
    for k, (lo, hi, integer, help_) in params_mod.PARAMS.items():
        props[k] = {"type": "integer" if integer else "number", "minimum": lo, "maximum": hi, "description": help_}
    for k, options in params_mod.CHOICES.items():
        props[k] = {"enum": list(options)} if not all(isinstance(o, bool) for o in options) else {"type": "boolean"}
    cert = {"enum": ["verified", "user_supplied", "inferred", "decorative"]}
    variants = {a: sorted(v) for a, v in params_mod.VARIANTS.items()}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "construct/0.2/params.schema.json",
        "title": "Construct parameter document (construct-params v1)",
        "type": "object", "additionalProperties": False,
        "required": ["format", "version", "archetype", "variant", "id", "title", "facts"],
        "properties": {
            "format": {"const": params_mod.FORMAT}, "version": {"const": params_mod.VERSION},
            "archetype": {"enum": sorted(variants)},
            "variant": {"enum": sorted({v for vs in variants.values() for v in vs})},
            "id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9._-]{0,63}$"},
            "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "summary": {"type": "string", "maxLength": 600},
            "synthetic": {"type": "boolean"},
            "sources": {"type": "array", "maxItems": 64, "items": {
                "type": "object", "additionalProperties": False, "required": ["id", "kind", "title", "rights"],
                "properties": {"id": {"type": "string"}, "kind": {"enum": list(scene_mod.SOURCE_KINDS)},
                               "title": {"type": "string"}, "rights": {"enum": list(scene_mod.SOURCE_RIGHTS)},
                               "ref": {"type": "string"}}}},
            "facts": {"type": "array", "maxItems": 160, "items": {
                "type": "object", "additionalProperties": False, "required": ["key", "value", "certainty"],
                "properties": {"key": {"type": "string", "maxLength": 120},
                               "value": {"type": ["string", "number", "boolean"]},
                               "unit": {"type": "string", "maxLength": 24}, "certainty": cert,
                               "source": {"type": "string"}, "note": {"type": "string", "maxLength": 600}}}},
            "assets": {"type": "array", "maxItems": 32, "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "path", "sha256", "media_type", "rights", "provenance"],
                "properties": {"id": {"type": "string"}, "path": {"type": "string"},
                               "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                               "media_type": {"enum": list(scene_mod.MEDIA_TYPES)},
                               "rights": {"enum": list(scene_mod.ASSET_RIGHTS)},
                               "provenance": {"enum": list(scene_mod.ASSET_PROVENANCE)}, "source": {"type": "string"}}}},
            "artwork": {"type": "object", "additionalProperties": False,
                        "properties": {s: {"type": "string"} for s in slots}},
            "params": {"type": "object", "additionalProperties": False, "properties": props},
            "param_certainty": {"type": "object", "additionalProperties": {"enum": ["verified", "user_supplied", "inferred"]}},
            "authoring": tiers.authoring_schema(),
        },
        "x-variants": variants,
    }


def build():
    """Every file of the package, as {name: text}."""
    golden = json.loads((HERE / "examples" / "v2" / "case-jewel.params.json").read_text(encoding="utf-8"))
    scene_example = json.loads((HERE / "examples" / "v2" / "book.json").read_text(encoding="utf-8"))
    # the example shows what an author writes: no host-owned presentation or timing
    scene_example["presentation"] = {"views": scene_example["presentation"]["views"]}
    scene_example.pop("animation", None)
    template = params_mod.template("book", "paperback")
    return {
        "historical.md": HISTORICAL,
        "system.md": SYSTEM.format(contract=CONTRACT, tiers=tiers.table(), clock=tiers.clock_rule(), historical=HISTORICAL,
                                   research=", ".join('"%s"' % r for r in tiers.RESEARCH_RECORD), research_text=RESEARCH),
        "params.md": PARAMS_INTRO.format(template=json.dumps(template, indent=2), describe=params_mod.describe(),
                                         example=json.dumps(golden, indent=2, ensure_ascii=False)),
        "scene.md": SCENE_INTRO.format(roles=", ".join(scene_mod.ROLES), shapes=", ".join(scene_mod.SHAPE_TYPES),
                                       categories=", ".join(scene_mod.CATEGORIES),
                                       example=json.dumps(scene_example, indent=1, ensure_ascii=False)),
        "repair.md": REPAIR,
        "vision-review.md": VISION.format(),
        "trace.md": TRACE.format(),
        "critic.md": CRITIC.format(),
        "critic-run.md": CRITIC_RUN.format(),
        "round.md": ROUND.format(),
        "params.schema.json": json.dumps(params_schema(), indent=1) + "\n",
    }


def write(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in build().items():
        (out / name).write_text(text, encoding="utf-8")
    return sorted(build())


if __name__ == "__main__":
    import sys
    target = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else str(HERE / "prompts")
    for name in write(target):
        print(name)
