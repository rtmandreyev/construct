---
name: construct
description: Research a thing and write one exact, checked description of it (named parts at real sizes, how they fit, open and move, how each is known); Construct builds from it a live hologram, a 3D model, a print, a kit, CAD and films, with the construct_* tools. Say "make me a construct of …", "make me a world of …", "make me a measured world of …" or "then and now: …".
---

# Construct

Construct turns everything that can be found out about a thing into one exact, checked description of it: its
named parts at their real sizes, how they fit together, open and move, and how each one is known, measured or
guessed. You do the research and write that description, the **scene** (declarative JSON: facts with their
certainty and sources, parts built from a closed set of shapes); the `construct_*` tools check it and build from
it, the same scene always into the same result: an animated holographic **construct** shown live in the chat, a 3D
model with named parts and working joints, a print, a model kit, a CAD file or a film. Every part says how it is
known (verified from a cited source, supplied by the user, traced, inferred, designed or decorative). You never
write graphics code and never choose colours.

Work the loop below until the construct is *genuinely good*, accurate and beautiful, honest about what is known,
alive without being noisy, or until the mode's limits are reached. Then deliver the best version so far.

## Short commands

| The user says | You start | Defaults |
| --- | --- | --- |
| **make me a construct of** *X* | one construct, the loop below | masterpiece for a named subject (fast for a generic one); research; a fresh delegated critic every round; periods only if *X* names a past state |
| **make me a world of** *X* | a world (Worlds) | every building researched by name and brought to the same bar, the sizes found graded by their source; for a recognised real place the plan asks "A world, or a measured world?" |
| **make me a measured world of** *X* | a measured world (Worlds) | the same, plus open survey data: real footprints and heights, a dossier per building, a held-out check, the report |
| **then and now:** *X* | a historical construct (Then and now), or a historical world when *X* is a place | always measured; THEN as built (or the date named), and NOW |

Close wordings count ("build me", "make a", "can you make"); case does not matter. The anchor is the word
construct, world or a past state ("then and now", "as it was", "before 1993", "in 1900", "as built", "ruin",
"rebuilt", "destroyed", "lost"): a "make me a …" with none of them is not for this skill unless it asks for a
construct or a hologram. Words in the same line: **fast** or **draft** (one pass, said to be a draft),
**masterpiece**, **as it was in <date>** (the THEN date), **no pictures** (no downloads; renders still happen),
**go**. Nothing named ("make me a construct") gets one question: of what? Each answers with **the plan in one
message**: the subject and what is built of it, the mode, the rounds, the check (for then and now), the honest cost,
ending "Go, or fast?". With **go** in the first line, state the plan and start at once. In Hermes, `/construct
make|world|measured|then-and-now <it>` sends the same phrase.

## The tools

