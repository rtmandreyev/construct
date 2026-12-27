---
name: construct
description: Turn a description into a hologram and a 3D model.
version: 1.4.6
author: Artyom Andreyev (rtmandreyev)
license: Apache-2.0
platforms: [macos, linux]
prerequisites:
  commands: [python3]
metadata:
  hermes:
    tags: [creative, 3d, construct, hologram, webgl, animation, visualization, html, provenance, video, music]
    category: creative
    related_skills: [anatomy]
    requires_toolsets: [terminal]
    upstream: https://github.com/rtmandreyev/construct (v1.4.6)
---

# Construct

Construct turns a description of a real or fictional thing — an object, a building, a machine,
a creature — into an animated holographic construct (WebGL). You write a short declarative scene (facts with
their certainty, and parts built from a closed set of shapes) or fill an archetype's few
parameters; the bundled tools validate it, audit it, compile it deterministically and render
it in one holographic style. You never write graphics code and never choose colours.

Inspired by the truth-first construction method of `anatomy` (true numbers first, a parts
list before geometry, an audit run to zero, every rendered image read). Construct shares that
method, not code, and adds 3-D animation, certainty as material and a repair loop.

## When to Use

- The user asks for a construct or a hologram — a holographic or wireframe light model, or an
  animated 3-D presentation of a thing: "make a construct of my CD", "a hologram of this
  lighthouse", "show this guitar as a construct", "a fictional creature for my game".
- A collection entry needs a consistent animated figure: CDs and their cases, books,
  guitars, synths, bottles, cans, glasses and cars have ready archetypes.
