# Rounds: how a masterpiece (or unbounded) run gets better, and when it stops

A long run improves only if each round is judged fairly and nothing good is thrown away. In live
runs a construct gained about one rubric point per round, up to about 20 of 27 by 45–50 active
minutes. What wasted rounds there:
- comparing every round with the luckiest score so far (single scores wobble by about ±1);
- reverting a whole round over one local regression;
- bundling 5–10 edits, so nobody could tell which one hurt;
- retiring defects as "known limits" while they were still being fixed.

`python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds` keeps the run on disk, so it can be read, steered and resumed. It is the
masterpiece and unbounded modes; fast mode is one pass without it.

## Start

In the run's own folder, named after nothing (`run-3f9a/`, not the subject's name), with the
first draft saved and passing `check`:

```bash
python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds start scene.json --mode masterpiece      # or --mode unbounded, only when asked
```

The run's memory is these files. Every command saves them, so an interruption loses at most one
step:

| file | holds |
|---|---|
| `state.json` | `round`, `step`, `active_seconds`, `critic_seconds`, `best_round`, `status` (running / stopped) |
| `ledger.json` | every defect ever raised: `id`, `title`, `criterion`, `severity`, `first_round`, `status` (open / fixed / regressed / known-limit), `rounds_attempted`, `history` |
| `rounds.md` | one section per round, appended: what changed, the critic's requests, won or lost |
| `checkpoints/round-NN/` | that round's scene, its artwork (the files its `assets` name), its renders, the critic's answer, the A/B key (never shown to the critic) |
| `checkpoints/references/` | the reference pictures, kept for every later packet |
| `packets/round-NN/` | that round's packet, kept after `record` (its renders as small previews once recorded; gone once it is neither the best nor the newest round, its text and JSON kept) |
| `metrics.json` | the run's time and rounds, for the project |
| `compacted.json` | each render turned into a preview or removed: its original size and sha256 (renders stay for at most three rounds: the best whole, the newest recorded as previews, one not yet recorded; every other round's images go, listed under `rounds` with their bytes, and `python3 ${HERMES_SKILL_DIR}/scripts/cli.py review checkpoints/round-NN/scene.json --out <folder>` draws them again; texts, scenes, answers and references are never touched; `rounds record --keep-renders` keeps all; `python3 ${HERMES_SKILL_DIR}/scripts/cli.py compact --dry-run <folder>` sizes an older run first) |

## One round

1. **Work on at most 4 ledger items.** Regressions come first, then the rest from most severe
   down. Never work on a known limit. Tag every edit with its ledger id:
   `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds change D3 "lowered the bonnet 40 mm at the axle"`. In round 1 the tag
   is `draft`. A fifth item is refused: check the round in and let the critic judge first.
   Small batches tell you which edit did what. While a round's packet is out (the critic judging), a tag counts for
   the next round, and `record` keeps edits made meanwhile: on a kept round they stay the working scene (tag them),
   on a reverted one they are saved as `checkpoints/round-NN/after-packet.json` and the working scene goes back to
   the best. A construct's finish map (`scene.materials.json` beside it) goes into each checkpoint with the scene,
   so the packet's solid renders show its colours: never copy it in by hand.
2. **`check` until clean, then look at the solid view yourself** before a critic does: `review` and open
   `sheet-solid.png` (front, side, back, top) and `solid.png`. Answer every solid-view or opening warning
   `check` lists (`see-through-by-name`, `curve-bulge`, `open-roof`, `source-skin`, `repeat-anchor`,
   `off-centre-opening`, `lopsided-gable`, `no-surface`; each says what it measured and the fix) by fixing it, or, if it is
   meant, by a line in `defects.md` beside the run: `- <part id> (<code>): <reason>`. A quality stop waits for
   every one.
   Then `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds packet --reference side=side.jpg
   --reference top=top.jpg ...`. That checks the scene in to `checkpoints/round-NN/` (with
   its artwork, so the critic sees the signs and covers) and writes one packet to
   `packets/round-NN/` in the run's folder (or `--out`, a folder inside the project), with the
   references copied in, for **one** fresh critic:
   - **part 1:** this version alone, the standard critique;
   - **part 2:** this version and the best so far, from the same views, unlabelled and in a
     random A/B order, beside the references. The pictures are re-encoded and named at random,
     so no file comparison tells them apart;
   - **part 3:** the ledger.

   **The likeness gate.** When the scene's parts name traces in their `basis` (or the project
   has `traces/`) and a trace's reference names its view, the packet runs `compare` for each
   such view: its overlay (the reference amber, this version violet, both white) and the picture
   traced go into part 1 (`step-1/likeness/`) and the critic is asked for silhouette defects
   against them; the IoU and outline distance go into the round's `likeness.json`, the round in
   `state.json` and `metrics.json`. **The masterpiece mark and the outline lock are not set yet:**
   their numbers are derived from tests, not guessed, so until then likeness is measured and
   reported every round and gates nothing. Once set, a round that meets the mark locks the outline:
   a later round that loses more shape than the lock allows is recorded but not accepted as best.
   Detail rounds must not undo the shape. Build and
   keep outlines from the trace's own points, resampled smoothly (`python3 ${HERMES_SKILL_DIR}/scripts/cli.py trace` keeps up to
   128), never cut to a few dozen: `check` warns `outline-coarse` when an outline has under half
   its trace's points (corners the trace lacks are not checked: that cannot be told reliably
   cheaply).

   The critic writes part 1 before it opens part 2. Its blind judgement never sees the history.

   Part 2 also comes as one picture, `step-2/sheet-AB.png`: one view a row, A always in the left
   column and B in the right, labelled on every panel. `rounds record` sends an answer back once
   when its vote is named by none of its own criteria and differences while the other version is;
   relay only that message to the same critic. For a host that asks before every file read,
   `rounds packet --compact` gives a packet the critic reads in four files, part 1 first and blind:
   `packet.md` (the instructions and part 1 alone) with `sheet-1.png` (part 1's pictures with the
   references; a big world's go on `sheet-1b.png`, `sheet-1c.png` and so on, each named in
   `packet.md`); the critic writes part 1's scores before it opens `part2.md` (parts 2 and 3, the
   ledger) and `sheet-2-AB.png`. Never make your own bundle that puts the history beside part 1.

   **A critic with no workspace** (Antigravity's agentapi starts a conversation with none) must
   not write its answer outside one: the host stops to ask. It returns the JSON in its reply, or
   writes it inside the project; you save it as `answer.json` and record it, with its session:
   `rounds record answer.json --critic-session antigravity:<conversation id>`.

   The packet holds only what the critic judges by: the renders, the reference pictures and the
   user's request (`--request`, in the user's words, or `--request-file request.txt` for a long
   one; without it, none). `--reference` takes pictures only (png, jpg, webp, gif) or links:
   your notes, reasons and rationale never go in, and a document is refused. A reference names
   one of the scene's views (`side=`, `top=`, a view of its own); a picture given with no view
   (just its path) is set beside the hero. Both are checked before anything is built.

   References and the request given once (to `start` or to any packet) are kept in the run and
   used by every later packet. Giving new ones replaces them; `--reference none` drops the
   references and `--request ""` drops the request. When the best version lacks a view this
   one added, the pair shows the views both have.

   Once written, the packet is sealed: its files are read-only and its hash is in `state.json`.
