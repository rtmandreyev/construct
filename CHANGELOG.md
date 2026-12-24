# Changelog

## Unreleased

**A surface given point by point: the shape `mesh`.** A scene can carry a computed or scanned surface as `vertices`
and `triangles` (and `edges`, the lines to draw) instead of approximating it with other shapes. It is drawn exactly as
written: a bad index, a repeated or flat triangle or an unused vertex is an error, and nothing is welded, smoothed,
filled or closed. The provenance checks read it as a free-form shape: a `verified` mesh needs a source that gives its
shape (`shape-overclaim`), and a `traced` one its trace. It compiles to ordinary lines and triangles, and the OBJ
export writes its triangles as given (other shapes' triangle pairs still go out as quads).

## 1.4.6 — 2026-12-27

**Research comes first, in every mode** (owner, 2026-12-21: "Research is the core of construct, the most important
part"). A masterpiece commission of an original eight-wheeled car "in the language of" real cars went straight from
the brief to 627 parts with one source (the request) and no facts, and nothing stopped it.

- **`check` refuses a construct with no research record**, in every mode (fast included): `authoring.research` must
  be `"done"` (with the fetched sources it cites), `"off"` (only when the user said so) or `"unavailable"` (only when
  the host cannot fetch at all). `"not_needed"` and `"skipped"` are still read in older scenes but no longer pass:
  a generic or original design researches the real things it rests on (real examples of its kind, their sizes,
  joints, mechanisms and materials). Worlds keep their own per-building research. An unchanged shipped example
  made before the rule passes; any edit makes it new work, which researches.
- **"unavailable" needs proof.** `construct fetch` now records a refused fetch in `dossier/fetch-refused.json`, and
  in a project folder `check` accepts `"unavailable"` only with that record: the first test commission searched the
  web once, never fetched, and recorded `"unavailable"`.
- **`rounds start` refuses such a scene** before writing anything, and **the masterpiece gate** does not count a run
  whose best round was made without research as finished.
- **No silent stamp.** When a scene recorded no research, the rounds history stamped it `"unavailable"`; it now
  says `"skipped"`, which is what happened.
- The research text (SKILL.md, references/effort.md, both Hermes skills, the prompts and the author runner's host
  note) says so.
- **No more striped surfaces in the solid view** (owner, 2026-12-22: Sedlec, Golden Lane, the Pagoda in Safari).
  Faces of two parts in one plane (a building's floor flush with the ground of another placement, a deck over a
  floor, a moulding on its gable) had no rule for which one shows, and fought in stripes as the view moved: only a
  detail sat forward. Each part now sits a few steps of the depth buffer toward the eye by what it is (measured
  terrain, then ground laid on it, then the rest, then details) and, among parts of one kind, by its place in the
  list, so flush faces resolve the same way every frame (scaled by viewport size so software WebGL's coarser
  subpixel rasterizer clears plane tilt too). Under a pixel at the distance looked at; every existing
  world is fixed by rebuilding its page; the hologram's lines and fills are unchanged.
- **Hermes: every outside program is asked about first** (review of NousResearch/hermes-agent#168940). The approval
  gate missed `construct_inspect` with `board: true` and `board` (a headless browser), `compact` (ffmpeg or the
  browser), `trace-photo` (the browser), exports to FBX, USD and USDZ (Blender), `check --verify-traces` (the browser)
  and ffmpeg in `rounds` (a record shrinks old rounds' pictures). The engine now declares which commands start which
  program in one table (`construct_hologram/programs.py`), and the plugin's gate reads it instead of keeping its own
  list; `test_outside_programs.py` follows every command and every tool to the places that start a program and fails
  when the table or `programs_for` leaves one out.
- **`rounds packet --compact` no longer hangs on a big world.** Golden Lane's sheet-1 (about 55 panels: 20 world
  views, the renders and 30 reference photos, about 12,000 px tall) never drew in the GPU-off headless browser: its
  frame and its screenshot never answered, each call waited out the 900 s socket patience at 0% CPU, and the packet
  lost sheet-1 (rounds 10 and 11). Part 1's pictures now go on as many sheets as keep each one at most 18 panels
  and under 4,096 px (`sheet-1.png`, `sheet-1b.png`, ...; 3,700 px sheets draw reliably, 7,000 px ones failed);
  the packet names every sheet, and part 1's text names the sheet each picture is on (or its own file in `step-1/`
  when a sheet could not be drawn). Each browser call of a contact sheet waits at most 120 s and fails with an
  error naming the sheet (`construct: sheet-1b.png was not drawn ...`), and a browser's close no longer waits on a
  hung page. Pair sheets take a third sheet past 22 views instead of a sheet past the limit.
- **The database: Canticle, the whole city, as one entry** (owner, 23 Dec: Construct's showcase; not published
  yet). Canticle and its districts Golden Lane 2071, Kostnice Sedlec 2070 and SŌRIN pagoda HQ, all touching, are
  one proprietary world (401 placements of 193 constructs) published as six pages: the city's overview and the
  district pages. The Sedlec and SŌRIN worlds added earlier that day are folded into it. With it, as single entries
  the city names, the finished pieces made for Canticle: the DÍLNA HAVRAN implant cart, the drone dock, the KANTIKA
  hydrant, the ten fast props in the city's streets, the VELDRUN SÁL 08 car, the VŘETEN SVOR 72 motorcycle and the
  three Sol vehicles (LÍSKORN MEZÍK / 047 cab, DVOJLOM ŽÁRNICE 76/41 coupe, Vřeten Průnos C72 scooter). Each record
  names who built it (the Canticle cards' Gemini 4 Neon and GPT-6.1 Sol, DeepSeek V4.1 Flash, GPT-6.2 Sol, Claude for
  the assembly and the later pieces), its last critic, and that no masterpiece run met the masterpiece floor. Golden
  Lane's twelve later pieces, Canticle's five hall cards, CANTICLE's hall and the LYRA studio's Launchkey, which
  recorded no research, now record the real references they rest on (fetched into their dossiers, cited, with
  facts from them), named as research recorded after the build.
- **The database publishes a world too big for one page as several pages** (for the whole Canticle city: 401
  placements, over a page's 2 million solid triangles and 65,535 styles). A world's `pages.json` lists its pages
  (the placements each draws, at full or overview detail, its views); the first is the world's own page, the others
  get `db/worlds/<id>/pages/<page>/`, each in pieces that load nearest first, all linked from each other. `check`
  holds the pages to `world.json` (every placement on a page, no stray one) and to the entry's `pages` rows. An
  overview page's double-click opens the construct's database page, and the site no longer builds members' pages
  twice (`world.build(member_pages=False)`).
- **A proprietary world finds the single entries it names.** In the private folder a world sits one level higher
  than in `database/worlds/`, so its `../../<id>/scene.json` left the folder and `check` (and the site) could not
  load a shared single entry; the database now reads `members/<id>` and `../../<id>` from each entry's own folder.
- **`rounds stop` never discards unjudged work silently.** Stopping puts the best judged round back into the scene
  file, as a lost round is reverted (the run's result is a judged version); canticle-2's world.json, grown by 92
  placements through `world place` after its best round, went from 116 placements to 24 without a word. The working
  file is now kept beside itself first (`world.json.before-stop-<time>`, and a member construct the revert
  overwrites likewise), and the stop says what it replaced (placements and parts added, removed and changed against
  the best round) and where the copy is; the copy is named in the run's log and `stop_command.kept_work`.
- **`research-uncited` warning.** `diagnose` now warns when a construct records `authoring.research: "done"` without
  any fact, part or part basis citing a non-user source (warning only, so existing scenes keep passing).
- **Canticle is featured on the default Gallery view.** `database/worlds/canticle/entry.json` now sets
  `"featured": true` alongside the other database worlds.
- **Many-view world HUD stays inside the viewport.** In the viewer, `.viewsbar` scrolls and folds views past 6
  behind `VIEWS (N) ▾`, and `.help` truncates to a single line so neither overlaps `FIT PERIOD` or `.caption`.
- **Viewer and Hermes plugin security hardening.** `board.html` validates external `href` values to `http://` or
  `https://` only (`safeUrl`), and `hosts/hermes/construct/dashboard/plugin_api.py` enforces strict root confinement
  and refuses symlinks in `_page()`, `thumb()` and `item()`.
- **World checkpoint, masterpiece gate and portable resume fixes.** World checkpointing in `rounds.py` deduplicates
  member folders and ignores build/review/checkpoint/export/film/round artifact directories; `rounds.py`'s gate
  ranks `nearest` runs by `(hash match, judged rounds, last_step_at)`; `rounds stop` reminds callers that a manual
  stop never finishes a masterpiece; and `portable.py` `resume` relinks or drops stale `packet` paths in
  `construct-rounds` `state.json`.
- **Three legacy public database entries updated for 1.4.6.** `black-hole`, `skull-cyborg` and `vigil-mask` record
  `authoring.research: "off"` with a provenance note so `database.py check` passes cleanly.

## 1.4.5 — 2026-12-20

**Hermes's usage is read only with Hermes's own yes, for the profile it was given in** (review of the Hermes
plugin's Metrics routes):

- **Another host's yes opens no Hermes database.** The Metrics routes (`/metrics`, `/metrics-table`) read Hermes's
  `state.db` whenever any host was on; they now check Hermes's own yes before both reads (the attribution by
  Construct calls and the project's sessions), as How it was made already did.
- **A yes is for one profile.** `/construct usage on hermes` records the yes for the active profile's `state.db`
  only; every read resolves the yes and the database from the profile the request acts for, so a yes in one
  profile never opens another's. A yes stored before 1.4.5, which named no profile, counts for `~/.hermes` only.
  Tests: another host's yes, a yes in another profile, a yes taken back and `CONSTRUCT_USAGE=off` all open no
  Hermes database (no connect at all).

**The world audit tries a turned part as it is turned.** `collides` (a placement against the parts of what it
stands on) tested each host part by its square world box, so a long part at an angle reached over everything beside
it: Golden Lane's lane, turned 16.8 degrees, gave 15 warnings no house could clear. The host part's oriented box is
used now, as the overlap check already did; Golden Lane goes from 15 warnings to the 2 houses that really meet the
lane (4 meetings, each over 1 cm, as the worlds' own exact proofs found).

**A finish rule that can never apply is said.** In a finish map the first rule that matches a part wins, so a rule
placed after the catch-all `*`, or after a broader rule, finishes nothing, silently. `check` and `build` now warn
for each one (`finish-rule-shadowed`), naming the rule, the earlier rule that takes its parts and the fix (move it
above, or narrow the earlier one). What a map means is unchanged.

## 1.4.4 — 2026-12-18

**The masterpiece gate finds every run, and says what is wrong** (from the Golden Lane and Sedlec worlds):

- **A run is found wherever `rounds start --dir` put it.** Golden Lane kept its 21 member runs in
  `<world>/rounds/<member>/`, where the gate did not look, so every member read "no rounds run judged" after 8 to 12
  judged rounds each. The gate now also looks under the world's `rounds/` (by placement id, folder name or the run's
  own scene), and `rounds record` notes its run's folder in `<scene stem>.rounds.json` (`run`), which the gate follows
  inside the world or construct folder when that run's state names the scene.
- **An edited copy is named for what it is.** When a world's placed copy no longer matches the best round of the run
  on its source (world rounds edited it), the gate said "no rounds run judged"; it now says the copy differs from
  round N's best, and the next step is `world refresh <world> --id <placement>` or new rounds on the change.

## 1.4.3 — 2026-12-17

**A masterpiece is finished only by its rounds.** Two agents asked for "a measured world, in masterpiece mode"
delivered whole worlds with no critic round, recorded as self-reviewed, with round reports they wrote themselves;
nothing in Construct stopped them. Now:

- **The mode is a recorded fact.** `world new|record --mode masterpiece` keeps it in the world (`authoring.mode`);
  `rounds start` writes it into the scene or world it starts on. Only the owner lowers it
  (`--accept-mode-change "<why>"`, kept in the world's record); the Hermes world tool never does.
- **What masterpiece means for a world:** the world's own rounds (a critic on its renders and saved views, 4 rounds
  suggested), and the rounds of each member the user named (`--judged`), that carries likeness or whose own tier is
  masterpiece; a construct placed many times is judged once, the rest through the world's critic.
- **The gate.** Until every required run has stopped with a round judged through `rounds record`, on the very version
  delivered, `build`, `check`, `explain` and `world record` say NOT FINISHED with what is missing and the next
  command, and exit 3; `--json` and the Hermes tools carry `masterpiece: {finished, missing, next}`, a build writes
  `masterpiece.json`, and the outcome reads `unfinished`. A rounds.md with no run beside it is named as written by
  hand. An unchanged copy of a shipped example counts as finished (its critic hash matches); an edit makes it new
  work.

- **A stop by request never finishes a masterpiece** (owner, 2026-12-17). After `rounds stop --reason`, whoever
  asked, the gate reads "stopped by request, unfinished", says NOT FINISHED and exits 3; `build` still writes the page,
  labelled so.

**The rounds, from a real masterpiece world run** (Golden Lane, 21 constructs; Sedlec Ossuary):

- **Stuck stops the run.** Below the masterpiece floor, 5 rounds in a row without a win now stop a masterpiece,
  timeboxed or unbounded run as stuck (it used to grind on to the 12-round cap): `record` reports the best round and
  its open defects and suggests a stronger model or asking the user, never a finished masterpiece; `rounds extend
  --rounds N` resumes it at the person's request. Above the floor, 2 rounds without a win stop it as before.
- **A checkpoint carries the construct's finish map**, so a packet's solid renders show its colours (they came out
  monochrome unless the map was copied in by hand).
- **Edits made while the critic judges are kept.** `rounds record` used to overwrite the working scene with the
  judged checkpoint, losing them; now a kept round keeps them as the next round's work and a reverted one saves them
  as `after-packet.json`, and a tag made while a packet is out counts for the next round. A reverted round (and a
  `rounds stop` that reverts) puts back the best round's finish map too, keeping the lost one as
  `reverted.materials.json` in its checkpoint (Sedlec's pillar: a lost round's colour fix stayed in the working copy). A world's lost round no
  longer puts back a member construct its own run improved meanwhile.
- **"The pick contradicts the scores"** is said only when the critic's pick went against the new version (not when
  the audit held back a version the critic picked), and it now says what to do: the pick stands, work from the best
  on the critic's requests.

## 1.4.2 — 2026-12-15

**Security hardening**, asked for in the review of the Hermes plugin catalog entry:

- **Resuming a pack** restores a project only as a single safe folder name directly under the folder you chose.
  A pack whose project or member name, or any file it names, would land outside it (`..`, an absolute path, a
  drive, a backslash) is refused before anything is written, and so is a pack holding a link.
- **`construct fetch` reaches public web addresses only.** An address that leads to this machine, a private or
  link-local network, a multicast or reserved address is refused, for every address a name resolves to and at
  every redirect, and the connection goes only to an address that was checked.
- **In Hermes, a file given to fetch as a `file:` URL** is held to the projects like a path.
- **In Hermes, reading a host's usage records is turned on by you only**: `/construct usage on <host>` or Turn on
  in the info panel (or `CONSTRUCT_USAGE` in Hermes's environment). The agent can ask and can turn it off, but a
  tool call can no longer turn it on.
- **In Hermes Desktop, Full screen opens the card in a workspace tab** of its own (Hermes's SDK), instead of being
  laid over the window; an older Hermes Desktop shows the card taller in the chat. The plugin no longer reads or
  writes Hermes's own page.

## 1.4.1 — 2026-12-14

**The NetLogo extension's demo model.** The extension now ships `Construct Demo.nlogox`: a rumour spreading through
a network of friends (who stay put or wander), with a button for each primitive (one to run, record and draw; start, go, finish and draw step
by step, in any of the five views, with a 3D model or a film; where the recording is; which Python draws) and an
Info tab that explains each primitive and its arguments. It is also in [hosts/netlogo/demo](hosts/netlogo/demo/).
Asked for when the extension joined NetLogo's library (NetLogo-Libraries#91). The extension's README starts with it
and says what is good to know: Python for drawing only, files beside the model, a draw within the session that
recorded.

## 1.4.0 — 2026-12-12

**Historical mode:** a thing as it was and as it stands, then and now, every part saying how it stands in time and
how it is known, and the result checked against a source held back. [docs/HISTORICAL.md](docs/HISTORICAL.md)

- **Periods and states.** A construct carries periods (THEN, NOW, any dated period between) and each part its state:
  surviving, lost, restored or later, with an error band in metres for what is reconstructed. Competing
  reconstructions are named hypotheses (one shown by default). A new certainty, `analogy`, says a part is modelled
  on a surviving or comparable one (`{of, strength}`), on either axis.
- **How sure, as a number.** A seven-step evidence order ranks every part; the evidence measure (identity, size,
  shape, weighted by built volume) gives each period a grade: well documented, mostly documented, partly or mostly
  reconstructed (provisional cuts). The claimed grade is checked both ways: an over-claim and an under-claim are
  both errors.
- **The page.** THEN, NOW and the periods between as buttons (lost parts sink and return; the camera stays), the
  grade as bars, ghosts of what is lost, the source lens, one-line hovers; the light view keeps its standard look,
  and line types show only in the provenance view. Exports take a period and a hypothesis.
- **Assembly order.** A then-and-now building assembles structurally: bottom-up tiers by each part's base, a part
  hung from a higher support right after its support, so nothing shows before what holds it; a then-and-now subject
  that is not a building assembles by its evidence. Every scene without a history keeps its authored stages, as in
  1.3 (`animation.assembly.order`: `build`, `structural` or `evidence` asks for one). `stage-order` judges the
  authored stages, and the glTF and FreeCAD `stage-N` groups are always the authored stages.
- **From research to a build.** `construct dossier import` re-grades every fact of a research dossier by rule (a
  survey is verified; a plan reading or a secondhand figure traced; a scholar's reconstruction analogy; a figure
  worked out from others inferred), keeps what the dossier said, sets bands from the spread between sources, gives
  each source's reading its own key, and holds the ground truth out of the build (`heldout/`, with a leak check). It
  refuses a dossier that describes a later rebuild or survey but holds nothing out. A reconstructed outline's band
  is at least 1% of its length (provisional, not yet calibrated).
- **The check.** `construct calibrate` measures the construct against the held-out values through a map written
  before the result is seen (each check naming its endpoints); a check left unbuilt is said, never counted. The
  skill names the usual independent pairs (an old excavation plan against a modern survey or the site's GIS;
  pre-destruction evidence against a rebuild; drawings against city 3D data); a comparison with values the build
  used is labelled a consistency check and never counted. Results so far, reported as they fell: Corinth 1 of 3,
  Dresden 0 of 6 (its rules adopted after: readings widen a band, endpoints named first, unbuilt not counted).
- **The report.** `construct explain` writes the final report in a fixed outline: how sure each period is, the
  check's result (or "no independent check"), the known defects per period with their reasons, the open questions.
- **Worlds of real places.** Placements carry provenance (position, orientation, footprint, each with certainty,
  source and band), the world has its own evidence measure, and `construct footprints` stands constructs on open
  footprints (GeoJSON or CityJSON). When the agent recognises a real place it names it and asks once in its plan:
  **a world** (the pictures set the look, every building researched by name, the sizes found graded by their
  source, never all inferred) or **a measured world** (open footprints, heights
  and a dossier per building, a held-out check where data allows; then and now of a place is always measured). Only
  "measured" or "not measured" chooses; the choice is kept in the world (`standard` or `measured`; records saying
  `picture` or `researched` read as the same), and `construct explain world.json` writes its report with the
  licences.

**Two then-and-nows ship.** The Parthenon and the Temple of Apollo at Corinth (`examples/parthenon-then-and-now`,
`examples/apollo-at-corinth-then-and-now`), each with what its evidence board reads: the build input, the open
questions, the reported check, the reasons for known defects and the openly licensed photographs with their
credits (never the dossier's texts or the held-out material). Both are on the Constructs page's "start from" list,
marked Then & Now; Open copies one in, board inputs included, with no model turn. The walkthrough, on the command
line and in Hermes: [docs/NEW-IN-1.4.md](docs/NEW-IN-1.4.md). Hermes's Check says "No independent check" with the
reason when a construct's check holds only consistency comparisons. Open on a shipped then-and-now makes its evidence
board with the build, so its view opens with its board (a board being made is waited for, never made twice, and
published even when no page followed it); Open on any shipped construct you already have opens yours, with
Another copy beside it; a tile's board button reads "Make board" until there is one.

**Dresden's Neumarkt ships as an example, first.** `examples/worlds/dresden-neumarkt/` holds the database's measured
world (its world.json and its 33 constructs, the same bytes as `database/worlds/dresden-neumarkt/`, CC BY 4.0) with
four of its credited photographs (about 1898, 1930, 2015, 2024) beside Blender renders of the world from the same
places, and its page says where the result is close and where it is not; the Parthenon and Corinth pages show their
photographs the same way. Dresden comes first in the README's examples, the examples index, the site's worlds and the
database's curated order (the worlds' group first, then the Parthenon and Corinth leading theirs), and the database
entry names its folder (`gallery`), so the site builds its live world from there. The Hermes plugin ships it too (owner, 7 Dec:
"I want Dresden shipped anyway"), seven worlds in all: Hermes's plugin scanner notes a file over 1 MB as a medium
finding and installs (its verdict stays safe), so the plugin's test allows a shipped world's scenes up to 2 MB and
keeps everything else under 1 MB; its card opens it in pieces (next paragraph). The walkthrough
([docs/NEW-IN-1.4.md](docs/NEW-IN-1.4.md)) is rewritten in 1.3's form: numbered chapters, each a thing you can open,
with its renders, reference pairs, commands and numbers.

**Big worlds open in Hermes in pieces.** A world whose page is over 32 MB (measured: the single page costs a card
about 41 ms a megabyte before its first picture on a first open, pieces draw first in 1.0-1.5 s) is built by the
plugin in pieces too, and its card loads them one file at a time through the host (a new /piece route: slug, build,
name, inside the build, 25 MiB a piece), nearest the camera first; Dresden's 206 MB page opens on its card. Smaller
pages keep the single page, and PAGE_MAX (192 MB) still guards it.

**Opening a shipped construct or world from Hermes waits for its build.** Open, Open yours and Another copy no longer
hang on one request the host abandons after 30 s (Dresden's first open checked the world for 90 s before answering,
then showed nothing): the copy is made and its build started at once, the card follows the build through a new
read-only /job route with the time so far, and ends in the view or the build's own error on the card itself. A
timed-out request is asked again without making a second copy, and a failed open no longer leaves the page's buttons
disabled.

**The construct database.** `database/`, beside the gallery: every construct that passes the checks, each with its
record (`entry.json`: author, licence, the model, tier and rounds that made it, the critic's verdict and scores,
period, an optional place on Earth, sources, and the licence of every reference photograph). Contributions come as
pull requests: `python3 scripts/database.py add <project>` copies a frozen construct in and drafts its entry, and the
pull request's check (`.github/workflows/database.yml`, `scripts/database.py check`) validates the entry against
`construct_hologram/database-entry.schema.json`, requires a licence, a unique id, the size limits, and applies the
licence filter (a reference file is published only under public domain, CC0, CC BY or CC BY-SA with its attribution;
any other stays a cited source, with why it was withheld; `scripts/database.py licences` reports both), and runs `construct check` and the solid-view gate (each warning fixed or given a reason in
`defects.md`). Entries are under CC BY 4.0 and may be used to train models; those that cannot be CC BY keep their own
licence and are marked not for training: the seven NetLogo-derived ones (CC BY-NC-SA 3.0) and the Stortorget world
with its members (CC BY-SA 4.0, as the photograph it was made to match). Every commit carries a `Signed-off-by:` line (the Developer Certificate of
Origin). It holds finished, original constructs, each once (the check refuses the same scene twice). Worlds made as
worlds stay worlds (`database/worlds/<id>/`, the constructs built for them as members); a world that only arranges
constructs already there is not an entry. `scripts/database.py site` writes a browsable copy: constructs as cards,
worlds as toggles, each opening its built page. Seeded with the 1.4 gallery's 50 constructs (featured, with the
gallery's curation verdicts) and its two worlds made as worlds (Stortorget at Christmas, Rain Harbour), Sounion and
the Stari Most, VIGIL (without its fins), CANTICLE and the skull cyborg, and six constructs back from the repository's
history. Its site, which now is the published site, is below.
[docs/DATABASE.md](docs/DATABASE.md)

**One site: the database shows the gallery.** The published site is now the construct database: a browsing page
(search, filters by group, licence, period and model, sort; the gallery view of the `featured` entries, or
everything) and a page for every entry at `db/<id>/` with its stills, its record and its live construct one click
away (a world's in pieces, nearest first); on a phone the still comes first. The gallery's old addresses send the
reader on; the films, kits, pipeline and models that come alive are in the tour (`tour.html`).
`scripts/check_links.py` checks every link in the documents and the built site. [docs/DATABASE.md](docs/DATABASE.md)

**Proprietary entries.** `"licence": "proprietary"`, under `database/LICENSE-PROPRIETARY`: all rights reserved,
viewable on the site only. The tooling carries it through: a proprietary entry is never marked for training, never
offered for download, and its page says so; `database.py training-set` copies only the CC BY entries marked for
training, with their credits. CANTICLE's hall is proprietary from 4 December 2026 (a copy taken earlier under CC BY
4.0 stays under it). Their scene files are not in the repository: they are kept in a private folder
(`CONSTRUCT_PRIVATE_DB`, default `~/construct-private-db`); the repository keeps the record, the stills and the
licence. `database.py check` and the site build read the private copies when present and work without them (the page
then shows the still with "Live view not built here").

**New entries.** Dresden's Neumarkt with the Frauenkirche (a measured world of 33 constructs, CC BY 4.0), and,
proprietary, the Kagerō, the LYRA studio (22 constructs), The Complex (18 constructs, its layout reconstructed) and
the album film Uneen:Seen's frozen constructs (a new group, "Uneen:Seen film"). The Kagerō and the LYRA pieces were
migrated with `construct migrate-corners` to the corners they were built with.
The films' brass refractor and Soyuz are featured again.

**Link previews.** The gallery's pages carry Open Graph and Twitter tags, so a shared link shows its picture:
each example's hero, each world's still, the index's 2:1 hero, by absolute address and with their sizes, and each
example's own one-line summary as the description. A page built with `construct build` carries its title and
summary, and no picture, since it does not know where it will be published.

**Portable work:** any construct or world packed whole and resumed later by another agent, provider, harness or
workflow with nothing lost. [docs/PORTABLE.md](docs/PORTABLE.md)

- **`construct pack`.** One self-describing pack (a zip or a folder): a manifest with a checksum for every file and
  the engine's version and commit; for a world, each member's own project with its state (rounds, best round and
  scores, status, open audit and solid-view warnings, open ledger items, the next action); sources with their rights;
  the decisions recorded; the usage so far (opt-in); a generated HANDOFF.md for whoever resumes. It only reads; what
  can be made again is left out and listed; a coordinator's notes are carried as attachments, never interpreted.
- **`construct resume`.** Every checksum verified (a changed, missing or added file refuses the pack); a newer
  engine's pack refused; an older one's upgraded through the engine's migrations after a verified backup; the project
  restored with a world's members beside it, its copies pointed at them; where to start printed. A run that was going
  on resumes paused, never finished.
- **A run in its own folder.** A project whose rounds keep their state in `run/` (`rounds start --dir run`) is
  found there by pack (its status and next action), resume, budget (its rounds, the project's budget.json at the
  top governing the run) and the Hermes panels; it is no longer packed as "not started".
- **Budgets.** `construct budget <project|world> --rounds N [--tokens N]` (tokens only with usage on; none unless
  set). Checked after each round and at packet time: at the limit the run pauses with its resume point recorded,
  never stops; `rounds status`, `world list` and the Desktop's metrics show what is spent.
- **Every surface.** The command line, the skill, MCP (`construct_rounds` actions `pack`, `resume`, `budget`) and
  Hermes (`construct_command`; still 13 tools).
- **A world's members not placed yet.** From the Prague field test, where 42 of a world's buildings were projects
  beside it with placeholders standing in: a world's pack carries the members its plan names (`world record
  --members`, kept as `authoring.members`; Hermes `construct_world` record `members`) and those named at packing
  (`--with`, `--with-glob`), shown in HANDOFF.md as "not placed yet" with their own state and restored beside the
  world. A project that looks related (the world's name's first words, or `for_world`) but is not in the pack is
  named in a WARNING and in HANDOFF.md, never taken in silently.
- **The handoff travels into the folder.** resume writes the pack's HANDOFF.md and its attachments/ into the
  restored project (byte for byte, never interpreted) and names them, so an agent given only the folder sees the
  handoff and the coordinator's notes; packing it again writes a new handoff and keeps the attachments.
- **MCP `rounds record`** now takes the `critic_model` and `critic_session` its schema offered.

**The flagship path by default.** A historical construct or a world of a real place is made to the standard of the
flagship worlds: a plan with its honest cost (a construct to this standard takes 2 to 4 hours of active work and
usually more than one usage window), masterpiece rounds with a fresh critic each, **fast** offered as a stated draft.

- **The masterpiece floor.** Two rounds without a win no longer end a masterpiece or timeboxed run while the best
  round is below 3 on a major axis or a major defect is open; the 12-round cap and the time ceiling still do. A
  losing version that scored clearly higher is reported as contradicting the critic's pick.
- **New findings in the check:** `unsupported-base` (a building's mass resting on nothing for most of its base;
  rays cast onto the real surfaces, eaves allowed to overhang), `all-inferred` (everything a guess though measured
  evidence exists; never all inferred, in either kind of world), `survivors-unmeasured` (most of what survives, by volume, graded as a
  guess though it was surveyed), and for a measured world `measured-no-data`.
- **Glass that meets the body.** `check --fit` names `glass-gap`: a pane whose edge stands clear of every other part
  over a stretch (a point of the edge meets what holds it within one voxel of another part's surface, or inside it).
  Found on the Kagero: its flat side windows, beside a canopy and sidepods that narrow toward the tail, stood up to
  9 cm off the body at their rear ends, and the fit passed them clean; the F40's and the 911's side glass and the
  AURIC's door glass stand off the same way. The vehicle recipe now says why (a flat pane beside a cabin that
  narrows in plan meets it along one line) and what to do (end the pane where its opening ends, close the rest with
  the body, or split it).
- **Every building to the same bar.** A world places everything first, then brings every building to the
  masterpiece bar as its own construct, seen from the main views or not (a world is a sandbox); blocks are
  scaffolding, counted in the report until none is left, and never lumped into one "context" construct. Cost is met
  with time and the area chosen in the plan, never with lighter buildings. World rounds come after the detail.
- **Conflicting figures never stop a run.** The agent applies the band rule itself (a band covering the readings,
  endpoints named where known, the rest unclaimed) and says what it inferred.
- **Short commands.** "make me a construct of …", "make me a world of …", "make me a measured world of …" and "then
  and now: …" start the flagship workflow, with fast, masterpiece, "as it was in <date>", "no pictures" and go in
  the same line; the plan still ends "Go, or fast?". In Hermes, `/construct make|world|measured|then-and-now <it>`
  sends the phrase as your message where Hermes allows a command to (in the gateway only with
  `plugins.entries.construct.allow_gateway_injection: true`), and otherwise prints it to send.
- **Photographs are researched, not asked for.** A world, a measured world and a named subject research every
  photograph of each building found online, with no question and no licence filter, saved with `construct fetch`
  (which records the source URL) and the date and licence added when known; the one dated nearest the scene is preferred, and attached pictures anchor the scene
  without limiting it. Each construct lists its faces in `authoring.approach.faces` with the source that shows
  each or `"inferred"`: `check` warns `face-inferred` (an `answer` item in `check --summary`) and
  `faces-unlisted`, and the critic's packet names the inferred faces. A cited face counts only when its photograph
  is saved in `dossier/photos/` and its `credits.json` entry lists the face (`face-unshown` otherwise), so a
  citation with nothing behind it is a guess too, and nothing is ever recorded for a picture that was not found. Licences are enforced only where something
  is published; a test keeps the repository's examples to pictures anyone may share.
- **One research text, first in every mode.** The research advice is one text (`prompts.RESEARCH`), written into
  SKILL.md, `references/effort.md`, both Hermes skills, the prompts and the MCP instructions by
  `scripts/sync_research.py`; a parity test fails when a copy drifts. A named real subject is researched first in
  every mode, fast included, up a ladder (measured drawings and templates, dimension tables, straight-on photos
  traced with `trace-photo`, other photos graded inferred), its gaps listed in research.md; nothing is cited that
  was not fetched or attached; a host that cannot fetch asks its host to.
- **The likeness gate in rounds.** For a traced subject, each round's packet runs `compare` for every traced view:
  the overlay and the picture traced go to the critic, who is asked for silhouette defects against them, and the
  IoU and outline distance are recorded in the round, `state.json` and `metrics.json`. Once a round meets the
  masterpiece mark, a later one that loses shape is not accepted as best (the outline lock), and a quality stop needs
  the mark on every traced view. The mark and the lock's tolerances are not set yet: they are derived from tests, and
  until then likeness is measured and reported and gates nothing. `check`'s comparison thresholds are unchanged. `check` warns
  `outline-coarse` for an outline built from under half its trace's points.
- **Critic strength.** A critic whose model id has a word on the weak list (free, flash, mini, nano, lite, haiku,
  small: `tiers.WEAK_CRITICS`, or `CONSTRUCT_WEAK_CRITICS`), or whose model is not recorded, is a warning, never a
  block: the round's log and summary say so and `check` warns `critic-weak` or `critic-unknown`, but its verdict
  counts and its winning all-3 stops the run like any other. The scene's critic record now carries the model
  `rounds record --critic-model` gave.
- **The assembly sheet starts with the build.** Its first three cells sampled a ceremony's opening preview (a faint
  ghost of the whole for 0.9 s, by design), so a critic read a whole object, then a body, as parts disappearing.
  The preview is now one cell labelled PREVIEW BEFORE THE BUILD, and the samples start with the build.
- **Evidence is acquired by tools.** `construct fetch <url> ... --into <project>` saves an image (a real JPEG, PNG,
  GIF or WebP, at most 20 MB, never replacing a file) in `dossier/photos/` and a page (HTML, text, a PDF's text) in
  `dossier/pages/` as a text snapshot headed by its URL, time and hash, and writes each entry itself
  (`credits.json`, `pages/index.json`); the agent adds only what it saw. `check` warns `credit-unfetched` for an
  entry the tool did not write and `credit-altered` for a file changed since. Without a network it says the host
  must fetch, and how; the User-Agent is generic.
- **Quoted facts.** A verified fact carries `quote` (the exact sentence or table row of its source) and, when the
  page writes the figure otherwise, `as_written`; `check` warns `fact-unquoted`, `quote-missing` (not in the saved
  snapshot of the source's page) and `number-not-in-quote` (the value, as written or converted between in, ft, mm,
  cm and m within 0.5%, is not in the quote). No reason in defects.md answers them. `dossier import` keeps quotes
  and lists the read figures no saved page backs (`import-report.json`, `quotes`).
- **The pixel tracer.** `construct trace-photo <photo> --out trace.json` reads an outline from a photo on a clean
  background (a cut-out's alpha, a threshold on plain white, or a flood from the border through a grey gradient),
  fills holes, keeps the largest piece, follows its boundary and resamples it denser at the turns; `--mask` writes
  the mask to check by eye. Standard library only: PNG decoded here, JPEG, GIF and WebP through the review's
  browser. The trace records its photo (`photo`: file and sha256) and how it was read (`tracer`); it is the first
  choice in `references/tracing.md` for a clean background, a model's trace the fallback for a busy one.
- **Shapes held to their traces.** A part's `basis` may name the trace its outline was read into (`{"kind":
  "trace", "file": "traces/body.json"}`; `construct trace` writes it into the part stub). `check` warns
  `traced-no-trace` for a traced outline (a shape drawn from points; not a box or cylinder sized from a drawing)
  whose basis names no trace file in the project, `trace-unbacked` for a trace
  whose photo matches no saved picture, and with `--verify-traces` `trace-edited` for a `trace-photo` trace that its
  tool, re-run with the recorded parameters, no longer gives. `trace-image` records the saved photo it traced. No
  reason in defects.md answers them.
- **What a design rests on.** A part of an original or fictional design may say in its `basis` what each choice
  rests on: `{"kind": "measured", "fact", "scale"}` (a fact from a source, scaled), `{"kind": "principle",
  "source", "note", "quote"}` (a sourced rule, quoted from its saved page) or `{"kind": "decision", "note"}`. `check`
  warns `principle-unquoted`; a measured entry naming a requirement meets it (`requirement-unmet`). The legend (P)
  counts the parts designed from each kind and the evidence board lists them under the part. KESTREL passes as it was.

**A lens per view.** A view (a scene's or a world's) may carry `fov`, its vertical field of view in degrees (more than 0,
less than 180: where the projection exists). The page and everything drawn from a view use it (review stills, sheet
cells, boards, kit guides, Hermes stills and saved views, films), and a tour flies from one lens to the next. A view
without it keeps the 34-degree lens, pixel for pixel. A camera given as eye, target and lens is a view of its own
(`eye` with a point `target`, compiled to the saved-camera form): `construct world view --eye --target --fov`, Hermes
`construct_world` op `view`, or a scene's `presentation.views` (MCP's `construct_compile` and `construct_review` too).

**The Hermes plugin.** A card opens its project's newest build with a *Round k of N* menu; `construct_command` runs
dossier, period, calibrate, footprints and explain; `construct_world` op `record` keeps how a world is made and its
sources; `construct_edit` sets `analogy`. When the gateway still runs an older plugin than the files on disk, every
answer says to restart it (`plugin_stale`). The skill no longer lets the agent write its own skills for Construct
work: what it learns goes in the report.
Ready for Hermes Desktop's redesigned shell: a full-screen card, world editor or Evidence Board starts below the
redesign's 79-pixel window-drag band (34 in the classic shell), so its header takes clicks instead of moving the window;
the Start buttons wait for the new chat Hermes now opens asynchronously; a renamed or deleted profile answers "no such
profile" instead of an error.

**Usage, from the Parthenon in Antigravity.** Once a host is agreed, the others are named in one line instead of
the whole question again, and a run with no yes prints the question and exits 0. `--session host:id=model:role` and
`--sessions-file` record many sessions in one call. A host's model id with an effort suffix
(`claude-opus-5-5-high`) is priced, with `--estimate`, as its base model, and says so.

**Usage on every surface, opt-in.** `construct metrics <project> [--html]` shows a project's time and rounds and, for
the hosts the user agreed to, its tokens (in, cached, out) and tool calls by host, model and role, on Hermes, Claude
Code, Codex and Antigravity, with tokens per round and per accepted round, the builder and critic split, the largest
consumers and any plan-quota share the user noted (`--note`). Reading is opt-in, host by host: nothing is read before
the user says yes (`--usage on|off [--host X]`, stored in Construct's config); only usage numbers are read from this
machine's own records, no conversation text is kept and nothing leaves the machine. A session counts when its
working folder is the project's or when the project records it (`--session host:id`, `rounds record
--critic-session`, for Antigravity critics and subagents). No dollars by default; `--estimate` adds an estimate at
dated API list prices, never a bill. `rounds report`, `explain` and the MCP server's `construct_rounds report`
print the one-line summary with the page; Hermes's Metrics panel uses the same reader.

**The MCP server.** `construct_compile` answers with a summary (a 4.5 MB construct in under 400 KB; `inline: true`
for the whole geometry). It stays read-only unless the user gives it a folder (`--workdir DIR`, or the Claude
Desktop bundle's Output folder): then exports are written there, and `construct_review` (the review renders) and
`construct_rounds` (the masterpiece loop, the critic a fresh reviewer, never the agent) work inside it.

**A second critic for the quality stop, when asked for.** The quality stop is 1.3's: a round that wins and scores
every criterion at 3 stops the run, whatever the critic's model, family or strength, even while a major defect is
open (the solid-view gate and the outline lock still hold it back; the masterpiece floor holds back only the stop
after two rounds without a win). `rounds record` keeps each critic's model
(the answer's `model`, or `--critic-model`), and the stop and the round's summary name it, "every criterion at 3
(critic: claude-opus-5-5)", or say it was not recorded. Critics do differ in leniency by model family (on the same
Parthenon bundles Gemini 4 Hydrogen gave a round eight 3s where Claude Opus gave all 2s), so a run can ask for a
second opinion: started with `rounds start --confirm-family` (MCP `construct_rounds` start: `confirm_family`), an
all-3 verdict waits for a critic of another model family, another than the all-3 critic's and than the builder's
when `--builder-model` names it; the run stops when that critic agrees, and the stop says it was confirmed, and if
it scores below 3 its defects open and the run goes on. Without it nothing waits, so a run judged by one model
family alone can still stop on quality. A run saved by an earlier 1.4 build while it awaited a second critic,
without having asked for one, has that wait released at its next recorded round: an all-3 there stops it, and
anything less lets it go on, the log saying the wait was released. The compact packet keeps part 1 blind: its text
and sheet come first, parts 2-3 and the ledger in a second file opened after part 1 is written. `calibrate` gains
measures that follow the geometry instead of its bounding box: `section` (a beam's height or a shaft's diameter at a
station), `rise` (curvature), `tilt` (inclination) and `deviation` (entasis).

**From the Parthenon run on Gemini 4 Hydrogen.** The dossier's own grade (`dossier_certainty`, traced say) that the
import keeps is accepted by `check`. A rejected choice gives an example: a licence written as `rights` points to
`permitted` with `licence`; a traced part names the source kinds it needs (drawing or reference image); `analogy.of`
says the nearest id. Raw held-out material goes under `heldout/` only, on every surface, and `dossier import` and
`dossier check` warn about a `heldout*` folder or a file the pre-registration names inside the dossier.

**From the Corinth run on Gemini 4 Hydrogen.** A pairwise packet also carries `step-2/sheet-AB.png`, one view a row,
A always in the left column and B in the right, labelled on every panel; `rounds record` sends an answer back once
when its vote is named by none of its own criteria and differences while the other version is (then keeps it,
noted). `rounds packet --compact` gives a critic four files to read, for hosts that ask before every file read: part
1's text and sheet, written blind first, then a second text (parts 2-3 and the ledger) and the A/B sheet. A then-and-now run with nothing held out says so at `dossier import` and `rounds
start`, not first at `calibrate`. `rounds extend --rounds N` raises the cap of a run stopped on it, when asked;
time alone still never does. A source a part counts only through a basis fact is listed with it (`via_basis`).
`rounds change --dir run D3 "..."` works with `--dir` first. `explain` lists buried parts as hidden inside another
part, not as defects, so it and `check --fit` agree. The skills say a critic with no workspace (an agentapi
conversation) returns its JSON in its reply.

**From the Acropolis fast test world.** A world's period now drives each placed construct's own: THEN and NOW on the
world show the Parthenon whole and as the ruin, in the page, the audit, the evidence measure and every export. A
placement's `period_map` chooses which of its periods shows in each world period; left out, the same id, then the same
kind, then the nearest date. The overlap check runs per period (a THEN copy and a NOW copy at one spot do not overlap,
and an overlap in one period says which) and with oriented boxes, so a turned building no longer collides with a
neighbour its axis-aligned box only reaches. A member's finish rule that cannot be read (`"finish": "stone"`) is left
out and named, with the finishes allowed, and the rest of the world's map applies. `construct footprints --ground
<terrain>` stands each building on a terrain member, its height sampled from the surface under the footprint, its
outline drawn at that ground, and the audit no longer calls it unsupported. `construct world new|place|move|remove|
list|view|record|refresh|undo <folder>` assembles a world from the command line, on any host with a shell, each change
checked before it is written; the skills and the MCP server's instructions say so. `print`, `kit` and `freecad` of a
world say what to use instead; `video` of a world takes `--period`. A view that belongs to a period (the world's
"TODAY (2026)") switches to that period when chosen on the page or by a host, as it already did when a page or a
capture opened on it; a period named in a capture's address holds.

**The evidence board.** `construct board <project>` writes one self-contained page that shows what a construct, a
world or a historical dossier stands on, as a drawing sheet: the construct's own glTF export with each part's line
type for how it is known (continuous measured or traced, dashed by analogy, phantom for a reconstruction), the
sources as numbered balloons (click one and every part resting on it lights), facts drawn as dimensions where the
model has the span (the calibration map's parts and axis where it names them; "documented, model" where they
differ), a title block with the period, the evidence measure, the hypothesis and the revision table, and notes
beside it. A historical construct or world adds then and now and a date bar; a dossier its figures by
publication, the photographs placed where they were taken (stand there and lay the picture over the drawing),
plans and open data with what each licence allows, the open questions, and the held-out check, sealed until
`calibrate` reports it (the board never opens `heldout/` or the ground truth). A world gets a tag per construct and
each construct's own board on a click. It reads only Construct's own outputs; the research step now writes the plain
words it shows (a fact's `label` and `about`, a source's `cite`, questions as `- [about] Question? Where it
stands.`), and the scene accepts them. Nothing is fetched: a picture is on the page only when it is already on disk
(saved at research with `construct fetch`), large ones shrunk in the headless browser; `--remove-images` deletes them and
keeps every link and credit. The figures are grouped by part, lettered on the drawing as in a drawing's key
(Platform, Columns, Walls and rooms, Entablature, Roof, with how many are disputed or not settled), every leader ends
on its part, labels read as plain words, and the date bar carries the dated events (built, removals, restorations,
surveys, publications, photographs). In Hermes it is `construct_inspect` with `board=true`, shown in the chat like a build
(Hermes keeps its 13 tools; a board never becomes the project's page). three.js r180 is the Hermes plugin's own
bundle, now also in the runtime for this page (NOTICE). [docs/BOARD.md](docs/BOARD.md)

**The evidence board, after the owner's review.** The timeline is a row of discrete stops, never a slider: each
period, each dated event (showing the state the scene has for it, and saying so) and each year with photographs; click
one or move with the arrow keys. A photograph gets a camera only from Construct's own record (the view the builder
compared it with in the rounds) or a scene view its viewpoint words name, fitted as the construct page fits a view,
its field of view from the photograph's lens where the JPEG records one; a photograph's stop or marker stands there,
with the picture one click from being laid over the drawing at the same scale, labelled an approximate viewpoint.
Markers stand on the ground just outside the construct, show with the Photos tab or a toggle, and a photograph with
no camera has none. The board's colours are the construct page's own, read from it when the board is made. Every
shipped construct and world, and older 1.2/1.3 projects, make a board: with no dossier the sources and facts are the
scene's, with no periods there is no timeline, with no photographs no marker, and a panel with nothing in it (no
review rounds, no photographs) is left out rather than shown empty; a test builds one for every shipped example.

**From Prague: a critic's own notes at any level.** rounds.md said a critic's extra notes are kept, but only the top
of the critique was: a key of its own inside `pairwise` (`evidence_scope`, `evidence_notes`, `inspection`), a
difference, a defect or a ledger item was refused as unknown and stalled the loop. Such a key is now kept verbatim
in the recorded answer at every level and never read; a mistyped field, a key named like a second judgement and an
over-long note are still refused, as is every malformed validated field.

**From Prague: a large scene's check in seconds.** A façade of 8,192 copies whose elements stood on nothing took
the audit almost six minutes: asking whether one part comes near another walked every line and triangle in each grid
cell, every part's, and kept the asked one's. The cells are now indexed by part too (and a box test comes first), and
each part's box is worked out once: the same scene checks in about 13 s, with the same findings word for word (every
shipped example compared).

**Budgets: copies almost free, more triangles.** Measured on a Retina Mac (finding 44): copies cost a page almost
nothing by themselves (8,192 at a fixed line budget: 2 MB more, 0.02 s more to the first frame, 60 fps), while lines
and triangles cost about 115 and 130 bytes each and a little frame time. A construct may now hold **8,192 copies**
(was 1,024) and **64,000 triangles** (was 48,000; the solid compile's 267,000 keeps its ratio); parts (1,024), lines
(48,000) and the scene file (1 MiB) are as they were. The skill says what to do at the part limit: a row of like
elements is one part with `repeat`, a symmetric front a `mirror`, elements never seen apart one part.

**A world of full-detail buildings: an overview, when asked for.** `presentation.world_detail: overview` (or
`construct build --world-detail overview`) draws each construct without its `detail` parts (identity-toned parts
stay), counted so by the world's budget and audit, each construct still compiled and checked whole and given its own
page beside the world's (`members/`). A double-click opens a construct whole over the world (in Hermes, in the card,
with Back to the world). Ten 4,096-copy houses: a 27 MB page instead of 104 MB, 60 fps instead of 48. `auto` (the
default) and `full` draw every construct whole (an earlier 1.4 build made `auto` an overview over a budget; see
below), and exports stay whole.

**A world over the budget, whole when asked for.** A world past 2,000,000 solid triangles is still refused by
default, now with both ways out in the message: `--world-detail overview`, or `construct build --whole` /
`construct export --whole` for one page or one file anyway (it may be slow to open on a smaller machine).
[docs/WORLDS.md](docs/WORLDS.md)

**From Canticle: a large world's solid view without shimmer.** Seen from outside everything it draws (the world,
its grid and projector), the page starts its depth range at half the distance to that box instead of at 1 % of the
camera's distance, so surfaces a few millimetres apart no longer fight across a world of a hundred metres and more.
Inside it (a street, a room, a close-up) the range is as before. The small steps toward the eye that keep a detail
part (a window flush with its wall), an artwork or an edge in front of its surface are scaled with the near plane, so
each stays the same distance in front as before rather than shrinking with the finer depth steps.

**From Prague: what the solid view draws see-through.** The solid view took any part whose id said window, glass or
canopy for glass, even when its finish map said copper or stone: the Old Town Hall's façade rectangles, mullions,
lintels and the Orloj's canopy were drawn clear. A rule of the finish map that names a part now wins over its name
(a catch-all `*` names nothing), a `facade` is never glass by its name, and a building's stone and joinery
(mullion, transom, lintel, reveal, jamb, stone, tracery, moulding, arch, soffit, recess, shadow, shutter) is never
glass: the last word that says either decides (a transom's glazing is glass, a glazing's transoms are not). The
shipped Villa Savoye, garden shed, Duomo, Sainte-Chapelle and Serum now draw their frames solid.

**From Prague: a tube keeps the corners it is given.** A smoothed tube was swept through every point as one curve,
so a ridge or a downpipe with a corner bowed off its points (0.75 m on a 3-point ridge, 1.86 m on another). A tube
now takes `corners`, the indices of the path points where it turns sharply, and is smoothed only between them, so it
bends there; without `corners` it is smoothed as in 1.3. No turn angle decides it: a curve sampled coarsely turns as
sharply at its points as a corner does (Saturn's plume jets 54°, a power loom 70°, both meant smooth), so a corner
rule by angle (45°, in earlier 1.4 builds) kinked them. The Sagrada Família's pointed archivolts mark their corners
and are pointed again (two sculpture clusters that rested on the old rounding moved onto their arches).
A scene built on those earlier 1.4 builds (16 Nov to 1 Dec 2026) gets its corners back with `construct
migrate-corners scene.json --force`: the turns over 45 degrees written in as `corners`, so 1.4 draws it point for
point as it was built (Dresden's Neumarkt 1, Friedensbrunnen, Friedrich-August-Denkmal and Lutherdenkmal: identical
lines and triangles; Neumarkt 1 back under the page budget, 47,870 lines). A 1.3 scene needs nothing: the 21 shipped
examples whose tubes the earlier builds drew differently are drawn by 1.4 exactly as 1.3.2 drew them.

**From Prague: what the solid view shows, named.** Four new audit warnings, each naming the part, what was
measured and the fix: `see-through-by-name` (a building's mass or structure part the solid view draws clear because its id says
window or glass), `curve-bulge` (a tube bowed more than three radii and 15% of its span off its own points),
`open-roof` (a building's pitched sheet whose underside the open air sees sideways over more than 5 m²: an open
gable, by casting rays along it) and `source-skin` (a surveyed or GIS outline standing 0.3 to 3 m outside the
modelled wall or roof over more than 10 m²). A building's build checks its solids (`fit`) every time, and `review`
adds `sheet-solid.png`: the solid from the front, side, back and top, which the critic sees too.

**From Prague: openings off their axis.** The Old Town Hall's three gable lancets sat 0.80 m off centre, one over
the gable's edge: their `at` was the gable's middle, but a repeat steps from its first copy. A building's audit now
warns `repeat-anchor` (a repeated opening group sitting (count - 1) / 2 x step off the middle of what holds it, with
the corrected `at` to paste), `off-centre-opening` (openings off both the middle and the apex of a gable, dormer or
arch, or over its edge) and `lopsided-gable` (an extruded gable whose apex is more than 5% of its width off its base
centre while the openings in it keep to the middle, as the Storch house's traced outline). The vocabulary says, next
to `repeat`, that `at` is the first copy, with an example.

**Safeguards (finding 51).** What the Prague buildings taught, made hard to repeat:

- **A repeat's anchor.** `"repeat": {"count": 3, "anchor": "centre", "step": {...}}` makes `at` the middle of the run;
  the default, `"first"`, keeps every scene as it was.
- **Reference parts.** `"reference": true` marks survey or GIS geometry kept as evidence: it stays in the scene for
  every check, is drawn as a faint line, and is left out of the solid view and exports once the modelled parts cover
  60% of its surface within 3 m (`presentation.references`: auto, show, hide). A surveyed second skin's warning
  suggests it.
- **Warnings a program can act on.** Each solid-view and opening warning carries `measured` (what was measured) and
  `fix` (the change that answers it: the corrected `at`, `"reference": true`, `"smooth": false`...), in the audit
  and in `check --json`.
- **The gate.** A round that scores every criterion at 3 is not a quality stop while a solid-view or opening
  warning is open on the judged version without a reason in `defects.md` beside the run (`- <part id>: <reason>`,
  as the fit check's defects); `rounds record`, `status` and `report` say which. A building is placed (or
  refreshed) in a world only on the same terms. A refusal names each open warning, its part and its fix; a reason
  clears one warning (`- <part id> (<code>): <reason>`, or the part alone when it has only one); the owner can
  override a placement in words (`--accept-open-warnings "<why>"`, kept in the world's authoring), which an agent
  never does on its own.
- **The same gate in Hermes.** The Hermes world tool (`new`, `place` and its batch `placements`, `refresh`) and the
  Desktop's place by hand refuse a building on the same terms as the command line, with the same text, before
  anything is copied in; they have no override (only the owner's, on the command line). The rounds' quality stop
  was already gated on every path (the Hermes command tool and the MCP server run the same `rounds record`).
- **The critic sees it.** Every round's packet (and the compact packet's sheet) carries the solid view from the
  front, side, back and top, and a close-up of each part the audit flags (up to four), the part coloured magenta, with
  what was measured; the rubric's `density` now names rendering glitches in the solid view.
- **Regressions kept out.** One small fixture per Prague failure (`testdata/solid-view/`: a wall drawn see-through
  by its name, an open gable, a bowed tube, a survey's double skin, a repeat set from its middle, a lopsided gable),
  each flagged by its check and drawn right by its engine fix, with a corrected twin that must be clean; and a
  release sweep (`scripts/release_sweep.py`, in CI) that fails on any new error or solid-view warning in a shipped
  example.
- **The skill.** craft.md gains an Architecture section (survey geometry is reference; close every gable; a
  symmetric facade from its axis; a repeat's anchor; name a part for what it is; tubes and their corners), and
  each round starts with a solid-view self-check before the builder hands it to the critic.

**Hermes Desktop: then and now, the evidence board, how it was made.** No new tab and no new tool.

- **The gallery.** A construct with periods carries a Then & Now mark and the evidence grade its audit computed
  (never the scene's claim); the Constructs page gains a Historical filter beside its groups.
- **The project view.** A historical construct opens at any of its periods (Then, Now, any dated one), and has
  Evidence board, Check (what `calibrate` reported, "2 of 3 within band", or no independent check, with why) and
  Report (`construct explain`, written on request, kept, and marked when the construct changed since). A
  researched construct (sources and facts, or a dossier) gets the Evidence board too; a draft does not.
- **The evidence board inside Hermes,** in the large frame construct pages use: made on request
  (`/construct board`, a job), kept as a board build, marked when the construct or its dossier changed since, its
  sources' links opening in the browser, with Open in browser and full screen. A board shown in a chat now opens
  as a board.
- **How it was made,** behind an info control on every card and tile and in the project view: Construct's own
  record always (mode, rounds, the best round and its scores, why it stopped, active and critic time, first and
  last activity, the engine version, the models by role); with the user's yes for a host, per model and role its
  tokens (new, cached, output, reasoning and cache writes where the host records them), model calls, tool calls by
  tool, subagent sessions and cache hits, and the cost: Hermes's own figure labelled by its status (estimated,
  actual, included, unknown), other hosts only at the plugin's list prices. A build spanning hosts shows each
  host's share; what a host does not record says "not recorded". With usage off, the panel says what it would
  read and asks before turning it on for that host (`/construct usage on|off <host>`, the same consent
  `construct metrics --usage` stores).
- **Found in use, fixed.** A page's buttons run in the page's own quiet session, never in whichever chat was last
  in front (one revived a chat the user had stopped). Worlds' Open opens your copy of a shipped world when you
  have one (Another copy makes a new one), takes one click however many arrive, shows a building banner that stays
  until the world opens in its project view, and every build started from the page is published even when no page
  followed it (`/construct settle`). How it was made explains an empty record (what is missing and why) instead
  of a near-blank panel. The evidence board is a button on every researched construct's tile, a link from How it
  was made, and where the Historical filter opens each construct. Every nested view has a trail back (Constructs,
  the project, what is open in it), and the page's tabs stay in view.
- **How it was made, usage.** Turning usage reading on shows what it is doing at once (turning on, then reading the
  records) and takes one click however many arrive; the question is brought into view. Token counts say they are
  tokens: the panel groups them under Tokens (new input, cached input, output, reasoning, cache writes) apart from
  Calls, and the metrics table's columns read "New input tokens", "Cached input tokens", "Output tokens".
- **Records.** metrics.json records the Construct version that wrote it (and the first); build cards in Hermes
  record theirs. The usage readers keep model calls (Hermes's `api_call_count`, Claude Code's responses), tool
  names (Hermes's `tool_name`, Claude Code, Codex, Antigravity) and Hermes's parent sessions.

**The construct page's panels keep apart.** With provenance on, the legend was drawn over the then-and-now panel
(periods, Ghosts, Fit period, Order, the hypotheses and the grade) in a card in Hermes, and a construct made in
rounds pushed the panel off a small frame. Whatever the frame and wherever a host's card puts the legend, the page
now places it below the panel when they share a side, gives it the height that is left (it scrolls), keeps the
caption to its left, and starts the panel under the round list only while that list shows (shortened to fit).

**Instancing in a world's page.** A construct placed at least eight times (stalls, lamps, trees) is written once and
drawn by the GPU in one draw for all its copies: lines, fills and points from a texture and a table of copies (each
vertex finds its copy by the draw's own count), solid surfaces from one indexed buffer by one multi-draw. Each copy
is placed by its rotation, scale and offset, first style and assembly span exactly as the world placed it, and keeps
each line's own index; every placement keeps its parts, styles, audit and provenance, and the audit's and exports'
geometry is unchanged. Fewer copies are not instanced (their draws cost more than they save);
`presentation.instancing: false` writes every copy out. Measured (headless Chrome, a Mac's GPU, frame medians of six
runs against the code before; the same drawing to a few pixels): Stortorget 61.2 to 24.0 MB, load 1.38 to 0.84 s,
frame 18.2 to 17.9 ms light and 17.5 to 17.2 solid, JS heap 86 to 42 MB; Prague's 34 stalls 77.2 to 67.1 MB, 0.81 to
0.73 s, frames unchanged (6.86 to 6.87, 5.56 to 5.58 ms), heap 225 to 97 MB; Rain Harbour (two to six copies each)
unchanged.

**The world run's scheduler (finding 45).** Prague's run averaged about 3 jobs over 38 hours: builders idle while
their critics judged, a memory guard that stepped down and never back up, a full re-verification after every batch.
`construct world schedule <world> --runs 'members/*'` (and `construct_command` in Hermes) reads each member's run and
a reading of the machine and says what to start now: how many jobs at once, down under memory, swap or disk pressure
and back up when calm; builders for the ready members, a builder taking another member while its round is judged
(one round in flight per member); light acceptance of a stopped member with the world's full verification at
checkpoints; `rounds extend` for a member still improving at its cap; a fresh builder after a round that did not win.
Every part is a switch in the world's `schedule.json`, off being the old behaviour; the quality rules are unchanged.
With a simulated builder and critic and no model (24 members, memory taken by another program for two hours): 1,305
simulated minutes against 4,225, 8.1 jobs at once against 1.9, 4 full verifications against 23, the guard back up
after the pressure.

**A part left behind when its articulation opens (Grok's find).** The garden shed's door-open hinge moved the leaf,
ledges, brace, strap and latch bar but not the board joint drawn on the leaf, so the joint's lines hung in the open
doorway (and in Blender renders). The joint now opens with the door in both shed examples (and so in the-shed world),
in the light view and in the glTF export Blender and Godot import. A new audit warning, `rides-unmoved`, names a part
whose every point lies on an articulation's moving surfaces, mostly on no fixed one (a rim or seam where a lid meets
its case is an interface, fixed on purpose), and not on a hinge's own axis. Across every shipped example and world
member it finds the two shed doors and nothing else.

**One member from a world's pack.** `construct resume <pack> --member <name>` restores only that member (its files
checked, the pack's handoff and attachments beside it, its run resumed paused), to take up one construct without
restoring the whole world: one Prague house in seven seconds, 51 MB of the pack's 8 GB.

**A lean round for a world's members (finding 52).** Prague's builders, in long resumed sessions with renders kept
in the context and whole files pasted, re-read 4,848 M cached tokens against 147 M new input. Every `rounds record`
(and `rounds start`) now writes the next round's `brief.md` in the run's folder: the round, the best round, the items
to fix (at most four, the ledger's order, each with its parts and fix), the files and the steps, never the history;
`rounds brief` writes and prints it again. `rounds parts --item D3 | --part ID | --match TEXT | --index` reads the
scene in slices, and `check --summary` gives the errors and the solid view's warnings whole and counts the rest. The
skill (references/rounds.md, the world section), docs/WORLDS.md and Hermes's command tool say how: a fresh builder
session a round from the brief, pictures looked at by short side calls that answer in text, files read in slices,
compaction at half the window. The quality rules are unchanged (four items, a fresh blind critic, the stop rules, the
same effort). Measured with no model by `scripts/round_tokens.py` on five Prague and three Dresden members: a round's
own reading went from 40 to 218 thousand tokens (the whole scene, the whole ledger, check, two renders) to 4 to 15
thousand, and the context each turn re-reads fell 9 to 13 times over a run (today's session counted as compacted at
272 thousand tokens).

**The evidence board turns without shimmer.** Turning the Parthenon, its roof shimmered at some angles and then
stopped. The board drew its surfaces translucent and sorted them with the lines by distance, an order that changes
as the drawing turns, so whether a tile's line showed through the tile over it flipped from one angle to the next
(drawn in the reverse order, some 130 000 of 1.6 million pixels changed). The surfaces are now opaque, in the colour
the translucent ones made over the sheet, and drawn first; each line is drawn in full where nothing is in front of
it and faintly where a surface is, by depth alone, in a fixed order per part; a surface sits a fixed fraction deeper
along the eye's ray, so a line on its own edge always wins; and the depth range follows the camera, as the
construct page's does. The drawing is now the same whatever the order (none changed), and turns as fast. The
construct page has no such order: its lines are added light in a fixed order over opaque surfaces.

**The evidence board, as the owner found it in Hermes.**

- The drawing has its own area: the title block and the date bar sit in a band below it, never on it; a narrow
  sheet starts with fewer details in the band (title, what is shown, how sure, the hypothesis), the rest one click
  away.
- Switching hypotheses shows what changes: the parts the new one brings are lit and drawn over the walls in front
  of them, the parts it takes away stay in the conflict colour, and a note says so in words, with the hypothesis's
  confidence, note and sources (or that the two differ in no drawn part).
- A photograph's marker in the drawing names its photograph and year, never stands inside the construct's outline,
  and a click stands where it was taken and shows the picture; the timeline's photograph stops say "Photograph"
  instead of a glyph.
- The tab row wraps instead of cutting a tab off; the timeline says how many stops lie off screen at each end
  ("2 earlier", "3 later") and brings them in with a click; a date figure reads 432 BC, never -432.

**No dot dividers.** The construct page (its caption, legend, keys line, arranging bar, historical panel and round
history), the evidence board, the Hermes Desktop plugin and the /construct command text no longer separate items
with "·": words, commas, brackets or space between them instead ("APPROXIMATE RECONSTRUCTION, 96 LINES", "OPEN PORCH
(MODERATE)", "ROUNDS: 3, BEST: ROUND 2"). A round's heading in rounds.md reads "## Round 02: kept, ...". The shipped examples' own content (their titles, labels,
notes and READMEs, "Sainte-Chapelle, Paris"), the model kit's pages and the public site's builder follow; only a
run's own log (examples/villa-savoye/run/) keeps its dots, as it was written.

**Found by a measured world (Dresden).**

- A building seated on its terrain by `construct footprints --ground` (its `ground.on`) stands on that terrain in
  the overlap check too, as in the floating check: no false overlap with the ground's terrain, paving, rails and lamps.
- The footprint geometry (`min_rect`, its hull) takes points as `[x, z]` lists, as JSON gives them, as well as tuples.
- A dossier import config may carry its own notes, a top-level `about` and `holdout.why`, as the starter configs do;
  every other key stays strict, and the why never reaches the build.
- **What stands in the air drawn as lines warns.** Dresden's masts, tram wires, lamp posts, Litfaßsäulen, bollards,
  benches, gate bars and terrace posts were drawn as `paths` (lines only) in roles `identity` and `detail`, so the
  solid view, exports and prints had no surface for them and they vanished, and `no-surface` (main and structural
  parts only) said nothing. Now any part drawn only as lines, whatever its role, that stands clear of every surface
  warns `no-surface`, with the fix (a tube, a lathe, a box). Lines lying on a surface (seams, rustication, trim,
  glazing bars, cobble courses) stay legal: on a surface is the contact check's own gap (1% of the construct's size),
  every sample of the part within it of a surface or the ground. Over a copy of Dresden's 25 members, 16 of its 948
  line-only parts warn (balcony railings and bars, the tram catenary, the lamps and Litfaßsäule, a rooftop script and
  a ridge cresting standing proud, one roof's seams set clear of their roof); no seam or course on a wall does.
  The vehicle template's wheel arches stood as a flat arc 5 to 7 cm off the lofted side; each point of the arc is
  now laid on the side itself (the smoothed loft the solid view draws, seen from the side at its height and length),
  so the arch is a line on the body, legal under `no-surface`, with no dimension of its own. Where an arch rises
  past the side's top edge (over a low wedge's bonnet) it is drawn up to the edge. A builder still models a real
  lip where a car has one.
- **A world's page draws what is on screen, and keeps every part.** A world over 400,000 lines or triangles was
  switched to an overview, which dropped every construct's `detail` parts (Prague's missing faces and details).
  Now `auto` draws every construct whole and the page has no line, triangle or point cap (`overview` stays, when
  asked; the solid and export cap is unchanged). The viewer treats each placement as a piece, with its runs of
  lines, fills, points and surfaces and its box, and skips a piece wholly outside the view: no pixel changes (Rain
  Harbour, 41 views, light and solid: none differs), `?lod=0` draws every piece. A finer skip, parts under one
  device pixel, is in the viewer and off until measurement shows it is worth it (`?lod=1` turns it on).
  Measured on a copy of Dresden (715,699 lines, 760,036 triangles, 202 MB), six alternating runs on a shared
  Mac: first picture 3.6 s (old viewer 3.9), JS heap 176.5 MB either way (the 562 MB seen before was garbage not
  yet collected, not a leak), a frame over its 38 views 21.3 ms light and 11.2 ms solid (26.2 and 9.8), within the
  runs' spread; the sub-pixel skip 22.1 and 9.7 ms: no frame time bought, so it stays off.
- **A world's page carries its numbers packed.** Its lines, fills and points were JSON numbers, the slowest part of the page
  for the browser to read; now they are little-endian Float32 in base64, one chunk per run of a placement's records
  (`packed` in the page's geometry; `render.packed_page`), and the viewer turns them back into the same arrays before
  it reads anything. The GPU always received Float32, so no pixel changes: Rain Harbour and Stortorget, 48 views each,
  light and solid, none differs. Measured on this Mac (headless Chrome, 1280 x 800 at 2x, five alternating runs): the
  page 27.8 to 24.5 MB (Rain Harbour) and 30.2 to 26.0 MB (Stortorget), first picture 0.52 to 0.49 s and 0.47 to 0.43 s,
  JS heap 35.3 to 10.9 MB and 41.7 to 21.9 MB. A single construct's page is unchanged. The single page decodes its
  chunks all before the first frame; a world in pieces (below) draws them as they come, nearest first.
- **A world in pieces, for a web host.** `construct build world.json --out build --pieces` also writes `build/site/`:
  `index.html` (the page's code), the JSON the page carries in `pieces/geometry.json.gz` and `solid.json.gz`, and
  one gzip piece a placement with its lines, fills, points and share of the solid view (`render.write_pieces`;
  split before 24 MiB, so every file stays under a static host's 25 MiB). Over http the page draws at once and fills
  in nearest the camera first, six pieces at a time; the solid view and a world's evidence outlines come with the
  last piece, and from then on it is the single page byte for byte: no pixel differs (Dresden, 49 views, and Rain
  Harbour, 48 views, light and solid). Dresden's copy (33 members, 930,958 lines, 1,005,868 triangles): the single
  page 204.8 MB, first picture 3.4 to 4.0 s; in pieces 0.2 MB of code, 2.3 MB of JSON and 33 pieces of 26.1 MB in
  all (the largest 1.3 MB), first picture 1.0 to 1.5 s, every piece in by 2.2 to 3.3 s (three alternating runs,
  headless Chrome on a shared Mac). `construct.html` stays one file, for offline use and small worlds.
- **No glitter in the solid view.** The solid view draws into a 4x multisampled framebuffer of its own, resolved
  onto the canvas (thin rails, mullions and roof ladders no longer shimmer as they cross the pixels), and a `detail`
  part sits 8 steps of the 24-bit depth buffer toward the eye, so a window or panel flush with its wall no longer
  z-fights; where it lands on the screen is unchanged. The light view is untouched: multisampling the whole page
  tripled Dresden's light-view frame time (orbit 26 to 77 ms), so it stays as it was. Proof (every view, 1280 x
  800): the light view is pixel-identical (Rain Harbour 48 views, Dresden 49); in the solid view 0.81% (Rain
  Harbour) and 3.00% (Dresden) of pixels move by more than 16 levels, 78% and 95% of them on edges, the rest the
  removed z-fighting. Dresden frame time, solid view (1280 x 800 at 2x, three alternating runs on a shared
  Mac, medians): orbit 10.3 to 13.1 ms, views 15.7 to 22.7 ms; the untouched light view varied as much (orbit 37.2 to
  46.8 ms) on the same runs. Closing a browser also ends any helper still running on its profile: a Chrome killed
  while its GPU hung left its GPU process adopted by launchd, holding memory (`render.kill_helpers`).
- **Shell closure: no slit the outside sees into** (owner, 4 Dec: the Frauenkirche's corner stair towers had
  full-height slots with the galleries behind them, and a round-12 critic scored it with them: the fixed views look at
  corners edge-on). `check` now looks at every construct from about two hundred and forty directions all round (every
  5 degrees at eye level and from 25 degrees up, every 10 from 10 and 20 degrees below, every 15 from 55 degrees up,
  straight down;
  each period) and lists each gap the outside sees into, `shell-leak`: how wide, how high, from which yaws, the parts
  on each side and what shows through. Interior is geometry, never a name: the filled surfaces (glass included, so a
  pane closes its window) go into a voxel lattice (the construct's longest side / 320), air that at most 12 directions
  see is inner air, inner air joined to air no direction sees is an inside, and a ray that reaches an inside has come
  through a gap; a niche, a porch or a notch is seen into all along and is no gap. A real opening is declared:
  `"opening": "door"` (window, arcade, vent, hatch) on the part that frames it, a part on a joint, a facade's own
  openings; those are listed apart. Standard library only (a slab of cells is one Python integer), cached by what the
  surfaces are made of. Measured (first check, compile included, every period, on a shared Mac under load): median 2.5 s a construct, at most 24.8 s, over 146 scenes; the Frauenkirche, two periods of 24,000 triangles each, 8 to 20 s; a check of an unchanged construct is at once. `check --no-shell` leaves it out.
- **The gate.** `check --summary` lists every `shell-leak` to answer, and a reason in `defects.md` never answers one.
  `rounds record` never keeps a version the outside sees into, nor one the audit fails: the critic's pick is
  recorded, the best round stays, and the gaps and errors lead the ledger as critical items (fixed once a kept version
  is clean); a first version with them stands, said plainly not to be clean, and no round is a quality stop while
  one is open.
- **The gap gate's loopholes closed** (owner, 6 Dec: two tests, a Kyoto machiya with planted faults and Hydrogen's
  Horyu-ji pagoda, found them). (1) A declared opening excused every gap whose mouth touched its box: on the
  machiya's front house a corner slit, an open upper storey and a roof standing clear of its walls merged with the
  declared ground-floor lattice and read "closed". Now each ray is followed through the lattice, and only the sight
  lines that pass through a declared part's box (or the box round declared parts that touch: two jambs under a head)
  are declared; a gap with a declared part at its own mouth is declared too (a door beside its jamb); every other
  mouth is a leak of its own, and leaks between the same parts a metre apart are one. The machiya's three now read as
  leaks (the upper storey, the roof clear of the rear wall, the corner slit); the lattice's frame, the rear passage
  and the kura's door stay declared. Two of its "correct" openings are not framed by what declares them, and now say
  so: the lattice's frame is a facade, which stands on its base, so it is drawn 0.7 m above the lower part of the
  lattice it was meant to frame (with the frame moved over the lattice, the corner slit reads alone, 0.12 m wide
  and 4.9 m long); and the courtyard's arcade is a solid box, so the passage's undeclared end onto the open courtyard
  reads as a leak. (2) `rounds record` refuses a packet that
  `rounds packet` did not make and seal: the machiya's hand-made packet, md files only and no seal in the run, would
  have been recorded (the seal was checked only when there was one). (3) `rounds record --dry-run` runs every check record runs: the seal, the
  answer, the gaps in the shell, the audit's errors and the outline lock, and says whether record would keep the
  version. (4) The audit's errors gate a round like gaps do: a version with one (the machiya's roof floating
  over its walls) is never kept after round 1. Round 1 still stands as the baseline, but the round's report, its log
  heading ("NOT CLEAN") and the dry run say plainly that it is not clean, and each error and gap is an open critical
  ledger item (`audit`, `shell`) until a kept version closes it. (5) Shell closure said "to 0.1 m" yet missed the
  pagoda's 0.23 m slot between two sloped roofs: no direction threaded it. A ring of viewers 10 degrees below the
  eaves (every 10 degrees of yaw, 36 directions more) finds it; the check now finds gaps from two and a half cells
  (a slit seen square-on from 2, the pagoda's slot from 2.3) and says so ("finds gaps from 0.25 m, cell 0.1 m"). A
  gap's size was the spread of the rays that reached the inside, so wide openings read small (the pagoda's 0.37 m
  slit all round as "1 m", a 0.5 m soffit cut as "0.1 m"): it is now measured on the triangles at its mouth, the
  narrowest place across the ray on the way in, width and length ("0.2 m wide and 5 m long"). Method version 3:
  every cached result is read again. Time on Dresden's members (six, uncached, one after the other on the
  same Mac): 43.7 s before, 44.3 s after (each 0.92 to 1.12 times); Dresden's world check, first time, 549 s before,
  766 s after on a loaded Mac. Tests: test_shell (Declared: gaps beside a declared window are leaks and the window is declared; Resolution:
  a slit of the smallest size found wherever it falls on the lattice and measured, a wide slot at its real size, the
  pagoda's slot; Gate: a hand-made packet refused, the dry run's gates, a dirty baseline kept but said plainly, then
  no round kept until it is clean), each failing on the engine before. The stricter check on the shipped examples and
  the database (nothing edited; the list and close-ups went to the owner): examples 22 gaps to 72 (35 at places the
  old check listed none, every one of them excused before by a declared opening's box: Neuschwanstein, the Nissan's
  wheel arches, the Sagrada Familia's nave gables, the state bench, the tea house, the Tompion clock, the Volkswagen
  Samba, Rain Harbour's Auric), the database 56 to 171 (47 new places), the worlds 58 to 164 (14 new places); the rest
  is old leaks split into their separate mouths (the tube worms' openings, the Sounion porch's intercolumniations).
- **The check's own false alarms answered** (owner, 7 Dec, after the triage of the stricter check's new places:
  TRIAGE.md's CHECK class). (1) A `terrain` or `globe` shape was always the site, so the Volkswagen Samba's 32 body
  panels (its roof, rear apron and quarters) vanished and the bus read as open: now such a part is the site only when
  it lies under everything and spans it (or is alone), and a body panel is a surface like any other. (2) A court open
  to the sky (Sagrada's trench between the nave and its gable screens, Villa Savoye's ramp well and terrace) read as an
  inside: air the outside looks down into that is open to the sky over at least 2 m (and 8 cells) is now listed apart,
  `shell-court` ("a court, or a roof missing"), never passed in silence: it holds a round like a gap until it is roofed
  or declared with the new kind `"opening": "court"` (sight lines from above pass, a slit in its walls does not).
  (3) A world's seam pair was checked on the union's coarser lattice, so a slit between two of the Braun's own speaker
  ribs showed only in the table and Braun pair: a gap between one member's own parts is now that member's when it has
  an inside of its own and its own check looks at least 2.5 times closer than the pair's (listed under it if that
  check finds it there, else not at all: Stortorget's stall gaps now read under the stall, not the Christmas tree;
  Dresden's terrace houses keep their seam gaps), and a pair with a much smaller member is checked at twice the
  cells. (4) An open `tube` declares its own open ends for what comes in through them into the tube itself, when
  they are wide enough to look through (4 cells) and a ray crosses them at 20 degrees or more (the tube worms' tubes;
  a handrail's end frames nothing). Lathes, open cylinders and cones were tried and left out: their ends excused real
  holes (the Porsche's and the Aston Martin's wheel wells through the rims, the orrery's gear deck, the Revox's tape
  pack), so the black hole's jet sheaths and the worms' chimney still need `"opening": "vent"`; eye height is measured from the ground (y 0 when foundations go below
  it: the end station's door leaves were seen from under its floor). Method version 4. Tests: test_shell Checks (a
  terrain roof closes a hall, a terrain site stays the ground; a roofless well with a gallery is a court, a declared
  court passes and its wall slit does not; an open tube declares its mouth and the same lathe does not; eye height
  over y 0)
  and Worlds (a hall's own slit under a table reads under the hall). Re-measured on every example, the database and
  the worlds: see work/shell-check/GATE-FIX-NEW-LEAKS.md.
- **Worlds.** `check` on a world runs every member's shell closure in place, and checks members that form one building
  as one shell across their seams: placements whose boxes touch (not the site, nor what others stand on) or that share
  the new placement key `building`; a gap at a seam is reported once, by the pair.
- **The critic sees all round.** Every packet carries `around.png`, the solid view from 8 yaws at eye level and 8
  raised in one picture, and, when shell closure finds gaps, `shell.png`: each gap close up from where it shows, the
  parts on each side magenta, and each gap an earlier round found, as it is now, to judge the repair. The compact
  packet copies them beside `sheet-1.png` (`sheet-around.png`, `sheet-shell.png`): two files more at most; they are
  never paired.
- **Measured on everything.** Every shipped example (85 scenes, world members included), the database's 61 entries and the 7 worlds, Dresden among them, were checked; nothing was edited (the list goes to the owner). Examples: 21 with gaps, 45 gaps, 17 through declared openings; database: 19 with gaps, 40 gaps, 18 declared; worlds: 121 gaps in members in place and at seams (Dresden: 42, 30 of them the Frauenkirche's roof and dome dormers in both periods, 8 the Johanneum's, 3 at seams of touching houses; its first world check, 33 members and 63 touching pairs, took 886 s, then at once). On the Frauenkirche as it was before the owner's fix, shell closure finds what the prototype found (the open choir shoulders, 0.4 to 23 m up; the choir pier slots, 4.4 to 18.5 m; the west pier slot, 0.25 m wide, 0.6 to 21.8 m) and, as fixed, nothing below the roofs. Tests: test_shell (a slit found where it is, with the parts on each side; a declared door passes, an undeclared doorway does not; glass closes a window; a niche is no gap; check, --summary and defects.md; a round with a gap not kept, the repair kept and the item fixed; no quality stop on a first version with a gap; two halves of a hall closed across their seam, and a slit at the seam found; the packet's text and close-up camera).
- **`no-surface` holds the gate like the other solid-view warnings** (owner's decision). A round is not a quality
  stop, and a building is not placed or refreshed in a world, while a `no-surface` warning is open without a reason
  in `defects.md` (`- <part id> (no-surface): <reason>`); the warning carries `measured` (its shape, the point clear
  of every surface and the gap, or a main part's role) and `fix`, and the critic sees the part close up. The release
  sweep's baseline records the 304 `no-surface` warnings the shipped examples hold today (32 of 85 examples: data
  trails and orbits in the NetLogo and sky examples, rigging, wires, railings and rods elsewhere), so a new one
  fails it; three of Stortorget's members (the Christmas spruce, the russet and the yellow mansard houses) hold
  some, so a refresh of them waits for a fix or a reason. A regression fixture (`testdata/solid-view/line-only-lamp`)
  keeps a lamp post drawn as a line flagged and its tube twin clean.
- **`no-surface` says mark or object** (owner's decision). The warning found two different things: marks meant to
  lie on a surface that stand off it (a cheek's grain 6 mm off its extrude, rock cracks over a metre off their
  strata, body lines, pleats, lancets) and real thin objects that vanish (mullions, wires, cresting, rails). Its
  advice is now split, in both forms of the warning, `fix` (`mark`, `object`), `diagnose` and the craft and review
  references: a mark is moved onto its surface, or the surface to it where the line is the truer drawing; an
  object gets a solid (a tube, a lathe, a box) at its real size. The clear-of-surface form also names the nearest
  surface and how far off it the part stands (`measured.nearest_surface`, `nearest_m`), a measure with no threshold
  of its own.
- **Lines drawn from recorded data are marked so** (owner's decision). `construct netlogo` marks each line part it
  draws from a recording (tracks, links, fronts, walls, landmark frames, the time axis) `"data_line": true`, under
  the data lock, and `no-surface` does not ask them for a solid: they are the data's drawing, not objects. The mark
  holds only on a part from the recording's own `dataset` source with the lock intact; on an art layer's part, a
  hand-built lamp post or after the lock breaks it excuses nothing, and the warning says so. A scene without the
  key is read as before, but a NetLogo construct made on 1.3 (locked, no marks) now gets `no-surface` warnings on
  its recorded lines (4 to 7 on each of the six shipped examples, re-marked since): `construct netlogo-remark
  scene.json --force` (Hermes: `construct_command netlogo-remark`) marks the recording's lines and recomputes the
  lock over them, refusing a broken lock, and the warning names it (`docs/NETLOGO.md`, vocabulary).

**From the Parthenon finish round.** A compact round packet (`rounds packet --compact`) with many A/B pairs (21 on
the Parthenon's round 13) skipped part 2's sheet and told the critics it was the first version, so the round had no
blind pairwise vote. A pair sheet now loads its pictures by file address (one page holding 42 full-size renders
never became ready), more than eleven pairs go on a second sheet (part 2 stays three files at most), and part 2 is
there whenever a best round is: on the sheets, or pointing at `step-2/` if no sheet could be drawn. The craft guide
gains "Figures and ruins": figure sculpture lofted from traced profiles, not stacked primitives; ruin interiors
with rubble, fallen drums and exposed foundations, not empty grids; views that never crop the building.

**One bundled library, and where it may be used.** NOTICE now says that three.js r180 (with GLTFLoader and
OrbitControls, MIT) is bundled, and has been in the Hermes plugin since 1.2.0: the earlier line that no third-party
software was bundled was wrong. The rule, in NOTICE and CONTRIBUTING: the construct page (the hologram viewer) stays
plain WebGL2 with no dependencies; three.js is the single permitted library, only for secondary viewers that read the
exported glTF (the Hermes viewer, the evidence board, film and website integrations, future XR), one bundled file,
never fetched; any other library needs a named requirement and the owner's OK. The repository holds it once
(`construct_hologram/viewer/three-bundle.min.js`); the Hermes plugin build copies it, and a test holds every shipped
copy to the same bytes. SECURITY.md and the Hermes plugin's README say so too.

**Long runs stay small.** Once a round is recorded, `rounds record` turns its packet's renders and the renders of every
checkpoint but the best round's into JPEG previews of the same base name (longest side 800 px), with ffmpeg or the
headless browser; every scene, answer, score, ledger, packet text and reference stays, and `compacted.json` keeps
each original's size and hash (`--keep-renders` turns it off). `construct compact [--dry-run] <folder>` does an
existing run, a project or a folder of projects at once, and also keeps the newest builds and review whole while
older ones keep previews and drop their page and geometry when a kept scene rebuilds them. On a copy of a Prague
building run (12 rounds) it went from 482 MB to 199 MB. Renders now stay for at most three rounds (the best whole,
the newest recorded as previews, one not yet recorded untouched); every other round's images go, listed in
`compacted.json`, and its kept scene draws them again with `construct review`.

**Fixes.** **The critic's packet is blind again**: since the rounds loop began, `rounds packet` included the
review still `rounds.png`, which draws the run's whole history (each round kept or reverted, the best, the minutes,
the previous critic's top requests). A packet now holds no timeline picture, and its renders are built from the
scene without its rounds, verdicts and next steps, so no still can show them; the author's own review keeps it.
The renderer's headless browser removes its profile folder when it closes, and sweeps the ones killed
runs left behind (64 folders, 103 MB, were found in one temporary folder).

**Before release: the 1.4 audit's fixes** (1.4 against 1.3.2, on 189 real projects and 36 runs). Builds of this
release before it was out said `1.4.0.dev0` (product, pyproject, the Hermes plugin and skill), so runs, packs and
exports made on them say so (the Blender manifest takes it as `1.4.0-dev0`).
- **1.3's assembly and quality stop are back** (the owner's decisions): see Assembly order and the second critic
  above. A round summary says why the floor holds a run back ("Not stopped: the masterpiece floor: ..."), and the
  status and report name the floor once ("Masterpiece floor: NOT MET — round 2 is below 3 on proportions; open major
  defects: D1"), the report with its blank lines. `rounds report` no longer stops on a checkpoint's missing
  `round.json`: it says it is missing.
- **Worlds.** `construct footprints` gave a near-square footprint an inferred orientation citing the dataset, which
  its own check refused (an under-claim): it now cites nothing there. It reads the world as written, so it no longer
  writes the run's round history into it. The hints for measured worlds name `construct footprints` (in Hermes,
  `construct_command footprints`). The WORLDS.md walkthrough runs as written (`--id chair`).
- **The schema and the contract.** `geometry.schema.json` describes a then-and-now construct's `history` (the
  geometry's and each part's) and `analogy`, CONTRACT.md says them (Then and now), and every shipped example's
  geometry is held to the schema. The two then-and-now examples ship their dossier import (`build/`), so their
  boards show what was checked in a fresh clone.
- **Hermes.** Its README and the submission notes said that nothing but gallery scenes was fetched, but
  `construct_command fetch` downloads what the agent cites (as SECURITY.md says): now they say so. `construct_inspect`'s legend key
  is "designed to a requirement" (it was "designed · to a requirement").
- **MCP.** `construct_compile` and `construct_export` are no longer labelled read-only (with an output folder they
  write); an output folder that does not exist no longer fails a compile or an export: they answer in the reply, as
  1.3 did, and say why nothing was written. `construct_rounds` takes `builder_model`, `critic_session_model`,
  `rounds` (extend by rounds), and the actions `brief` and `parts`.
- **Smaller.** `--confirm-family` counts OpenAI's bare `o1`, `o3` and `o4` ids as OpenAI. `trace-image` records the
  photo as the project names it, not as it was typed. The headless browser runs with `--use-mock-keychain` and
  `--password-store=basic`, so a capture never asks the keychain. The historical guide's links work from a skill's
  copy, and the Hermes optional skill runs its commands through its own script.
- **`rounds stop`** (found in real runs, 2 December). A run stopped only when a round was recorded, so a time
  ceiling that ran out in the middle of a round (the packet issued, the critic never asked) left it `running` with no
  time left: judging another round went over the ceiling, and editing `state.json` is tampering. `construct rounds
  stop [--dir DIR]` closes it with the stop `record` would have written (the time ceiling by record's own arithmetic,
  the critic's time included where the tier counts it, or the round cap); with no budget exhausted it needs
  `--reason TEXT` and stops "at the person's request: ...", which `extend` never reopens (a ceiling or cap stop it
  reopens as before). The best round stays the result; a round in flight is recorded as not judged, never a loss or
  a win, its packet closed, and the working scene goes back to the best round if that round changed it, as a lost
  round is reverted. Caps, clocks, the ledger and the history stay as they were; rounds.md, `status` and `report`
  show the stop, `status` names `rounds stop` when a running run's budget is exhausted, and a stopped run is left as
  it is. MCP `construct_rounds` has the action `stop` (with `reason`).
- **A spent budget, read** (7 December): `rounds status`/`report` never pause, write or (once stopped) clock a run, `rounds stop` counts budget.json's rounds as spent, and a stop at step `recorded` says the last judged round stands.

## 1.3.2 — 2026-11-13

- **The Hermes plugin asks before it runs a program.** *Ask before running programs* is now on by default: before
  Construct first runs a headless browser, ffmpeg, FreeCAD, Blender or NetLogo, Hermes asks, once for each program,
  and an *always* answer covers that program from then on. Scheduled runs are refused while it is on (nobody can
  answer); turn it off in **Settings → Plugins → Construct** to schedule them, as before 1.3.2.
- **What is tested where.** The README has a table of each path, the program it needs, and where it is tested: the
  whole suite in CI on macOS, Linux and Windows (review capture in headless Chrome on all three), NetLogo in CI on
  Linux and Windows, films, FreeCAD/STEP and Blender on macOS before each release. It replaces "tested on macOS".

## 1.3.1 — 2026-11-12

- **The MCP server's print fits its answer.** In 1.3.0, `construct_print` with its defaults refused the starter
  book: its 3MF made a 4.4 MB answer against the server's 4 MB limit. Given no `detail`, the tool now takes the
  finest voxel whose file fits (the book prints at 0.45 mm, the FJ62 at 0.6 mm), and its report
  (`detail_for_response_mm`) and first note say so and that the command line writes it at 0.4 mm. A `detail` asked
  for is kept as before, and the refusal now says that leaving it out picks one that fits.
- **The MCP server as a bundle for Claude Desktop.** Each release carries `construct-mcp-<version>.mcpb`, the MCP
  server as Claude Desktop installs it with a double-click, and the official MCP Registry lists it as
  `io.github.rtmandreyev/construct`. `scripts/build_mcpb.py` builds the bundle and the registry's `server.json`
  reproducibly, so the hash in the entry holds for the attached file ([PUBLISHING.md](PUBLISHING.md)).
- **The gallery build makes its model kits as the machine's memory allows** (`scripts/build_site.py`): up to four
  side by side, one per 4 GB. Four at once ran a 7 GB Linux CI runner out of memory.
- **The Hermes plugin stops a child with what it started.** A still or a thumbnail that outlived its time (a slow
  machine, software WebGL) was stopped alone, and its headless browser ran on with nothing to close it: a Linux test
  run left seventeen behind. A short child now runs in its own process group like a job. A child, or a cancelled or
  unloaded job, is asked to stop first and unwinds, so its browser is closed as a browser should be (on macOS, Chrome
  stopped by a signal leaves a copy of the whole app behind in the system's temporary folder); whatever is
  left of its group after 12 seconds is killed.
- **A capture browser that never answers is closed.** With no GPU, the first try (GPU rendering) could time out on
  its connection, an error the fallback did not expect: the browser was never closed and outlived the build that
  opened it. It is now closed whatever stops it, starting or capturing, and the capture goes on in software rendering
  as it was meant to.
- **Deleting a project stops its jobs first** (the Hermes plugin's Delete). A rebuild still running wrote its build
  into the deleted folder and brought the project back.

## 1.3.0 — 2026-11-10

**Worlds:** whole constructs placed together in one scene. A room, a street, a city or a game map, made in Hermes
from the chat. [docs/WORLDS.md](docs/WORLDS.md)

- **A world is not a bigger construct.** Each placed construct stays whole under its placement's id
  (`vespa/legshield`): its parts, sources, provenance, critic's verdicts and joints are its own. A construct keeps a
  construct's budgets and checks; a world has its own (400,000 lines and triangles for its page, 2,000,000 solid
  triangles for exports, 4,096 placements, 1,000 km). Worlds place worlds, eight levels deep (a city, its
  districts, their buildings), and the same construct placed many times is compiled once.
- **Placements:**
  - `on` stands a construct on a part of another (a floor, a table, the ground under the pilotis), at real size;
  - `floating` is for what hovers;
  - `sky` puts a planet or the Moon far away at its real angular size, with `of` naming the part whose diameter is
    given (Saturn's globe);
  - a world names its own views.
- **The world's audit, and `construct check` for a world:**
  - placements that overlap;
  - a placement that runs into the construct it stands in (each part against the host's, all but its support: a
    car must clear the columns);
  - a placement in the way of another's door, lid or cowl when it opens (each joint's open pose);
  - what stands on nothing, and what isn't at real size.
- **The page:**
  - every joint in a world opens: the viewer keeps joint and motion poses in a texture, so a world's dozens of doors
    and lids are not held to a construct's sixteen;
  - a world's views are buttons (the whole, each placement, the world's own);
  - the sky is never lost to depth haze.
- **Exports:** one glTF for Blender or a game engine (each placement a group, material maps merged, every joint in
  the `open` animation); with `--pieces glued`, a Godot game map whose fixed body stays put while every hinged or
  sliding part (doors, lids, hatches) moves on its own joint. The Blender add-on imports a world.
- **In Hermes,** `construct_world` makes, places (several at once), moves, removes, lists and names views, and shows
  each change live in the chat. Its constructs come from the user's projects, the constructs the plugin ships, or the
  gallery, fetched by name from this release's tag after the user approves the download in Hermes's prompt (an
  unattended run is refused). Six worlds ship, in the plugin too: Rain Harbour and Stortorget (below, each with its
  constructs and artwork), the Villa Savoye lived in, the shed and the things around it, a street of landmarks, and
  KESTREL at Saturn.
  `construct_inspect` reads a shipped construct by name.
- **Arranged by hand.** On a world's page, G (and Arrange on its card in Hermes Desktop) lets you move and turn the
  constructs yourself: click one, drag it over the ground, Shift-drag or Q/E to turn, arrows to nudge, Page Up/Down
  to lift; what stands on it goes with it. In Hermes Desktop, Save runs `/construct arrange` in the gateway (no
  model turn): the world is checked with the moves, saved, logged as the user's and rebuilt; `/construct undo`
  steps back one saved change. A **Worlds** tab lists your worlds and the shipped ones, and a construct's card can
  place it in a world.
- **Worlds made to a masterpiece's standard by default.** A world from a picture or a brief builds each missing
  construct in its own subagent in masterpiece rounds, with a fresh critic each round (an orchestrator subagent
  per construct; Hermes's `delegation.max_spawn_depth: 2`), then judges the whole world against the picture. Say
  "fast" for one pass each. Signs and plates say real words.
- **Looking around:** the arrow keys fly, Space and Shift go up and down (Alt is faster), double-click focuses on a
  part, the wheel walks on through a room when it is as close as it goes, F skips the assembly, ? lists every key.
  In an app (Hermes) the camera stays where you leave it: no tour, no drift, and the keyboard follows the pointer
  into the picture. The solid view (S) cuts away what stands between you and the room a view looks into.
- **Arranging (A):** a construct dragged rides on whatever is under the pointer, a floor, a table, a roof, and a wall
  stops it; Alt keeps its level. Saved, it lands on what is under it. The construct under the pointer is named. A
  construct put into a world lands where it fits: on a floor it fits on, else on clear ground in front.
- **In Hermes Desktop:** a world's card is full-screen on request, names its views in a menu instead of covering the
  picture with buttons, and has Skip and Keys; the construct chosen while arranging has its own bar (Turn 90°, Lift,
  Lower, Put back, Duplicate, Remove). Its library (Add a construct) shows your constructs, the shipped ones and the
  gallery by kind, with previews; a construct's card drops it into one of your worlds; shipped constructs and worlds
  open without a chat. The Constructs page holds constructs only (worlds have their tab), sorted by kind, with what
  was made for a world folded under it and the shipped ones to start from below; missing previews are filled in. Large pages travel gzipped (the Villa world: 37 MB to 5).
- **More by hand, no chat:** ⌘Z and ⇧⌘Z step through unsaved moves; N snaps to a quarter-metre grid and 15° turns;
  ⌘-click chooses several to move and turn together; what the dragged construct runs into is named while you drag. A
  card makes a picture from where its camera is (2560 × 1440), saves that camera as a named view of a world, and
  exports a glTF or a Godot game map. The Constructs page stars favourites first, renames, and archives (nothing is
  deleted).
- **Exports for more tools:** FBX (Unity, Unreal, Maya) and USD or USDZ (Omniverse, Houdini, Apple's Reality
  tools), carried over from the glTF by Blender when it is installed; a card's Export menu offers them with the glTF,
  the Godot map, OBJ, and STL or 3MF sized to a desktop printer.
- **Every construct finishes with its own map, by default.** The skill's last building step writes
  `scene.materials.json` beside the scene (paint, brushed metal, chrome, wood, rubber, plastic, glass, light), and
  every export, the Blender add-on and the plugin use the map beside a scene without being told (`--materials`
  still overrides). Without one, tyres come out rubber and chrome comes out chrome; a map that misses surfaces lists
  them as `unmapped` in the export's summary. Fifteen gallery constructs gained maps (19 in all sit beside their
  scenes).
- **Artwork in exports:** a construct's artwork (a sign's picture, a label, a screen) exports as a textured quad under
  its part, in glTF and OBJ; a world carries each construct's artwork (Rain Harbour's glTF: 26 images).
- **The Constructs page sorts by what a thing is**, a designed thing too (an original ship goes with the vehicles,
  marked an original design); your own groups (More → Move to → A new group) come first, and a construct goes back
  with its kind when you like. A construct that has only files (an export, no page) is built once for its picture.
- **Fixes from use:** a far-off placement (a planet set down a kilometre from the square) no longer pulls every view
  of the world out to empty ground; the solid view's cutaway keeps the floor and the road under the eye; Lift, Lower
  and the nudges move a big construct in steps its size; a construct put into a world finds a clear spot instead of
  the middle of the floor where something already stands, and is never set on a top too small to carry it; Add a
  construct saves unsaved moves first instead of being greyed out; after a drop-in the world shows once, with the
  new construct, not the old world first; full screen in Hermes is opaque and clear of the title bar; How to read it
  shows only where there is a reading panel.
- **Two worlds from one picture each, in masterpiece mode:** Rain Harbour, a game level from a concept picture (21
  constructs placed 50 times, signs in real English and Chinese, a drivable hero car; 12 world rounds, verdict good),
  and Stortorget, Stockholm's old square at Christmas from a photograph (8 houses researched one by one, one stall
  placed 41 times; 12 world rounds, verdict improve, good at rounds 9 and 10). Each ships with its constructs, the
  picture it was made from and a page on how it was made.
- **Stortorget's provenance, revisited** by the agent that built it: every part of its ten researched constructs
  names its source (1,491 of 1,491), 36 documented facts that are not measurements are marked verified and say so,
  four over-claimed facts are now inferred, and each changed construct has a fresh critic's verdict (4 good, 6
  improve). No geometry changed. [Provenance, revisited](examples/worlds/stortorget/README.md#provenance-revisited)
- **The documentation, read through for plain language:** the same facts, commands and links, in shorter sentences.
- **Masterpiece rounds, from those two runs:** a critic's tie (`same`) is a result; `rounds extend MINUTES` reopens a
  run stopped by its time ceiling; a construct's artwork travels with each checkpoint and comes back with a lost
  round; the picture and the request given at `rounds start` carry to every packet; a reference naming a view the
  scene lacks is refused before the build; `rounds record --dry-run`; packets stay in the project; `--request-file`;
  a round with no requests still has a summary; colour is judged in the solid view.
- **Big worlds:** the viewer keeps style and pose records 256 to a texture row, so a world with thousands of styles
  keeps its colours on every GPU (Stortorget, about 15,600 styles, drew black in software WebGL and on GPUs with smaller textures); checks put boxes on a
  grid (a 7,700-part spruce: 86 s to 14 s; reports unchanged); the solid view cuts away only where a view looks into
  something, so a street keeps its façades; a construct placed many times embeds its artwork once; in Hermes a page
  up to 192 MB travels gzipped, and one larger says so.
- **In Hermes, from the same runs:** a construct a subagent built is shown by building it in the chat, so it opens
  live; `construct_world` op `refresh` brings improved constructs back into a world, and copies are named after their
  projects; a project may be named by its folder; `construct_command --help`; edits take `views[1]`, JSON pointers and
  dashed keys; errors name the limit they hit; a review whose capture fails says why and tries smaller; a material map
  names the key it does not know. The Blender add-on imports a world that names its constructs.
- **The constructs that ship (24, from 16):** the Villa Savoye, SERUM 2 / 61, the Leica M3, the Jackson, State Bench,
  Saturn, the Aston Martin DB5, the Sagrada Família, the James Webb Space Telescope and Rietveld's Red-Blue Chair join;
  the Eames is the one built in the ChatGPT app; the Yamaha CFX and the first KESTREL leave (KESTREL v2 stays).
  Wordmarks on a maker's product are left off.
- **The Learn tutorials, run end to end** against the plugin's own tools: every step that did not work as written,
  or said what the tools no longer do, corrected.
- **Colours by hand, Finish:** on a card in Hermes Desktop, click a part in the solid view, pick its colour and what
  it is made of, for that part or every part of its kind, and save: written into the construct's map with no model
  turn (in a world, that world's own copy), tried on the part before saving, undone like any change.
- **Tidying, without a model:** an archived world or construct can be deleted for good (the page asks first); worlds
  go in folders of the user's own; Keep only the newest clears a project's older builds. A shipped world opened in
  Hermes brings the shipped constructs with their maps, never a project of the user's with the same name.
- **The solid view (S) in a construct's real colours:** a part with no colour of its own takes its finish map's (the
  map beside its scene; in a world, each placed construct's own), or its name's finish (tyres rubber, chrome trim),
  as the exports and Blender show it, and what the map finishes as glass is see-through. The light view keeps the
  house palette.
- Tested in Hermes Desktop with GPT-6.1 Sol and DeepSeek V4
  Pro; what each had to work around became the tool's: placing many at once, named views, host collisions, door
  swings, and sky sizing by a part.

## 1.2.1 — 2026-11-08

The Hermes plugin's security review (the catalog's, at 1.2.0), and an examples polish.

- **Options only by their whole names.** Construct's command line, and every subcommand's, refuses a prefix of an
  option (`--ou` for `--out`); before, argparse took prefixes, so a check of flags by name could be walked around.
  The plugin's `construct_command` now reads a command line as Construct's own parser does, in a child, without
  running it, and decides on what the parser understood: options that call a model over the network (`--base-url`,
  `--key-env`, the `--critic-*` options), `rounds ... run` wherever its options stand, and writes outside the project
  are refused.
- **No program paths from a tool call.** `--freecad` and `--blender` are refused in the plugin; the programs it runs
  come from its settings, a `CONSTRUCT_*` variable or the PATH.
- **Minimal environments.** Chrome, ffmpeg, Blender, FreeCAD, Java (NetLogo) and the plugin's own Construct child
  get what a program needs to start and keep its files, and Construct's `CONSTRUCT_*` settings for the child; never
  the rest of the environment, where provider keys live (`construct_hologram/procenv.py`).
- **NetLogo code is approved first.** A run of a model from outside the installed Models Library, or with `setup`/
  `go` code the agent wrote, always goes through Hermes's approval prompt, showing the code, whatever *Ask before
  running programs* is set to; an approval covers that code only.
- The plugin's README says so, and its skill references no longer show the direct model calls the plugin refuses.

Examples polish: every gallery example checked again, by measurement and in the solid view, for slips the light
forgives. One small kit-plan addition; nothing else in the library changed.

- **Measured, not eyeballed:** every example's compiled surfaces were checked for parts that float clear of
  everything (none at rest), articulations that nest the wrong way round, glass that the solid view, exports and
  kits would make opaque, and printed text that is upside down, off its part or hidden under a cover.
- **SERUM 2 / 61:** with the control deck open, two knobs, a fader and the ASSIGN key hung in the air above the
  keybed: their own turns were ordered before the deck's opening, and Construct nests articulations by order, so
  they moved about their closed-deck pivots. They now move after the deck. The display covers' dark fill hid the
  display text from above; the covers are drawn as outlines in the light and stay glass in the solid view.
- **Vespa GS 150:** the owner's chrome bars, rack, mudguard hoop and badge carrier rebuilt as continuous tubes that
  meet the body and clear the factory parts. Its kit follows: the badge carrier, held only by the two legshield bars,
  is moulded with them, each cowl with the lower return it lifts with; 28 pieces on 2 plates in 22 steps.
- **Kit plans name pieces** (`names` in `kit-plan.json`, `{"owner-rear-rack": "owner-rear-rack"}`): a merged piece is
  named for what its parts' ids share, and the Vespa's owner parts share only "owner" (its booklet read "build the
  dual seat, with the owner"); a plan can now name such a piece by any part in it.
- **Leica M3:** the lens's name ring capped the front element and its inscription was cut by the lens's lip; it is a
  ring on the recessed step now, inscribed *Summicron* and *5 cm 1:2*. The ASA/DIN reminder read upside down; the
  vulcanite ran past the flat front into the air.
- **Eames Lounge Chair (Claude Opus 5.5):** the headrest cushion stood 5 to 7 cm off its shell and the back cushion
  floated over a hollow up to 22 cm deep; both now rest on their shells.
- **Omega Speedmaster 321, Patek Philippe 5320G, Volkswagen T1 Samba:** crystals, sapphires and skylights whose ids
  did not say glass were opaque in the solid view; renamed, the dials show. The 5320G's dial text also shows in the
  light now (its sapphire's faint fill hid it).
- **Duomo di Milano:** the Madonnina was drawn as data, in the palette's pink, so the great spire ended in a pink tip;
  she is drawn in the building's light now.
- **New example: State Bench, an invented instrument** (GPT-6.1 Sol, masterpiece): an original bench for repeatable
  numerical experiments on dynamical systems, at object scale what KESTREL is at ship scale; its plots are computed
  RK4 runs of a Duffing oscillator.
- Every changed example was judged again by a fresh independent critic, recorded in its scene; each README says what
  changed under **Revised after the run**. Left as they are, and why: the Skyline's door
  frames run 1 to 2 cm outboard of its roof (a refit of the roof, not a polish); the Andromeda galaxy's arms are
  dust lanes, so its solid view is ribbons (a galaxy has no surfaces); the Braun SK 4's legends under its glass lid
  are hidden in the light's x-ray, because the viewer lets glass hide the text under it (a viewer change, for a later
  release).

## 1.2.0 — 2026-11-06

- **Construct for Hermes, a native plugin** ([hosts/hermes/construct](hosts/hermes/construct/README.md); install with
  `hermes plugins install rtmandreyev/construct#hermes/construct`, built into `hermes/construct/` by `scripts/hermes_plugin.py`). Twelve tools, a
  `/construct` command and the `construct:construct` skill with sixteen tutorials. In Hermes Desktop the construct
  is live in the chat with its own controls (provenance, solid, replay, how to read it); a glTF turns in a 3D viewer
  with its joints; a STEP or FreeCAD file shows its exact shapes; a kit steps through in 3D beside its booklet; a
  NetLogo run plays with its replay bar. Every export is read back from the written file and summarised; work longer
  than Hermes's tool deadline (films, NetLogo runs, large builds and kits) runs as a background job with its progress
  in the chat; a Constructs page keeps every project, build, kit and file. Tested end to end with GPT-6.1 Sol: a
  masterpiece Villa Savoye, its provenance, a solid-fit repair, glTF, STEP and FreeCAD, a 30-piece desktop kit and a
  film, all from the chat. The plugin keeps Construct's version.
- **Villa Savoye, made in Hermes** ([examples/villa-savoye](examples/villa-savoye/README.md);
  [docs/for/hermes-walkthrough.md](docs/for/hermes-walkthrough.md)): the final test's construct joins the gallery
  with its five requests, its research notes, every round, the fit repair, a Blender finish and its 30-piece desktop
  kit (the gallery's fifth). The walkthrough shows each step as it looked in Hermes.
- **KESTREL, an invented ship, start to finish** ([docs/for/invent-from-what-exists.md](docs/for/invent-from-what-exists.md)):
  the invented brief that page used to give as an illustration, run by GPT-6.1 Sol in Codex. The page now follows it
  step by step: the brief, the NASA and ISS studies it reasoned from, the first build, thirteen masterpiece rounds
  and what the critics found in them, a more detailed version that keeps all 256 parts and adds 242, the joints in
  Godot and what it handed back. Both versions join the gallery under Apache-2.0
  ([examples/kestrel](examples/kestrel/), [examples/kestrel-v2](examples/kestrel-v2/)), with their briefs and the
  record of how they were made, and KESTREL takes a place among the constructs at the top of the README.
- **Documentation → product** ([docs/for/documentation-to-product.md](docs/for/documentation-to-product.md)): a new
  use case and a "Find your path" route. A well-documented system as the specification for a physical product,
  followed through one run, a software synthesizer's 354-page manual made into a 61-key instrument concept in a
  64-minute session, with what it showed, what it did not and why it worked. The same page sets out the
  design-freedom continuum, from reconstructing what exists to inventing from requirements, with the gallery's
  examples placed on it and the untested points marked as such; [About](docs/ABOUT.md) gives it in brief.
- **Solids wound outward, and closed:** in Blender's face orientation the R34's whole left side, every tyre, lamp
  and wheel showed inside out. A mirrored copy kept its original's winding (a mirror turns a surface inside out),
  and cylinders, cones, lathes, tori and spheres were wound inward; an extrusion of a clockwise profile and a
  tube's start cap were wound against the rest of their own surface. Every primitive is now wound outward and a
  mirrored copy is wound back, so a 3D export's normals, a modelling program's face orientation and its booleans,
  solidify and recalculated normals agree. A fully rounded loft section (`round` 1 on a narrow section, the R34's
  C-pillar) left corners a rounding apart and an extrusion closed by repeating its first point left an edge of no
  length: both now make one closed surface, and the poles of spheres and lathes no longer leave slivers. The
  light is unchanged; tests in `test_solids.py`.
- **Is it held?** A Red-Blue chair's back board stood on the rear low rail along its bottom edge and leaned back with
  nothing behind it (the upper rail ran on the sitter's side), and `check --fit` passed it. The audit now asks of each
  structural part that stands on something whether its weight is over where it touches, seen from above; a `tips`
  warning names the part, what it stands on, where, and how far its weight lies off it, with the fix (a second hold on
  the side it leans to). A part fixed into the side of another or hung from it is left alone, and so is a rod's end
  joined across its section. Over the gallery's scenes and the bundled examples it finds nothing.
- **Small gaps are detached:** touching meant within 1% of the object's size, 4.6 cm on a car, so a fin 2 cm under a
  floor passed when something near it kept its box in touch. For `detached` a part must come within 5 mm, or 0.3% of
  the object's size on a large one (1.4 cm on a car, half a metre on a cathedral, whose stones are not set to 5 mm).
  It named 57 parts in 12 scenes. Nine were set through another part's face (a piano's pedals and lyre posts through
  its lyre box, a DB5's cross-members through its rails, an F40's rear slats through its wing's end plates, a foyer
  mullion through the Opera House's podium) with no corner, edge midpoint or face centre near a face: an edge through
  a face now touches. The other 48 were real gaps, and the scenes were mended before the check changed (below); over
  the gallery and the bundled examples it now names none.
- **Seated, not floating** (each moved part says so in its `note`; ids, certainty and the light look are kept): the
  Porsche 911's lamp slats now follow their lamp's face, which slants back outboard, and its door handle (9 cm out
  from the body), brake discs (now against their hubs), rocker line, rear arch, front lower edge, roof rails, wipers
  and top demister wire meet the body or glass they lie on; the F40's nose wrap, sill line, door handle, brake
  intakes and a louvre return meet its body; the R34's front duct rims sit on the bumper's face (2 cm proud), the
  FJ62's rear wiper on its liftgate glass, the T1's speedometer pod in its dashboard's face (it floated 10 cm behind
  it). The CFX's bridge stands on its soundboard, its plate just under the treble strings, its bass strings just over
  them and its folded prop against the lid (its turn to the open lid grows from 69 to 71.1 degrees). The Opera House's
  14 foyer mullions stand on the terrace's edge (they began 1.8-2.3 m beyond it, in the air); the nave's clerestory
  oculi rise into their window heads and its rose glazing into the tracery's plane; the castle's gate roof bears on
  the gatehouse's walls, and the sea-cliff lighthouse's (and The Last Light's) lantern cap closes onto the lantern.
- **The stock examples check clean:** the T1's side trims assemble with the body they rest on, its wheel-arch lips
  and wipers are fine trim (`detail`, drawn as before), and the CFX's outcome is "self-reviewed", since no critic
  judged it. Two warnings were the checker's: `duplicates` counted the ring where two parts meet (a knob on its skirt)
  and a lathe closed by repeating its first point drew that ring twice (the Braun knob read 18%), so a lathe now
  draws it once and `duplicates` counts a part overlapping itself; `tube-outline` warned a vehicle with six thin tubes
  however its body was built (the T1's 47 panels, its drip rail and bumpers), and now does when the tubes outnumber
  its body's surfaces. What remains is advice (`tiny`, `clutter`) or the record (`critic-stale` and `compare-stale`
  where a scene changed after its critic and comparisons, `tier-rounds` where the rounds ran past the tier).
- **A flash between samples:** a Fireflies run's landmark said "Most at once: 83%" while 1500 of 1500 flashed
  together from tick 638. A run's reading kept evenly spaced records (every 7th of 2000), and a flash lasts a record,
  so the samples caught the flashes part way and the landmarks were read from them. The pulse's reading now keeps the
  most at once in each group of records, as its rings do; on a 1000-tick run with NetLogo 7.0.4, "All at once" moves
  from tick 957 to 547, the first tick all 1500 flashed.
- **A run is a recorded run:** a NetLogo run's construct was captioned DOCUMENTED RECONSTRUCTION, though nothing in
  it is reconstructed. `subject.accuracy` takes `recorded` (a minor addition to the contract), which `construct
  netlogo` sets and the viewer captions RECORDED RUN; the gallery's six recorded runs say so.
- **The fit, more exact:** `check --fit` left glass out altogether, so a pillar standing through a quarter window
  passed; it now names a solid part that crosses a pane (`crosses-glass`), not what holds the pane's edge. A poke is
  confirmed on its two parts alone at voxels four times finer: on the R34 a 2 cm diffuser was said to poke through
  the strakes it only touches (at 3 cm voxels), and over the gallery about 90 such false pokes go. A solid shape left
  open where it shows, an uncapped tube end or a lathe that stops short of its axis, is named (`open`), with how to
  close it; holes on the ground or inside another part are not.
- **Designed to a requirement:** a designed part could cite nothing it was designed to, so a part the user asked for
  ("two seats") or a documented function ("a 64-slot modulation matrix") looked like free invention. A fact may now
  be a `requirement` (from the user's request or a document, citing it), and a part names it in its `basis` while it
  stays `inferred`, shaded designed. The provenance legend splits DESIGNED into "designed · to a requirement" and
  "designed" and names the requirements' sources; `check` counts them ("designed parts: 2 to a requirement") and warns
  `requirement-unmet` when no part names one. A new design is `subject.accuracy: "original"`, captioned ORIGINAL
  DESIGN instead of APPROXIMATE RECONSTRUCTION. The viewer's pinned copy moves to `testdata/hologram-1.2.0.js`.
- **The critic stands apart:** an audit of a run found an author's rationale in a critic's packet, and a critic that
  had written to the author mid-review changing its blind score. A rounds packet now holds only the renders, the
  reference pictures and the user's request (`--reference` refuses a document; the scene's own summary no longer
  stands in for the request). Once written it is sealed: read-only, its hash in the run's state; `rounds record`
  refuses an answer when the packet changed or is gone, and answers a packet once: a recorded blind verdict is not
  rewritten (its `round.json` is read-only, its hash in the history, and `rounds report` names a round edited
  afterwards). A new answer needs a new packet.
- **Numbers that went stale:** a chair's How to read it still gave an 11.8 deg lean after the fact became 15.2. The
  audit warns `stale-number` when a number with a unit in How to read it or an annotation contradicts the one fact it
  clearly names (every telling word of the key in the same clause, and no fact at all with that value). Over the
  gallery and the bundled examples it finds nothing.
- **Kits: boards lie flat, rails keep their ends:** a Red-Blue chair at 1:6 laid its 2 mm back board, set at a slant,
  on its edge, and each rail's ends standing proud of the leg it passes through came out as 2.5 mm chips of their
  own. A thin board set at a slant now lies on its broad face; a bit the trimming cuts off a part, under 6 mm every
  way, is moulded with the piece that cut it off, and what is left of the part is counted again ("cross-low-rear",
  not "1 of 3"). Plates fill each row before starting a new one (the chair: 30 pieces on 2 plates became 20 on one),
  and a piece every neighbour of which hangs from it no longer starts a second tree the base never reaches.
- **No critic packets left behind:** masterpiece rounds wrote each round's critic packet (renders, references,
  pairs) to the temporary folder and never removed it, so gigabytes built up over many runs. Once a round's answer is recorded the
  packet is removed; its renders were already kept with the round's checkpoint. A packet written with `--out` stays.
- **Twice the lines and triangles:** a construct's page may hold 48,000 lines and 48,000 triangles (was 24,000 each),
  so a large, detailed construct fits; the 3D export's own budgets are unchanged, and terrain, globes and NetLogo runs
  keep drawing as lightly as before.
- **Up to 1,024 parts:** a scene could hold 256 parts, and the best constructs were at the cap (the T1 255,
  Sagrada Família 256), so "make it more detailed, keep every part" had nowhere to go. A scene may now hold as many
  parts as copies (1,024); what costs is copies and lines, and their budgets are unchanged.
- **Glued joints inside joints:** `--pieces glued` named every body after its last joint, so the T1's four sunroof
  panels shared one name, three of its nine joints were lost and in Godot the bus flew apart. Each body now has its own
  name, a part moved by joints inside joints carries the whole chain (one Generic6DOFJoint3D in
  `construct_joints.gd`), a slide's joint sits on the piece it moves rather than at the scene's origin, and a
  construct's pieces no longer collide with one another. Measured in Godot 4.7: the T1 keeps all nine joints and
  nothing moves past its own travel.
- **FreeCAD gets only what it needs:** `construct freecad` ran FreeCAD with a copy of the whole environment, API keys
  included. It now passes only what a program needs to start and keep its files on Windows, macOS and Linux, and
  FreeCAD's own settings (`FREECAD_USER_*`); the job travels in the script. Hermes's skill scan read the copy as a
  possible leak and refused to install the skill from GitHub without `--force`; it now installs as is
  (`hermes skills install rtmandreyev/construct/skills/construct`).
- **The published schema takes 1.2's constructs:** `geometry.schema.json` still allowed 256 parts and 24,000 lines
  and triangles, so an app that re-validated a compiled file against it rejected KESTREL v2 (498 parts) and the R34
  (24,924 triangles). It now allows what the compiler allows; a test ties the two and validates both.
- **A hint for every problem:** fifteen audit codes came back with no fix hint (`tier-*`, `critic-*`, `research`,
  `authoring`, `likeness`, `self-graded`, `identity-unbuilt`, `no-checklist`, `compare-stale`, `data-lock`,
  `glass-name`, `no-surface`, `tube-outline`), though `check` and the MCP tool promise one. Each now has one, and so
  does each `check --fit` finding in `--json` (`pokes`, `crosses-glass`, `open`, `buried`); a test keeps every new
  code from arriving without one.
- **Packaging:** a pip install lacked `construct.nls`, so `netlogo-instrument` failed there; the wheel now carries
  it and film mode's loader, and no longer the tests' fixtures (`testdata/`). The NetLogo extension's zip is made from
  what git holds, not the working tree, and leaves out the tests, their fixtures and the unrendered skill.
- **KESTREL is an original design:** both versions said `subject.accuracy: "generic"`, captioned GENERIC
  RECONSTRUCTION, because the run predated `original`; they now read ORIGINAL DESIGN, a post-run correction their
  pages note. The Eames chair's back cushion no longer comes down through its shell, nor its welts through the
  cushion and the arm pads (`check --fit`); each moved part says so in its `note`. Five older gallery scenes move
  from the `tessera-hologram` format id to `construct-scene`.
- **The film constructs leave:** the three view-only constructs made for a film, never under a licence, are no
  longer in the repository or the gallery, and the gallery's "New things from real ones" group is gone with them
  (`examples/worlds.json`); KESTREL, which anyone may reuse, shows the use case instead.
- **The R34's windows fit their frames:** a second pass judged in the solid and in Blender: its A-pillars, sashes,
  B-pillar and C-pillars hold their glass (every pane meets its frame or panel along at least 95% of its edge,
  within 4 mm; the A-pillars stood up to 9 cm proud), its rear quarter panels end on the tail panel instead of in caps
  standing out of it, its tail lamps sit on the tail panel's face and its bumper flanks end where the bumper's bands
  begin ([its page](examples/nissan-skyline-gt-r-r34/README.md)).
- **The R34, refined for the solid** ([its page](examples/nissan-skyline-gt-r-r34/README.md)): its C-pillar
  closes between the rear glass and the shoulder instead of standing as a fin through the quarter window, its
  bumper flanks are closed, its rear bumper and tail no longer pillow, its sills run straight and flush, its
  diffuser follows the bumper and its tubes are capped. Every part keeps its name; the parts no longer traced say so.

## 1.1.1 — 2026-11-03

- **New things from real ones** ([docs/for/invent-from-what-exists.md](docs/for/invent-from-what-exists.md)): a use
  case for game developers, filmmakers, Blender artists and worldbuilders: how to write a brief that grounds an
  invented ship, vehicle, creature or artefact in real designs, with an invented brief to follow. Three view-only
  examples made for a film joined the gallery as their own group (since withdrawn).
- **The provenance legend on embedded pages:** a page embedded with `ui=0` (every gallery example) coloured
  its parts on **P** but hid the legend that says what each colour means and how many parts are each; it now
  shows wherever **P** does, and stays out of stills (`capture=1`). The viewer's pinned copy moves to
  `testdata/hologram-1.1.1.js`.
- **No copy of Chrome left behind:** on macOS, Chrome copies itself on every launch to check its signature and
  removes the copy when asked to quit, but not when it is terminated. Construct's headless browser (every
  capture, still, kit picture and many tests) was terminated, so each launch left a full copy of Chrome in the
  user's temporary folder (thousands over a week of work). It now asks Chrome to quit first.

## 1.1.0 — 2026-11-02

Models come alive: the NetLogo bridge, made reliable on the whole Models Library and usable from
inside NetLogo; runs as films and 3D models in Blender; and runs for the classroom, compared side by
side, printed as worksheets and cited. The story: [release notes](docs/releases/v1.1.0.md).

- **Construct for NetLogo** ([hosts/netlogo](hosts/netlogo/README.md)): a NetLogo 7 extension,
  built by `scripts/build_netlogo_extension.py`. `extensions [construct]`, a few `construct:` lines
  in setup and go, then `construct:draw "phase"` in the Command Center draws the run and opens it.
  It writes the same recording as `construct.nls` (the same turtles, tick by tick, in the tests);
  recording needs only NetLogo, drawing runs the Construct it carries with Python 3.10 or newer.
  Its errors say what to do ("construct:start first", the options a view takes).
- **Instrumenting, on the whole Models Library:** It finds `reset-ticks` and `tick`
  in the procedures setup and go call, reads models whose code is escaped XML, takes `--setup` and
  `--go` commands (with inputs: `--setup "setup 4"`, which a refusal suggests from the model's own
  buttons), and the recorder's names can no longer clash with a model's (all `construct-`).
- **Pulse, and where the order forms:** a new view, `pulse`, for turtles that switch a state on and off
  again and again (fireflies, firing cells): one ring per tick, its area the share in that state, so
  falling into step shows as a thin, ragged column opening into wide plates; `--view auto` picks it
  when turtles switch a true/false state at least four times each on average, at regular gaps. Moving turtles are measured by their
  alignment and pulses by their synchrony (the order parameter r); when that order forms early in a
  long run, space-time and pulse are drawn over the window where it formed, said in the title, a
  `window` fact and How to read it (`--window whole|auto|TICK`; also in `construct:draw` and MCP).
- **Landmarks:** a construct of a run marks the moments worth marking from its first count (half way and
  most of the way, a peak, or half and all at once for a pulse): dashed frames in the accent, labelled
  with their value and tick, inferred and under the data lock; `--landmarks off` (and in
  `construct:draw` and MCP) leaves them out.
- **Labels wait for their parts:** a construct's labels appear as the build reaches the point each one
  names (the geometry's annotations carry that `phase`), never over an empty frame; the viewer's
  pinned copy moves to `testdata/hologram-1.1.0.js`.
- **A run as a film** (Blender): File > Import > NetLogo Run (.jsonl), `construct netlogo-film run.jsonl
  --out film.mp4` (or `--blend`; it finds Blender), or `(construct:draw … "film" true)` in NetLogo
  (`film.blend` beside the page), draws a recording itself, every turtle at every tick as glowing
  light with a trail in its own NetLogo colour, each link as a line of light while it lasts, the patches
  as a floor of cells in their recorded colours, the world's edge as a line of light, bloom and an
  orbiting camera, at 30 ticks a second, silent, in a steady light. Nothing is sampled, so a long run
  of many agents loses nothing.
- **NetLogo 3D:** the extension records each turtle's height (last in its row, so 2D readers are
  unchanged) and the world's depth, and skips 3D patches; a NetLogo 3D model opens headless in the
  tests' driver. The film flies the turtles at their heights inside the world's box.
- **Two runs side by side:** `construct netlogo-compare a.jsonl b.jsonl` draws two runs the same way on
  one time scale, A on the left and B on the right, each part, fact, label and count marked with its
  run, under one data lock (a run's lock covers every `run…` source in the scene).
- **A worksheet:** printed, a construct with a reading is a one-page worksheet: its picture as on
  screen, how to read it, the counts at that tick, the citation and three questions with room to answer.
- **For a spreadsheet or a report:** a run's *How to read it* panel offers its counts as CSV and a
  citation of the run (model, NetLogo version, seed, ticks, Construct's version, data lock);
  `construct netlogo … --csv` writes the counts at every record.
- **A legend on every NetLogo construct,** each part named where it is and shown from the start;
  no projector or drifting motes on a construct of data. An art layer's `"legend": false` drops it
  where its own annotations replace it (the three examples). A scene may now ask to open with its
  labels showing (`presentation.labels`); other pages are unchanged.
- **The field view's fronts are declared floating** (each hangs at its own tick), so a run whose
  earliest front sits above the floor passes the audit; the Fire example's data lock changes for
  this alone.
- **The Models Library, unattended:** 388 of the 445 two-dimensional stock models now record a run
  with no hand edits (256 at 1.0, counted the same way: at least two records). Setup and go come
  from the model's own buttons when it has them (their whole command), a turtle's forever button is
  asked of every turtle, a model with only step buttons steps, a model that never starts the tick
  counter is recorded by steps (`"clock": "steps"`, and its construct says "step"), and a clock
  that moves in fractions (`tick-advance`: GasLab, Connected Chemistry, system dynamics) records
  each step; the recorder and the extension record each moment once. Most of the 57 left wait for
  a player or a classroom ([NETLOGO.md](docs/NETLOGO.md#how-it-was-checked)).
- **Reading a construct**: a scene may carry a `reading`, how to read it and, for a run,
  its clock and counts. Its page then has a **How to read it** panel (**H**) and a replay bar that
  draws the run up to any tick, with the tick and the counts beside it; labels stay inside the
  window, on a phone too. The bridge writes a reading for every view; an art layer may reword it;
  the clock and counts are under the data lock (the three examples' locks change for this). Pages
  whose scene has no reading are the stock viewer, unchanged (`viewer/reading.js` is added only to
  pages that ask).
- **One command:** `construct:run` in the Command Center runs the model as its buttons do, records
  what is worth recording, lets it run until it stops by itself (or 1000 runs of go;
  `construct:run-for n`), picks the view the data suits and opens the construct; the step-by-step
  commands are unchanged. `--view auto` makes the same choice from the command line: a network that
  grows rises by each turtle's arrival, and static agents are a last resort, said so. A run of a
  model in NetLogo's own Models Library (or unsaved) is written to Documents/NetLogo Constructs,
  not into NetLogo's installation; a setup that fills the world is preferred to one that empties it.
  Checked over the whole Models Library with the new machine checks (`scripts/library_check.py`):
  373 of 445 models draw, every data lock holds, and no label leaves the window or covers another;
  the run fixed a breed born mid-run (now declared floating), fields whose patches all change at
  once (the next view is chosen) and a field over the scene's point budget.
- **Critic rounds for a run** (opt-in): the rounds' critic, given a NetLogo construct, checks
  every label and milestone against the recording's facts and counts and judges how a student
  would read it (`critic-run.md`); with GPT-6.1 Sol it ranked a planted false milestone first. The
  network view's reading line no longer claims the change passed along a link.
- **A run as a 3D model** (opt-in): `construct netlogo … --solid --glb run.glb` adds solids
  (each turtle a sphere where it rose, a cycle as a tube, a spread as a surface) and exports the
  run in its own NetLogo colours, its build replaying the run in Blender; `--materials-out` writes
  the colour map, and `construct:draw … "model" true` does it from NetLogo.
- **NetLogo for every agent**: the MCP server gains `construct_netlogo_instrument` (a model's
  text in, the recording copy, its experiment and the recorder out) and `construct_netlogo_draw` (a
  recording in, the locked construct out, with an art layer, solids and the run's colours on
  request); the skill's NetLogo steps cover the extension, the reading and 3D models.
- **Things you can make**:
  - **3D printing** ([PRINTING.md](docs/PRINTING.md)): `construct print scene.json --out model.3mf`
    (or `.stl`) makes a construct one watertight solid to print, at a size (`--size`, 100 mm on its
    longest side by default) or a scale (`--scale 43` for 1:43). It is made in voxels at the print's
    own scale: closed parts filled, open surfaces and too-thin parts thickened to the wall, gaps
    between parts up to `--join` closed so it is one piece, sealed cavities filled, the surface
    smoothed and moved onto the construct's own surfaces so flat faces come out flat. The report says
    whether it is watertight, how many pieces it is and whether any would start in the air, whether it
    fits the bed, where it needs supports, and which parts were thickened or left out (annotations,
    and parts drawn only in lines unless `--lines`). Also the MCP tool `construct_print` and the
    skill. Checked against PrusaSlicer when it is installed: manifold, one part, and it slices.
  - **FreeCAD** ([FREECAD.md](docs/FREECAD.md)): `construct freecad scene.json --out model.FCStd --step
    model.step` builds a construct in FreeCAD (1.0 or newer, run through its own `freecadcmd`) as named
    solids, each part's closed pieces sewn and refined, its role, certainty, source and stage as
    properties, in a group per stage; each articulation a nested group with its type, axis, pivot,
    amount and an `Open` placement that opens it; then STEP with the same tree and names.
  - **A run you can hold** ([PRINTING.md](docs/PRINTING.md#a-run-you-can-hold)): `construct netlogo-plates
    run.jsonl --out plates/` prints a NetLogo run as plates, one per moment (`--plates N` or `--at
    ticks`): every turtle a dot, tall where its true/false state is on (`--state`, `--tall`), every link
    a ridge; keyed 3 mm and 4 mm pin holes, the plate's number engraved as dots; pins, spacer sleeves
    and a key card with each plate's tick and counts and the recording's SHA-256. Flat faces are merged
    into strips, so a plate is about 2 MB, not 9.
- **Runs in their own colours:** a NetLogo run is drawn in its NetLogo colours, made to read as light (a part
  may now carry `look.color`; the geometry's optional `style_colors[]` carries it to the viewer and the 3D
  model); `--colors house` keeps Construct's tones. Risen turtles of a network end in a bead of light.
- **For game engines** ([GODOT.md](docs/GODOT.md)): `construct export --colliders` (a box collider per part,
  moving with its joint) and `--pieces` (every part a rigid body, for break-apart), checked in Godot with
  its physics; part names Godot would misread (`steering-wheel`) are kept safe. `construct params --seed N`
  draws a seeded variant of an archetype (a new coupe, a new guitar), the same seed the same object.
- **Prints keep their line art:** `construct print --lines engrave` cuts the parts drawn only in lines into
  the surface, like a model kit's panel lines.
- **FreeCAD documents open framed, every part showing.**
- **More than two runs compared:** `construct netlogo-compare` takes 2 to 8 recordings, left to right (in rows of
  four beyond four), on the longest run's time scale, under one data lock over every recording.
- **Kits, Revell-style** ([PRINTING.md](docs/PRINTING.md#a-kit-revell-style)): `construct kit` makes a construct a
  model kit to print, glue and paint: pieces that fit where they meet (overlaps trimmed, clear parts yielding),
  small bits merged into a piece of their own part or paint (never across clear and opaque), panel lines
  engraved, pieces laid flat on numbered plates, a booklet of steps with pictures and a painting guide. A
  critic's brief (`--critic`) and a plan (`--plan`: merges, parts to keep, clear parts, sub-assemblies in
  order) make it the way constructs are made: drafted, reviewed, revised. The FJ62 at 1:24: 68 pieces.
- **Size and shape, known apart** ([CONTRACT.md](CONTRACT.md#two-axis-certainty-an-addition-within-02)): a
  part's certainty may be `{"size": "verified", "shape": "traced"}`, a car body whose length a spec
  sheet gives and whose outline was fitted to a blueprint, and a new certainty, `traced`, for a fit to
  an orthographic drawing a verified size scales. The provenance view keeps fully verified parts white
  and gives size verified (cyan), shape verified (violet) and traced (blue) their own colours; its
  legend counts the parts of each kind and names the sources behind the verified ones. One word still
  means both axes, and geometry readers still get one word (the weaker axis). Fifteen gallery examples
  now say what they knew: the FJ62 has 142 parts traced on its blueprint and 4 of verified size where
  it had 214 inferred; the buildings, modelled mostly from photographs, rightly stay mostly inferred.
  Their light view is unchanged (the compiled geometry is identical but for the certainty fields).
- **Guesses in shades:** in the provenance view an inferred part is deeper amber the more firmly it is
  held to the real thing: designed, described, seen (read from a picture of it), seen and checked (also
  resting on a verified fact, or drawn from a reference a silhouette comparison passed against); a
  traced part deepens to a strong blue once its reference's comparison passes. Computed from what the
  scene already cites (geometry `evidence` per part, `provenance.checked`); the legend shows each shade
  with its count and the comparisons that checked them. On the Duomo the measured facade stands out deep
  against 98 pale spires that cite nothing.
- **Printers, and every detail:** `construct print --printers` says, for five printer classes (small,
  desktop, 256 mm, large and resin), the largest print that stands on each, the smallest feature of the
  real object that survives and how many parts print as themselves; `--printer` takes a class's bed,
  voxel and wall, and `--fit` prints at that largest size, turned a quarter on the bed if it fits only
  that way. `--exact` (3MF) writes the construct's own closed solids as the parts of one object the
  slicer joins, so a print keeps every detail the construct has at the printer's own resolution; only
  open and too-thin surfaces become voxels. The voxel grid now goes to 900 along the longest side (a
  36 cm print at 0.4 mm). PrusaSlicer reads an exact FJ62 as one manifold object of named parts and slices it.
- **True CAD shapes:** `construct freecad` builds parts from their own parameters as real CAD shapes:
  exact boxes, cylinders, cones, spheres and tori, lathes revolved from a spline, extrusions, lofts as
  smooth NURBS surfaces through their sections, tubes swept along a spline. Each is checked against the
  construct's own surfaces and falls back to straight, then to facets, when it does not match. Every part
  of the CFX and the DB5, 89 of the FJ62's 93, are true shapes; STEP files carry cylinders as cylinders.
  `--facets` keeps the old faceted solids.
- **OBJ ready to subdivide, and triangle quality:** an OBJ's positions are shared between faces and its
  strips are quads again, so it subdivides cleanly (it was a soup of separate triangles, which a
  subdivision pulls apart). Every export reports the share of thin triangles (an angle under 10 degrees),
  and `export --quality` colours each triangle by its smallest angle.
- **Pieces that settle:** `export --pieces` now gives every mirrored or repeated copy a body of its own,
  shapes that follow the surface (a hollow body shell is a skin of convex patches, not a solid block),
  interlocked parts as one assembly (a rim in its tyre, an axle through its hubs) and shapes pulled in
  slightly, written with the glTF physics extensions Godot imports. The FJ62 in Godot went from 249
  pairs of pieces pressed into each other at rest, and a burst when released, to 17 pairs and a car that
  falls apart onto the floor.
- **Found by two overnight masterpiece runs (an R34 and a VW T1, on Opus):** `compare` fills a tyre drawn as
  a lathe or cylinder and a wheel well under an arch drawn as a tube (it only knew a torus and a curve); a
  scene's `open` view is shown opened in review even when its still pose is closed; a critique reference
  keyed to the scene's own view reaches the packet; a kit plan's `opaque` overrides a glassy name; a merged
  piece is built at its largest part's stage; the kit's check flags slivers, fragile blades and merges that
  came apart; the kit booklet's pictures keep their dark background when opened on their own (they
  carried a literal `100%%`); `check` says when a file is a trace, not a scene; a critique records the
  run's round.
- **`check --fit`:** the parts that poke through others where it shows (a bit of a part out on the far side
  of another, seen from outside) and the parts buried in others, each with where it is, the most visible first,
  so an agent or a person can refine a solid part by part. A part merely set into another is not reported.
- **Glued buildings stand still:** a glued building's fixed body is static in Godot (a castle on its rock does
  not topple; its doors still hang on it, `construct_joints.gd` joins to static bodies too). All 28 gallery
  constructs of the time export glued with every joint made.
- **Kits of buildings go up from the ground:** in a building what starts lower holds what starts higher.
- **Kits closer to a real model kit:** pieces true to the construct's shapes (each
  surface snapped back onto its parts', untrimmed solids exact); repeated sub-assemblies one step done that many
  times; a 3D guide with the instructions big at the top and lines to the pieces, the controls at the bottom,
  what is built barely dimmed; a booklet with a cover, the paints, plates drawn with each piece's real outline,
  and a card per step with pictures of the parts it needs.
- **Kits in the gallery:** four kits open in the browser, their steps in 3D and their booklets: the Yamaha CFX,
  Tompion's clock, the VW T1 Samba and an owner's Vespa GS 150 (`examples/kits.json`; `scripts/build_site.py`
  makes them with `construct kit`, `--no-kits` leaves them out), and their plates as release zips
  (`scripts/build_kit_zips.py`: `construct-kit-<slug>.zip`, the plates, booklet and 3D guide). The 3D guide no
  longer shows the construct's caption under its controls or its reading panel over the step card.
- **One construct, end to end:** [a longcase clock](docs/END-TO-END.md), built by DeepSeek V4.1 Flash in masterpiece
  mode through Hermes, taken through provenance, the solid, Blender, Godot, a film, FreeCAD, a print and a kit.
  What a first end-to-end run found, fixed: a merged kit piece is named for what its parts are together ("the
  door"); a clear piece stays clear whatever a colour map's catch-all says; the 3D guide frames the whole model
  below its instructions; both construct skills teach kits, kit-ready copies, true CAD shapes and glued pieces.
- **Found by the clock's walkthrough and a sweep of the whole gallery** (every example through check, fit,
  build, every export, FreeCAD, print, PrusaSlicer and kit): glass named only in a label (`"Glazed hood door"`)
  is a `check` warning, since the solid view, exports, prints and kits know glass by its id; an exact print's
  thickened surface that would touch itself (half-ribs meeting at a vault's pointed apex) goes through the
  voxels and stays watertight; a thin part merged into a kit piece no longer moves that piece first in the
  build; a kit merge that came out in pieces counts the bits too small to keep; a kit says how far it has got (a
  building's kit takes many minutes) and says "1 plate", not "1 plates"; FreeCAD stopping early (a crash on a
  busy machine) says how it ended rather than its launcher's copy of the environment; the headless browser that
  draws pictures and films waits to start and to answer on a busy machine, and says which it was; a view is
  centred on the object as it stands, pulled back so that an opened door still fits (it was centred on the
  door's swing). Two gallery parts that were glass only by their label are named so (Neuschwanstein's
  `conservatory-glass`, the Last Light's `lantern-room-glass`); Neuschwanstein's critic record now says, truly,
  that it judged the version before.
- **For everyday use, with no terminal:** Find your path gains an everyday group (a digital copy of something
  you own, a change to your home or garden, your vehicle, a part that is missing, a model kit of your own thing,
  showing someone what you mean), each with a page, an example and a message to copy, and [one
  page](docs/for/in-the-apps.md) on using Construct in the Claude app (Cowork) or the ChatGPT app (Codex), both
  tested. New examples from photos: an Eames Lounge Chair made in the Claude app, a Braun SK 4 with a
  replacement knob to print, a garden shed with a planned change, and a 1960 Vespa GS 150 (GPT-6.1 Sol) with its
  owner's parts told from the factory's.
- **Contact measured on the surfaces** (from a desk fan two models built, reported from use): a part held up
  only because its box reaches its support passed the audit, as did a heavy part carried by a wire-thin strut
  across a gap. `check` now follows support through the solids themselves: a part whose surface meets nothing
  held up is an `unsupported` error, a part carried only by something far thinner than itself a `thin-support`
  warning, each naming the part to rest it on and the gap; both in every mode, needing no vision. It found three
  such gaps in the gallery, now closed: the Aston Martin DB5's side vents and passenger door handle, which stood
  10 to 21 cm off its body, sit on it; the brass orrery's drive bearing reaches the drum (the mechanism above it
  hung in the gear deck's hole); and the James Webb film's sunshield hub reaches the bus (it stopped 22 cm above
  it).
- **Adapters:** [docs/ADAPTERS.md](docs/ADAPTERS.md) says what a construct holds, where an adapter reads it (the
  glTF, the compiled geometry, the scene) and the rules that keep one honest, with a tested template that writes
  a parts sheet and an STL per part ([hosts/adapter-template](hosts/adapter-template/construct_parts.py)).
- **Timeboxed mode:** masterpiece in two hours in all. The same rounds and stop rules, but the
  2-hour ceiling counts the critic's time with the author's (masterpiece counts only the author's,
  as before), so a slow critic means fewer rounds rather than a three-hour wait. `--mode timeboxed`
  or `mode: timeboxed`; the skill uses it only when asked. The published geometry schema knows it, and a test keeps the
  schema's tiers equal to the compiler's.
- **The gallery:** the Nissan Skyline GT-R R34 and the Volkswagen T1 Samba join it; its constructs are in the
  page's own flow (a scroller inside the page caught the wheel), and a construct set in a page takes the wheel
  only once it is clicked, so the page never stops scrolling under it.
- **Kits polished:** booklet drawings as a kit sheet draws them: shaded pieces with
  their outlines and no hidden lines, a lens's elements fanned out along its axis, many of one kind lifted
  together with one callout, small pieces on a big model drawn close; at the bench the 3D guide ghosts the model
  so far around the sub-assembly; copies closer than the kit can print apart are one piece (a whole keyboard, not
  blocks of random widths); every piece also on its own (`pieces/`) and `--only` to print a few again; a check for
  pieces held a hair away from what they are glued to; a big thin piece is no fragile detail; each booklet and
  the docs say that no kit has yet been built by a person. Any page: **T** hides the text printed on surfaces.
- **Kits a careful builder can finish (from a kit critic's review):** at the bench the 3D guide shows only the
  sub-assembly being built, close up, until it is fitted; slivers and long thin pieces that would chip or break
  (hinge leaves, a 1 mm base plate) are moulded with the piece they touch, as a kit does; a lens's ring, cell
  or button is no longer taken for clear plastic. The Leica M3's lens now has its fixed mount sleeve and a cell
  that seats each glass element, so nothing in it floats; the Sainte-Chapelle's turret lanterns are closed at
  the top, so their spires stand on them.
- **Three more kit rules from the car runs' critics:** glass goes into the last opaque part that frames it (a
  windscreen into the roof, not the nose before the roof is on); fragile pieces under 2 mm (chrome, trim, plates)
  go on in a last Details step; a moving part hangs by its largest piece (a lid, not its handle).
- **Kits glued and ordered as a kit designer would:** each piece onto the most firmly joined, more
  foundational piece (never a fixed part onto one that opens; a door's glass into the door); sub-assemblies
  built at the bench before they are fitted (glass into a shell before it meets the chassis, a wheel before
  it goes on), shells after the interior, doors hung last; clear pieces on plates of their own; a merge that
  came out in pieces highlights each piece's own lines. Found by two live runs' kit critics.
- **Kit booklets in colour and in 3D:** step pictures on paper, each new piece in its own colour with its
  number and paint chip, the target darker, bench work drawn alone; plates in each piece's paint; and
  `assembly.html`, the steps on the solid view in the kit's paints, pieces dropping into place, numbered.
- **Glued pieces:** `export --pieces glued` keeps what does not move as one body and gives each articulation
  chain a body of its own with its joint in its extras (pivot, axis, travel, the body it hangs on);
  `hosts/godot/construct_joints.gd` turns them into Godot hinges and sliders. A loose car slumped apart on a
  floor; the glued FJ62 settles within 2 cm and its tailgate falls open on its hinge to its limit.
- **S for solid:** every built page carries the construct's surfaces (packed: quantised positions, normals,
  each part's style and build phase); **S** or `?mode=solid` shows them lit like a modelling program, opening
  and building with the lines, coloured by provenance with **P**. Review writes `solid.png` and the critic
  sees it.
- **Smoother solids:** a solid compile (export, prints, kits, the solid view) passes lofts smoothly
  between their sections (monotone cubics: nothing swells past its neighbours) with rounder corners, and
  gives round tubes twice the sides; the hologram's lines are unchanged.
- **Exact prints without voxels:** `print --exact` gives open surfaces a true shell the wall thick and
  grows too-thin solids to the wall, in their own shape; only a surface that branches or folds still goes
  through the voxels. The R34 at 1:16 prints with no voxel parts (97 thousand triangles, not a million).
- **Plainer answers to files that cannot be read:** a missing or unreadable scene names the file and why
  (`print: cannot read scene.json: No such file or directory`, not `cannot read sheet: FileNotFoundError`),
  a scene nested thousands of brackets deep says so in every command, and `check` counts "1 problem".
- **A provenance note:** `authoring.provenance_note`, shown under the caption in the provenance view
  only. Seven gallery constructs made before 1.1 carry one saying where their shades understate their
  evidence (parts that do not cite what they were read from, traced parts never compared).

## 1.0.0 — 2026-10-27

Construct 1.0 takes a construct beyond the hologram: into Blender, game engines and the web as a
3D model with named parts and working joints, plain or finished, and, for a NetLogo model, a
recorded run drawn in time. The scene and geometry contract keeps its id, `construct/0.2`: 1.0
adds to it and changes nothing in it. [Release notes](docs/releases/v1.0.0.md).

- **Licence: Apache-2.0** from 1.0 (versions up to 0.3.0 stay MIT): as open as before, with the
  NOTICE file kept in every copy, no right to Construct's name, and a patent grant. The Blender
  add-on is GPL-3.0-or-later, as Blender's extensions platform requires.
- **3D export** ([EXPORT.md](docs/EXPORT.md)): `construct export scene.json --out model.glb|.obj`,
  the MCP tool `construct_export`, and a step in the skill.
  - glTF 2.0 (.glb): every part a named node under its stage, with its role, certainty and source;
    surfaces with smoothed normals and a material per role (or from `--materials map.json`); the
    line art as edges, thin tubes (`--wire tubes`) or nothing; the articulations as the `open`
    animation (and `open:<id>` for each), nested so a chain still rides; spin, swing and bob as
    the looping `idle` animation; each vertex's build phase as `_PHASE`.
  - OBJ with its MTL: the same surfaces and edges in one pose (`--pose`, `--frame z-up`).
  - The export reads a solid compile (`compile_scene(scene, solid=True)`), which keeps every
    shape's surfaces; the hologram's own compile is unchanged.
  - Checked against the compiler: every vertex of an opened joint or a spinning part lands where
    the compiler puts it, in a pure-Python glTF evaluator and in Blender 5.2's importer.
- **Construct for Blender** ([hosts/blender](hosts/blender/README.md)): an add-on (a Blender
  extension, 4.2 and later) built by `scripts/build_blender_extension.py`. File → Import →
  Construct reads a scene or a `.glb`; the construct gets three controls, **Build**, **Open** and
  **Light ↔ Metal**, plus the line thickness and an operator that keyframes a reveal. The controls
  are custom properties driving the joints, materials and line art, so a .blend works without the
  add-on. In Blender 5.2 the opened joints land exactly where the compiler puts them. The add-on
  is GPL-3.0-or-later (`hosts/blender/LICENSE`), as Blender's extensions platform requires of
  add-ons; its zip bundles the scene compiler and the export under their Apache-2.0 licence.
- **From light to metal** ([examples/light-to-metal](examples/light-to-metal/README.md)), the full
  pipeline in the gallery: four gallery constructs (the FJ62, the James Webb Space Telescope,
  the Revox A77 and the MiniFreak) as their exported files, lit live with three.js: a scan line
  from the hologram to the solid model, the build, the joints, an exploded view with each part's
  name, role, certainty and size, and a download of each file. The site build exports the files
  (`exports` in `examples/beyond.json`); a beyond card may name its own buttons.
- **Finished models:** a material map's rules take a `finish` (paint, brushed, chrome, wood, rubber,
  plastic, glass, light), exported with standard glTF extensions (clear coat, transmission and IOR,
  emissive strength) and kept in `extras.construct.finish`. The Blender add-on adds a **Plain ↔
  Finished** control, reads `<scene>.materials.json` beside a scene (or a map chosen on import),
  and makes wood, brushed metal and rubber procedural. The example page gains the same control and
  material maps for its four constructs; its hero shows the hologram, the plain model and the
  finished one in one Blender render.
- **Seams, not wireframes:** on the solid and finished model, a part's construction lines (the
  edges of its own surfaces) fade, faint on the plain model and gone on the finished one; parts
  drawn as lines (seams, creases, outlines) stay as seams. In the add-on and on the example page.
- **Fixed in the Blender add-on:** the line art's tubes rendered with Blender's default material
  (geometry made by a modifier carries none); each tone now has a node group that sets it.
- **Game-ready export:** `--merge` merges every part that does not move into one mesh per material
  (the FJ62 goes from about 300 draw calls to 27, its tailgate still opening); `--wire seams` makes
  tubes of the design lines only, in a dark seam material, for a finished model; surfaces carry
  box-projected texture coordinates (also in OBJ); a part named for its glazing gets glass, and
  glass also carries a translucent base colour for engines without transmission. Checked in
  Godot 4.7.2 (`CONSTRUCT_GODOT`).
- **The NetLogo bridge** ([NETLOGO.md](docs/NETLOGO.md)): `construct.nls`, a NetLogo include file that
  records a run (turtles, links, reporters, patch fields, the seed) as JSON Lines, streamed so a
  63,000-patch world records in seconds; `construct netlogo-instrument` adds it to a copy of a model
  with a headless experiment; `construct netlogo run.jsonl --view space-time|network-time|phase|field`
  draws the run as a construct, deterministically, every data part verified against the recording.
  It reproduces the Simple Viral Marketing example's run exactly. Three new examples: Flocking,
  Wolf Sheep Predation and Fire (each CC BY-NC-SA 3.0, like its model).
- **Art direction for a recorded run, with a data lock:** every scene the bridge draws carries a
  `data_lock` fact, the fingerprint of its data, and the audit (so `check` and `build`) refuses a
  scene whose data no longer matches it. `construct netlogo … --art art.json` adds an art-direction
  layer on top (title, views, a data part's label and look, milestones and callouts of its own,
  credited), never the data. The three examples are art-directed by Claude Opus 5.5, every
  milestone computed from the run; the gallery opens them with their labels on.
- **A new shape, `paths`:** up to 4,000 polylines in one part (a contract addition within 0.2).
- **Audit:** `no-surface` warns when a main or structural part is drawn only as lines, so it would
  be missing from a 3D export.
- **Fixed in the export:** a merged file whose stage had all its parts merged kept an empty list
  of children, which glTF forbids. Eleven exports (finished, merged, seam-only, tubes, open,
  plain, animated, a NetLogo run) now pass the Khronos glTF Validator with no errors or warnings.
- **Who it is for:** the README opens on what people make, for game developers, 3D artists, film
  and motion, educators and researchers, and museums, and the skills' descriptions name the 3D
  model and the NetLogo bridge.
- **The gallery in three parts:** the constructs and films in a compact scroller that moves with a
  click, then the full pipeline from hologram to finished model, then the recorded NetLogo models.

## 0.3.0 — 2026-10-24

- **Film mode** ([FILM.md](docs/FILM.md)): a construct can assemble across a whole track of
  music, and you can see the music in it.
  - `construct audio` measures a track per video frame: loudness, brightness, attacks
    (`onset`), the moments it changes section, and a voice stem if you have one. Each track is
    measured against its own range by default (`--scale fixed` keeps one fixed window).
  - `video --assembly S --audio features.json --sound track.wav` renders an assembly of S
    seconds with the track in the MP4. The build nearly pauses in quiet passages and surges in
    loud ones, the light swells and dims (60–140%), strong attacks flare the build front, and
    each new section starts a new stage of the construct. `--reactivity` (0..2, default 1) sets
    how strongly; 0 is an even build.
  - `--camera tour|steady|still` chooses the camera; a scene's own tour keeps its place in a
    longer assembly.
  - Scenes may set an assembly of up to 1200 seconds, with a `long-assembly` warning above 20.
  - The skill knows the film workflow, for requests like "a construct of X that assembles
    across this track".
  - Strictly optional: film mode is its own script (`viewer/film.js`), embedded only with
    `build --film` or a film option to `video`. Without it Construct writes exactly what 0.2.1
    wrote: the viewer is the 0.2.1 viewer, byte for byte, and `check`, `build`, `review` and
    `video` give identical files for stock examples.
  - An optional three.js loader for filmmakers ships in `construct_hologram/film/`.
- **Docs for people new to Construct:** [How a construct is made](docs/HOW-IT-IS-MADE.md) (with a
  construct improving round by round), [The Measured Light style](docs/STYLE.md) (with annotated
  pictures), [Troubleshooting](docs/TROUBLESHOOTING.md), a docs index with a short glossary, and
  release notes. USING is rewritten for users, and the contributor material moved to
  [DEVELOPMENT.md](docs/DEVELOPMENT.md).
- **A README in the house style**: a plain opening, the three most complex examples assembling,
  how it works as a flowchart, then install, quick start, modes, models and requirements.
- **Repository furniture:** a test workflow on every push and pull request, issue and pull
  request templates, and SECURITY.md.
- **The gallery's construct pages** are built without the round history, so no published page
  shows the round timeline, whatever its URL.
- **Tests that need a browser** now skip cleanly as a class when none is available (or with
  `HOLOGRAM_SKIP_CAPTURE=1`); before, the skip marker sat on a helper that compile-only tests
  also use.

## 0.2.1 — 2026-10-23

Construct 0.2.1 makes long runs pay off and makes the result easy to choose and to trust: three
modes, a masterpiece loop judged by an independent critic, drawing rules that keep constructs
detailed, and a gallery of 24 examples made by AI agents.

### Three modes, and the skill picks one

- **fast:** one pass with self-review, about 10 minutes (30 for a richer subject). For generic
  subjects, simple objects and quick requests; cheaper models such as DeepSeek V4.1 Flash do these well.
- **masterpiece:** rounds judged by an independent critic, each new version compared with the
  best so far. It stops after two rounds without a win, at 12 rounds, or after 2 hours of active
  work. For a named car, landmark or building whose likeness matters.
- **unbounded:** the same rounds without the cap or the time limit, only when you ask for it.
  The critic finds an improvement almost every round, so it can run for hours at a high token
  cost; every round is reported, so you can stop it at any time.
- When you name no mode, the skill picks one and tells you before it starts: which mode, why,
  roughly how long and what it costs, and how to switch. It never picks unbounded. A smaller
  model asked for a hard named subject says so and recommends GPT-6.1 Sol or Claude Opus 5.5.
- The old tier names still work: quick, standard and showcase are fast, masterpiece is
  masterpiece. `--mode`, `mode:` in a request, the MCP `construct_limits` tool and the Claude
  Code budget hook all accept them.

### The masterpiece loop (`construct rounds`)

- **One fresh critic a round, in three parts:** it judges the new version on its own, then
  picks the better of the new version and the best so far (unlabelled, in random order, from the
  same views, beside the references), then updates the list of open defects.
- **The pairwise pick decides.** A version that wins is kept and its regressions are repaired
  next; one that loses is reverted. Scores are recorded, but every score below 3 must name the
  defect that holds it back.
- **Small rounds:** at most four defects worked on per round, each edit tagged with the defect
  it addresses, so it is clear what helped.
- **What the renderer cannot draw** (hidden lines showing faintly through solids, tinted glass,
  an opening in a still) is known from the start and never sent back as work.
- **Fair timing:** active time is measured from the run folder's own activity; the critic's
  time is logged separately, and `rounds pause` marks a break.
- **A record you can read and resume:** a short report in chat after every round, `rounds.md`,
  a checkpoint per round, `rounds status` after any interruption, and the round timeline in
  `construct.html`.

### Drawing that reads

- **A drawing-craft guide** (`references/craft.md`): a line-weight hierarchy, dark fills under
  a faint contour wire, a sub-volume per feature, density where the identity lives, and a
  critic round answered by a refine pass, with excerpts from the strongest constructs.
- **Main surfaces keep their contour.** A body, roof or tower drawn as a flat dark shape reads
  as cardboard; `check` now warns `bare-surface`, and the critic is told that faint surface
  contours are form, not clutter.
- **Detail everywhere:** one clear object at full view, and something true to find in every
  region up close. A bare face or an empty corner is unfinished work.

### An independent critic, and likeness you can measure

- `construct critique` writes a packet for a fresh model (instructions, the request, an identity
  checklist, renders beside the reference photos) and records its answer bound to the scene's
  hash. Only the critic can call a construct "good" or "outstanding".
- `authoring.identity`: the features that make the subject itself, each mapped to the parts
  that build it.
- `construct compare` measures the construct's silhouette against a traced reference outline,
  and `construct loft-from-traces` builds a body from side, top and front traces.

### New shapes

- A `loft` shape and a `vehicle` archetype, so cars come out as cars; an architecture kit
  (`tower`, `roof`, `dormer`, `facade`, `battlements`, `buttress`), parabolic towers and ribbed
  `shell` roofs; measured terrain as a building's site; a cleaner globe from dense coastline data.

### Examples

- **24 example constructs** in `examples/`, each with its scene, a hero image, its mode and
  the model that made it, and a live gallery built from them (`scripts/build_site.py`). All of
  them build with this release.
- Six new skill examples drawn with the craft guide: a Leica M3, an open-reel tape recorder, a
  sea cliff at dusk, a Jackson Juggernaut ET7, a Porsche 911 (964) and the Sagrada Família.

### Fixes

- The packaged skills ship the examples and prompts that `critique`, `author` and `prompts`
  read; they crashed from an install before.
- `compare` leaves ornament out of the silhouette, fills a tyre drawn as a wire torus, and finds
  a plan trace drawn in any orientation.
- `check` warns when a car's outline is drawn with thin tubes (`tube-outline`) and when a run
  passes its review rounds (`tier-rounds`); an opt-in Claude Code hook enforces the limits.

## 0.2.0 — Construct (2026-10-19)

The first release as **Construct**, an independent MIT-licensed project.

- **Name and ids.** Skill, MCP server and command `construct`; Python distribution
  `construct-hologram`, import package `construct_hologram`. Contract `construct/0.2` with
  formats `construct-scene` v2, `construct-geometry` v2 and `construct-params` v1. The previous
  ids (`tessera.hologram/0.2`, `tessera-hologram`, `tessera-hologram-params`,
  `tessera-hologram-geometry`) are read for one release with a `legacy-format` warning and are
  never written.
- **Any-model authoring:** `construct author` drafts with any OpenAI-compatible endpoint, checks
  and repairs until clean (the key comes from an environment variable and is never stored).
- **"Construct" is the noun.** What Construct makes is a *construct* ("build a construct of a
  lighthouse"; "holographic" still describes the look). MCP tools are `construct_diagnose`,
  `construct_params_template`, `construct_expand_params` and `construct_compile`; the pre-release
  names `hologram_diagnose`, `hologram_params_template`, `hologram_expand_params` and
  `hologram_compile_scene` still answer for one release (unlisted). `build` writes
  `construct.html` (was `hologram.html`; `review` and `video` still read an old `hologram.html`).
  The tagline is "Holographic constructs any agent can build — from a description, honestly."
- **Research and effort, bounded.** Research is optional and decided by the request: none for
  a generic subject; for a concrete, named one, preferred whenever the model is unsure of its
  identity-defining shape — the maker's pages, specs and reference photos first, viewed and
  measured with vision (any model that can see, DeepSeek V4.1 Flash included), then authoring; the user can
  say "research: on/off". Three effort tiers — quick, standard (default), showcase — with
  wall-clock, check-round, review-round and research limits. The aim is genuinely good
  (an art-direction rubric in `references/review.md` and `prompts/vision-review.md`: silhouette,
  proportions, identity, depth, composition, assembly, motion, density, honesty); the run stops
  at whichever comes first, a "good" verdict or any limit, and delivers the best version so far.
  An optional `authoring` record (tier, research, sources, review rounds, outcome, next
  improvements) is validated, audited and carried into the geometry's provenance.
  Draft early: research takes at most 40% of the time and ends in a complete, valid scene saved
  to disk, improved in place after that; at 80% nothing new is added.
  `construct author` saves every new best valid draft at once and enforces the limits (`--tier`, `--vision` review rounds, `--max-seconds`,
  `--max-images`, `--max-total-tokens`, `--max-cost`); MCP hosts read them from
  `construct_limits`.
- **The review hero is the whole object.** `hero.png` is taken in the hero view's fitted
  framing with the camera held still (`?camera=still`), so a camera tour or drift can no longer
  crop it to a detail.
- **Measured globe.** A `globe` shape (longitude/latitude paths on a sphere, a graticule, glass
  faces) and `construct globe`, which draws GeoJSON coastlines the user supplies (Natural Earth,
  public domain) simplified only as far as the line budget needs, with the axis at the cited
  axial tilt and a slow spin, labelled MEASURED COASTLINES with its scale and data credit.
- **Terrain that looks its part.** Contours about three dozen levels deep with bold index
  contours on round heights (every 100 m at 50 m spacing); the ridgelines that fall from the
  summit traced from the data and lit as identity, with a summit marker; no survey grid on a
  massif or range; closer hero framing. `--dem` takes several tiles or a folder, reads only the
  area thinned to the sampling (twenty 2 m swissALTI3D tiles in about 5 s and 35 MB), reports the
  data's true extremes, and caps the grid at 100 cells per side so the output always fits the
  triangle budget.
- **Measured terrain.** A `terrain` shape (a heightfield of up to 128×128: contours, a survey
  grid, a skirt, glass) and `construct terrain`, which samples an ESRI ASCII grid or XYZ export
  the user supplies (LV95, UTM or degrees), scales it by the ladder (spot, site, valley, massif,
  range), drapes a GPX route, places markers and labels the construct MEASURED TERRAIN with its
  scale and data attribution; a hand-made relief is SKETCHED TERRAIN. Pulled forward from 0.3.
- **Likeness from references.** `construct trace` fits a traced outline (`construct-trace`,
  measured by a model that can see, from the user's photo or a web image viewed and never
  kept) to a documented dimension: an `extrude` profile, features in metres, a `reference_image`
  source, an `inferred` part. `construct trace-image` runs the vision step on any
  OpenAI-compatible vision model; `author --reference` attaches images. `shape-overclaim`
  warns when a free-form shape is verified without a drawing, measurement or dataset.
- **One house palette.** Every construct renders in the house palette whatever the model wrote:
  a scene's `presentation.style_hint` is ignored (warning `style-hint-ignored`). Only a person
  chooses another colour, through a host option (`build --palette`, `--identity`, or the viewer's
  `?palette=`). The examples no longer carry colour hints.
- **Legibility:** thin or small mass and structure parts get a minimum visual weight.
- **Docs:** README with pictures, `docs/ABOUT.md` (what it is, its credits, how
  to talk about it), `docs/USING.md` (every entry point, a worked example, costs and times),
  `docs/ARCHETYPES.md`, `docs/EVALUATION.md`, `CONTRIBUTING.md`; `scripts/docs_media.py` and
  `scripts/release_video.py` render the pictures and the release video.

## 0.2.0-pre — as hologram-studio (2026-10-19)

From the first live runs (Hermes with DeepSeek V4.1 Flash and GPT-6.1 Sol), which passed the audit with
visible defects:

- `detached`: a part whose real surfaces and segments come within 1% of the object's size of
  no other part (and not the ground) is flagged with its nearest part, beyond what bounding
  boxes can see (a shade floating off a diagonal arm). `floating: true` is the exception.
- `thin`: a mass or structure part thinner than 0.6% of the object's largest size (a tube, a
  curve, a long cylinder or box, a torus) gets a minimum radius.
- Both set the report's `needs_repair`, and lead `repair_text`, so the repair loop continues
  until they are fixed.
- `prompts/vision-review.md`: an optional self-review of `hero.png` against the request for
  models that can see images.
- Fixed in the examples by these checks: the jellyfish's oral arms now hang from the bell,
  the can has a lid under its tab, the lighthouse rail is detail, the organism starter's eye
  sits on its body.

First standalone release, extracted from the Tessera project's `hologram-skill` branch with its
history (`git subtree split` of `tools/hologram`: the toolkit's files only, one author).

- Relicensed under MIT by its author (previously Apache-2.0 inside Tessera).
- The product's name lives in `construct_hologram/product.py` and `pyproject.toml`.
- Layout: the package in `construct_hologram/`; the contract, README, licence and notices at the
  root. Removed: the Tessera branch's handoff and working notes and the v0.1
  `create-hologram` skill (superseded by `construct_hologram/skill`).
- Contract `construct/0.2` (accepted by Tessera, with the `open` view): scenes with
  facts and certainty, a closed shape vocabulary, roles, stages, periodic motion, one-shot
  articulations, labels from facts, artwork slots and masks, anchors, views; compiled
  geometry with `geometry.schema.json`.
- Diagnostics with JSON paths, codes, hints and `repair_text`; every problem in one round;
  placeholder values are unknown facts.
- The simple path: parametric archetypes for cases, books, guitars, a synth and vessels, with
  15 synthetic golden documents.
- Any-model prompts and `params.schema.json`; read-only v2 MCP tools; Hermes and Claude Code
  skill packages; a synthetic cross-model evaluation and its scorer.
- WebGL2 viewer: staged construction, idle life, articulations and the `open` view, labels
  set from facts, masks, provenance mode, reduced-motion still; headless review captures and
  video.

## 0.1.0

The construction-sheet prototype (`hologram.py`, `schema.json`, the v0.1 CLI and MCP tools),
kept as a legacy layer.