- The user wants a video of a construct assembling across a piece of music ("make a construct
  of X that assembles across this track"): film mode, step 7 below.
- The user wants a 3D model of the thing for Blender, a game engine or the web (glTF, GLB, OBJ):
  author the construct, then export it, step 8 below.
- The user wants to 3D print it (STL, 3MF): author the construct, then print it, step 8 below.
- The user wants a model kit to print, glue and paint, or a FreeCAD or STEP file: author the
  construct, refine its solid, then step 8 below.

Do **not** use it for photoreal renders, rigged characters, machining-grade engineering, charts, or for
finding or recreating real cover art (artwork is shown only from images the user supplies).

## Prerequisites

- Python 3.10+ (standard library only). Nothing is installed or downloaded.
- Optional: the `web` and `vision` toolsets, for researching a named subject and looking at
  references and captures. Any model that can see images works (tested: DeepSeek V4.1 Flash,
  GPT-6.1 Sol). Without them, the construct is built from general knowledge and labelled so.
- For review stills and video: a Chromium-family browser already on the machine (Chrome,
  Chromium, Edge, Brave, or `HOLOGRAM_CHROME=/path`) and `ffmpeg`. Without them you can still
  check and build; say that captures were not made.

## How to Run

All commands use `terminal` and run the bundled CLI by its absolute path:

```bash
python3 ${HERMES_SKILL_DIR}/scripts/cli.py params --list
python3 ${HERMES_SKILL_DIR}/scripts/cli.py params book --variant paperback --output book.json
python3 ${HERMES_SKILL_DIR}/scripts/cli.py check book.json --json
python3 ${HERMES_SKILL_DIR}/scripts/cli.py build book.json --out out
python3 ${HERMES_SKILL_DIR}/scripts/cli.py review book.json --out out
python3 ${HERMES_SKILL_DIR}/scripts/cli.py video book.json --out out/book.mp4 --seconds 12
```

Work in a folder of your own. `out/construct.html` opens in any browser.

## Quick Reference

| need | command or file |
|---|---|
| an archetype (case, book, guitar, synth, bottle, can, glass, car) | `params <archetype> --variant <v> --output p.json` |
| a full scene starter | `new <object\|architecture\|machine\|organism\|cd\|book> --output scene.json` |
| check: every problem with a path, code and fix hint | `check file.json --json` (`ok`, `needs_repair`, `diagnostics`, `repair_text`) |
| build the construct | `build file.json --out out` |
| review images | `review file.json --out out` → `out/review/hero.png`, `sheet-views.png`, `view-open.png` |
| examples to start from | the scenes beside `${HERMES_SKILL_DIR}/assets/examples/cd.json` (a CD, a book, a lighthouse, a castle, cars, a camera) |
| shapes, fields, roles, motion, labels, anchors | `references/vocabulary.md` |
| recognition and composition | `references/composition.md` |
| masterpiece rounds: ledger, pairwise gate, stop rules, resume | `references/rounds.md` |
| drawing craft: weights, fills, sub-volumes, refine rounds | `references/craft.md` |
| assembly, articulations, idle life | `references/animation.md` |
| certainty, sources, artwork rights | `references/provenance.md` |
| a car body from traced side, top, front views | `loft-from-traces --side s.json --top t.json --front f.json --length 4.14 --into car.json --part body --drop glasshouse` |
| measure likeness against a traced reference | `compare car.json --trace side.json --view side --record` |
| an independent critic (fresh subagent or second call) | `critique scene.json --reference side=photo.jpg`, then `--record critique.json` |
| the art-direction rubric | `references/review.md` |
| the modes (fast, masterpiece, unbounded), research policy and limits | `references/effort.md` |
| film mode: measure a track, then render the construct assembling across it | `audio track.wav --out audio.json`, then `video scene.json --out film.mp4 --assembly <seconds> --audio audio.json --sound track.wav --camera steady` |
| how the solid fits: parts that poke through others or hide in them | `check scene.json --fit` |
| a 3D model (glTF or OBJ) for Blender, game engines, the web | `export scene.json --out model.glb` (`--wire tubes`, `--pose open`, `--materials map.json`) |
| a game-engine prop: a body per hinge, colliders, or pieces that break apart | `export scene.json --out model.glb --pieces glued --colliders` (`--pieces` alone: loose) |
| a 3D print (STL or 3MF): one watertight solid, checked | `print scene.json --out model.3mf` (`--printers`, `--printer desktop --fit`, `--exact`, `--size 100`) |
| FreeCAD and STEP: named solids with joints (needs FreeCAD) | `freecad scene.json --out model.FCStd --step model.step` |
| the evidence board: what a construct, world or dossier stands on (sources, facts as dimensions, then and now, photographs, licences, the check), one page; it fetches nothing | `board <project folder> --out board.html`; `board <project> --remove-images` (ask first) |
| a world: whole constructs placed together (checked at each change, undoable) | `world new yard --title T --construct house.json`, `world place yard --construct chair.json --on house/floor --at 1,0,2`, `world move\|remove\|list\|view\|record\|refresh\|undo yard ...`, then `build yard/world.json --out out` |
| hand a construct or a world to another agent or harness; take one up; a budget (only when the user sets one) | `pack yard --out yard.zip` (`--attach notes.md`; a world's members not placed yet: `world record yard --members a,b`, or `--with a --with-glob 'yard-*'`), `resume yard.zip --into DIR`, `budget yard --rounds 40` |
| a model kit: plates, a booklet, the steps in 3D | `kit scene.json --size 200 --printer desktop --materials map.json --out kit/` (`--plan`, `--only 12`, `--critic`) |

## Procedure

1. **Mode and research.** Four modes (`references/effort.md`); the user can just say one:
   - **fast:** one pass with self-review, no rounds loop: at most 10 minutes, 2 review rounds,
     5 searches, 3 sources, 3 reference images (30 minutes and 4 reviews for a richer
     subject). Generic subjects, simple objects, quick asks; DeepSeek V4.1 Flash is fine here.
   - **masterpiece:** judged rounds (below), stopping after 2 rounds without a win (not while a major axis is below 3 or a major defect is open: the masterpiece floor; 5 without a win stop it even below the floor, as stuck), at every
     criterion 3, at 12 rounds or at 2 hours of active work. A named subject whose likeness
     matters. Frontier-model token cost. The mode is recorded (`rounds start` writes it into the scene; a world:
     `world new|record --mode masterpiece`), and until its rounds reach a stop rule `build`, `check`, `explain` and
     `world record` say NOT FINISHED and exit 3.
   - **timeboxed:** masterpiece in 2 hours in all: the same rounds and stop rules, but the
     2-hour ceiling counts the critic's time with yours, so a slow critic means fewer rounds,
     not a longer wait. **Only when the user asks for it** (by name, or for masterpiece
     within two hours).
   - **unbounded:** the same rounds with only the stop rules, no round cap and no time
     ceiling: many rounds and hours at a high token cost, stoppable after any round. Only
     when the user asks for it by name.

   Quick, standard and showcase still work and mean fast. **If the user names no mode, choose
   one and announce it before any work:** the mode, why, the rough time and cost, and how to
   switch. Fast for generic subjects, simple mechanical objects and quick asks; masterpiece
   for a specific named subject whose likeness matters (a car model, a landmark, a named
   building); never unbounded. On a smaller or cheaper model with a hard named subject, say so
   and recommend GPT-6.1 Sol or Claude Opus 5.5 (or a model of that class) for masterpiece, with fast as the option here.
   <!-- research: generated from prompts.RESEARCH by scripts/sync_research.py; edit it there -->
   **Research comes first, always: it is the core of a construct.** Research before the first part,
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
   bridge does); never skip the step. Record `"research": "done"` with the sources used.
   <!-- /research -->
   Look at the saved references with `vision_analyze`. Research
   every photograph of a named building or subject you can find, with no question and no licence
   filter (licences matter only for what is published), saved with `cli.py fetch <url> --into
   <project>`, which writes its `credits.json` entry (source URL, when, hash); add the date and
   licence when known, never an entry of your own; the user's attached pictures anchor the scene, they do not limit it. In a world,
   each construct lists its modelled faces in `authoring.approach.faces`, each with the photo
   that shows it or `"inferred"`; `check` lists the inferred ones, and a gap means search harder.
   A face counts only when its photo is saved in `dossier/photos/` and its `credits.json` entry
   lists the face in `"faces"`; never record a photo, file or face that was not found.
   **Draft early.** Research takes at most 40% of the time; by then a complete scene that
   passes `check` is saved in your folder. Improve that file in place, checking and saving
   after every round. At the run budget's wrap-up notice (80%), stop adding: make the saved
   scene valid, build it and deliver.
2. **Facts.** Write down what the user said or gave you and what your sources say. Each fact
   gets a certainty: `verified` (cites a source and quotes the saved page: `"quote"`), `user_supplied`, `inferred` (your estimate
   or a traced measurement, with a short note) or `decorative`. Without a cited source
   nothing is `verified`. Leave unknown facts out entirely — never `null`, "unknown" or a
   guess. A generic reconstruction is `subject.accuracy: "generic"`; a new design, with nothing
   real to reconstruct, is `"original"`. What the user asked for, or a document says the thing
   must do, is a fact with `"requirement": true` and its source; name its key in the `basis` of
   each part that realises it (the part stays `inferred`). Read `references/provenance.md` if
   artwork or sources are involved.
3. **Pick the path.** If an archetype fits (`params --list`), fill its parameter document:
   copy the facts, leave `params` empty unless the user gave sizes. Otherwise start from
   `new <category>` or an example and read `references/composition.md` and
   `references/vocabulary.md`: name the silhouette and the two or three identity features,
   build masses first, then structure, identity and a little detail. Draw with craft
   (`references/craft.md`): a line-weight hierarchy, dark depth-writing fills under a faint
   contour wire (never a main surface with `line: "none"`), a sub-volume per feature, density
   where the identity lives and true detail everywhere (one clear object at hero scale,
   something true in every region up close), and a critic round answered by a refine pass; the
   example scenes beside `assets/examples/castle.json` show all five.
   When the identity is a shape text cannot give (a guitar body, a car, an elevation) and you
   can see images, trace it from a reference saved with `scripts/cli.py fetch`
   (`references/tracing.md`: on a clean background `scripts/cli.py trace-photo` reads it from the
   pixels; otherwise trace it with `vision_analyze`), then `scripts/cli.py trace` fits it to a verified
   dimension. Traced shapes are `inferred`, cited to the image. A real place or peak comes from
   elevation data the user supplies: `scripts/cli.py terrain`, and Earth from coastline data
   (GeoJSON): `scripts/cli.py globe` (`references/terrain.md`).
4. **Check until clean.** Run `check --json`. While `needs_repair` is true, fix every
   diagnostic at its JSON path using its hint, and check again. Fix every `detached`,
   `thin-support`, `tips` and `thin` warning: they are what a viewer notices first.
5. **Review as an art director.** Run `review`, then open `out/review/hero.png`,
   `sheet-views.png`, `sheet-assembly.png` and (if it opens) `view-open.png` with
   `vision_analyze`. Score them with the rubric in `references/review.md` (silhouette,
   proportions, identity, depth, composition, assembly, motion, density, honesty). The aim
   is genuinely good — something you would put in a launch video — not merely
   recognisable: improve the weakest point, check, review again. Your own review records
   `self-reviewed`; for a named subject run the independent critic: `scripts/cli.py critique
   scene.json --reference side=photo.jpg`, then delegate `critique/packet.md` to a fresh
   subagent (or add `--base-url --model --key-env` for a second model call) and record its
   answer with `--record` (`references/review.md`). Before each review add
   one to `authoring.review_rounds` and save; `check` warns `tier-rounds` past the cap. Stop when every criterion
   is good, or when the tier's review rounds or time run out, whichever comes first.
   **Masterpiece and unbounded run judged rounds** (`references/rounds.md`): `scripts/cli.py
   rounds start scene.json --mode masterpiece` (or `unbounded`). Each round, work on at most 4 ledger items and tag each edit (`rounds change
   D3 "..."`). Then `rounds packet --request "the user's words" --reference ...` (without
   `--request` the critic gets no request), with ONE delegated critic a round (or
   `rounds run --base-url ...`), and `rounds record answer.json`. A version is kept only when
   it beats the best so far, and its regressions lead the next round. After every round,
   report its summary in chat. Stop when `record` says STOP: two rounds without a win (not while a major axis is below 3 or a major defect is open: the masterpiece floor), five without a win even below the floor (stuck: report the best round and its open defects, and suggest a stronger model or ask the user; never as a finished masterpiece), every
   criterion at 3 (whatever the critic's model; record it with `--critic-model`, and the stop names it), or, in
   masterpiece, 12 rounds or 2 hours of active work. Only when the user asks, `rounds start --confirm-family` makes
   an all-3 verdict wait for a critic of another model family first. After an interruption run
   `rounds status` and redo only the step it names. **A world in masterpiece mode** (`world new ... --mode
   masterpiece`, `--judged` the members the user named, or `all`) is finished only when the world's own run
   (`rounds start <world>/world.json --mode masterpiece --dir <world>/rounds --max-rounds 4`: a critic on its renders
   and saved views) and the runs of every member the user named, that carries likeness (a vehicle, a building not
   marked generic) or whose own tier is masterpiece have each reached a stop rule on the version placed; the rest
   are judged through the world's critic (`references/rounds.md`, The masterpiece gate).
6. **Deliver.** Record `authoring` in the scene (tier, research, sources used, outcome,
   `next` improvements). In masterpiece mode deliver only when `build` exits 0: exit 3 (NOT FINISHED) names what
   is missing and the next command; do it, or tell the user plainly the work is not finished. Give the user `out/construct.html` (and the video if asked), and say
   plainly what is evidence, what is inferred or designed, which artwork is the user's own
   and which is generated decoration, and — if a limit stopped you — what the next
   improvement would be. Never call a generic reconstruction exact. Then run
   `scripts/cli.py metrics <project folder> --html` and give the user its one-line summary and
   the link to `metrics.html` (time, rounds, tokens and tool calls). Reading a host's records is
   opt-in: ask the user first, with the files it lists, and store only their yes (`metrics
   --usage on --host hermes`). No dollars unless asked (`--estimate`, never a bill).
7. **Film mode (only when asked).** For a construct that assembles across a piece of music,
   author the construct as above (keep its own assembly at most 20 s), then:
   `scripts/cli.py audio track.wav --out audio.json` (add `--voice vocals.wav` for a vocal stem)
   and `scripts/cli.py video scene.json --out film.mp4 --assembly <track seconds - 1.25>
   --audio audio.json --sound track.wav --camera steady --size 1920x1080 --fps 24` (the 1.25 s is
   the ceremony opening; use the full length for another assembly style). `--camera steady`
   keeps the whole construct in view; `tour` plays the scene's own camera flights. Leave
   `--reactivity` at its default unless the user asks for a calmer (0.5) or stronger (1.5) film.
   It renders about a frame or two a second, so say how long it will take before starting.
   Review it by sampling frames (`ffmpeg -i film.mp4 -vf fps=1/10 frame-%02d.png`) and look at
   them with `vision_analyze`: the build should visibly move with the music and end whole.
8. **A 3D model (only when asked).** `scripts/cli.py export scene.json --out model.glb` writes
   glTF 2.0: every part a named object, its joints as the `open` animation, periodic motion as
   `idle`, each vertex's build phase as `_PHASE`. `--out model.obj` writes OBJ and its `.mtl`.
   `--merge --wire seams` makes a game-ready prop (static parts merged, design lines as dark seams),
   `--wire tubes` keeps all the line art as geometry, `--pose open` rests it open, and
   `--materials map.json` colours and finishes parts by id (paint, brushed, chrome, wood, rubber,
   plastic, glass, light) when the user wants a finished model; keep it beside the scene, never in
   it. A `no-surface` audit warning names a part that would be missing: an object gets a solid shape, a mark (a seam, a crease) is moved onto its surface. Say
   what it is: correctly sized named parts with working joints, without textures; a blockout or
   prop, not a hero asset. **A 3D print** (only when asked): `scripts/cli.py print scene.json --out
   model.3mf` (or `.stl`) writes one watertight solid on the bed, 100 mm long (`--size`, or `--scale
   43` for 1:43); report its size, scale and notes (supports, thickened parts, line-only parts left
   out: `--lines` raises them). Exit status 1 means not watertight: never hand that over as printable.
   `--printers` says how large it prints on five printer classes; `--printer desktop --fit` prints at the
   largest that fits; `--exact` keeps the construct's own solids. **For an engine's physics:** `--pieces
   glued` makes what stays put one body and each door or lid one more on its hinge (`--colliders`: a box per
   part; `--pieces` alone: pieces that break apart). **FreeCAD:** true CAD shapes where a part allows
   (boxes, lathes, splines, NURBS lofts), faceted otherwise; it reports how many.
   **A model kit (only when asked).** Refine the solid first: `check scene.json --fit` names parts that
   poke through or hide (a kit cannot glue what does not touch). Then `scripts/cli.py kit scene.json
   --size 200 --printer desktop --materials map.json --out kit/` (`--size` is the built model's longest side
   in mm; `--scale 24` suits cars, not buildings): numbered plates (3MF), `booklet.html`, the steps in 3D
   (`assembly.html`), each piece on its own (`kit/pieces/`; `--only 12,14` reprints a few). Without
   `--materials` the paints are named by role; a map gives real paint names. Exit status 1 means the kit is
   written but its check has notes (pieces too thin, gaps, pieces that touch nothing): read them and fix
   the construct, or a kit-ready copy of it: a window of many panes as one clear sheet behind its frame;
   what a factory casts in one piece merged by a plan (`--plan kit-plan.json`,
   `{"merge": [["side-west-*"]]}`). Say what the kit is: made and checked by software, not yet built by a
   person; print one piece first.
9. **A NetLogo model (only when asked).** `scripts/cli.py netlogo-instrument Model.nlogox --title
   "Model" --out run/` (with `--turtles`, `--reporters "a;b"`, `--patches pcolor:4`, `--seed`,
   `--ticks`) makes the model record itself; after the user runs it, `scripts/cli.py netlogo
   run/run.jsonl --view space-time|network-time|phase|field --out scene.json` computes the construct
   from the run, no authoring needed. Credit the model as its Info tab asks. For art direction
   (only when asked), never edit the data: write an `art.json` layer (`credit` with your exact model
   name, `title`, `summary`, `looks` by data part id, its own `parts`, `facts` and `annotations` with
   source `art`, `presentation`) and redraw with `--art art.json`; compute milestones from
   `run.jsonl` with a script. The scene's `data_lock` fact makes `check` refuse any data change.

## Resume someone else's work

Work moves between agents, providers and harnesses as a pack (`docs/PORTABLE.md`). To take one up:
`resume pack.zip --into DIR` checks every file and restores it (a world's members beside it); read the restored
folder's `HANDOFF.md` and `attachments/` (a coordinator's notes: Construct never reads them, you should); then `rounds status --dir <folder>` for each run before anything else, and do the next action it names.
A run that was going on resumes paused, never finished: carry on from its step, never redo a recorded round. To hand
yours on: `pack <folder> --out X.zip` (it only reads; `--attach` notes ride along, never interpreted). A world's
members built for it and not placed yet come only when the world plans them (`world record <world> --members a,b`)
or you name them (`--with`, `--with-glob`); read the pack's WARNING for related projects left out. A budget
(`budget <folder> --rounds N`, tokens only with usage on) is set only when the user asks; at it the run pauses, and
only the user raises it.

## Then and now: historical constructs (including films)

Read the canonical [then-and-now checklist](references/historical.md)
before researching a past state or a ruin. It applies to historical films and exports too. In order, skipping nothing:

1. **Plan/budget:** subject, THEN date and NOW, minimal context, measured research, source pair, masterpiece
   rounds and cost; wait for go unless given. Offer fast as a draft with all the check steps but no rounds.
2. **Research dossier:** measured reports, plans and open data first; record dates, rights, dimensions,
   tolerances, endpoints and questions. Audit every build source's citations for held-out figures, per key.
3. **Pre-register/seal:** register source pair, lineage, endpoints and bands; keep append-only dated addenda.
   A separate extraction agent writes `dossier/ground_truth.json` (raw held-out PDFs and scans under `heldout/`
   only, never in `dossier/`), runs `dossier import` to split it and gives
   only sanitized `build/` inputs and a value-free manifest back. The builder never writes or reads truth values,
   the unsplit dossier or `heldout/` before checking. Set quoted figures aside before exposure; otherwise mark
   affected keys non-blind. Preserve `blind`, `blind_reason` and `lineage` per check. Without a usable pair,
   say why with `--no-holdout`; build-value consistency checks are never independent validation.
4. **Build THEN/NOW and rounds:** import sanitized evidence, model the actual ruin, grade size and shape
   separately, check fit, show both periods; a fresh critic per round through the masterpiece stop rules/floor.
5. **Map/check:** freeze scene, bands and `ground-truth/map.json` with endpoints, periods and unbuilt spans
   before `calibrate --json ground-truth/calibration.json`. Never retune to pass; separate blind/non-blind/unknown.
6. **Explain/deliver:** `explain` with calibration, import report, questions and known defects; give period grades,
   results and lineage, open questions and completed steps. An early stop is a draft. A reconstruction is an
   evidence-shaded hypothesis, not the scholarly record.

On rejected critic JSON, relay only the validator's message to the same critic, once; a second rejection goes
to a fresh critic on the unchanged sealed packet with no earlier answer or author coaching. Details: rounds reference.

## Pitfalls

- **Inventing facts.** A year, an author, a label or a size the user did not give must not
  appear. The checker refuses placeholders such as "unknown" or "n/a".
- **Choosing colours or materials.** There are no colour fields; the renderer owns the look.
  Words like "glowing" become facts or roles (a light is role `data`).
- **Parts that only seem to touch.** A shade at the end of a diagonal arm, a handle above a
  lantern: the `detached` check names the nearest part; move the part onto it. A pole that
  stops short of the motor it carries is `unsupported` (an error) when only the boxes meet,
  `thin-support` when a strut bridges the gap. Work out both heights and make them meet: a
  cylinder's base is at its `at`; on its side, its underside is `at.y - radius`.
- **Parts that would fall over.** A board standing on one rail along its bottom edge and
  leaning back with nothing behind it is `tips`: give it a second hold on the side it leans to.
- **Hairline structure.** A thin arm or leg barely renders: `thin` gives the minimum radius.
- **Real artwork.** Show a cover only from bytes the user supplied, declared with its SHA-256
  and rights. Never download covers or recreate one from memory.
- **Running unbounded, or writing at the end.** The tier's limits are ceilings; Hermes's own
  run budget applies on top. A scene held only in context is lost when the budget ends: save a
  valid draft by 40% and keep it valid. When a limit is reached, deliver the saved version
  with its `next` notes.
- **A masterpiece critic that stops after two rounds.** In a one-shot run (`hermes chat -q`),
  Hermes lets a session start only two helper agents by default (`delegation.oneshot_max_children`),
  and the critic is a fresh helper each round. Tell the user to raise it in `config.yaml`
  (14 covers a masterpiece run; `0` means no limit), to run interactively, or use a second model
  as the critic (`rounds run --base-url ... --model ... --key-env ...`).
- **Ending the rounds before the loop does.** A one-shot session can run out before the masterpiece loop's
  stop rules (the critic's all-3, two rounds in a row without a win past the masterpiece floor, five below it, 12 rounds, 2 active
  hours). Then `rounds
  pause` and tell the user the run can be resumed (`rounds status`); do not record the outcome as `limit`,
  which means a stop rule ended it.
- **A masterpiece delivered without its rounds.** Asked for masterpiece (a construct or a world), recording
  `review_rounds: 0` and `self-reviewed`, or writing your own ROUNDS.md, finishes nothing: only `rounds record`
  writes a round, and `build` exits 3 (NOT FINISHED, outcome `unfinished`) until every required run has stopped on a
  stop rule. Never lower the recorded mode (only the owner does, `--accept-mode-change`), and never `rounds stop
  --reason` on your own.
- **Messages that are too large.** A message larger than about 8 MB stops the run. Do not attach
  several full-size review stills at once: ask for smaller ones (`review --size 1280x800`) and
  only the sheets you need (`--sheets assembly,views`). The saved scene survives the stop.
- **Captures without a browser.** If no Chromium-family browser exists, deliver the HTML and
  say the review stills were not made; do not install one.

## Verification

- `check` reports `audit: PASS` and `needs_repair` is false.
- `out/construct.html` exists; `out/review/hero.png` shows the requested thing, recognisably.
- Facts in the scene match the user's words and the cited sources; nothing unknown is filled in.
- `authoring` records the tier, whether research was done, the outcome and what comes next.
- In masterpiece (timeboxed, unbounded) mode, `build` exits 0 and prints FINISHED, never NOT FINISHED (exit 3).
- For a quick self-test: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py check ${HERMES_SKILL_DIR}/assets/examples/cd.json`
  must report `audit: PASS (0 errors, 0 warnings)`.