3. **The critic.** Give a fresh critic the packet folder and nothing else: a subagent, one
   delegated task (in Hermes, one child a round fits its two-child budget), or direct model
   calls: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds run --base-url URL --model M --key-env VAR` (one conversation,
   part 1 answered before parts 2 and 3 are shown). Save its answer outside the packet folder.
   The critic and the author do not discuss the judgement: no questions, explanations or coaching.
   The only pre-record contact allowed is the validator-only correction below.
4. **`python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds record answer.json`.** `--dry-run` first checks the answer exactly as
   `record` would and writes nothing: the seal, the answer, and the gates on the judged version (gaps in its shell,
   the audit's errors, the outline lock), saying whether record would keep it. Only a packet `rounds packet`
   made and sealed is recorded: a packet made by hand is refused. **On validator rejection, relay only the
   validator's message to the same critic, once**, using the unchanged sealed packet. Do not edit the answer yourself, suggest scores,
   invent defects or add author commentary. If that retry is rejected, discard the unrecorded answer and give
   the unchanged packet to a fresh critic with no earlier answer or commentary. If the original critic is
   unavailable, use a fresh critic directly. Packet-integrity failures need a valid packet restored or
   regenerated, not coaching around the validator. The critic's own notes are kept, not refused, at any level of
   the answer (the top, `critique` and each of its scores, checklist items and defects, `pairwise` and each of its
   differences, `reconcile` and each of its items): a key of the critic's own (`evidence_scope`, `inspection`, a
   `notes` string) stays in the recorded answer exactly as written and is never read, so it never changes a score,
   a winner, a ledger result or any validated field. Still refused: a key that looks like a mistyped field
   (`winer` for `winner`), one named like a judgement where it is not one (`verdict`, `scores`, `status`,
   `severities` beside the validated fields), a note longer than 8000 characters, and every validated field that
   is missing or malformed. It refuses an answer when the packet changed
   after it was written (or is gone), and a packet is answered once: a recorded blind verdict is
   not rewritten (the checkpoint's `round.json` is read-only, its hash is in the round's history,
   and `rounds report` names a round whose answer was edited afterwards). A new answer needs a
   new packet and a fresh critic. Then it un-blinds the pair and decides:
   - **Won overall: keep it.** Its regressions go to the top of the ledger. Repair, don't
     revert.
   - **Lost overall: revert.** The working scene, and its artwork, become the best round again.
     Next round, try a different fix.
   - **Never kept while the audit fails or the outside sees in.** A version with an error `python3 ${HERMES_SKILL_DIR}/scripts/cli.py check`
     gives (a roof floating over its walls) or an undeclared gap in its shell is not kept, whatever the critic
     picked: the best stays, and each leads the ledger as a critical item. The first round still stands as the
     baseline (there is nothing to go back to), but the run says plainly that it is not clean, and the items stay
     open until a kept version closes them.

   Absolute scores are recorded but decide nothing.
5. **Report the round in chat,** every round.
   `record` prints it: the critic's top requests, what changed (with ledger ids), won or lost
   against the best, and the minutes. Copy it as it is. Then go to step 1, unless it says STOP: in a world, or any
   long run, from the new `brief.md` in a fresh session (a lean round, below).

Each round's section in `rounds.md` also answers "would a 4-round finish cap stop here?". Finish
starts at the first round with no critical or major silhouette, proportions or identity item
open. This is logged only, to compare stop rules; it never stops the run.

## The masterpiece gate

The mode is a recorded fact, not a promise. A construct's is its `authoring.tier` (`rounds start` writes the run's
mode there); a world's is `authoring.mode` (`world new|record --mode masterpiece`; only the owner lowers it, with
`--accept-mode-change "<why>"`, kept in `authoring.mode_changes`). While it is masterpiece, timeboxed or unbounded,
`build`, `check` (not `--summary`, which a round's builder uses), `explain` and `world record` end with

```
NOT FINISHED (masterpiece mode): the rounds have not reached a stop rule for everything this world requires.
  missing: ...
  next: construct rounds start ... --mode masterpiece
