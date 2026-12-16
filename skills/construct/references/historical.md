# Historical mode: then and now

Construct rebuilds a thing from its evidence, and says of every part how it is known. Historical mode adds
**when**: what stands today, what was there at a named date and is lost, what was rebuilt, and what came later.
It is for a ruin in two states (as the photographs show it today, and as it was built), and for a historic place
as it stands or as it stood at a named date.

A historical reconstruction is an evidence-shaded hypothesis, never the scholarly record. Each lost part names its
basis, each placement its source, and every number carries its error band.

**Historical constructs stay ordinary constructs.** The additions are optional keys; a historical construct opens
as Measured Light and solid, exports to glTF, OBJ, print, kit and FreeCAD, and places in worlds. Every export is
made of one period (by default the construct's default period, usually THEN): `--period now` makes the ruin.

This page goes through historical mode one step at a time, each with a picture and the commands to try it, on the
examples that ship: [the Parthenon](https://github.com/rtmandreyev/construct/tree/main/examples/parthenon-then-and-now),
a building as built in 432 BC and as it stands, and [Dresden's
Neumarkt](https://github.com/rtmandreyev/construct/tree/main/examples/worlds/dresden-neumarkt), a whole square around
1930 and in 2026. [The Temple of Apollo at
Corinth](https://github.com/rtmandreyev/construct/tree/main/examples/apollo-at-corinth-then-and-now) ships beside them.
The rules in full, for an agent or for anyone writing a scene by hand, are in the
[reference](#reference-the-rules-in-full) at the end. Everything here is implemented and tested
(`construct_hologram/test_history.py`); the grade cut-offs are provisional until the calibration runs (below).

In the commands below, `construct` is short for `python3 construct_hologram/cli.py` in a checkout of Construct.

- [What then and now is](#what-then-and-now-is)
- [1. Open the Parthenon as built](#1-open-the-parthenon-as-built)
- [2. Step to today](#2-step-to-today)
- [3. See how each part is known](#3-see-how-each-part-is-known)
- [4. Two readings of the lost roof](#4-two-readings-of-the-lost-roof)
- [5. The grade, and what holds it up](#5-the-grade-and-what-holds-it-up)
- [6. The order of evidence](#6-the-order-of-evidence)
- [7. The check against figures the build never saw](#7-the-check-against-figures-the-build-never-saw)
- [8. One period out](#8-one-period-out)
- [9. Dresden's Neumarkt: a measured place](#9-dresdens-neumarkt-a-measured-place)
- [10. Make your own](#10-make-your-own)
- [Reference: the rules in full](#reference-the-rules-in-full)

## What then and now is

<p align="center">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/examples/parthenon-then-and-now/blender-then.jpg" width="49%" alt="The Parthenon as built in 432 BC, in Blender: the whole peristyle, the pediments and the marble roof">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/examples/parthenon-then-and-now/blender-now.jpg" width="49%" alt="The Parthenon as it stands today from the same place: the colonnades with their gaps, no roof">
</p>
<p align="center"><sub>One construct, two periods: the Parthenon at THEN and at NOW from the same place, exported for each
period and rendered in Blender. The second picture is the first without the parts the scene marks lost.</sub></p>

A historical construct carries **periods** (THEN, NOW and any dated one between) and each part a **state** in time:
surviving, lost, restored or added later. A lost or restored part carries a **band**, how far its size and place may
be off. Where scholars disagree about what is lost, each reading is a named **hypothesis**, shown one at a time.
Every part still says how it is known, and the audit turns that into a **grade** for each period. When research held
figures back, `python3 ${HERMES_SKILL_DIR}/scripts/cli.py calibrate` checks the finished construct against them.

The Parthenon has 596 parts: 208 surviving, 334 lost, 43 restored in modern times and 11 added later. Two of them, as
the scene writes them:

```json
{"id": "col-w8", "label": "Peristyle Column W8", "certainty": {"size": "verified", "shape": "verified"},
 "history": {"state": "surviving", "periods": ["then", "now"], "sources": ["penrose1888", "ysma_qualitative"]}}
{"id": "col-s9-then", "label": "Peristyle Column S9 (THEN complete)", "certainty": {"size": "verified", "shape": "verified"},
 "history": {"state": "lost", "periods": ["then"], "band_m": 0.025, "sources": ["penrose1888"],
             "note": "Column truncated/lost in 1687 explosion; exact order dimensions measured from adjacent standing cols."}}
```

W8 stands today and is measured; S9 fell in 1687, and its size is known from the columns beside it, to 2.5 cm.

## 1. Open the Parthenon as built

<p align="center"><img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-then.png" width="95%" alt="The Parthenon's construct page at THEN: the temple whole in lines of light, the period buttons As built and Today, the grade Mostly documented in the corner, the caption naming the period and the roof reading shown"></p>

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py build examples/parthenon-then-and-now/scene.json --out out/parthenon
```

Open `out/parthenon/construct.html`. It opens on one clean model: its default period, THEN (432 BC), under its
default reading of the roof, whole and readable. Every part is drawn in the ordinary Measured Light look, whatever its
period or grade; uncertainty stays quiet until you ask for it. The caption names the period and the reading shown,
and the grade in the corner is the one the audit computed for this period, never the scene's own claim.

## 2. Step to today

<p align="center">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-now.png" width="49%" alt="The same page and camera at NOW: the ruin, the colonnades with their gaps, no roof, the cella walls mostly gone">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-ghosts.png" width="49%" alt="NOW with GHOSTS on: what is lost drawn faintly, dotted, around the standing ruin">
</p>
<p align="center"><sub>Left, NOW from the same camera: the lost parts have sunk to their footprints and dissolved. Right,
NOW with GHOSTS on: what is lost stays faintly in view.</sub></p>

Press **N**, or click **Today**. The lost parts drift down to their footprints and dissolve, and the camera stays
where you left it, so what changes is only what was lost. **N** again goes back: their footprints trace in light,
then they rise and lock into place. **GHOSTS** keeps what is lost faintly in view in NOW.

The same from the address, for a link or a host: `construct.html?period=now` opens on the ruin, and
`construct.html?period=now&ghosts=1` with the ghosts. A view named after a period opens on it: the Parthenon's views
`now`, `now-west` and `now-south` show the ruin, the others the temple as built.

## 3. See how each part is known

<p align="center"><img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-provenance.png" width="95%" alt="The Parthenon at THEN in the provenance view: standing parts solid, lost parts dashed, the reconstructed roof dotted, parts known by analogy in chartreuse, and the legend counting each"></p>

Press **P**. Each part takes its colour from how it is known (by analogy is chartreuse, deeper the closer its
comparable) and archaeology's line convention: solid standing, dashed lost or restored, dotted conjectural, later
additions thin and fading, what is lost in a cooler ghost light. Hover a part for one line about it: its name, its
state, how it is known and its band.

Here: the standing columns are solid; S9, lost in 1687 and sized from its neighbours, is dashed; the roof, of which
nothing survives, is dotted. A lost part is never verified by a photograph: a photograph shows it, it does not
measure it.

## 4. Two readings of the lost roof

<p align="center">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-roof-continuous.png" width="49%" alt="The Parthenon from above at THEN under the continuous pitched roof, the default reading">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-roof-hypaethral.png" width="49%" alt="The same view under the hypaethral reading: an open light well over the middle of the cella, the rest of the temple unchanged">
</p>
<p align="center"><sub>Left, the continuous pitched roof (moderate confidence, the default); right, the hypaethral light
well after Fergusson (low confidence). Only the roof's own parts change.</sub></p>

What covered the cella is lost, and the sources disagree. The scene holds both readings as hypotheses, each naming
its sources and its confidence:

```json
"hypotheses": [
  {"id": "continuous-roof", "label": "Continuous Pitched Timber-Marble Roof (standard)",
   "sources": ["penrose1888", "michaelis1871"], "confidence": "moderate"},
  {"id": "hypaethral-clerestory", "label": "Hypaethral / Clerestory Light-Well Roof (Fergusson)",
   "sources": ["penrose1888", "michaelis1871"], "confidence": "low"}],
"default_hypothesis": "continuous-roof"
```

Press **H** to switch, or open `construct.html?hypothesis=hypaethral-clerestory`. Readings are never drawn over each
other, and switching never touches the common evidence: what survives belongs to every reading by definition. Each
roof part names its one hypothesis (`"history": {"state": "lost", "hypothesis": "continuous-roof", ...}`).

## 5. The grade, and what holds it up

<p align="center">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-grade.png" width="49%" alt="The grade opened on the Parthenon's page at THEN: Mostly documented, its bars for identity, size and shape, the claimed grade beside it">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-source-lens.png" width="49%" alt="The source lens: the pointer on Penrose 1888, every part it supports lit, and its share of what is built"></p>
<p align="center"><sub>Left, the grade opened to its bars; right, the source lens on Penrose's survey of 1888.</sub></p>

Click the grade. It opens to its bars per axis, with the grade the scene claims beside it. The audit computes it for
each period, and `python3 ${HERMES_SKILL_DIR}/scripts/cli.py check` and `python3 ${HERMES_SKILL_DIR}/scripts/cli.py explain` print the same:

```
Classical Completion (c. 432 BC): Mostly documented (0.71 of 1; identity 0.89, size 0.64, shape 0.59)
Ruin / restoration (2019-21 photo evidence): Well documented (0.93 of 1; identity 1.00, size 0.90, shape 0.89)
```

The ruin is better known than the temple as built: most of what stands today is surveyed, while the roof and much of
the cella are reconstructed. The scene claims "Mostly documented" for THEN and "Well documented" for NOW, and the
audit agrees. Had it claimed more, or less, the check would fail (`overclaim`, `underclaim`).

Below the bars is the **source lens**: hover a source and everything it supports lights up, with its share
("supports 42% of what is built"; in a world, "holds 31% of positions").

## 6. The order of evidence

<p align="center"><img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/parthenon-evidence-order.png" width="95%" alt="The Parthenon assembling in the order of evidence: the surviving stylobate and columns drawn, the lost parts not yet, the step named in the corner"></p>

Press **R** to replay the assembly. A building with a history assembles in structural order by default, bottom up,
nothing before what holds it. Press **E** for the order of evidence: the construct builds from what survives, through
what is measured, traced and inferred, to what is illustrative, and names each step as it builds. **E** switches
between the order of evidence and the build order; in the address, `?order=evidence` or `?order=build`.

## 7. The check against figures the build never saw

Before the build, the research set figures aside: column heights and diameters, spacings, the architrave, the cella
frieze, the curvature, how many columns stand today. A separate agent, never the builder, extracted them;
`python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier import` held them out of the build input, and `python3 ${HERMES_SKILL_DIR}/scripts/cli.py calibrate` measured the frozen construct
against them through a map written before the result was seen. The example ships that result
(`ground-truth/calibration.json`) and its map; the held-out material itself never ships.

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py explain examples/parthenon-then-and-now/scene.json \
  --calibration examples/parthenon-then-and-now/ground-truth/calibration.json \
  --questions examples/parthenon-then-and-now/dossier/open_questions.md \
  --import-report examples/parthenon-then-and-now/build/import-report.json \
  --defects examples/parthenon-then-and-now/defects.md
```

The report says how sure each period is and why, then the check, each figure with its blindness and lineage:

```
10 of 12 checks fall inside the construct's bands (83%).
Blind: 7 of 9 checked inside the bands; 6 not checked.
Non-blind: 3 of 3 checked inside the bands.
- peristyle-column-height (...): the source gives 10.435 m, the construct 10.44321 m (0.00821 m off;
  band ±0.025 m (construct 0.01 + truth tolerance 0.015)): inside.
- architrave-height (...): the source gives 1.35 m, the construct 1.3994 m (0.0494 m off;
  band ±0.02 m (construct 0.005 + truth tolerance 0.015)): outside.
```

Read it in this order: the figures the build never saw (blind) apart from those it had (non-blind), then each figure
outside its band, said as it fell, then those not checked because the construct does not build what they measure.
The two outside here are the architrave's height and the number of peristyle columns standing today (42; the
construct has 41). A failed check is reported, never fixed by retuning. Then come the known fit defects with their
reasons and the open questions. Corinth's report says instead that it has **no independent check**, and why.

`python3 ${HERMES_SKILL_DIR}/scripts/cli.py explain` writes `metrics.json` and `metrics.html` into the project's folder: run it in a copy
(`cp -R examples/parthenon-then-and-now my-parthenon`) to keep the example clean.

## 8. One period out

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py export examples/parthenon-then-and-now/scene.json --period now --out out/parthenon-ruin.glb
python3 ${HERMES_SKILL_DIR}/scripts/cli.py period examples/parthenon-then-and-now/scene.json --period now --out out/parthenon-now.json
```

Every export is one period and one hypothesis (`--hypothesis`), as ordinary geometry: glTF, OBJ, print, kit,
FreeCAD. A glTF carries the history as attributes: each part's state, periods, band and analogy in its node's
extras, and on the root the period and hypothesis the file is. The Blender stills on this page are those exports,
finished with the construct's own material map.

## 9. Dresden's Neumarkt: a measured place

<p align="center">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/examples/worlds/dresden-neumarkt/blender-then-square.jpg" width="49%" alt="Dresden's Neumarkt around 1930 from high over the south-west, in Blender">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/examples/worlds/dresden-neumarkt/blender-now-square.jpg" width="49%" alt="The same square in 2026 from the same place: the rebuilt church and houses, the Hilton on the north side">
</p>
<p align="center"><sub>THEN (around 1930) and NOW (2026), the world's <code>then-square</code> and <code>now-square</code>
views, in Blender. Switch the period and the houses that went or came change.</sub></p>

A place then and now is a world, and always a **measured world**: 33 constructs, each its own historical construct,
on footprints from the Saxon land survey's open cadastre (GeoSN ALKIS) and ground from its 1 m terrain model. It was
made by Gemini 4 Hydrogen, a small model, almost entirely; it is less detailed than the photographs and close where it
was measured ([the example](https://github.com/rtmandreyev/construct/tree/main/examples/worlds/dresden-neumarkt)).

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py build examples/worlds/dresden-neumarkt/world.json --out out/dresden --pieces
python3 -m http.server -d out/dresden/site 8000     # then open http://localhost:8000/
```

<p align="center"><img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/dresden-footprints.png" width="95%" alt="Dresden's Neumarkt from directly above at THEN on its page: every building drawn on its footprint around the open square, the round plan of the Frauenkirche in the middle, the terrain's contour lines around them, the saved views listed along the top and the caption naming the terrain model and the surveyed footprints"></p>

**Where each building stands, and how that is known.** Every placement carries its provenance: a tier, and a
certainty, a source and a band for its position, orientation and footprint. The page draws each footprint on the
ground: solid where surveyed, dashed where traced, dotted where placed from photographs (the three are told apart only
close up; from above the whole square, as in the picture, the outlines look alike). The Frauenkirche's is
surveyed, to 0.3 m; Neumarkt 10, lost in 1945 and not rebuilt, is placed from the pre-war street layout, to 1.5 m:

```json
{"id": "frauenkirche", "construct": "constructs/frauenkirche-dresden/scene.json", "ground": {"on": "neumarkt-ground"},
 "provenance": {"tier": "landmark",
   "position": {"certainty": "verified", "source": "geosn-alkis", "band_m": 0.3},
   "footprint": {"certainty": "verified", "source": "geosn-alkis", "band_m": 0.3}}}
{"id": "neumarkt-10", "construct": "constructs/neumarkt-10/scene.json", "periods": ["then"],
 "provenance": {"tier": "fabric", "position": {"certainty": "inferred", "source": "city-stadt-rom", "band_m": 1.5}}}
```

<p align="center">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/dresden-then.png" width="49%" alt="Dresden's Neumarkt on its page at THEN, the view Then Juedenhof looking E (1939): the Frauenkirche's dome behind the houses, a fountain in front, a sign on a roof at the left, the period buttons and the saved views along the top">
  <img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/dresden-now.png" width="49%" alt="The world at NOW, the view Now Juedenhof and Friedensbrunnen (2024): the rebuilt Frauenkirche, the Friedensbrunnen in front, the rebuilt houses at the right">
</p>
<p align="center"><sub>Two of the world's saved views on its page, each matched to a photograph of its own date: THEN from
the Jüdenhof as in 1939 (<code>then-juedenhof</code>), NOW from the Jüdenhof as in 2024 (<code>now-juedenhof</code>).
They are two cameras, not one.</sub></p>

**The world's period drives each construct's own.** THEN and NOW switch the whole square: a placement that stands in
one period only (`"periods": ["then"]`) comes and goes, and each placed construct shows its own matching period: the
Frauenkirche as it stood around 1930 or as rebuilt. On the page every part is drawn in the same Measured Light look in
both periods; the stone's colours (dark in 1930, pale new sandstone today) show in the exports, as in the Blender
stills above. Its saved views are named by period and by the photograph each was matched to (`then-juedenhof` for
1939, `now-juedenhof` for 2024).

**Checked the same way.** `python3 ${HERMES_SKILL_DIR}/scripts/cli.py check examples/worlds/dresden-neumarkt/world.json` checks every member in place,
the world's own measure per period and its claimed grade; `python3 ${HERMES_SKILL_DIR}/scripts/cli.py explain world.json` writes the world's report.
Six figures were held back from Dresden's build, and it came out at 0 of 6 within band. That stays recorded as it was
run, and what it showed became [three rules](#three-rules-adopted-after-dresden-owner-2026-11-13).

## 10. Make your own

<p align="center"><img src="https://raw.githubusercontent.com/rtmandreyev/construct/main/docs/media/historical/hermes-then-and-now.png" width="80%" alt="The Parthenon's project view in Hermes Desktop: its two periods (Classical Completion, c. 432 BC, and Ruin / restoration, 2019-21), Evidence board, Check and Report, and 10 of 12 within band"></p>

Ask your agent: "make me a then and now of …", or `/construct then-and-now <it>` in Hermes. A then and now is planned
with its honest cost (typically 2 to 4 active hours, possibly across usage windows), in masterpiece rounds, and
follows the six steps of the [checklist](#then-and-now-checklist-all-hosts-including-film): plan and agree the budget;
research the dossier; pre-register and seal the held-out figures with a separate extraction agent; import, build THEN
and NOW and run the rounds; freeze the map, then check; explain and deliver. **fast** is offered as a stated draft:
every step and the check still apply, only the rounds go.

In Hermes, the Constructs page lists the Parthenon and Corinth under **Shipped constructs to start from**, marked
**Then & Now**: **Open** copies one in with everything its board reads, and its project view has **As built** and
**Today**, **Evidence board**, **Check** and **Report**. What the construct stands on, source by source, is the
[evidence board](https://github.com/rtmandreyev/construct/blob/main/docs/BOARD.md):

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py board examples/parthenon-then-and-now --out out/parthenon-board.html
```

Each example's folder is a project: copy it and work in the copy. The walkthrough of everything new in 1.4 is
[What's new in 1.4](https://github.com/rtmandreyev/construct/blob/main/docs/NEW-IN-1.4.md#2-the-parthenon-then-and-now-and-corinth).

## Reference: the rules in full

Everything an agent, or anyone writing a scene by hand, needs to make one: the procedure, the format, what the audit
computes, the check and the page.

### Then-and-now checklist (all hosts, including film)

This is the canonical procedure; skills, prompts and adapters carry short reminders and link here (shipped as
`references/historical.md`). Follow these six steps in order and report which were completed. A historical world
is always a measured world, each building its own historical construct, with placement provenance. A film is a
presentation of the same checked reconstruction, not an exemption from this procedure.

1. **Plan and agree the budget.** Name the subject, the THEN date and NOW, minimal context, measured research,
   masterpiece rounds (up to 12 and the time ceiling, with the masterpiece floor), the independent source pair
   to seek and the cost (typically 2–4 active hours, possibly across usage windows). Wait for the user's go unless
   already given. Offer fast as an explicitly labelled draft: every step and the check still apply, only rounds go.
2. **Research the build dossier.** Prefer excavation/survey reports, measured plans, sections and open data before
   photographs; record sources, rights, dates, dimensions, reading tolerances, endpoints and open questions.
   Research every photograph, drawing and postcard of the subject you can find, without asking and without a
   licence filter, saved with `python3 ${HERMES_SKILL_DIR}/scripts/cli.py fetch <url> --into <project>`, which puts each in `dossier/photos/` and
   writes its `credits.json` entry (the source URL, when, its hash); add the date and licence when the page states
   them, never an entry of your own. Prefer the one dated nearest THEN. Save every page a figure is read from the
   same way (a text snapshot in `dossier/pages/`) and quote the sentence or table row that prints it. Licences are enforced only where something is published. Inspect every build source's citations for the held-out publication, including
   tables, notes, quoted figures and a common earlier plan. Audit contamination per key, not just per publication.
3. **Pre-register and seal the extraction.** Choose the held-out source by identity before the builder sees its
   values. Save `ground-truth/preregistration.md`: source pair and lineage, check keys, endpoints, measurement
   definitions, proposed bands and exclusions, timestamp, builder identity and extractor identity. A **separate
   extraction agent**, never the builder, reads the held-out publication, writes `dossier/ground_truth.json`,
   runs `dossier import ... --build build/ --holdout heldout/holdout.json`, and checks the split. Raw held-out material (the held-out publication, its PDFs and scans) goes under `heldout/` only, never in `dossier/`, which the builder reads; `dossier import` and `dossier check` warn when it is there. Its handoff gives
   only paths, check keys, counts, contamination flags and diagnostics, **never held-out values**, previews or
   excerpts. The builder never writes or reads truth values, the unsplit dossier, or `heldout/` while building;
   it reads only the sanitized `build/` inputs and a value-free check manifest. A host without separate agents
   must ask another person to perform extraction (or report no blind check), not simulate a separate identity in
   the builder's conversation. Import is a splitter, not itself a seal if the builder already saw the input.
4. **Import, build THEN and NOW, and run the rounds.** Build only from sanitized inputs, grade size and shape
   separately at the strongest supported level, and carry sources and bands per part. NOW is the actual ruin,
   including losses, fallen blocks and exposed foundations, not an intact slab. Show both periods, check fit,
   and use one fresh independent critic per round until the stop rules. Two no-win rounds do not stop a
   masterpiece below its floor; the cap and time ceiling still do. On validator rejection, use the critic-repair
   rule below. Pause and resume at usage limits rather than calling an unfinished run done.
5. **Freeze the map, then check.** Write `ground-truth/map.json` from the value-free manifest before `calibrate`:
   name endpoints and periods; explicitly mark unbuilt spans. Freeze the scene, bands and map before unsealing.
   Run `calibrate ... --json ground-truth/calibration.json` only at the check step. Never retune the construct
   or bands to make held-out figures pass. Report blind, non-blind and unknown-status keys separately, plus
   lineage, unmapped and deliberately unbuilt checks. Without a usable held-out source, record why with
   `--no-holdout`; label comparisons with build values consistency checks, never independent validation.
6. **Explain and deliver.** Run `explain` with calibration, import report, open questions and reasons for any
   remaining fit defects; include each period's grade, the blind and non-blind results, lineage, unknowns and
   which checklist steps were done. State that a reconstruction is an evidence-shaded hypothesis, not the
   scholarly record. Deliver after a stop rule; an earlier stop is a draft with open defects. Film/export only
   the selected period and keep its provenance and uncertainty in the accompanying report.

#### Sealing, contamination and dated addenda

The extractor checks every build source's citations against the held-out publication. A citation alone is not
proof every key is contaminated: identify the quoted or derived keys. Put those figures aside **before the
builder reads them** (also remove derivative notes, dimensions and geometry). If the builder already read a
quoted figure, used it, or cannot establish that it was excluded, record loss of blindness for that key. A later
exclusion cannot make an exposed key blind again. Indirect exposure counts just like reading the held-out book.
A source relationship and builder exposure are different facts: an unseen check may be blind yet share an
original plan with the build; it must not then be described as independent.

Keep pre-registration append-only. **Dated addenda** are allowed: each gives an ISO-8601 timestamp, author,
affected keys, change, reason, and whether it was made before or after exposure to held-out values. Preserve the
original registration and earlier results. A post-exposure addendum labels the affected result exploratory or
non-blind; it never retroactively widens a band or rewrites the registered claim. Record accidental exposure as
soon as it happens, even mid-build.

#### Per-check blindness and lineage metadata (implementation contract)

The extractor puts metadata on each entry of `ground_truth.json`'s `checks`; dossier import must preserve it in
`heldout/holdout.json`, and calibration must copy it to each result for `explain`. It is check metadata, not a
scene fact or an import grade. Example (illustrative placeholders, not a measured result):

```json
{"key": "lower-diameter", "value": 1.0, "unit": "m", "tolerance": 0.01,
 "source": "heldout-survey", "blind": true,
 "blind_reason": "Builder used only the sanitized dossier; no quoted value was exposed",
 "lineage": "The survey re-measured this diameter; no shared measurement identified"}
```

- `blind`: JSON boolean; `true` only when the builder never saw the held-out or quoted/derived value before
  freezing the build and map. `false` means non-blind. Missing or invalid status is **unknown**, never silently
  promoted to blind for legacy checks. Report unknown separately from explicit non-blind keys.
- `blind_reason`: nonempty text explaining the exposure or the sealing basis per key. Record the citing build
  source and affected figure when exposure occurred. This explanation must not disclose the value to the builder.
- `lineage`: text naming the relationship between build and check sources (independent re-measurement, shared
  original plan, quotation, or unknown), including the earlier source's identity where known. Missing lineage is
  unknown, never the word "independent" by default. For example, a Staïs plate derived from Dörpfeld's plan is a
  shared-origin comparison even if the builder never opened Staïs.

`calibrate` and `explain` must keep inside/checked totals for **blind**, **non-blind**, and **unknown** groups
separate (not just an aggregate 5/5). List each check's status, reason and lineage beside the numerical result;
consistency checks are not independent validation. Neither blindness nor independence is inferred from a
successful numerical match. The source pair, timestamps and dated addenda stay in the registration record.

#### Critic-repair rule (all rounds hosts)

When `rounds record` or `--dry-run` rejects a critic answer (for example, a score below 3 without a defect of
that criterion), relay **only the validator's message to the same critic, once**. The critic may correct its own
answer using the unchanged sealed packet. Do not suggest a score, defect, fix or desired verdict, edit the
answer yourself, or change the scene/packet to cure the answer. If the retry is rejected too, discard that
unrecorded answer and give the unchanged packet to a **fresh critic** with no earlier answer or author commentary.
If the original critic is unavailable, use a fresh critic directly; never impersonate its retry. Packet-integrity
errors require restoring or regenerating a valid packet, not coaching a critic around the validator. A recorded
verdict is never rewritten.

### What a historical construct adds

#### Periods

```json
"history": {
  "periods": [
    {"id": "then", "label": "As built", "date": "c. 540 BC", "kind": "then"},
    {"id": "roman", "label": "Roman Corinth", "date": "after 44 BC", "kind": "between"},
    {"id": "now", "label": "Today", "date": "2026", "kind": "now"}],
  "built": "c. 570-540 BC",
  "default": "then",
  "claim": {"then": "Partly reconstructed", "now": "Well documented"}
}
```

- Periods run earliest first; NOW, when named, is last and is always what physically survives or can be observed
  today. At most one THEN (the named date of the reconstruction) and one NOW; any number of dated periods between.
- A `then` or `between` period names its date in words a reader and the checker both read: "c. 540 BC",
  "1773", "1726-1743", "after 44 BC".
- `built` is when the thing was built; a world dated before it flags the placement (below).
- `claim` is the grade the construct claims, one for all periods or one per period. The audit checks it against
  the grade it computes (below), both ways.

#### Each part in time

```json
{"id": "column-lost", "certainty": {"size": "analogy", "shape": "analogy"},
 "analogy": {"of": "column-standing", "strength": "same_building"},
 "history": {"state": "lost", "band_m": 0.03}}
```

Every part of a historical construct says how it stands in time (`history.state`):

| State | Means | Present in |
| --- | --- | --- |
| `surviving` | seen in the photographs or recorded as standing | every period |
| `lost` | there at the named date, gone today: reconstructed | every period but NOW |
| `restored` | a modern anastylosis or rebuild, said so | NOW (list it: `periods: ["now"]`) |
| `later` | added after the named date | every period after the first |

A part may list its periods instead (`history.periods`), for a part that came and went (a Roman addition lost
since). The checker holds the list to the state: a lost part is never in NOW, a surviving or restored one always
is, a later one never in the first period.

- **Error bands.** A lost or restored part carries `band_m`: how far its size and place may be off, from its
  source's precision ("traced from the 1773 plan, ±0.4 m" is `0.4`). Bands replace disclaimers. A surviving part
  may carry one too; without it, the check uses the bands of the dimensions in its `basis`.
- **Further sources.** `history.sources` lists sources beyond the part's own `source` and its basis facts': a
  reconstruction resting on several indirect sources says which.
- **Scholars who disagree.** `history.alternatives` names the alternative and its source
  (`[{"source": "dinsmoor-1950", "note": "a lower pitch from the cornice blocks"}]`). Where the disagreement is a
  different part, it is a competing hypothesis (below).
- **A lost part is never verified by a photograph.** A photograph shows a lost part; it does not measure it.

#### By analogy: a certainty on either axis

`analogy` joins `verified | user_supplied | traced | inferred | decorative`, on either axis (size, shape). The part
names its comparable and how close it is:

```json
"analogy": {"of": "column-standing", "strength": "same_building"}
```

- `of`: a surviving part of the same construct, or a source (kind `analogy` for a comparable building).
- `strength`: `same_building` (strongest), `same_site` (the same site or period), `type` (the general type).
- The comparable is itself what survives or is documented: an analogy of a reconstruction is refused.
- Corinth: 7 of 38 columns stand, so a lost column's size and shape are by analogy, same building. The lost roof's
  size is traced (its span fixed by the foundations on the excavation plan); its shape is by analogy, Archaic Doric
  type: `{"size": "traced", "shape": "analogy"}`.

Analogy works in any construct, historical or not.

#### Competing hypotheses

```json
"history": {
  "hypotheses": [
    {"id": "dinsmoor", "label": "Low pediment", "sources": ["dinsmoor-1950"], "confidence": "high"},
    {"id": "robinson", "label": "Steeper pediment", "sources": ["robinson-1976"], "confidence": "moderate"}],
  "default_hypothesis": "dinsmoor"}
```

A part common to every hypothesis (the evidence base) names none; a competing part names its one hypothesis in
`history.hypothesis`. What survives is common evidence by definition: only a lost or later part competes.
Switching hypotheses never touches the common parts (tested). Each hypothesis names the sources it rests on and its
`confidence` (`high | moderate | low`); every hypothesis has at least one part of its own, and one hypothesis alone
is refused (there is nothing to compete with).

#### Sources and facts

Historical evidence adds three source kinds to Construct's own: `report` (an archaeological or survey report),
`reconstruction` (a scholar's reconstruction: cited as an interpretation, never proof) and `analogy` (a surviving
comparable). A source may carry its `date`, its `licence`, a `credit` line and its short citation `cite` ("Powell
1905"). A fact may carry its `tolerance` (in its unit: the stated precision, or half the spread between sources), its
`date`, and the research step's plain words for the [evidence board](https://github.com/rtmandreyev/construct/blob/main/docs/BOARD.md): `label`, what is measured, the same
for every publication of it ("Stylobate length"), and `about`, the part or group it is about ("platform"). The
research dossiers are written in exactly this format, so they drop into a construct unchanged. Each line of
`dossier/open_questions.md` is written `- [about] A plain question? Where it stands, naming the sources.`

### What the audit computes

#### The seven-step epistemic order

Each part's rank, from its state, certainty, sources and band:

1. surviving present-day geometry (`surviving`);
2. directly measured or documented historical evidence (both axes `verified` or `user_supplied`);
3. high-confidence reconstruction: traced, with a tight band (within 5% of the part's largest size);
4. reconstruction supported by several indirect sources (traced with a wider band; or inferred from two or more
   sources). The sources counted are the part's own, its `history.sources`, its analogy's, and those of the facts
   in its `basis`; a source counted only through a basis fact is listed in the compiled part as `via_basis`
   (`{source, fact}`), so a rank it raises is never hidden;
5. by analogy (the weaker axis is `analogy`);
6. lower-confidence inference (inferred, from one source or a stated fact);
7. illustrative or design-dependent (decorative, or designed with nothing cited).

A then-and-now building (a scene with a `history`) defaults to structural assembly: bottom-up part-base tiers
finish columns before starting their entablature, independent of certainty, and a part hung from a higher support
comes right after its support, so nothing shows before what holds it. Every scene without a history keeps its
authored stages (`build`, as in 1.3), and a then-and-now subject that is not a building defaults to `evidence`. Set
`animation.assembly.order` to `structural`, `evidence` (the epistemic narrative), or `build` (authored stages).
`stage-order` judges the authored stages, and the glTF and FreeCAD stage groups are the authored stages, whatever the
order. Evidence ranks remain visible in provenance regardless of build order.
`geometry.history.parts[id]` carries each part's state, periods, rank and sources.

#### The evidence measure and its grade

The measure is computed by the audit, never claimed by the model. For each period (and the default hypothesis):

- each part scores on three axes: **identity** (that it was there: 1 for what survives, 0.85 for a lost part a
  source documents, its analogy's strength, else its inferred shade), **size** and **shape** (by its certainty on
  that axis: verified 1, user-supplied 0.9, traced 0.75 (0.8 checked), analogy 0.65 / 0.5 / 0.35 by strength,
  inferred 0.4 / 0.3 / 0.2 / 0.1 by shade, decorative 0);
- Mark surroundings such as headland, terrain and water with part-level `context: true`. The subject and its
  context have separate volume floors, evidence measures and tiny/thin scales. Context remains drawn and can
  support the subject, but never dilutes its grade. The audit and report label context separately.
- each axis is the mean over the subject parts **weighted by built volume** (each copy's box, every side at least 2% of the
  subject's largest size so thin plates count);
- a world adds **position**: each placement's position certainty (verified 1, traced 0.75, inferred 0.3, unstated
  0.1), weighted by the volume it holds;
- the grade comes from the mean of the axes:

| Grade | Mean of the axes |
| --- | --- |
| Well documented | 0.75 and above |
| Mostly documented | 0.55 to 0.75 |
| Partly reconstructed | 0.35 to 0.55 |
| Mostly reconstructed | below 0.35 |

**The cut-offs are provisional.** The spec sets them from the calibration runs (each test site checked against its
ground truth: the bands are right when the truth falls inside them most of the time); these starting values are
what the first runs are measured against, and will move with them.

A ruin has a measure per period: the surviving state and the as-built state. `python3 ${HERMES_SKILL_DIR}/scripts/cli.py check` prints them (here
for the small test ruin in `test_history.py`, whose surviving stylobate and columns are measured):

```
evidence measure, then: Well documented (0.78; identity 0.88, size 0.83, shape 0.64)
evidence measure, now: Well documented (1.00; identity 1.00, size 1.00, shape 1.00)
```

#### Over-claims and under-claims, equally

The critic and the audit flag under-claims as hard as over-claims:

- **the claimed grade** must equal the computed one: higher is `overclaim`, lower is `underclaim` (both errors);
- **a part claiming less than its source**: an axis `inferred` while the part cites a drawing, measurement or
  dataset of it is an `underclaim` error (claim it traced or verified, or move that source to `history.sources` if
  it does not show this part); a size inferred with a verified dimension in its basis, and a lost part inferred
  while a surviving part of the same kind stands in the same construct, are `underclaim` warnings;
- the existing over-claim checks stand (a verified part needs its source; a verified shape needs shape evidence),
  and a decorative part cannot be surviving.

#### Findings for every construct of a real thing (1.4)

- **`all-inferred`** (a warning): every part is inferred or by analogy, though the scene holds measured evidence (a
  verified dimension, or a drawing, survey or dataset among its sources). The grading then says nothing: a size from
  a measured dimension is verified, an outline fitted to a measured drawing traced, split as `{size, shape}` where
  they differ (as the T1 Samba does). A scene with no measured evidence is not flagged: everything inferred is honest
  there. A construct made for a world is held to it like any other: the sizes its research found are graded by
  their source, so never all inferred.
- **`unsupported-base`** (a warning, architecture): a building's mass whose base is mostly in the air, measured on
  the real surfaces (rays cast down from its base onto the other parts, with an allowance for eaves and cornices that
  overhang). A lintel on two posts and an arch on its abutments pass; so does a roof whose underside meets its walls
  at both ends of its long side while its eaves hang below and beyond them. The hint names the nearest part under
  the base. In a historical world, a placement standing on nothing is an error.

#### Measured survivors and known defects (1.4, after the Sol Corinth run)

- **`survivors-unmeasured`** (a warning): most of what survives, by built volume, is sized as inferred or analogy,
  though the construct holds measured dimensions. What stands today and was surveyed is measured: a column whose
  total height and lower diameter a survey gives has its shaft sized verified (traced if secondhand), the height
  being the total less the capital; only the subdivisions no survey gives (the capital's and abacus's proportions,
  the flutes) stay inferred or analogy. (`all-inferred` now counts analogy too.)
- **A figure worked out from others is not a measurement.** The import grades a value "reconstructed from surviving
  capitals" as a reconstruction, and one "derived from" or "estimated from" other figures as inferred, even when
  the note names what survives.
- **Known defects:** `python3 ${HERMES_SKILL_DIR}/scripts/cli.py explain` runs the fit check on each period (the default hypothesis, so mutually
  exclusive versions never count against each other) and lists what pokes through, crosses glass or is left open.
  Each is open unless `--defects defects.md` gives its reason (`- <part id>: <reason>`); an open one marks the report
  **not done**.
- **The masterpiece floor:** two rounds without a win do not end a masterpiece run while the best round is below 3
  on a major axis or a major defect is open (the cap and the time ceiling still end it, and so do 5 rounds in a row
  without a win: stuck, reported with the best round and its open defects, never as finished).

### Worlds: placement provenance

```json
{"id": "frauenkirche", "construct": "constructs/frauenkirche/scene.json", "at": [0, 0, 0], "yaw": 12.4,
 "provenance": {
   "tier": "landmark",
   "position": {"certainty": "verified", "source": "geosn-lod2", "band_m": 0.3},
   "orientation": {"certainty": "verified", "source": "geosn-lod2", "band_deg": 0.5},
   "footprint": {"certainty": "verified", "source": "geosn-lod2", "band_m": 0.3}}}
```

- A world may carry `sources` (the same format as a construct's) and `history` (`periods`, `default`, `claim`).
- Each placement may carry `provenance`: its **tier** (`landmark`, researched in full, or `fabric`, the ordinary
  buildings around them, lighter) and a certainty, a source and an error band for its **position**, **orientation**
  and **footprint**. Verified cites survey, cadastre or LOD2 data (a `dataset` or `measurement`); traced cites a
  historic map or plan (a `drawing`); inferred comes from the photographs.
- `periods` lists the world periods a placement stands in (a wing lost in 1945).
- The world's audit: an inferred position citing survey data is an under-claim, a verified one citing a photograph
  is refused; a placement in a historical world with no provenance is a warning; a construct `built` after the
  world's date and placed in its THEN is flagged (`date`); the world's measure (identity, size, shape, position)
  and its claimed grade are checked as a construct's are.
- A historical world assembles in order of evidence: surveyed placements first, then traced, then inferred.
- **The world's period drives each placed construct's own** (1.4): in the world's THEN a placed ruin shows its own
  THEN (its lost parts standing), in NOW its NOW, at its default hypothesis. Each world period is mapped to the
  construct's periods: an explicit `period_map` on the placement first (`{"then": "as-built"}`), then the same
  id, then the same kind when the construct has one of it (THEN, NOW), then the nearest date, else its default. A
  plain world in between passes the period on. The viewer, the world's evidence measure (per period), its audit
  (per period) and its exports (`--period`, and `video --period`) all follow the same mapping. Print, kit and
  FreeCAD make one construct, not a world: print each member from its own project with the period the world shows
  it in.

### From a dossier to a build

A research dossier says what was **read**: its `verified` means the number is printed in the cited publication, and
its tolerance is the precision of the printed digits. A construct's certainty says how a thing is **known**. So a
dossier is never passed through; `python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier import` re-grades every fact:

| Grade | What it is | The fact's certainty |
| --- | --- | --- |
| verified | a direct survey or excavation measurement of what survives | verified |
| traced | read from a plan or drawing, or a measurement reported secondhand (the original not read) | inferred |
| analogy | a scholar's reconstruction: proportions, restorations, options, bounds | inferred |
| inferred | derived: a computed value, an interpretation | inferred |

- **Explicit grades win over wording.** A fact's `grade` (with `grade_reason`), or explicit `traced`/`analogy`
  certainty, is not changed by its note. A per-fact config override wins over the fact; a source grade supplies a
  default. Older dossiers retain source-kind/note inference, but every note-driven change is listed in
  `import-report.json`'s `note_driven_grades` and printed as a warning: set an explicit grade to resolve it.
  Imported facts keep `dossier_certainty` and `dossier_tolerance`, plus `grade`, `grade_reason`, `quantity`, `band`
  and `band_basis`, and `quote` and `as_written` as the dossier wrote them.
- **A figure read in a source quotes it.** A dossier fact the dossier calls verified (read in the publication)
  carries `quote`, the exact sentence or table row that prints it, from the page or text saved with `construct
  fetch` in `dossier/pages/` (the source's `ref` or `url` its address); `import-report.json`'s `quotes` lists
  every one with no quote, a quote not in the saved text, or a value not in its quote, and the scene's `check`
  warns the same for its verified facts ([Quoted facts](https://github.com/rtmandreyev/construct/blob/main/docs/PROVENANCE.md#facts-not-only-parts)).
- **Bands** use the build-source spread (half the range), never narrower than the stated `reading_tolerance`
  (or `tolerance`) and any survey precision in the note. Tolerances use the fact's unit; `band_m` uses metres.
  Assumed grade bands (0.5%, 1%, 3% or 5%, more for rounded readings) are only a fallback when precision is absent.
  Upper/lower bounds never set a value or a spread. Mark a reconstructed outline with
  `reconstructed_outline: true`; reconstruction/analogy readings also receive the provisional floor automatically.
- **A reconstructed outline's band is at least 1% of its length (PROVISIONAL).** The spread of the build's own
  sources can understate how far publications disagree: Corinth's stylobate band from Powell and Andrikou was
  ±0.08 m, and the held-out CCP length (Stillwell's) lay 0.52 m away. The floor was chosen **after** seeing that
  result, so it is not calibrated: `band_basis` says "provisional floor, not yet calibrated", and the rule is
  marked calibrated only when a fresh held-out check (Sounion, or another source held back before the build)
  falls inside it. Corinth's recorded calibration stays as it was: an honest over-claim at ±0.08 m.
- **Under-claims are defects too:** the rules do not push everything to inferred; a part whose basis dimensions
  are graded verified or traced and which claims less gets an under-claim warning, and a part claiming more than its
  basis dimensions' grade is an over-claim error. Only lengths count: a count or a date in the basis says nothing of
  a part's size. A part's size may be `traced` on a basis dimension graded traced, without a drawing of its own; a
  traced shape still needs the drawing as its source, and a traced outline (a profile, a path, a curve, a loft)
  its trace file in `basis` (`traced-no-trace` otherwise; the skill's `references/tracing.md`); a box or cylinder
  sized from the drawing needs none.
- **One fact per source.** Where several sources give one key, the import appends each source's id
  (`stylobate-length` from `table` becomes `stylobate-length-table`, keeping `dossier_key`), so the scene's keys stay
  unique and the quantity is unchanged. `build/sources.json` keeps every dossier source except those only the
  held-out facts and checks cite.
- **The ground truth is held out.** Every fact the site's ground truth checks against (only the check's own
  source's fact when the check names its source: another source's reading of the same quantity stays in the build,
  renamed with its source), and every key, pattern, source or note word the import file names, goes to
  `heldout/holdout.json`, which the builder never reads; the
  import and `python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier check build/ --holdout heldout/holdout.json` fail when a held-out key reaches the
  build input. The calibration compares against the held-out set only at the ledger's ground-truth step. Where the
  ground truth repeats the dossier's own facts, the held-out set is chosen by source, so the build never uses the
  publication it is checked against.

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier import dossier/ --config import.json --build build/ --holdout heldout/holdout.json
python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier check build/ constructs/ --holdout heldout/holdout.json
```

#### Import config format (`dossier import --config import.json`)

A JSON object, not an array. Unknown keys (including nested keys), formats, versions, override fact keys and
source ids fail with a diagnostic. Two notes for whoever reads the config next are allowed and never read for
meaning: a top-level `about` and `holdout.why` (the why is not copied into the build's import report). `format` and `version` may be omitted for old configs; when supplied they must
be `construct-dossier-import` and `1`. The dependency-free schema is `dossier.config_schema()`.

```json
{
  "format": "construct-dossier-import", "version": 1,
  "holdout": {"truth_checks": true, "sources": ["modern-survey"]},
  "qualifiers": ["option"],
  "source_grades": {"historic-plan": {"grade": "traced", "reason": "Read from the measured plan"}},
  "overrides": {
    "stylobate-length": {
      "grade": "traced", "reason": "Outline reading, not a printed dimension",
      "quantity": "stylobate-length", "reading_tolerance": 0.02,
      "reconstructed_outline": true, "band_m": 0.1, "band_reason": "Build-source spread"
    }
  }
}
```

`holdout` additionally accepts string arrays `keys`, `patterns` (globs), `note_words`, and `keep`; `truth_checks`
is boolean. `qualifiers` removes listed suffix qualifiers when grouping quantities. `source_grades` entries
require `grade`, with optional `reason` and `reconstructed_outline`. `overrides` accepts precisely the fields
shown above, all optional. Grades are `verified`, `traced`, `analogy`, `inferred`; tolerances/bands must be finite
nonnegative numbers. Explicit bands cannot erase reading tolerance or the provisional reconstructed-outline floor.

### Calibration against the held-out truth

**Find the independent pair first.** A ruin: an old excavation plan or report against a modern survey, the site's
open GIS, photogrammetry or a re-measurement. A rebuilt structure: pre-destruction evidence against the rebuild's
figures. A standing building: measured drawings against city 3D or LOD data. What is held back is chosen by source
before the builder reads its numbers, through the separate extraction agent in the checklist above. A source
pair is not automatically independent: record shared lineage and quoted figures per key. When none exists,
the plan says so up front and the report says **no
independent check**; a comparison with values the construct was built from is a consistency check, labelled so and
never counted as the check (found in the Sol Corinth run, which reported "13 of 13" consistency checks and no
holdout although an excavation report and a modern survey were both at hand).

```sh
python3 ${HERMES_SKILL_DIR}/scripts/cli.py calibrate scene.json --holdout heldout/holdout.json --map ground-truth/map.json [--hypothesis id]
```

At the ledger's ground-truth step, measure each held-out check through a **frozen calibration map**, then compare
it with the effective band below. Deliberately unbuilt and unmapped checks are reported, never counted either way.
The bands are right when the truth falls inside them most of the time: wider is over-caution, narrower is
over-claiming. A failed check is reported, never fixed by retuning bands against the held-out values.

#### Calibration map format

`--map` reads a plain JSON object keyed by held-out check key, **not** an array, a scene, or a wrapper containing
`checks`. Each value is a measurement object. Unknown check keys, unknown/inapplicable fields, wrong types,
invalid axes/periods, and negative or nonfinite bands fail with a field path and a repair hint; the native CLI
prints `error: calibration map['key']...` and exits 1, without a traceback. Validation runs before measuring,
including entries whose endpoints are missing or whose span is unbuilt. An empty map is valid: every check is
then reported as unmapped. There are no `format` or `version` fields on a map.

Illustrative **map shapes**, not measured results (each key must exist in the actual held-out checks):

```json
{
  "total-height": {
    "measure": "extent", "parts": "column-*", "axis": "y", "period": "then",
    "endpoints": "base of shaft to top of abacus"
  },
  "roof-underside": {
    "measure": "level", "parts": "roof-*", "edge": "bottom", "period": "then",
    "endpoints": "lowest built ground point to the roof underside", "band_m": 0.12
  },
  "front-interaxial": {
    "measure": "distance", "parts": ["front-column-1", "front-column-2"], "axis": "x",
    "period": "then", "endpoints": "first front column axis to second front column axis",
    "band_fact": "front-interaxial-build-survey"
  },
  "standing-columns": {
    "measure": "count", "parts": "column-standing-*", "period": "now",
    "endpoints": "all column copies standing today"
  },
  "height-to-cross": {
    "measure": "extent", "parts": "tower-*", "axis": "y", "period": "then",
    "endpoints": "ground to the cross tip", "unbuilt": "the cross, absent from the build drawing"
  },
  "cella-width": {"measure": "not_built", "why": "The cella was deliberately not reconstructed"}
}
```

These are **all** accepted fields; fields for one measurement are not accepted on another:

| Field | Type and meaning | Used by |
| --- | --- | --- |
| `measure` | Required string: `extent`, `level`, `distance`, `count`, `not_built`, or one that follows the geometry: `section`, `rise`, `tilt`, `deviation` (below) | all |
| `parts` | Required **one nonempty glob string**, e.g. `"column-*"`; lists are invalid | extent, level, count |
| `parts` | Required **two-item JSON array of nonempty glob strings**, e.g. `["column-a", "column-b"]` | distance |
| `axis` | Required `x`, `y` or `z` for extent; optional for distance (omit for straight-line 3D distance) | extent, distance |
| `period` | Optional nonempty known scene period id; defaults to the scene's default period | all |
| `endpoints` | Nonempty text defining exactly what is measured, registered before the run; for count, name the population | all; optional only for not_built |
| `unbuilt` | Nonempty text naming the missing portion of the truth's span; the whole comparison is reported **not checked** | extent, level, distance, count |
| `edge` | Optional `top` (default) or `bottom` | level |
| `less` | Optional finite nonnegative number **in metres** subtracted from the geometric extent; default 0 | extent |
| `band_m` | Optional finite nonnegative **whole-measurement** uncertainty in metres, including 0 | extent, level, distance |
| `band_fact` | Optional nonempty exact key of a scene **length** fact for this measured quantity; uses its `band`, else `tolerance`, in that fact's unit | extent, level, distance |
| `band_from` | Optional nonempty exact part id; explicitly adopts that part's band as the **whole-measurement** band (legacy escape hatch, not endpoint propagation) | extent, level |
| `why` | Required nonempty text explaining why the entire check was deliberately left out | not_built |

**Measures that follow the geometry (1.4).** `extent` and `level` read the parts' axis-aligned bounding boxes,
which is right for a straight, upright part, and wrong for a beam that follows the stylobate's curvature (a 1.35 m
architrave read 1.399 m in a Parthenon run) or for the classical refinements, which a box cannot see. These cut
the parts' own triangles and lines instead:

```json
{
  "architrave-height": {"measure": "section", "parts": "architrave-north-*", "axis": "y", "along": "x",
                        "at_fraction": 0.5, "endpoints": "soffit to the top of the taenia, at mid-span"},
  "stylobate-curvature-flank": {"measure": "rise", "points": [
      {"parts": "stylobate-top-north", "along": "x", "at_fraction": 0},
      {"parts": "stylobate-top-north", "along": "x", "at_fraction": 0.5}],
    "endpoints": "the top at the corner and at mid-length"},
  "column-inclination": {"measure": "tilt", "parts": "shaft-north-3", "toward": "z",
                         "endpoints": "the shaft's axis, foot to top"},
  "entasis": {"measure": "deviation", "parts": "shaft-north-3", "across": "x",
              "endpoints": "the profile's largest swell over the straight line from foot to top"},
  "upper-diameter": {"measure": "section", "parts": "shaft-north-3", "axis": "x", "along": "y",
                     "at_fraction": 0.98, "endpoints": "across the shaft just under the capital"}
}
```

| Measure | What it reads | Fields |
| --- | --- | --- |
| `section` | the parts' size along `axis` where a plane across `along` cuts them, at a station: `at` (metres) or `at_fraction` (0 to 1 of the parts' own extent along `along`; default 0.5): a beam's height, a shaft's diameter, an orthostate's height | `parts`, `axis`, `along` (default `x`), `at` / `at_fraction`, bands as extent |
| `rise` | the height of the top (or `edge: bottom`) of a section at the second point minus at the first: curvature, a crown's rise; signed | `points` (two `{parts, along, at / at_fraction, edge}`), `axis` (default `y`), `band_m` / `band_fact` |
| `tilt` | the lean of the parts' axis over their whole height, from the section centres (along `toward`) at two inner stations, `from` and `to` (fractions along `along`, default 0.05 and 0.95, away from the end caps) | `parts`, `along` (default `y`), `toward` (default `x`), `from`, `to`, `band_m` / `band_fact` |
| `deviation` | the largest bulge of the half-width (along `across`) over the straight chord between the stations `from` and `to` (default 0.02 and 0.98): entasis | `parts`, `along` (default `y`), `across` (default `x`), `from`, `to`, `band_m` / `band_fact` |

Without a map band, these take the measured parts' own bands (the widest of each group, added for a rise's two
points). The truth is a length in the check's unit, as for every measure; an inclination given as an angle is
written as its lean over the height it names.

Choose **at most one** of `band_m`, `band_fact`, `band_from`. A referenced fact must have a finite nonnegative
`band` or `tolerance`; counts and dates cannot supply a length band. Use a fact about the **same measurement**,
not a diameter/height fact merely because the columns cite it. A fact supplies uncertainty, never the measured
construct value. `band_from` is not accepted for distance: a shaft's size uncertainty does not measure spacing.
The map deliberately has no free-form notes or per-entry hypothesis field: use `endpoints`/`why`, and choose a
single scene hypothesis with `--hypothesis id` (otherwise the default hypothesis). Only copies present in the
selected period and hypothesis enter the measurement.

Measurement definitions and unchecked cases:

- **Extent** is maximum minus minimum along the named world axis over all matching compiled copy boxes, minus
  `less`. It is the union's bounding span, **not** the sum of the parts' dimensions. Use a glob rather than a list
  for multiple parts. Rotated shapes use their compiled axis-aligned boxes.
- **Level** is the highest top or lowest bottom of the matching boxes, minus the lowest built Y coordinate of
  **all** parts present in that period/hypothesis (including context). It is not the part's own height and it does
  not accept an axis: Y is up.
- **Distance** is the distance between the centres of the **first matching compiled copy** on each side, in
  compiled order. An axis gives the absolute separation on that axis; omitting it gives Euclidean distance.
  Prefer exact unique part ids when you need specific column axes: a broad glob does not average the copies.
- **Count** counts every matching compiled copy. The truth must be a nonnegative integer in unit `count` (or
  omit the unit for a legacy count). Equality is exact; length bands and truth tolerance never soften a count.
- No map entry means `unmapped`. A well-shaped measurement with **missing** `endpoints` is also explicitly
  unmapped for legacy compatibility; supplied empty/non-text endpoints are invalid. `not_built` needs `why`, not
  endpoints. `unbuilt` names a missing portion; neither it nor `not_built` is scored. No matching boxes for a
  length measurement means `no parts`, unscored; no matches for count means a real count of zero.

#### Calibration uncertainty and units

Freeze the uncertainty basis with the map **before unsealing values**. These are conservative absolute bands,
not standard deviations: add endpoint uncertainty arithmetically (worst-case), never root-sum-square without an
explicit statistical model. No percentage or minimum spacing band is invented by calibration.

- **One box's extent:** use that part's `history.band_m` once, not twice. Without it, use the largest available
  length-fact band/tolerance in **that part's** `basis`, converted to metres. Count/date facts do not contribute.
- **Multi-part extent:** identify the boxes actually supplying the minimum and maximum endpoints and **add their
  bands**. A larger band on an interior part does not set the whole span's uncertainty. When several boxes tie at
  an endpoint, use the largest band among those endpoint candidates. Distinct repeated copies at opposite ends
  contribute twice even if they share a part id. If the same box supplies both endpoints, count its band once.
  The fallback to basis facts is resolved separately for each endpoint; one endpoint's `band_m` never suppresses
  another endpoint's fact band. This assumes endpoint placement uncertainty is covered by those declared bands;
  if a stack's component errors accumulate differently, register its propagated whole-height `band_m` or fact.
- **Level:** propagate the named edge's and the built-ground endpoint's bands by the same addition/tie rule;
  count a single box once when it supplies both. Register an explicit whole-measurement band when a datum is
  fixed or its uncertainty follows a different model.
- **Distance/spacing:** use **only** an explicit map `band_m` or `band_fact` for that spacing. Never borrow a
  column's diameter, height, `history.band_m`, or unrelated basis band. If the spacing comes from two uncertain
  axis positions, register their summed absolute endpoint bands as the spacing band; if directly surveyed,
  register that spacing's stated precision. A 1% spacing band must be authored as the appropriate absolute
  band on the map/fact; calibration does not use 1% of the shaft diameter. With no dedicated spacing band the
  construct contribution is 0 and an actionable **missing-band diagnostic** is printed; a numeric match then
  does not establish calibrated uncertainty. Missing endpoint bands are likewise diagnosed, never borrowed
  from unrelated interior parts.
- **Explicit whole-measurement bands:** `band_m`, `band_fact`, or the extent/level legacy `band_from` replace the
  automatic endpoint calculation. Do not add them a second time per endpoint. They must already cover all
  relevant size, placement and subtraction (`less`) uncertainty.

Scene geometry, `history.band_m`, map `band_m`, and `less` are in **metres**. Truth values and truth `tolerance`
use the truth check's `unit`: `m`, `mm`, `cm` or `km`; a missing unit means metres for legacy length checks.
Referenced fact bands/tolerances use the **fact's** length unit. Calibration converts geometry and construct
uncertainty into the truth's unit before comparing. Unsupported units, boolean/nonnumeric/nonfinite values and
negative tolerances are errors, not silently treated as metres or zero.

For every length check:

```text
construct_band = propagated or explicitly registered whole-measurement band, in the truth's unit
band = effective_band = construct_band + truth_tolerance
inside = abs(construct - truth) <= effective_band
```

The CLI and `explain` print that **total effective band**, including the truth tolerance, and show its construct
and truth components. For example a registered ±0.10 m plus truth ±0.05 m prints
`band ±0.15 m (construct 0.1 + truth tolerance 0.05)`, not ±0.10 m. JSON retains `construct_band`, the original
`truth_tolerance`, `band`/`effective_band`, `band_unit`, `band_components: {construct, truth_tolerance, unit}`, and
`band_basis`. Automatically propagated `endpoint_bands` identify endpoint parts, their `band_m` (always metres)
and basis; explicit whole-measurement bands leave this array empty. For count the effective band and both
applied components are 0; the original truth tolerance is retained but explicitly not applied. Measured values
and differences are not rounded in JSON; textual differences preserve small offsets (e.g. **0.006 m**, not 0.01 m).
Every result also retains its check source id, blindness, reason and lineage, printed **per check**, including
unscored checks. Held-out does not by itself mean independent; shared-origin or exposed comparisons remain
labelled as such.

#### Three rules adopted after Dresden (owner, 2026-11-13)

- **A source that disagrees with itself widens the band.** When a source's own drawings disagree on scale (Gurlitt's
  section against his plan, 8% apart), a traced value carries `readings`, its value under each scale, and its `band`
  must cover every reading. The checker refuses a narrower band.
- **What a drawing does not show is neither claimed nor checked.** A check whose span includes something the
  construct does not build (the cross on a dome the drawing stops below) is mapped with `unbuilt` and reported as not
  checked, never counted.
- **Every check names its endpoints before the run.** A map entry without `endpoints` is reported as unmapped.

Dresden's own result (0 of 6) stays recorded as it was run, before these rules; like the 1% floor, they are validated
on fresh sites, not on the figures already seen.

#### A real place without a past state: a world or a measured world (1.4)

A world of a real place records how it is made in `authoring.approach`: `{mode: "standard" | "measured", place,
date, fast?, data?}` (`construct_world` op `record`; each construct made for it carries the same block; records
written as `"picture"` and `"researched"` before the names were settled read as the same two). **A world**
(standard) is the Stortorget workflow: the pictures set the look, every building is researched by name, the sizes
that research finds are graded by their source and only the rest inferred, so `all-inferred` applies as anywhere.
**A measured world** adds open footprints and heights, a dossier per building and a held-out check where data
allows; the world audit warns `all-inferred` when it holds measured data that no placement stands on, and
`measured-no-data` when it records no data and does not say so (`data: "none"`). A then and now of a place is
always a measured world. Each measured construct's check prints its evidence measure, and
`python3 ${HERMES_SKILL_DIR}/scripts/cli.py explain world.json` writes the world's report: how it was made, the world's measure, each building's
grade, the check, what is unknown, the sources and licences. See [Worlds](https://github.com/rtmandreyev/construct/blob/main/docs/WORLDS.md).

#### Photographs in either kind of world

Research looks for photographs, drawings, postcards and street-level
images of every building as an ordinary step, asks nothing and filters no licence; each is saved with
`python3 ${HERMES_SKILL_DIR}/scripts/cli.py fetch`, which writes its `credits.json` entry (source URL, when, hash, size), and the agent adds the date
and licence when known and what it saw (the faces, what it shows, the viewpoint); `check` warns `credit-unfetched`
for an entry the tool did not write and `credit-altered` for a picture changed since. Attached pictures anchor the date and the views; research adds the rest unless
the request says to use only those. The photograph dated nearest the scene is preferred; an older or newer one
serves for unchanged fabric, with a note. Each construct lists its modelled faces in `authoring.approach.faces`
(`front`, `rear`, `left`, `right`, `roof`, `court`), each the source that shows it or `"inferred"`. `check` warns
`face-inferred` for each guessed face (an `answer` item in `check --summary`, answered by a photograph or a reason
in defects.md) and `faces-unlisted` when none are listed; the critic's packet names the inferred faces, so a
guessed front is never judged as researched. A cited face counts only when its photograph is saved in
`dossier/photos/` and its `credits.json` entry lists the face in `"faces"` (`face-unshown` otherwise); a
photograph, file or face that was not found is never recorded, and `"inferred"` is the honest answer where none
exists. A gap means search harder; the user is asked only for a main front
where nothing turns up. Licences are enforced only on what is published: the database, a public pack, the
repository's examples (only a picture anyone may share ships as a file; any other stays a cited link).

### The footprint importer

```sh
python3 construct_hologram/cli.py footprints neumarkt.json lod2.city.json \
  --match frauenkirche=DEBY_LOD2_4959 --match coselpalais=DEBY_LOD2_4961 \
  --source geosn-lod2 --source-title "GeoSN, 3D-Stadtmodell LoD2, 2024" --licence "dl-de/by-2-0" \
  --band 0.3 --origin 411520 5656830 --out neumarkt.placed.json
```

The agent fetches the data and gives Construct the file; the importer stays offline. From a GeoJSON
FeatureCollection (longitude/latitude, or projected metres) or a CityJSON file (its ground surfaces, or the outline
of all its vertices), each matched placement gets:

- its **position**: the footprint's centre, with the construct's own plan centre set on it; verified, the data as
  its source, the data's stated accuracy as its band;
- its **orientation**: the footprint's long axis (the facing along it kept from the placement's yaw); its band the
  accuracy over the footprint's length; a near-square footprint fixes no axis and says so (inferred, ±45°);
- a **footprint check**: the construct's plan against the footprint's smallest rectangle. Within the band on both
  sides, its footprint is verified too; outside, the report gives the misfit and nothing is claimed. CityJSON also
  gives the data's height beside the built one.

Longitude and latitude go to local metres on the WGS84 ellipsoid around the world's origin (x east, z south).
Projected data takes `--origin X Y` in its own coordinates (else the first footprint's centre, reported).

On a hill, `--ground <terrain placement>` stands each building on that terrain member: its height is sampled from
the terrain's surface under the footprint (the lowest of its corners and centre, so no corner floats), kept as the
placement's `ground` ({on, height_m}), and the audit does not call it unsupported. Its outline on the page is drawn
at that ground. A footprint outside the terrain keeps its height, and the report says so.

### The page

A historical construct's page opens on one clean model: its default period (usually THEN) under its default
hypothesis, whole and readable. Uncertainty is quiet; the full provenance is on demand.

- **Then and now are one toggle** (the period buttons, or N), and the camera stays where you left it. NOW is the
  ruin: lost parts drift down to their footprints and dissolve. THEN: their footprints trace in light, then they rise
  and lock into place. A view named after a period (`now`, `then-west`, a hypothesis's `then-andrikou`) switches to
  it as it frames it, from the page's views, a host's menu, `review`, stills and films.
- **The light view is the construct as it looks.** Every part is drawn in the standard Measured Light look,
  whatever its period or grade. The provenance view (P) shows how each is known: its colour (by analogy is
  chartreuse, deeper the closer its comparable) and archaeology's line convention (solid standing, dashed lost or
  restored, dotted conjectural, later additions thin and fading, what is lost in a cooler ghost light).
- **GHOSTS** keeps what is lost faintly in view in NOW (dotted in the provenance view).
- **Hypotheses are one switch away** (H), never drawn over each other; the common evidence never changes.
- **The order of evidence** (E): the construct assembles step by step from what survives to what is illustrative,
  the step named as it builds. ORDER: AS BUILT gives the stock assembly.
- **The grade** (the audit's measure for the period shown) opens to its bars per axis, the claimed grade beside
  it, and the **source lens**: hover a source and everything it supports lights up, with its share ("supports 42%
  of what is built"; in a world, "holds 31% of positions").
- **One line per part** under the pointer: "west column 4 · lost · by analogy, same building · ±5 cm".
- **The caption** names the period and, where parts compete, the hypothesis shown.
- **A view named after a period** (`now`, `now-south`) opens the page on that period. Add
  `"fit": "current-period"` to its `presentation.views[]` entry to fit only parts present in the selected period
  and hypothesis, excluding ghosts. For example: `{"id":"now", "yaw":31, "pitch":20, "fit":"current-period"}`.
  An optional string `target` restricts the fit to that part/placement; existing target-only views are unchanged.
  World fits respect placement periods and each child's period as the world's period maps it. A saved point camera or
  `distance_m` cannot combine with `fit`. Empty selections retain the camera (a finite neutral initial fallback).
  The **FIT PERIOD** button, `HOLO.history.fit()` or `HOLO.action("fit-current-period")` explicitly reframes while
  preserving the looking direction. Selecting a fit view again also reframes; ordinary period/hypothesis toggles
  never move the camera, including during a camera tour.
- **In a world**, every placement's footprint is drawn on the ground: solid where surveyed, dashed where traced,
  dotted where placed from photographs; the world assembles surveyed first.
- URL parameters: `period`, `hypothesis`, `order=evidence|build`, `ghosts=1`. A host drives it through
  `HOLO.history` (`period`, `hypothesis`, `ghosts`, `order`, `lens`, `measure`, `state`).

**The evidence board** (`python3 ${HERMES_SKILL_DIR}/scripts/cli.py board`, [BOARD.md](https://github.com/rtmandreyev/construct/blob/main/docs/BOARD.md); in Hermes `construct_inspect` with `board=true`)
is the same construct as a drawing sheet: sources as numbered balloons, facts as dimensions, line types for how each
part is known, then and now with a date bar, the figures by publication, the photographs standing where they were
taken (laid over the drawing), plans and open data with what each licence allows, the open questions, and the check,
sealed until `calibrate` reports it.

Exports are the default period and hypothesis as ordinary geometry (glTF, OBJ, print, kit, FreeCAD); `--period`
and `--hypothesis` choose another. A glTF carries the history as attributes: each part's state, periods, band and
analogy in its node's extras, and on the root the period and hypothesis the file is, its measure and each part's
rank. A construct without a history is exactly as it was.

### Commands

| Command | What it does |
| --- | --- |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py check scene.json` | validates the history, computes the ranks and the measure per period, checks the claim |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py period scene.json --period now --out now.json` | a plain construct of one period (and `--hypothesis`) |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py export scene.json --period now --out ruin.glb` | any export of any period; also `print`, `kit`, `freecad` |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py footprints world.json data.geojson --match ...` | places a world on surveyed footprints |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier import dossier/ --config import.json --build build/ --holdout heldout/holdout.json` | a research dossier into build input, re-graded, the ground truth held out |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py dossier check build/ --holdout heldout/holdout.json` | fails if a held-out fact reached the build |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py calibrate scene.json --holdout ... --map ...` | the held-out checks against the bands |
| `python3 ${HERMES_SKILL_DIR}/scripts/cli.py board <project>` | the evidence board: one page of what the construct, world or dossier stands on ([BOARD.md](https://github.com/rtmandreyev/construct/blob/main/docs/BOARD.md)) |

### Not in 1.4.0

Photogrammetry or meshes from photographs (constructs stay part-based and declared); Construct looking for data by
itself (`python3 ${HERMES_SKILL_DIR}/scripts/cli.py fetch` saves only the addresses the agent gives it); whole lost cities at once (the format allows
it; 1.4.0 ships two ruins, the Parthenon and Corinth, and one measured place, Dresden's Neumarkt). A world's periods
already drive each placed construct's own (world `history.periods`, a placement's `period_map`, each construct's own
periods).
