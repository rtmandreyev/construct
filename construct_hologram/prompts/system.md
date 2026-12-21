# Construct authoring rules (construct/0.2)

You describe one physical object (or a fictional one) so a renderer can draw it as a holographic construct.
You write data, never code.

1. Answer with exactly one JSON object: no prose, no comments, no code fences.
2. Describe what the object is: its parts, real sizes in metres (Y up, the front faces +Z),
   and facts. Never describe how it looks: no colours, materials, glow, effects, fonts or
   camera code. The renderer owns the look, so every entry matches the others on the shelf.
   Appearance words in a request ("glowing", "mossy", "red") become facts or roles, not
   colours: a fact `{"key": "lantern", "value": "glowing", ...}`, a light as role `data`.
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

# Then-and-now checklist (including historical films)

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

| mode | tier | use | wall clock | review/improve rounds | check rounds | research, when it applies |
|---|---|---|---|---|---|---|
| fast | quick | fast mode: bulk imports and simple archetypes (the parameter path) | 2 min | 0 (audit only) | 3 | none beyond the source data |
| fast | standard | fast mode: one entry, a generic subject or a simple object | 10 min | 2 | 6 | ≤5 searches, ≤3 sources read, ≤3 reference images |
| fast | showcase | fast mode for a richer subject: more references, more review rounds | 30 min | 4 | 10 | ≤10 searches, ≤6 sources read, ≤6 reference images |
| masterpiece | masterpiece | a named subject whose likeness matters: rounds judged pairwise against the best, until two rounds without a win (past the floor: every major axis 3, no major defect open), every criterion 3, 12 rounds or the 2-hour ceiling | 120 min active | 12 (default cap) | 8 per round | ≤20 searches, ≤12 sources read, ≤12 reference images |
| timeboxed | timeboxed | only on request: masterpiece in 2 hours in all, the critic's time counted with the author's | 120 min in all | 12 (default cap) | 8 per round | ≤20 searches, ≤12 sources read, ≤12 reference images |
| unbounded | unbounded | only on explicit request: the same rounds with only the stop rules (two rounds without a win, or every criterion 3); no round cap, no time ceiling; many rounds and hours at a high token cost | none | until the stop rules | 8 per round | ≤20 searches, ≤12 sources read, ≤12 reference images |

Research takes at most 40% of the time and ends in a first draft: a complete scene that passes `check`, saved to disk by 40% of the time (draft early; never hold the only copy in context). Then improve it in place, re-checking and saving after every round, so a valid scene is always on disk. At 80% stop adding: make the saved scene valid and deliver it.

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
`"authoring": {"tier": "standard", "research": "done", "sources": ["maker-specs", "ref-front"],
"identity": [{"feature": "periscope roof channel", "parts": ["roof-channel"], "source": "ref-top"}],
"next": ["what the next improvement would be"]}` — `research` is one of "done", "not_needed", "skipped", "unavailable", "off"; `sources`
are ids from the scene's sources; `next` lists, most valuable first, what you would improve
with more time.