```

and exit **3** (1 stays an audit's failure); `--json` carries `masterpiece: {mode, finished, missing, next,
subjects}`, a build writes `masterpiece.json` beside the page, and its outcome reads `unfinished` whatever the scene
says. A subject counts as finished only when one of its runs (found beside it, in its folder, `rounds/` or
`run-*/`; for a world member also in `members/*/`, where it was copied from, and under the world's `rounds/`, in
`rounds/<placement id>/` or any run there on this construct; and wherever `rounds start --dir` put it, through the
`run` that `rounds record` notes in `<scene stem>.rounds.json`):

- has stopped on a stop rule or a budget. A `rounds stop --reason` never finishes it, whoever asked: it reads
  "stopped by request, unfinished", the gate stays NOT FINISHED (exit 3) and `build` still writes the page,
  labelled so;
- has at least one round judged through `rounds record` (the answer's hash in the state, its `round.json` in the
  checkpoint and unchanged): a hand-written state or history has none;
- has as its best checkpoint the very version delivered (the critic's hash: the scene without its authoring block).

A `rounds.md` or `ROUNDS.md` with no run beside it is named as written by hand: it is not a round.

When a world's placed copy no longer matches its run's best (world rounds edited it, or its source changed), the gate
says so: the copy differs from round N's best. `world refresh <world> --id <placement>` puts the best back in the
copy; or judge the change in new rounds.

A lost round puts back the best round's scene, its artwork and its finish map; the finish map that lost is kept in
the lost round's checkpoint as `reverted.materials.json`.

An unchanged copy of an example that ships with Construct counts as finished (its critic hash matches the
shipped one); the first edit makes it new work, which its own rounds must finish.

### A world in masterpiece mode

What is judged, kept affordable:

1. **The world, whole:** its own run, `rounds start <world>/world.json --mode masterpiece --dir <world>/rounds
   --max-rounds 4`. A fresh critic judges the world's renders and its saved views (`world view`) against the request
   and the references: placement, scale, composition, what the world says of the place.
2. **Each distinct member construct** that the user named (`world record --judged a,b`; `--judged all` for every
   member), that carries likeness (a vehicle, architecture not marked generic) or whose own tier is masterpiece: its
   own run, as for any construct (lean rounds, below; `world schedule` orders them; a small prop a `--max-rounds`
   below 12). A construct placed many times is judged once.
3. **The rest** (ground, props, repeated fabric) are judged only through the world's critic.

`world list` and `world record` show what is still missing; build the members' rounds first, `world refresh` the
placed copies to their best rounds, then run the world's own.

## A lean round (a world's members, any long run)

A world of many members built in long resumed sessions re-reads its whole history every turn: Prague's builders
re-read 4,848 M cached tokens against 147 M new input, with renders kept in the context and whole files pasted. Build
each round cheaply instead; the rules above do not change (at most 4 items, one fresh blind critic, the stop rules,
the same reasoning effort).

- **A fresh builder session a round.** `rounds start` and every `rounds record` write `brief.md` in the run's folder
  (`rounds brief` writes and prints it again): the round, the best round, the items to fix (at most 4, the ledger's
  order, each with its parts and fix), the files and the steps. Start the round's builder from that file alone, in a
  new session (a subagent, one delegated task, a new conversation); it never opens `rounds.md`, `ledger.json`,
  `state.json`, earlier packets or answers. After `record`, that session ends; the next round starts from the new
  brief. One builder may run several members' rounds in turn, each from its own brief.
- **Pictures in short side calls.** The builder never opens a render itself: it asks a side call (a subagent, one
  delegated task) a question about named images ("in `review/solid.png`, is the arcade recessed?") and keeps only the
  few lines of text it answers. The critic is the exception: it reads its packet's pictures, as ever.
- **Files in slices.** The scene by `rounds parts --item D3` (the parts an item names), `--part ID`, `--match TEXT` or
  `--index` (one line a part), never whole; `check --summary` (the errors and the solid view's warnings whole, the
  rest counted); edits by small patches, never a whole file pasted.
- **Compact early.** A session that reaches about half its context window before the packet compacts, or writes what
  is done to a note beside the run and goes on in a fresh session from the brief and the note.

`scripts/round_tokens.py <run folder>` measures, without a model, what a round sends today and lean.

## The medium

The renderer cannot do three things, and `start` seeds them as known limits (L1–L3):
- hidden lines show faintly through solid parts (the x-ray style);
- glass cannot be tinted;
- stills show the closed still pose.

An ask the critic itself files under one of them (its `limits` answer in part 3) never enters the
ledger. Don't try to change the renderer from a scene.

## Scores need evidence

Every score below 3 cites a defect of its criterion, or the critique is refused. In the log, a
score that moves with no defect added or fixed for its criterion is marked as noise. The pairwise
gate, not the scores, decides which version is the best.

## The ledger

`record` reconciles every open item (fixed, open, regressed) and adds the genuinely new
defects. An item becomes a **known limit** in either case:
- 3 kept rounds attempted it without progress (rounds that were reverted don't count);
- the critic says the construct's tools cannot draw it (`inexpressible`).

Known limits are not worked on again. The final report lists them as **skill gaps**: what the
skill could not express.

## Stop

At the first of:
- 2 rounds in a row that don't beat the best (any pairwise win resets the count), above the masterpiece floor
  (below);
- **stuck:** 5 rounds in a row that don't beat the best, even while the floor is not met (masterpiece, timeboxed and
  unbounded). `record` says STOP: stuck, not masterpiece completion: the best round with its open defects, and to try
  a stronger model (the builder or the critic) or ask the user; only at the person's request does `rounds extend
  --rounds N` resume it, the count starting over;
- every criterion at 3 in a round that wins (whatever the critic's model; the stop names it, below), and **nothing
  open in the solid view**: while any solid-view or opening warning (`see-through-by-name`, `curve-bulge`, `open-roof`, `source-skin`,
  `repeat-anchor`, `off-centre-opening`, `lopsided-gable`, `no-surface`) is open on the judged version without a reason in
  `defects.md` beside the run (one line per warning: `- <part id> (<code>): <reason>`, or `- <part id>: <reason>`
  when the part has only the one), the round is not a quality stop: `rounds record`, `rounds status` and `rounds
  report` say which, with each warning's fix, and the run goes on; and, on a traced subject, **the likeness mark**
  met on every traced view, once the mark is set (it is derived from tests; until then this condition does not
  apply; `compare`'s own thresholds for `check` are unchanged);
- **masterpiece only:** 12 rounds (a default cap: in the author's own blind comparisons, on two
  subjects, no visible gain showed after about 12 rounds);
- **masterpiece only:** 2 hours of **active time**: the author's time from `start` or `record` to the
  next `packet`, measured from the run folder's own activity (edits, a generator writing the
  scene, builds). Time after the last write counts only if the next command comes within 10
  minutes; a silence of over 45 minutes between writes (a usage limit) is an interruption; and
  `rounds pause` marks one explicitly. The critic's time, from `packet` to `record`, is measured
  the same way, the packet's folder included, and logged separately;
- **timeboxed only:** the same 2 hours, counting the author's and the critic's time together;
- the user says so (`rounds stop --reason "..."`, below).

**The masterpiece floor** (masterpiece and timeboxed): the first rule does not stop the run while the best
round scores below 3 on a major axis (silhouette, proportions, identity, depth, density, assembly,
honesty) or a critical or major defect is open; the round cap and the time ceiling still do. The round's
section says why it went on. The floor is a quality condition, not permission to exceed a budget: a cap/time
stop below the floor is reported **NOT MET; budget exhausted, not masterpiece completion**, with the best
round and its open defects. `rounds extend MINUTES`, only at the person's request, can resume a legacy
no-gain stop below this floor as well as a time-ceiling stop. It never raises the round cap, overrides a
true all-3/no-gain quality stop, or resumes without time left in the extended budget. A winning round with every
criterion at 3 stops the run even while a major defect is open (1.3's quality stop; the solid-view gate and the
likeness mark above still apply). The log and status
explain a legacy resumption. When a version loses the pick although it scored clearly higher (2 or more
in all, no major axis lower), the log and the final report say the pick contradicted the scores. The pick stands
(scores decide nothing): the best stays, and the next round works from it on that critic's requests, its
regressions first, never by re-applying the lost version whole; the next fresh critic settles it. A round the
critic picked but the audit, the shell or the outline lock held back is not a contradiction: the log says which
held it.

**The critic's model.** Record it every round: the answer's own `"model"`, or `rounds record answer.json
--critic-model <id>`. The round's log, its summary and the stop name it ("every criterion at 3 (critic:
claude-opus-5-5)"), or say it was not recorded. A model whose id has a word on the weak list (`free`, `flash`,
`mini`, `nano`, `lite`, `haiku`, `small`; `tiers.WEAK_CRITICS`, or the host's own list in
`CONSTRUCT_WEAK_CRITICS`), or a critic whose model is not recorded, is a warning only: the round says so and `check`
warns `critic-weak` or `critic-unknown` for the critic recorded in the scene, but its verdict counts and its winning
all-3 stops the run like any other.

**A second critic, when asked for.** Critics differ in leniency by model family: on the same Parthenon bundles,
Gemini 4 Hydrogen critics gave a round eight 3s and a 2 where Claude Opus gave all 2s and a 1, with the same winner
both times. A run that wants that checked starts with `rounds start --confirm-family` (MCP: `confirm_family: true`).
Then an all-3 verdict does not stop the run on its own: the round says it is awaiting a critic of **another model
family** (another than the all-3 critic's, and than the builder's when `rounds start --builder-model <id>` names
it), and the next packet (no change needed) goes to such a critic. If it also scores every criterion at 3, the run
stops, and the stop says it was confirmed by another family; if it scores below 3, its defects open and the run goes
on. Without `--confirm-family` nothing ever waits.

**Unbounded** keeps only the first two: no round cap and no time ceiling. The critic finds a
win almost every round, so it can run for many rounds and hours at a high token cost. Report
every round, so the user can stop it at any time.

Then `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds report` appends the final report to `rounds.md`: the best round, the
curve, the minutes, the open defects and the known limits. Deliver the best round: it is the
working scene. The full history and decisions live outside it in `state.json`, `rounds.md` and the
checkpoints; `rounds record` also saves a portable `<scene stem>.rounds.json` beside the scene (for example,
`scene.rounds.json`). Keep that sidecar when copying or regenerating the scene. Its
`construct-round-history` version 1 document holds `tier` and the compact `rounds` timeline (last 40 rounds,
the same schema as `authoring.rounds`); the embedded scene copy remains for older hosts. File-based hosts
load it with `rounds.with_history(doc, scene_path)` after expanding parameters and before compiling, so
builds and reviews retain their timeline even after a generator rewrites the scene. Older runs without
a sidecar recover from an adjacent `state.json` only if its scene path matches exactly; otherwise an
embedded-only timeline continues to work. This overlay is presentation metadata, never a new judgement.
`construct.html` shows the timeline, and `review` writes it as `rounds.png` for your own review. A critic's
packet never holds it: its pictures are built from the scene without its rounds, verdicts or next steps,
so the critic judges blind. Hosts must load the external history before stripping it for a blind packet.

## Resume (usage limits are expected)

Before stepping away, `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds pause`. After any interruption, `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds
status` says where the run is and what the next step is. Redo only the step it names, never a finished round.

Another agent's run (a pack): `python3 ${HERMES_SKILL_DIR}/scripts/cli.py resume pack.zip --into DIR` checks and restores it, then `rounds
status --dir <folder>` for each run (one that was going on resumes paused, its time since not counted) and the next
action the restored folder's `HANDOFF.md` names (its `attachments/` hold the notes left for you). To hand yours on: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py pack <folder> --out X.zip` (it only reads; a world's
members not placed yet: `world record <world> --members a,b` or `--with`/`--with-glob`).

A budget, only when the user sets one: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py budget <folder> --rounds N` (and `--tokens N` with usage on; a
world's budget counts its members). It is checked after each `record` and at `packet`: at the limit the run is
paused, not stopped (`rounds status` says why and the resume point); only the user raises it, then `rounds status`
resumes it. Never stop or record `limit` for a budget.

Only the loop's own stop rules end a run: the critic's all-3, two rounds in a row that do not beat the best,
the round cap, the active-time ceiling, or the user.

**A budget that runs out mid-round.** `rounds record` checks the cap and the ceiling, so a ceiling that runs out while a
round is out with its critic leaves the run `running` with no time left; `rounds status` then says the budget is
exhausted. Do not judge another round (it goes over the ceiling) and never edit `state.json`: `python3 ${HERMES_SKILL_DIR}/scripts/cli.py rounds
stop` closes the run with the stop `record` would have written. The best round stays the result; the round in flight
is recorded as not judged (never a loss or a win, its packet closed), and the working scene goes back to the best
round if that round changed it, as a lost round is reverted. What it replaces is never lost: the working file is
kept beside itself first (`world.json.before-stop-<time>`), and the stop says how many placements and parts no round
judged and where the copy is; copy it back to carry that work on. Caps, clocks, the ledger and the history are left as
they are; rounds.md, `status` and `report` show the stop. `rounds extend`, at the person's request, reopens it as it
reopens any ceiling or cap stop. While budget remains, `rounds stop` refuses unless the person ends the run: `rounds
stop --reason "..."` stops it "at the person's request", and `extend` does not reopen that; in masterpiece mode
such a stop leaves the work unfinished (the masterpiece gate). A run already stopped is
left as it is; a paused one can be stopped. When your session ends first (a one-shot run's budget,
a usage limit), `rounds pause` and say the run can be resumed; do not record the outcome as `limit`, which
means a stop rule ended it. `rounds status` still says `running` until one has.