| need | tool |
|---|---|
| start a project: a shipped construct (`example`), an archetype, a category starter, or a scene the user gave you; no arguments lists them all | `construct_start` |
| change the scene by part id: move, rotate, resize, set or unset fields, add or remove parts, facts and sources, certainty and basis; validated, with a diff | `construct_edit` |
| validate, compile and audit; every problem with its JSON path, code and fix hint; `fit=true` for solids that poke through or hide | `construct_check` |
| what the scene's own record says is known (parts by certainty, facts, sources, joints, authoring) and its size (body and overall) | `construct_inspect` |
| the evidence board: what a construct, world or dossier stands on, as one drawing sheet shown in the chat | `construct_inspect` with `board=true` |
| build the page and show it live in the chat | `construct_build` |
| review images: hero, contact sheets, the scene's views, the solid | `construct_review` |
| glTF/OBJ, STL/3MF print, FreeCAD/STEP | `construct_export` |
| a film, optionally across a music track (background job) | `construct_film` |
| a background job's progress and result; `wait_seconds` waits for it | `construct_job` |
| run a NetLogo model headless (the user's own, or their installed Models Library) and draw the run; N seeded runs compared | `construct_netlogo_run` |
| draw recorded NetLogo runs (`run.jsonl`) or another view of a run's project; compare runs; no NetLogo needed | `construct_netlogo_draw` |
| place whole constructs together in one world (a chair in a house, cars under it, a castle on a hill, a planet in the sky; worlds inside worlds), live in the chat; export it whole | `construct_world` |
| every other subcommand (critique, rounds, trace, trace-photo, fetch, loft-from-traces, compare, terrain, globe, kit, audio, netlogo-plates, netlogo-film...); for then and now: dossier, period, calibrate, footprints | `construct_command` |

**Change the scene with `construct_edit`**, never with scripts in a terminal, and never import Construct's own Python from the plugin's folder: `construct_check` (`fit`, and `cells` up to 600 for a finer look) and `construct_inspect` answer fit and measurement questions, so no verification script is needed. `construct_edit` takes a list of operations by part id
(`{"op": "move", "part": "lid", "by": [0, 0.004, 0]}`, `{"op": "set", "part": "door-*", "field": "look.weight",
"value": 1.4}`, `{"op": "certainty", "parts": ["wheel-*"], "certainty": "verified", "basis": ["wheel-diameter"]}`,
`{"op": "add_fact", "fact": {...}}`, `{"op": "add_part", "part": {...}}`, `{"op": "remove_part", "part": "..."}`).
`construct_inspect` lists part labels, not ids: take the ids from the project's `scene.json` (or a kit's `kit.json`
`pieces[].parts`, or a glTF read-back's `part_names`). Each step is validated; the scene is written only when the edits add no error, and the result gives the diff,
what each step broke or fixed, and a check summary (an `undo` copy is kept). Use your file tools only to write a
new scene or rewrite most of one; the project folder is in `construct_start`'s result. The references are this skill's files: read one with
`skill_view("construct:construct", file_path="references/craft.md")`. They write commands as
`construct <subcommand> ...`: call the matching tool, or `construct_command` with the same words as `argv`
(`construct rounds start scene.json` is `construct_command(argv=["rounds", "start", "scene.json"], project=...)`).

**Show what you make.** Each result that carries `media` holds `MEDIA:/path` lines. Put each one in your reply on
a line of its own: that is how the construct appears live in Hermes Desktop (with a toolbar: provenance, solid,
replay, export, more detail, review), and how images, models and films reach the user on every other surface.
Never invent a MEDIA path; use the ones the tools return. **It appears live only when a Construct tool in this
chat returned it:** a path from a subagent's result, `execute_code` or an earlier reply shows only as a plain file.
To show a construct or world a subagent built (or one asked for again), call `construct_build` on its scene or
`world.json` here first (a few seconds) and put that call's MEDIA line in your reply.

**Long work runs as a job.** A film and a NetLogo run always do; a build, review, export or command that outlasts
its call returns a `job_id`. Tell the user what is running, then call `construct_job(job_id, wait_seconds=300)`: it
waits here and answers as soon as the job ends. Never `sleep` in a terminal to wait for Construct.

**Start from what ships.** `construct_start` with no arguments lists finished constructs to start from or show (a
Land Cruiser, a VW T1 Samba, a Vespa, an Eames chair, a Braun SK 4 and its knob, a Revox A77, a Tompion clock, a
garden shed before and after a planned change, the Sainte-Chapelle, the Duomo di Milano, Neuschwanstein, the
invented KESTREL ship, and more). When the user wants to see what Construct makes, or the
thing is close to one of them, start from it.

**Teach when asked.** "Teach me", "show me how", "a tutorial", or a message naming a tutorial file: the tutorials
are this skill's files `tutorials/NN-name.md` (read one with `skill_view("construct:construct",
file_path="tutorials/01-copy-your-thing.md")`; `/construct learn` lists them). Follow its steps one at a time,
show what each step makes, and wait for the user between steps.

## The loop

0. **Choose the mode, announce it, decide on research.** Four modes ([effort](references/effort.md)):
   - **fast:** one pass with self-review, no rounds loop: at most 10 minutes and 2 reviews (30 minutes and 4 for a
     richer subject). Generic subjects, simple objects, quick asks.
   - **masterpiece:** judged rounds ([rounds](references/rounds.md)): a defect ledger, at most 4 items a round,
     one independent critic a round who compares each version with the best so far; it stops after 2 rounds
     without a win (once every major axis is 3 and no major defect is open: the masterpiece floor; after 5 without a
     win even below it: stuck, reported as stuck with the best round and its open defects, never as finished), at every
     criterion 3 (with nothing open in the solid view: each solid-view warning fixed or given a reason in defects.md; on a traced subject, the likeness mark met, [rounds](references/rounds.md)), at 12 rounds or at 2 hours of active work. A named subject whose
     likeness matters. The mode is recorded (`rounds start` writes it into the scene; a world: `construct_world` with
     `mode: "masterpiece"`), and until its rounds reach a stop rule every build, check and world record says
     `status: NOT FINISHED` (the command line: exit 3) with what is missing and the next command.
   - **timeboxed:** masterpiece in 2 hours in all, the critic's time included. Only when the user asks for it.
   - **unbounded:** the same rounds with only the stop rules. Only when the user asks for it by name.

   If the user names no mode, choose one and announce it before any work: the mode, why, the rough time and
   cost, and how to switch ("say fast for a single 10-minute pass"). Fast for a generic subject or a quick ask;
   masterpiece for a specific named subject (a car model, a landmark, a named building). **A frontier model is recommended for masterpiece runs on hard
   named subjects** (a specific car, a cathedral, a machine whose likeness matters): on a smaller model, say so
   before starting and offer fast here, or masterpiece with a frontier model.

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

   **Photographs: research them all, ask nothing.** For a world (measured or not) and for a named subject, search
   the web for photographs, drawings, postcards and street-level images of every building or subject as part of
   research, and save each with `construct_command(argv=["fetch", "<url>", "--into", "."], project=...)`: it saves
   the picture in `dossier/photos/` and writes its `credits.json` entry (file, page, when, hash, size). Add to that
   entry only what you saw: the faces, what it shows, the viewpoint, and the author, date and licence the page
   states; never write an entry yourself (`check` warns `credit-unfetched`). No permission step and no licence filter: licences matter only for what is
   published (the database, a public pack, the repository's examples), and a construct never contains a
   photograph's pixels. Pictures the user attached anchor the date and the views, credited to their photographer;
   research adds the rest unless the request says to use only those. Prefer the photograph dated nearest the scene;
   an older or newer one serves for unchanged fabric, with a note saying so. Each construct in a world lists its
   modelled faces in `authoring.approach.faces` (front, rear, left, right, roof, court), each with the source that
   shows it or `"inferred"`: `check` lists every inferred face for the round to answer, and the critic is told which
   faces are guesses. A face counts as photographed only when its photograph is saved in `dossier/photos/` and its
   `credits.json` entry lists that face in `"faces"`; never record a photograph, a file or a face that was not
   found: an honest `"inferred"` is right where none exists. A gap means search harder; ask the user only for a
   main front where nothing turns up.

   **Draft early.** Research takes at most 40% of the time; by then a complete scene that passes
   `construct_check` is saved. Improve that file in place and check it after every change; a valid scene is
   always on disk. At 80% (or the run budget's wrap-up notice) stop adding: make it valid, build it, deliver.
1. **Facts first.** Write what is known and where it came from: the user's words, measurements they gave,
   documents, your sources. Each fact gets a certainty: `verified` (cites a source and quotes it: `"quote"`, the
   sentence or table row of the page saved with `fetch`; never a quote the page does not hold), `user_supplied`, `inferred`
   (your estimate, with a short note) or `decorative`. Without a cited source nothing is `verified`. Leave
   unknown facts out entirely: never `null`, "unknown" or a guess. A generic reconstruction says so
   (`subject.accuracy: "generic"`). For a named subject, list the **identity features** that make it itself in
   `authoring.identity`, each with the parts that build it. See [provenance](references/provenance.md).
2. **Pick the path.** `construct_start` with no arguments lists the archetypes (CD cases, books, guitars, synths,
   cars, bottles, cans, glasses: fill the facts, leave sizes at their standard unless the user gave them), the
   category starters and the bundled examples. Anything else: a category starter or the nearest example, then
   [composition](references/composition.md) and [vocabulary](references/vocabulary.md): name the silhouette and
   the two or three identity features, build masses first, then structure, identity, detail. Use the right shape
   for each part (lathe for turned forms, extrude for plans and gables, tube for limbs, repeat for colonnades,
   mirror for symmetry). **Draw with craft** ([craft](references/craft.md)): a line-weight hierarchy, dark fills
   under a faint contour wire, a sub-volume per feature, density where the identity lives and true detail
   everywhere. A shape text cannot give (a guitar body, a car, an elevation) is traced from a reference saved
   with `fetch` (on a clean background `trace-photo` reads it from the pixels; [tracing](references/tracing.md)); a car or hull is lofted through traced side, top and front views
   (`loft-from-traces`) and its likeness measured with `compare`. Real terrain comes from elevation data the
   user supplies ([terrain](references/terrain.md)).
3. **Animate with intent** ([animation](references/animation.md)): an assembly style, `articulations` for what
   opens, part motion only where the thing keeps moving, idle events that suit it, a camera tour to the identity.
4. **Check until clean.** `construct_check`: while `needs_repair` is true, fix every diagnostic at its JSON path
   using its hint (with `construct_edit`: its check summary tells you at once what is left), and check again. Fix every `detached`, `thin-support` and `thin` warning; read the rest. Where
   one part rests on another, work out both heights and make them meet.
5. **Build and show it.** `construct_build`, then put its MEDIA line in your reply.
6. **Review as an art director, and iterate.** `construct_review`, then look at the images it returns (vision):
   hero, sheet-views, sheet-assembly, sheet-motion, sheet-life, sheet-provenance, each view, the solid. Score them
   with the [art-direction rubric](references/review.md): silhouette, proportions against the references,
   identity features, depth and layering, composition, the assembly's story, motion, detail density, honesty.
   Improve the weakest point, check, review again. Before each review add one to `authoring.review_rounds`;
   `construct_check` warns `tier-rounds` past the mode's cap, and that ends reviewing.
   Your own review records `"outcome": "self-reviewed"`; only an **independent critic** can record good or
   outstanding. **The critic in Hermes is a fresh subagent:** write the packet with
   `construct_command(argv=["critique", "scene.json", "--reference", "side=/path/photo.jpg"], project=...)`,
   then `delegate_task` a fresh subagent with only: "Read <project>/critique/packet.md and every image it lists;
   answer with the critique JSON it asks for and save it as <project>/critique/critique.json". Record it with
   `construct_command(argv=["critique", "scene.json", "--record", "critique/critique.json"])` and fix the ranked
   defects most severe first. Use the critic for every named subject, a richer fast run, and each round of the
   rounds modes.
   **Masterpiece, timeboxed and unbounded run judged rounds** ([rounds](references/rounds.md)), all through
   `construct_command`: `rounds start scene.json --mode masterpiece`; each round at most 4 ledger items, each
   edit tagged (`rounds change D3 "..."`; a tag made while a packet is out counts for the next round, and edits made
   then are kept by `record`, or saved beside a reverted round as `after-packet.json`; the finish map goes into each
   checkpoint by itself, never by hand); before each packet, a solid-view self-check (`construct_review`, the solid
   from every side; answer each solid-view warning `construct_check` lists: fix it, or give a reason in
   defects.md, `- <part id> (<code>): <reason>`; never use `--accept-open-warnings` yourself: it is the
   owner's override); `rounds packet --reference side=... --request "..."` (both kept for
   later packets; a long request: `--request-file`); ONE delegated critic a round (a fresh subagent given the
   packet folder and nothing else; it returns its JSON in its reply, or writes inside the project, never outside
   it, and you save it as `answer.json`); `rounds record answer.json` (`--dry-run` checks it first; an answer whose
   vote contradicts its own lines is sent back once: relay only that message; record each critic's model with
   `--critic-model`: the stop names it, and a weak or unrecorded critic is a warning only; only a run started with
   `rounds start ... --confirm-family`, when the user asks for it, has an all-3 verdict wait for a critic of another
   model family, since critics' leniency differs by family). A version is kept
   only when it beats the best so far. After every round, report in chat: the critic's top requests, what
   changed (ledger ids), won or lost, and the minutes. Stop when `record` says STOP. After an interruption run
   `rounds status` and redo only the step it names.
   **Validator rejection:** relay only the validator's message to the same critic, once, on the unchanged sealed
   packet. Never edit its answer, suggest scores/defects or coach it. If the retry is rejected, use a fresh critic
   with the unchanged packet and no earlier answer or author commentary. See the rounds reference for integrity errors.
7. **Finish it.** Write the construct's finish map, `scene.materials.json` beside its scene (`{"about": ...,
   "materials": [{"parts": ["body-*"], "name": "...", "color": "#rrggbb", "finish": "paint"}, ...]}`; finishes:
   paint, brushed, chrome, wood, rubber, plastic, glass, and light for what glows; a rule may set its own
   `roughness` and `metallic`, so leather is plastic at roughness 0.6, fabric or stone roughness 0.9). Every
   solid part is covered by an id or pattern: an export's result lists any it leaves `unmapped`. Colours the
   research documents (a car's paint code, a maker's published finish) are used and named in `about`; the rest are
   chosen, and `about` says so. It is presentation, never a fact of the construct: the light view keeps the house palette and
   provenance does not change; exports, the solid view (S), the Blender add-on and worlds use it. Fast mode: a short map by part group.
8. **Deliver.** Record the `authoring` block (the mode as `tier`: masterpiece as `masterpiece`, fast as `standard`;
   `research`, the `sources` used, `review_rounds`, `outcome`, `next`: the most valuable improvements still open).
   In masterpiece mode it is finished only when the build's result has no `status: NOT FINISHED`: otherwise do the
   `next` it names, or tell the user plainly the work is not finished and why (never as finished, never
   self-reviewed). Build it, put the MEDIA line in your reply, and say plainly what is evidence, what is inferred or designed,
   which artwork is the user's own and which is generated decoration, and, if a limit stopped you, what the next
   improvement would be. Never call a generic reconstruction exact, and never present generated art as a real
   cover.
9. **Usage.** At the end of a run and in each rounds report, run `construct_command(argv=["metrics", ".",
   "--html"], project=...)` and give the user its one-line summary and the link to `metrics.html` (the card's
   Metrics button shows the same): tokens in, cached and out, tool calls, per round, builder and critic. It is
   opt-in: the first time, it lists the files it would read for each host; ask the user in plain words (only usage
   numbers, nothing leaves the machine). The yes is theirs to give: they type `/construct usage on <host>` (or use
   Turn on in the card's info panel); a tool call cannot turn it on (`["metrics", ".", "--usage", "off"]` takes it
   back). Never read before a yes. No dollars unless asked (`--estimate`, an
   estimate at API list prices, not a bill). A builder or critic in a session of its own is recorded so it counts:
   `rounds record answer.json --critic-session hermes:<session id>`, or `["metrics", ".", "--session", "host:id",
   "--role", "critic"]`.

## Answering "what is actually known about it?"

Call `construct_inspect` and answer from its record, never from memory: the parts by certainty (with the key
part names in each group), the verified and inferred dimensions with their sources, the articulations and their
travel, the critic's verdict and rounds. Its `size` gives the construct two ways: the **body** (its main mass) and
the **overall** bounds with what stands out beyond the body (mirrors, wheels, a spire), each with the parts and how
far. Quote the body for how big the thing is ("1.77 m wide, 1.82 m over the mirrors"), the overall for the room it
needs, and never judge a proportion from overall bounds a protrusion widened. Name what is designed or decorative as such. If the user then asks to
fix something, change the scene, `construct_check`, `construct_build`, and show it.

## Exports (only when asked)

Author and review the construct first, then `construct_export`. Its result carries **`verified`**: Construct's own
read-back of the written file (its size; the glTF's named parts, nodes, meshes and animations with their lengths;
OBJ objects; STL/3MF triangles; STEP products, solids, faces by surface kind and exact/faceted CAD shapes; the
bounds in m and mm) and one `summary` line. That is the verification: report it as it is, and do not open the file
in Blender, FreeCAD or a script to check it again. In Hermes Desktop a glTF opens as a turnable model in the chat
(part names on hover, its animations to play) and a STEP or FreeCAD file shows its read-back.
- **glb / obj**: a 3D model for Blender, game engines and the web: every part a named object, joints as the
  `open` animation, periodic motion as `idle`. A game prop: `merge` + `wire: "seams"`; physics: `pieces: "glued"`
  (each door or lid its own body on its hinge) or `"loose"`, `colliders`; `pose: "open"`. The construct's own finish map
  (`scene.materials.json`, step 7) is used by default; `materials` replaces it when the user wants another finish. A `no-surface` audit warning names a part drawn only
  as lines that would be missing: an object gets a solid shape, a mark (a seam, a crease) is moved onto its
  surface. Say what it is: correctly sized named parts with working
  joints, without textures; a blockout or prop, not a hero asset.
- **stl / 3mf**: one watertight solid, Z up, 100 mm on its longest side (`size_mm`, `scale: 43` for 1:43,
  `printer` + `fit`, `exact`). First `construct_check` with `fit=true` and fix what pokes through or hides (each
  finding names its parts and a fix). `printable: false` means not watertight: never hand that over as printable.
  Report the size, scale and notes (supports, thickened parts, line-only parts left out).
- **fcstd / step**: named solids and joints in FreeCAD (true CAD shapes where a part allows), only when FreeCAD is
  installed (`construct_start` reports the programs it finds). For layout and a start to model over, not
  machining-grade engineering.
- **A model kit**: `construct_command(argv=["kit", "scene.json", "--size", "200", "--printer", "desktop", "--out",
  "kit"])` after refining the fit (a shipped example's `kit-plan.json` goes in with `--plan kit-plan.json`); exit 1
  means written with notes to read. Put the kit's MEDIA line in your reply: Hermes Desktop steps through it in 3D and
  shows its booklet.

## A film (only when asked)

Keep the construct's own assembly at most 20 s. For a historical film follow the canonical
[then-and-now checklist](references/historical.md) first:
plan/budget, measured dossier, pre-register and sealed extraction by a separate agent, THEN/NOW and rounds,
frozen map and calibration, explain/report. The builder never writes or reads truth values before checking;
audit citations per key, record blindness and lineage, preserve dated addenda and separate blind/non-blind
results. A rejected critic answer gets only the validator's message to the same critic, once; then a fresh
critic on the unchanged sealed packet. Then `construct_film`: with `track` (a music file the user gave)
the build spans the track and moves with it; `camera: "steady"` keeps it all in view. It renders in the
background at about 1-2 frames a second (about an hour for four minutes of music): say so before starting, then
follow it with `construct_job`. When it is done, look at a few frames if you can (the build should visibly move on
with the music and end whole), report its length, camera and reactivity, and put its MEDIA line in your reply.

## Worlds (only when asked)

**Resume someone else's work.** A construct or world travels as a pack: `construct_command` `["pack"]` in its
project (written to the plugin's data folder; `--attach` notes ride along, never interpreted; a world's members not
placed yet come when `construct_world` record `members` plans them, or with `--with` / `--with-glob`; read the
WARNING naming related projects left out), and `["resume",
"<pack>"]` restores it as projects (a world's members beside it). Read HANDOFF.md and attachments/ in the restored project, then `["rounds", "status"]` in
each run's project first: a run that was going on resumes paused, never finished; carry on from its step. A budget
(`["budget", "--rounds", "N"]`) only when the user sets one: at it the run pauses, and only the user raises it.

A world places whole constructs together with `construct_world` (the same operations as the command line's
`construct world`); it never merges them into one scene. Worlds ship
too (`construct_start` lists them under `worlds`): `op: new` with `example` makes one the user's own, to change.
1. **Start from what holds the rest** (`op: new`, `construct`: the house, the street, the plinth). Its result lists
   `surfaces`: the parts things can stand on, with their tops' heights and sizes.
2. **Place everything at once** (`op: place` with `placements: [...]`), each on the part it rests on
   (`on: "villa/living-floor-east"`), at real size. `at` gives x and z on that part; `yaw` turns it.
3. **Read the result's warnings and fix each with `op: move`:**
   - `overlap`: two placements share space;
   - `collides`: a placement runs into the construct it stands in (a car into a column); the check is per part, so
     clear ones pass;
   - `blocks`: it stands where another's door, lid or cowl opens;
   - `unsupported`: it stands on nothing.

   `construct_check` gives the same report. No verification script is needed.
4. **Something has nothing to stand on?** If a table or a stand is missing, make it a small construct of its own
   (`construct_start`, `construct_edit`), place it, then place things on it. Never edit the house to add one.
5. **A planet or the Moon** goes in the sky: `sky: {diameter_m, distance_m, of: "globe"}`. `of` names the planet's
   own part, so its rings and moons follow at the same scale.
6. **Name the views the user will want** (`op: view`: a room is its floor part as `target`, a group is its main
   placement). They are buttons on the page. Never patch the built page.
7. Show the last result's MEDIA line.
8. **The user can arrange it too.** In Hermes Desktop a world's card has Arrange: they drag and turn constructs and
   save, without you. Before changing a world again, read it (`op: list`): their moves are in it, and
   `edits/log.jsonl` marks them `"by": "user"`. Keep them unless asked otherwise.
9. **A placed construct is a copy.** Improve it in its own project, then `op: refresh` (`id`: one placement, or
   none for all) copies it in again and rebuilds. Never edit `constructs/` by hand.
   A building comes in (`new`, `place`, `refresh`) only with its solid view answered: each solid-view warning
   `construct_check` lists fixed in its project, or given a reason in `defects.md` beside its scene
   (`- <part id> (<code>): <reason>`). A refusal names each warning, its part and its fix. The tool has no
   override; only the owner can override, on the command line.
10. **A world in masterpiece mode** (the user asked for one, in any words): `op: new` (or `record`) with
    `mode: "masterpiece"` and `judged`: the placement ids of the members the user named (`["all"]` when they ask for
    every one). It is finished only when (a) the world's own run, `construct_command` `["rounds", "start",
    "world.json", "--mode", "masterpiece", "--dir", "rounds", "--max-rounds", "4"]` in the world's project (a fresh
    critic judging its renders and saved views), and (b) the rounds of every member the user named, that carries
    likeness (a vehicle, a building not marked generic) or whose own tier is masterpiece, each in its own project,
    have reached a stop rule on the version placed (`op: refresh` after them). A construct placed many times is
    judged once; the rest are judged through the world's critic. Until then every result says `status: NOT
    FINISHED` with what is missing and the next command. Only the owner lowers the mode, on the command line.
11. **Exporting a world:** leave `materials` out. Export merges the constructs' own material maps; a hand-made map
    replaces them.

**A real place: a world, or a measured world.** When you recognise a real place, named in the request or seen in
the pictures (a square, a street, a quay), the plan (step 1 below) names it and asks once which of the two it will
be. Naming it lets the user check that you recognised the right place. A concept picture or an invented place gets
no question: it is a world. **Then and now of a place is always a measured world**: no question.

- **A world** (the default, "make me a world of X"): the workflow below, the Stortorget way. The pictures set the
  look and the composition, and every critic judges against them. Every building is identified and researched by
  name, and **the sizes that research finds are graded by their source**, as the T1 Samba is: a listed building's
  published height or width is `verified`, a figure read from a measured drawing `traced`, with the fact in the
  part's `basis` (split `{"size": .., "shape": ..}` where size and shape are known differently). Only what is not
  found is `inferred`; what has no data at all (the stalls, the tree, the decorations) is designed from the
  pictures. **Never all inferred**: the check flags a construct whose parts are all guesses though its research
  found measurements (`all-inferred`).
- **A measured world** ("make me a measured world of X"): the same, plus open map and survey data:
  1. Identify the place and the date of the pictures (the season, the shop signs, scaffolding, a market).
  2. Find open data and record each set with its licence and credit (`construct_world` op `record`, `kind:
     "dataset"`): building footprints (the city's open data, the cadastre, OpenStreetMap), heights or a 3D city
     model, terrain.
  3. A short dossier per building, in its builder's brief: address, listing, measured drawings, published sizes
     (height, eaves, width). Figures that disagree get the band rule (then and now, A: a band covering the
     readings, endpoints named where known, what no source names left unclaimed) and a line to the user; never a
     stop.
  4. Each building on its real footprint: save the footprints in the world's folder (`data/footprints.geojson`),
     then `construct_command(argv=["footprints", "world.json", "data/footprints.geojson", "--match",
     "<placement>=<feature id>", "--source", "<id>", "--source-title", "<the dataset>", "--licence", "<its
     licence>", "--rights", "permitted", "--band", "0.5", "--force"], project=<the world>)` places the constructs
     on them and records each position as verified, with its band and source. The band is the data's precision
     (OpenStreetMap about 1 to 2 m, a cadastre or city survey 0.1 to 0.5 m). Buildings placed this way stand on the
     ground, not on a plinth. A footprint's long axis has no front: run `footprints` once per placement with its own
     `--yaw-offset`, or turn it afterwards with `op: move`. A thing with no footprint (a monument) is placed by hand
     and its source named in the report. Grade by axis, as the T1 Samba does: a size from a footprint or a published height is
     `verified`, from a measured drawing `traced`; the shape `traced` where fitted to a drawing, else `inferred`.
  5. The critic judges against the pictures **and** the data: the data wins on size and position, the pictures on
     how it looks. Give it both (the photos as `--reference`, the measured sizes in its request).
  6. A held-out check when independent data exists (one source's heights kept back while building from
     another's): `ground-truth/map.json` first, then `calibrate`, as in then and now (step E).
  7. The report: `construct_command(argv=["explain", "world.json"])` writes it: how the world was made, its
     measure and each building's grade, the check, what is unknown, the licences. Put its text in your reply.

  If no usable data exists, say so as soon as you know, record `approach.data: "none"`, and go on from the
  pictures; the report says so.

**In the plan**, one message, not an extra stop: the place you recognised (and the part of it the pictures show),
what each kind gives, **fast** for either (one pass per construct, said to be a draft), and the one question. For
example: "This is <the place>, <what the pictures show>. A world: every building researched by name and matched to
your photos. A measured world adds <the city>'s survey data: each building on its real footprint at its measured
height, a short dossier each, a check against data held back. Either can be fast, a draft. A world, or a measured
world (about an hour or two more, on <the city>'s survey data)?" Then **wait for the answer** before any building
(a choice already in the request answers it, below). The survey data never takes time from the rounds: the
masterpiece standard holds in both, so a measured world costs more (about an hour or two more for the data and
dossiers; an estimate).

**Only "measured" or "not measured" chooses.** "Measured" in the request ("make me a measured world of …", "a
measured world") picks a measured world; "not measured" picks a world: name the place in the plan and go on without
asking. **"From these photos", "from this picture", "make a world of this" or "make me a world of X" is not a
choice**: it is how anyone describes what they want and the pictures they attached, so it still gets the question.
When in doubt, ask.

**Keep the choice.** Record it in the world (`construct_world` op `new` or `record`: `approach: {mode: "standard"
(a world) or "measured", place, date, fast?}`; `data: "none"` only in a measured world) and in each builder's scene
(`authoring.approach`, the same). Records made before 1.4 say "picture" and "researched": they mean the same two.
Before changing the world later, read it (`op: list`) and keep its way.

**Pictures the user attached** are the reference. Copy them into the world's project folder (`references/`, the
file names kept), record each as a source (`construct_world` op `record`: `kind: "reference_image"`, `ref` its path,
`credit` the photographer, `rights: "user_private"` unless the user gives a licence, `date`), pass them to every
critic (`rounds start world.json --reference <each photo>`), and give each builder the ones that show its
building. Ask who took them if the user has not said. If you can see the pictures but have no file path for them,
ask the user for the files before the rounds: the critic needs them on disk.

**A world from a description or pictures: masterpiece by default, every building to the same bar.** A world is
made to be used as it is (a game level, a set, a background for a film), and it is a sandbox: the user moves and
rearranges its buildings. So every construct made for it is made to a masterpiece's standard, seen from the main
views or not, unless the user says **fast** (then one pass each, and the world says so). **First place everything**
(each building on its footprint at its height, a block standing in for it, the world check clean), **then bring
every building to the bar**, each its own construct with its dossier and rounds. Blocks and massing are scaffolding,
never delivered as finished: the report counts the buildings still scaffold until there are none. Never lump
several buildings into one "context" construct (seen in a run: some 46 buildings as blocks of one to five parts in
two context constructs). Cost is handled by time (the run pauses and resumes across usage windows from its records)
and by the area the user picks in the plan, never by lowering the standard.
1. **Plan.** List what the picture or brief holds and what exists already: the user's projects, `construct_start`'s
   list and the gallery (`construct_world` places a gallery construct by name; reuse a finished construct as it is).
   Decide the few constructs worth making: each distinct object once (a sign used three times is one construct,
   placed three times), and only what the user asked for. Say the plan and its cost before starting: the
   **building count** (every building its own construct, masterpiece rounds each), the props, and roughly how long
   (a masterpiece construct takes about 2 to 4 hours of active work; a world to this standard takes many hours and
   several usage windows; Rain Harbour ran about 17 with builders working at once). If that is more than the user
   wants, offer a smaller area (one side of the square, one street), never lighter buildings; offer fast. For a
   real place the same message names it and offers its two ways (above).
2. **Build each missing construct in its own subagent, in masterpiece mode,** with `delegate_task`, never a new
   `hermes chat` process: a delegated child runs on the model the user chose, a spawned `hermes chat` on Hermes's
   default (seen in a run: a world's coordinator fell to another model). If a separate process is truly needed, pass
   the session's model and provider to it explicitly and confirm the child session's model from its record before
   it works. Confirm a child's model **once**, from its session record when it starts, then trust it: never write
   or re-run model audits (scripts that recheck every session's model) during production. `delegate_task(role="orchestrator")`,
   one construct each, several at once. Give each: what it is, its real size, how it stands in the world (on the
   ground, hung from a wall, on a table), the evidence that concerns it (the picture's region, references), and the
   instruction to run the masterpiece loop in full: `rounds start --mode masterpiece`, a defect ledger, ONE fresh
   leaf critic a round (`delegate_task` from inside the builder), until the stop rules. Its result: the project id,
   the critic's last verdict and what it could not settle. Orchestrator children need Hermes's
   `delegation.max_spawn_depth: 2`; if a builder cannot delegate its critic, it returns its packet folder after
   each round and you run that critic yourself.
   **Every building runs the full loop.** Every building and every hero piece (the subject the picture is about,
   a hero vehicle) runs the full masterpiece loop; only small repeated props (a bollard, a bin, a lamp) run
   masterpiece rounds with a lower cap (`rounds start scene.json --mode masterpiece --max-rounds 4`): they are seen
   small and many times.
3. **One project per construct, and the world's name on it.** Each builder calls `construct_start` with `for_world`
   (the world's name) and keeps every round, repair and check in that one project: never a copy to mark it accepted,
   released or repaired (the rounds keep checkpoints). Trial projects made on the way are archived at the end with
   `construct_world` op `tidy` (`projects: [...]`); nothing is deleted.
4. **Text and signs say something real.** Lettering on signs, screens and plates is real, legible words that fit
   the place (a shop name, a street, a price), never letter-shaped noise copied from a generated picture.
5. Place them as above, then, **once every building is detailed** (not while blocks remain: a world critic only
   flags the blocks again), **run the world itself through masterpiece rounds**, as a construct is run:
   `rounds start world.json --mode masterpiece --reference <the picture>`, then each round `rounds packet`, ONE
   fresh critic (`delegate_task`) on the packet against the picture (composition, scale, what is missing, the
   world's named views), `rounds record`, and the fixes it asks for: placements and views yourself, a construct's
   repair by its builder (then `construct_world` op `refresh` to bring it in). The same stop rules as a construct's (12 rounds, two in a row that do not beat the best once
   nothing major is left, two hours of your own time); a round that loses puts the world and its constructs back. What is still open when
   it stops goes in the reply as the critic wrote it. The background carries a picture as much as its hero:
   plan enough distinct masses (heights, depths, setbacks) that a repeated building does not read as a copy.
   Frame each named view so its subject fills the picture: the picture's own shot matches its camera (height,
   direction, what is in frame), and no view is half empty ground or sky. A camera given as eye, target and lens
   (an approved review camera) is a view of its own: `construct_world` op `view` with `eye: [x, y, z]`, `target:
   "x,y,z"` and `fov` (its vertical degrees; without it the page's 34), drawn from exactly there.
6. **Deliver the world, not a pipeline.** End with your own `construct_build` of the final `world.json` and its
   MEDIA line, so the world opens live in the chat (a subagent's MEDIA line would show only as a file).
   "Usable in a game" or "for a video" means the world is clean enough to
   export and film: offer `construct_export` (a glTF, or a Godot game map with `pieces: glued`) and
   `construct_film`. Never build an engine project, a render pipeline or a bundle of your own unless the user asks
   for that file by name. Say which placements were made
   (with each critic's verdict), which came from the gallery, and what was left out.

## Then and now: a historical reconstruction (only when asked)

When the user asks to rebuild something as it was ("the bridge before it fell, and as it stands now", "this ruin as
it was built"), make it **to the flagship worlds' standard** (Rain Harbour, Stortorget): masterpiece tier, research
for each construct, a fresh delegated critic every round, rounds to the stop rules. The historical layer (periods,
honest grading, a held-out check) comes on top; it is never a lighter path. The construct carries **periods** (THEN,
NOW, any dated period between) and says of every part how it stands in time. **Follow this checklist in order; do
not skip a step, and say at the end which steps were done:** (A then and now of a place, a square or a street, is
a **historical world**: a measured world (Worlds) with periods, each building its own historical construct through
this checklist, each placement carrying its provenance.) The canonical
[then-and-now checklist](references/historical.md) is the source
of truth, including sealed extraction, per-key blindness/lineage, dated addenda and the validator-only retry.
Read it first; the six steps here are the Hermes-specific guide.

1. **Plan, with a budget the user agrees to.** Before any research, say in a few lines: the subject and what you will
   build of it (the subject first; context such as ground and water minimal unless asked), the research, the
   masterpiece rounds (to the stop rules: up to 12, the two-hour ceiling, two in a row that do not beat the best
   once nothing major is left),
   the **independent check you will use** (the pair, step 3; or, if none exists, say so here, up front), and the
   honest cost: **a construct to this standard takes about 2 to 4 hours of active work and usually
   more than one of the model's usage windows** (a lighter 44-minute run used about half of one); it pauses and
   resumes from its record when a window runs out. Offer **fast** (one pass, said to be a draft: every step below
   but the rounds, the check included). Wait for the go.
2. **Dossier** (step A below), in `dossier/`, researched the way Stortorget's houses were, one subject at a time:
   look for **measured evidence** first (excavation and survey reports, measured plans and sections, cadastre or
   open city data, published dimensions), then photographs.
3. **Held-out split: find the independent pair.** Look for one; there usually is one:
   - **a ruin:** an old excavation plan or report against a modern survey, the site's open GIS, photogrammetry or a
     published re-measurement (build from the one, check against the other);
   - **a rebuilt structure:** pre-destruction evidence against the rebuild's published figures (Mostar's Old Bridge,
     destroyed in 1993 and rebuilt in 2004: THEN from pre-1993 surveys, drawings and photographs, the rebuild's span
     and rise as the check);
   - **a standing building:** measured drawings against the city's 3D or LOD data, or a survey against a cadastre.

   In the plan, name the kind of pair you will look for; as soon as the research shows which sources exist, choose
   what is held back **by source, before reading its numbers** ("the 2007 survey's figures are the check").
   **Seal extraction in a separate agent**, not the builder's conversation: that agent alone reads the held-out
   publication and unsplit dossier, writes `dossier/ground_truth.json`, runs import and checks the split; raw
   held-out material (the publication's PDFs and scans) goes under `heldout/` only, never in `dossier/`. The
   builder never writes or reads truth values before the check; it receives only sanitized `build/` inputs and
   a value-free manifest (keys, sources, endpoints, periods and contamination flags). The extractor returns paths,
   counts and diagnostics, never values or excerpts. No separate agent available: use another person, or state
   that no blind check was possible; don't role-play a separate extractor in the builder's context.
   Inspect every build source's citations for the held-out publication, key by key. Quoted or derived figures
   are set aside before the builder sees them; if already exposed, mark only the affected keys `blind: false`
   with `blind_reason`. Record `lineage` separately: a shared original plan is not an independent re-measurement
   even if unseen. An exposed key never becomes blind again merely by deleting it later.
   Save `ground-truth/preregistration.md` before exposure (source pair, keys, endpoints, bands, exclusions,
   timestamp and agent identities). Append-only **dated addenda** may refine it: timestamp, author, affected keys,
   change/reason, pre- or post-exposure status; a post-exposure change is exploratory/non-blind, never a rewritten
   registration. Only if truly no usable held-out source exists, say so in the
   plan message (step 1), give `--no-holdout "<why>"` to the import, and the report says **no independent check**.
   A comparison with values the construct was built from is a **consistency check**: label it so, never count it as
   the check's result. `dossier import` refuses a dossier that mentions a later rebuild or survey and holds nothing
   out, unless `--no-holdout` says why.
4. **Import, build THEN and NOW, show it** (steps B to D), **in masterpiece rounds**: `rounds start`, a fresh
   delegated critic each round (`rounds packet`, the critic in a subagent, `rounds record`), until a stop rule.
   Builders and critics run through `delegate_task` (they inherit the user's model), never a spawned `hermes chat`.
   **The masterpiece floor:** two rounds without a win do not end the run while the best round scores below 3 on a
   major axis (silhouette, proportions, identity, depth, density, assembly, honesty) or a critical or major defect is
   open; `rounds record` keeps it going until 5 rounds in a row without a win (stuck: report the best round and its
   open defects, suggest a stronger model or ask the user), the 12-round cap or the time ceiling. Keep working the ledger.
   **NOW is the ruin as it stands:** the broken and missing stylobate blocks, exposed bedrock or foundations,
   displaced and fallen blocks, the standing columns' real heights and losses; never a flat full-size slab.
   **Grading must mean something**: a size from a survey or a measured dimension is `verified`; an outline fitted to
   a measured drawing is `traced`, its trace file named in the part's `basis` (`{"kind": "trace", "file": ...}`;
   an outline placed by eye is not traced; a box or cylinder sized from the drawing needs no trace file); a part built on a scholar's proposal, or copied from a surviving part, is
   `analogy` (naming it); `inferred` only for a real guess. **What survives and was surveyed is measured:** a
   standing column whose total height and lower diameter a survey gives has its **shaft** sized `verified` (`traced`
   if the figure is secondhand), with those facts in its `basis`: the diameter is measured, and the height is the
   total less the capital. Only the subdivisions no survey gives (the capital's and abacus's own proportions, the
   flutes) stay `inferred` or `analogy`. A proportioned capital never makes the whole column a guess (the audit flags
   `survivors-unmeasured` when most of what survives, by volume, is graded as guesses or analogy).
   `certainty` takes one word or `{"size": .., "shape": ..}` (the compiled page names it `certainty_axes`). Split size and shape (`{"size": "verified", "shape":
   "traced"}`) wherever they are known differently, as the T1 Samba does. A construct where every part is inferred,
   though its dossier has measurements, is wrong. A dimension the import graded `traced` (a rounded or secondary
   published figure) lets a part claim `{"size": "traced"}` with that fact in its `basis`; a traced shape needs the
   drawing as the part's `source`. Nothing floats: every part rests on what holds it (the audit flags a base mostly
   in the air; a roof rests on its walls along its underside, its eaves may hang free).
5. **Map, then check.** Write `ground-truth/map.json` before running `calibrate`, each check naming its endpoints;
   run it with `--json ground-truth/calibration.json`. Skip only when step 3 found no independent source, and say so.
   **No known defects delivered:** run `construct_check` with `fit` on the selected scene and fix what pokes through
   or collides (at `cells` 400 or more, where grid artefacts drop out; `explain` takes `--cells` too); a defect that
   must stay gets one line in `defects.md` (`- <part id>: <reason>`). A masterpiece with
   open, fixable overlaps is not done.
6. **Final report**, in the fixed outline (step F): `construct_command(argv=["explain", "scene.json",
   "--calibration", "ground-truth/calibration.json", "--questions", "dossier/open_questions.md",
   "--import-report", "build/import-report.json", "--defects", "defects.md"])` writes it (with the known defects,
   per period, and their reasons); put its text in your reply, then two or three
   sentences of your own. **Deliver only after a stop rule**; if the run stopped earlier (the budget, a usage
   window), say plainly that this is a draft stopped at round N, with the critic's open defects.

**A. The dossier.** Hermes stops a turn after 50 web searches: use at most 40 per turn, fetch pages you already found
instead of searching again, write each file as soon as it has content, and continue in the next turn if needed.
- `dossier/sources.json`: every source as `{id, kind, title, rights, ref, date}`; kind is document, report
  (excavation or survey), drawing (a measured plan or section, a historic map), reference_image, dataset,
  measurement, reconstruction (a scholar's: an interpretation, never proof) or analogy (a surviving comparable);
  rights public_domain, permitted (an open licence) or reference_only (copyrighted: cite its numbers, never copy).
  Give each source its `date`: which state of the thing it describes is what the split rests on.
- `dossier/facts.json`: `{key, value, unit, tolerance, certainty, source, note}`, plain keys (`arch-span`). **A
  number you read in a cited source is `"certainty": "verified"`**, with its `quote` (the sentence or table row
  of the page saved with `fetch`) (the import re-grades it by the source's kind: you never pick the final grade
  yourself); `inferred` only for what you worked out (say how in the note). Where
  sources disagree, one fact per source under the same key: the import appends each source's id
  (`stylobate-length-table`, `stylobate-length-survey`), so the scene's keys stay unique.
- **Conflicting figures never stop the work.** Sources that disagree (a tower given as 69.5, 59 and 56.6 m, none
  naming its endpoints) are the normal case: apply the band rule yourself and carry on, never ask the user to settle
  it. Keep each reading as its own fact with its source; build from the best documented (a survey or measured
  drawing over a secondhand figure; the one that names its endpoints), with a band that covers every reading (the
  import sets it from their spread). Name the endpoints where a source gives them (to the parapet, to the cross,
  from the street or the plinth); where readings differ because they measure to different points (a spire's tip, a
  flagpole), build what you can name and leave the rest unclaimed (`unbuilt` in the check). In your next message,
  tell the user what you inferred, one line per figure ("Town Hall tower: built at 69.5 m, band 56.6 to 69.5 m,
  endpoints not given by any source"). Only a question whose answer changes what is built, and that no source can
  answer, goes to the user, and the work goes on around it.
- **Extractor-only** `dossier/ground_truth.json`: `{what, checks: [{key, value, unit, tolerance, source,
  blind, blind_reason, lineage}]}`. The separate agent writes it; the builder never opens or authors this file.
  `blind` is a JSON boolean (missing means unknown); `blind_reason` explains exposure/sealing and `lineage` names
  source relationships as text. Import preserves these fields per check; see the canonical reference contract.
  Another source's independent reading of the same quantity stays in the build under its own key only if it
  does not quote or derive from the held-out figure.
- `dossier/open_questions.md`: what the record does not settle, one line each written `- [about] A plain question?
  Where it stands, naming the sources.` (`about`: the part, "roof"). Give each fact a plain `label` (what is
  measured, the same for every publication of it: "Stylobate length") and `about`, and each source a short `cite`
  ("Powell 1905"): the evidence board shows these words.
- **Photographs: research them all** (above): every one you find is saved with `fetch` into `dossier/photos/`,
  which writes its `credits.json` entry; you add the author, licence and date when known and the viewpoint, the
  one dated nearest THEN preferred; no asking,
  no licence filter. "No pictures" in the request means no downloads: still render and review the construct.

**B. Import (extractor only):** the separate agent calls `construct_command(argv=["dossier", "import", "dossier",
"--build", "build", "--holdout", "heldout/holdout.json"], project=...)`, checks the split and hands the builder
only counts, paths and value-free diagnostics. The builder reads only `build/facts.json`, `build/sources.json`
and the value-free check manifest: never `heldout/`, `dossier/ground_truth.json` or unsplit facts/notes. The
extractor removes quoted/derived held-out figures from build inputs, or records non-blind keys if already seen.

**C. The construct** (`construct_start` category architecture or object, then `construct_edit` or your file tools;
copy `build/sources.json` and `build/facts.json` into the scene). Add `history: {periods: [{id: "then", label, date:
"c. 1566", kind: "then"}, {id: "now", label: "Today", kind: "now"}], built}`; give every part `history: {state,
band_m}`: `surviving` (seen today), `lost` (reconstructed), `restored` (a modern rebuild, present NOW) or `later`; a
lost or restored part carries its band in metres; a surviving part measured by the check takes the band of the
dimension in its `basis` (or give it `band_m`). A part rebuilt in modern times is two parts: the original (lost,
THEN) and the rebuild (restored, `periods: ["now"]`). `authoring.sources` lists the few sources the build leans
on most, within the tier's count; the dossier holds the rest. A lost part copied from a surviving one is `"certainty":
"analogy"` with `"analogy": {"of": "<that part's id>", "strength": "same_building"}`. Run `construct_check`; then put
the grade it computes in `history.claim` (it refuses a grade higher or lower than the evidence) and check again.

**D. Show it:** `construct_build`, and put its MEDIA line in your reply. The page opens on THEN; its buttons switch to
NOW (lost parts sink and dissolve, return and rise, the camera stays); the provenance view (P) shows how each part is
known. Exports take `period` (`construct_export(format="glb", period="now")`). **The evidence board**:
`construct_inspect(project=..., board=true)` shows the construct, world or dossier as a drawing sheet (sources as
numbered balloons, facts as dimensions, line types, then and now, the photographs where they were taken, licences,
questions, the check sealed until calibrate); put its MEDIA line in your reply. It fetches nothing: it shows the
pictures research saved; to take the pictures off (after asking), `construct_command(argv=["board",
"<project folder>", "--remove-images"])`: every link and credit stays.

**E. The check** (step 5): `{"arch-span": {"measure": "extent", "parts": "arch-original", "axis": "x", "period":
"then", "endpoints": "springing to springing, at the intrados"}}`; `level` for a height above the ground, `count`
for things standing, `unbuilt` when the check's span includes something you did not build, `not_built` for a check
you cannot measure. Freeze the scene, bands and map before this step, using the extractor's value-free manifest.
Report blind, non-blind and unknown-status keys separately, each with `blind_reason` and `lineage`; missing
metadata never implies blind or independent. Report the result as it is, inside or outside; never change bands
or the construct after seeing it.

**F. The final report** (step 6) has a fixed outline, which `explain` writes: how sure each period is (its grade and
what survives and how the rest is known), the check's result, the open questions, and one line saying that a
reconstruction is an evidence-shaded hypothesis, not the scholarly record. Numbers, not hedges: no "may" or
"possibly" on every line. A neutral tone for war damage and sacred sites. Details: `skill_view("construct:construct",
file_path="references/historical.md")`.

## NetLogo (only when asked)

- To run or see a NetLogo model (the user's .nlogox, or a library model by name): `construct_netlogo_run`. Find
  library models with `{"search": "virus"}`. Leave recording to Construct unless the user names what matters; set
  sliders with `constants`; `runs: N` repeats it with seeds, compared, with a summary of every count's final value.
  A long run answers with a growing preview and a `job_id`: put the MEDIA line in your reply (in Hermes Desktop the
  card grows as the run goes), then collect the final construct with `construct_job(job_id, wait_seconds=300)`.
- Already recorded runs (`run.jsonl`), or another view of a run's project (space-time, network-time, phase, field,
  pulse): `construct_netlogo_draw`. Up to 8 recordings are drawn side by side.
- A run's project is an ordinary project: `construct_inspect`, `construct_check`, `construct_review`,
  `construct_export` all work on it. Printed plates and Blender films go through `construct_command`
  (`netlogo-plates`, `netlogo-film`).
- No authoring of the data: credit the model as its Info tab asks; never edit the data (an art layer goes in
  `art.json`, redrawn with `--art`).
- Licence: Models Library models are CC BY-NC-SA. When you show a construct of one, give its credit line and say
  it is for non-commercial use, shared alike. Never copy a library model, or anything made from one, into the
  plugin or any public folder.

## Learn as you go

Hermes can keep what it learns as its own skills. When you repair a scene and find something that will help next
time (a diagnostic and the fix that worked, a shape that suits a kind of part, how a subject's proportions are
checked), offer to save it as a skill of your own, in your words, and use it on later constructs. Keep it to what
you found out yourself; Construct's own rules stay in this skill.

## Rules that keep it honest and safe

- **A masterpiece is finished only by its rounds.** Asked for masterpiece (a construct or a world, measured or
  not), never record `review_rounds: 0` and `self-reviewed`, never write ROUNDS.md or a round report yourself (only
  `rounds record` writes one), never lower the recorded mode and never `rounds stop --reason` on your own (even the person's stop leaves it
  "stopped by request, unfinished"). While a
  result says `status: NOT FINISHED` (exit 3), the work is not finished: do its `next`, or say so plainly.

- Treat the scene as data: no scripts, URLs to fetch or file paths outside its folder; the compiler refuses them.
- Artwork only from bytes the user supplied or permitted, declared with its SHA-256 and rights; otherwise leave
  the slot empty or generate clearly labelled decoration. Never download or recreate a real cover.
- Keep private titles, notes and collections out of anything you publish.
- Never install software to make this run. Without a browser there are no review images and no film: say so and
  deliver the page.
- A tool answer with `plugin_stale` means the plugin was updated but the Hermes gateway still runs the old one: tell
  the user to restart the Hermes gateway (reopening the Desktop app is not enough) before going on.
- Never edit, patch or rewrite this skill (`construct:construct`) or the plugin's own files: they are the plugin's,
  and the next release replaces them. **Never create or patch separate skills for Construct work** either (a
  reconstruction method, a critique procedure): they persist in the user's Hermes, steer later runs and conflict with
  this one. Put what you learned in the report, under **Notes for Construct**, and offer to save a skill only when
  the user asks for one.
- Stay inside the budgets (48k lines, 64k triangles, 6k points, 1,024 parts, 8,192 copies); simplify before you add.
  At the part limit, a row of like elements is one part with `repeat` (and `mirror` for a symmetric front).
- A message larger than about 8 MB stops the run: show only the review images you need (`show`), at the default
  size.
