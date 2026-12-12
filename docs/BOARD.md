# The Evidence Board

One page that shows what a construct, a world or a historical dossier stands on, drawn as a drawing sheet: the
construct in the middle, annotations on it, a title block in the corner and notes beside it. Click a source and every
part resting on it lights up; the figures are dimensions on the drawing; a line type shows how each part is known; and
you can stand where a photograph was taken and lay it over the drawing.

This page is first a guide, on the Parthenon that ships with Construct: what each part of the board is, then how to
check, add and report evidence, each step with a picture. The [reference](#reference) at the end says exactly what
the board shows and reads. In the commands below, `construct` is short for `python3 construct_hologram/cli.py` in a
checkout of Construct.

- [Make the board](#make-the-board)
- [What each part of the board is](#what-each-part-of-the-board-is)
- [Check the evidence](#check-the-evidence)
- [Add evidence](#add-evidence)
- [Report it](#report-it)
- [A world's board](#a-worlds-board)
- [Reference](#reference)

## Make the board

```sh
construct board examples/parthenon-then-and-now --out out/parthenon-board.html
```

Open `out/parthenon-board.html` in any WebGL2 browser. It is one self-contained page that fetches nothing: the
construct, its sources, its figures and the pictures already on disk are all inside it. In Hermes it is **Evidence
board** on a construct's project view (made in the background the first time, then shown in the large frame).

<p align="center"><img src="media/board/overview.png" width="95%" alt="The Parthenon's evidence board as it opens: the temple as built drawn as a drawing sheet in lines of light, lettered balloons outside it with leaders to its parts, a dimension outside the drawing, the title block in the corner, the notes beside it and the timeline of stops below"></p>
<p align="center"><sub>The Parthenon's board as it opens, at THEN.</sub></p>

## What each part of the board is

<p align="center"><img src="media/board/title-block.png" width="70%" alt="The board's title block close: the Parthenon's title; Showing, with As built and Today; How sure, Mostly documented, 0.71 of 1, and one shortened line of part counts (512 parts: 215 measured, 8 traced, 193 by analogy...); the two roof hypotheses; the line legend with show where 7 photos were taken; Revisions, 17 rounds of review and a Revision table link; Evidence, 5 sources, 41 figures, 11 photographs, 1 plan; Images, 3.3 MB on this computer, Remove"></p>

- **The drawing** is the construct itself, every part in a line type that says how it is known: continuous for
  measured (bright) or traced, dashed for by analogy, phantom (long dash, two dots) for a reconstruction, dim for
  inferred, dotted for decoration. On the Parthenon the standing columns are continuous, the lost roof phantom.
  Drag to turn it.
- **Lettered balloons** say what the figures are about: on the Parthenon, A Platform, B Columns, C Walls and rooms,
  D Entablature, E Roof, each outside the drawing with its leader on the largest part of its group. **Numbered
  balloons**, on the Sources tab, are the sources. Balloons and unchosen dimensions with no room for their text
  are left out.
- **Dimensions** are the figures drawn where the model has their span: at first the overall spans, outside the
  drawing; a part's own when you choose its figure.
- **The title block**, under the drawing: what it is; **Showing**, the period (As built and Today as buttons); **How
  sure**, the evidence measure for that period and one line counting the parts by how they are known, shortened when
  it is long; **Hypothesis**, the readings to switch between; **Lines**, the legend, with a link that shows where the
  photographs were taken; **Revisions**, how many rounds of review and a **Revision table** link (the rounds and the
  build time); **Evidence**, the counts of sources, figures, photographs and plans; **Images**, how much the pictures
  on disk take, and **Remove**.
- **The notes**, beside the drawing, in tabs: Figures, Photos, Plans, Open data, Sources, Questions, Check, Parts,
  Revisions, References.
- **The timeline**, below: a row of stops, never a slider. Each period, each dated event, and each year with
  photographs. Click a stop, or move along them with the left and right arrow keys.

<p align="center"><img src="media/board/timeline.png" width="95%" alt="The timeline under the Parthenon's drawing: the stops As built and Today, and the years with photographs, one stop selected and the line under the row saying what is shown"></p>

## Check the evidence

**What rests on a source.** Open the Sources tab and click Penrose's survey of 1888 (`penrose1888`). Every part that
rests on it lights up, and the rest dims: the source lens. Click another source to compare what each one holds up.
Hover any part for its certainty on each axis, its state in time and band, and its sources; click it for the figures
that size it.

<p align="center">
  <img src="media/board/source-lens.png" width="49%" alt="The source lens on the Parthenon's board: Penrose 1888 chosen on the Sources tab, the parts resting on it lit, the rest dim">
  <img src="media/board/part.png" width="49%" alt="A lost peristyle column clicked: its certainty for size and shape, its state lost with its band of 2.5 cm, its source, and the figures that size it"></p>
<p align="center"><sub>Left, the parts resting on Penrose 1888. Right, one lost column of the south flank, clicked.</sub></p>

**Where the publications disagree.** Open the Figures tab. Each figure is listed by what it is about (lettered as on
the drawing), and each publication of it has its own column, with the disagreements marked and how far apart they are.
The stylobate's length along the flank is 69.537 m in Penrose (1888) and 69.37 m in Stuart and Revett (1787), 0.167 m
apart; its width across the front 30.889 m and 30.828 m. Bounds, reconstructions, secondhand and rounded figures are
marked too.

<p align="center"><img src="media/board/figures.png" width="95%" alt="The Figures tab, A Platform: the stylobate's length and width, Penrose 1888 and Stuart and Revett 1787 in their own columns, the disagreement marked with how far apart they are"></p>

**Where the model differs from a figure.** Choose a figure and its dimension is drawn on the part. Where the model's
span differs from the documented figure by more than its tolerance (at least 3 cm), the dimension says both, as
"documented" and "model". On the Parthenon, choose the architrave's height under D Entablature and turn the drawing
to the west front: from the opening view the dimension is too short to draw. It reads "1.349 m documented, model
1.40", and the figure's note says "Drawn: the model measures 1.3994 m (+0.05 m)": Penrose's 1.349 m against the
model's beam, which follows the stylobate's curve and reads taller.

<p align="center"><img src="media/board/dimension.png" width="70%" alt="The Parthenon's board turned to the west front, the entablature chosen: the architrave's dimension reads 1.349 m documented, model 1.40; the Figures tab shows D Entablature, Penrose 1888's 1.349 m and the note that the model measures 1.3994 m (+0.05 m)"></p>

**Against the photographs.** Open the Photos tab. Each photograph with a viewpoint is a camera marker on the ground,
toward where it was taken. Click the west facade (2005): the drawing switches to the period the photograph shows and
the camera takes its angle. **Lay it over the drawing** puts the photograph over it at the same scale. Here the camera is
the photograph's own: solved from 9 points picked in it (the column bases and the entablature's corner), it stands
where the photographer stood, with the photograph's lens, and the points land within 0.32 % of the picture's width on
average. Laid over, the drawing stands on the temple's columns. A photograph whose record carries no solved camera
falls back to an approximate viewpoint: the view the builder compared it with in the rounds, or a scene view its
words name, never a guess; the board says so, and that overlay does not line up exactly.

<p align="center">
  <img src="media/historic/board-photo.jpg" width="49%" alt="Standing where a photograph was taken: the drawing seen from the photograph's camera, the photograph beside it">
  <img src="media/board/photo-overlay.png" width="49%" alt="The west facade photograph of 2005 laid over the drawing from its solved camera: the drawing on the temple's columns and entablature; the Photos tab beside it says Solved viewpoint, 9 points, 0.32 % of the width"></p>
<p align="center"><sub>Left, standing where a photograph was taken; right, the photograph laid over the drawing.</sub></p>

**Two readings.** Switch the hypothesis in the title block. The parts the other reading brings are lit, those it takes
away stay in the conflict colour, and a note says what changed, with the reading's confidence and sources. On the
Parthenon that is the roof; on Corinth, Andrikou's adyton inside the cella:

<p align="center"><img src="media/historic/board-hypothesis.jpg" width="70%" alt="Corinth's board with the adyton hypothesis: the parts the reading brings lit inside the cella"></p>

**The check.** The Check tab is sealed until `construct calibrate` has reported: before that it says only how many
figures are held out. The Parthenon's has reported, so it shows each figure with its band, inside or outside, blind or
not: 10 of 12 inside. Copy the example and take its result out (`cp -R examples/parthenon-then-and-now my-parthenon`,
then delete `my-parthenon/ground-truth/calibration.json`) to see the sealed tab.

<p align="center">
  <img src="media/board/check.png" width="49%" alt="The Check tab after calibrate: the twelve figures checked, each with its band, inside or outside, blind or not, 10 of 12 inside">
  <img src="media/board/check-sealed.png" width="49%" alt="The same tab in a copy without its calibration: sealed, saying only how many figures are held out"></p>

**What the evidence does not settle.** The Questions tab lists the open questions from `dossier/open_questions.md`:
on the Parthenon, how the cella was roofed and lit, the order of the western chamber's columns, the doorway's height.

<p align="center"><img src="media/board/questions.png" width="70%" alt="The Questions tab: the Parthenon's open questions as the board lists them"></p>

## Add evidence

The board shows only what is on disk in the project; nothing is typed into the board. To add evidence, add it to the
project and make the board again. Work in a copy:

```sh
cp -R examples/parthenon-then-and-now my-parthenon
```

**A photograph.** Save it with `construct fetch`, which keeps only a real JPEG, PNG, GIF or WebP, puts it in
`dossier/photos/` and writes its entry in `credits.json` (the source, when it was fetched, its hash and size):

```sh
construct fetch https://upload.wikimedia.org/.../a-photograph.jpg --page https://commons.wikimedia.org/wiki/File:... --into my-parthenon
```

Then add to that entry what you saw and what the page states: `viewpoint` ("from the north", "south flank", "west
facade"), `date`, `author`, `licence`, and the faces it shows. Never write an entry by hand: `check` warns
`credit-unfetched` for one the tool did not write and `credit-altered` for a file changed since. The viewpoint words
put a camera on the drawing when they name a scene view (the Parthenon's `north`, `west`, `now-west` and the others),
and the date puts the photograph in the period it shows and on the timeline.

**A question.** Add a line to `dossier/open_questions.md`, written
`- [about] A plain question? Where it stands, naming the sources.`, for example:

```
- [platform] Is the flank stylobate 69.54 m or 69.37 m long? Penrose 1888 against Stuart and Revett 1787, 0.17 m apart.
```

**A figure or a source.** Figures come in through the research dossier and `construct dossier import`, which grades
each and holds the check's figures out of the build ([Historical mode](HISTORICAL.md#from-a-dossier-to-a-build)). The
plain words the board shows come from there too: a fact's `label` ("Stylobate length") and `about` ("platform"), a
source's `cite` ("Penrose 1888"). Without them the board derives what it can.

Then make the board again:

```sh
construct board my-parthenon
```

`my-parthenon/board.html` now has the photograph on the Photos tab and on the timeline, and the question on the
Questions tab.

<p align="center"><img src="media/board/added.png" width="70%" alt="The board of the copy after adding a photograph: the new photograph on the Photos tab with its date, author and licence, and its camera marker on the drawing"></p>

## Report it

- **The report in words.** `construct explain` writes how sure each period is and why, the check with the blind and
  non-blind figures apart, the known defects with their reasons and the open questions
  ([Historical mode](HISTORICAL.md#7-the-check-against-figures-the-build-never-saw)). In Hermes it is **Report** on the
  project view.
- **The board itself.** It is one file that fetches nothing, so it can be sent or put on a page as it is. The pictures
  in it keep their own licences, and research saves pictures whatever their licence: before sharing it beyond your
  own use, make it with `--no-images` (links instead of pictures). `--remove-images` deletes the downloaded pictures
  from the project and keeps every credit, link, date and viewpoint; it cannot be undone, so an agent asks first.
- **What the check found** is on the Check tab, as `calibrate` wrote it: a figure outside its band stays outside.

## A world's board

```sh
construct board examples/worlds/dresden-neumarkt/world.json --out out/dresden-board.html
```

A world gets a numbered tag per construct (a construct placed many times has one tag; one with no room outside the
drawing is left off) and a schedule of them on the Constructs tab: what each rests on, how well it is documented,
how many sources. **Lines show** switches the drawing's lines between **Sources**, **Evidence** (each construct's
evidence grade, the default) and **Certainty**. The Sources tab holds the world's own sources with their licences
(click one to light the placements resting on it). Click a tag, or a row of the schedule, and that construct's panel
opens beside the drawing: its grade, where it stands and how that is known, its own notes, a still and its sources.
A world with periods has a drawing for each.

<p align="center">
  <img src="media/board/world.png" width="49%" alt="Dresden's Neumarkt as a world board at THEN: numbered tags outside the drawing with leaders to its constructs, 32 of the 33 (one has no room), Lines show set to Evidence, and the Constructs tab's schedule with what each rests on, how well it is documented and its sources">
  <img src="media/board/world-construct.png" width="49%" alt="The Frauenkirche's panel on the world board, opened from its tag: Mostly documented (0.64 of 1), where it stands (verified, GeoSN ALKIS, plus or minus 0.3 m), the construct's own notes, a still and its 15 sources"></p>
<p align="center"><sub>Dresden's world board, and the Frauenkirche's panel on it, opened from its tag.</sub></p>

## Reference

One page that shows what a construct, a world or a historical dossier stands on, drawn as a drawing sheet: the
construct in the middle, annotations on it, a title block in the corner and notes beside it.

```sh
construct board <project folder | scene.json | world.json> [--out board.html] [--no-images] [--no-shrink]
construct board <project folder> --remove-images        # ask the user first
```

It writes one self-contained page (default `board.html` in the project folder) that opens in any WebGL2 browser
and fetches nothing. A project folder may hold its construct as `scene.json` or as its one `constructs/<name>/`;
the dossier, build input, calibration and metrics are read from the project folder (the scene's folder, or one or two
above it). On every host with a shell it is this command; the MCP server's hosts run it the same way; in
Hermes it is `construct_inspect` with `board=true` (shown in the chat like a build; no new tool) and
`construct_command(argv=["board", <project>, "--remove-images"])`.

### What it shows

- **The drawing** is the construct's own glTF export (gzipped onto the page), every part with its node extras. Its
  line type says how the part is known: continuous for measured (bright) or traced, dashed for by analogy, phantom
  (long dash, two dots) for a reconstruction (a competing hypothesis's part, or one inferred only from a scholar's
  reconstruction), dim for inferred, dotted for decoration. Hover a part for its certainty per axis, its state in
  time and band, and its sources; click it for what sizes it (its basis facts), what a design's part was designed from (a
  measured fact, a sourced principle, a decision) and what it rests on.
- **Lettered balloons** are what the figures are about (A Platform, B Columns, C Walls and rooms, D Entablature,
  E Roof: a fact's `about`, else the first of these its key names), each led to the largest part of that group;
  **numbered balloons** (on the Sources tab, or where there are no groups) are the sources, each led to the largest part
  resting on it. A leader always ends on its part (a point of the part itself); the balloon sits outside the model's
  outline and inside the drawing frame, and one whose part is out of view or under the title block, or that has no
  room there, is left off; balloons never sit on one another or on a dimension's text. Click a
  source: **the source lens** lights every part that rests on it.
- **Facts drawn as dimensions**: a length fact is drawn where the model has its span: the whole construct's length,
  width or height outside the drawing, a part's span beside the part, or exactly the parts and axis the calibration
  map (`ground-truth/map.json`) names for that quantity. Where the model's span differs from the documented figure
  by more than its tolerance (at least 3 cm), the dimension says both ("4.28 m documented, model 4.24"). At first
  the overall spans are drawn (the whole construct's, a part spanning most of it, the map's), at most four and one
  per quantity (the reading the model matches best), outside the drawing with extension lines to the part; a
  part's own span appears when its figure is chosen, provided the span is at least 28 pixels on screen. The text
  runs along its line, and a steep line's text stands level beside it. Labels stay inside the drawing frame and
  give way to the chosen dimension. It tries the space outside the model first and can sit over the model beside
  the part when no outside lane fits.
- **The title block**: what it is, the period shown (then and now as buttons), the evidence measure for that period, the counts of parts by line
  type, the hypothesis switch, the line legend, the **revision table** (the authoring rounds, and the build time
  from `metrics.json`), the evidence counts and the pictures on disk.
- **Notes**: Figures (by part, lettered as on the drawing, each with "N figures, M disputed, K not settled"; in
  each, every fact with each publication in its own column, disagreements marked with how far apart they are,
  bounds, reconstructions, secondhand and rounded figures marked; dates apart), Photos, Plans, Open data (what each licence
  lets you do: trace, print or exhibit, use commercially, share-alike), Sources, Questions, Check, Parts, Revisions,
  References.

**The timeline** under a historical construct or world is a row of discrete stops, never a continuous slider: the
scene has states only at its periods, and the board does not invent one between them. The stops are each period
(as built, any dated period, today), each dated event (when it was built, a dated figure: a removal, a restoration),
showing the state the scene has for that date and saying so, and each year with photographs, which shows the state
they show and stands the camera where the first of them was taken. Click a stop, or move along them with the left and
right arrow keys; the selected one is marked and a line under the row says what is shown.

**A historical dossier** adds the photographs placed where they were taken: their viewpoint words ("from the NW
corner", "looking SE", "west facade", "plan (top)", "interior") put a camera glyph on the drawing in the period the
photograph shows (the latest period begun by its date; never one before photography). A photograph gets a camera
only from Construct's own record or the scene's own views, never a guess: the view the builder compared it with in
the rounds (`references` in the run's state: `now-west=…/parthenon-west.jpg`), else a scene view its viewpoint
words name (a compass direction in the view's id or label), else, for a plan, a view looking down. The camera is that
view fitted as the construct page fits it, its field of view the photograph's own lens where the JPEG records a 35 mm
equivalent focal length. A photograph with no camera has no marker and leaves the view where it is. Markers stand on
the ground just outside the construct, toward where each photograph was taken (its direction is recorded, its
distance is not); they show with the Photos tab, or when switched on in the title block. Click a marker, a
photograph or a photograph's stop to stand there: the drawing shows that period, the camera takes the photograph's
angle, and the photograph is one click from being laid over the drawing, at the same scale. A photograph whose credits
entry carries a `camera` (`eye`, `aim`, `fov` in vertical degrees, and a `note` on how it was solved) stands exactly
there and the board calls it a solved viewpoint; any other is an approximate viewpoint. In a world, compass words read x as
east and z as south, as worlds are laid out. **The check** is sealed until `calibrate` reports: before, the board says only how many figures are held out
(from `build/import-report.json`); after, it shows what calibrate wrote (each `calibration*.json`, one per
hypothesis say), each figure with its band, inside or outside, blind or not.

**A world** gets a tag per construct (a construct placed 41 times has one tag), lines by what each construct rests
on (records and pictures, pictures only, the request only), by its evidence grade or by certainty, the world's own
sources with their licences (click one to light the placements resting on it), the photograph the world was built
from (`reference.jpg` beside it), and each construct's own board on a click: its grade, where it stands and how
that is known, its sources, facts and rounds. A world with periods has a drawing for each.

**A dossier without a construct yet** shows the notes and an empty sheet that says so.

### What it reads, and what it never opens

Only Construct's own outputs: the scene or world (sources, facts, parts, periods, hypotheses, authoring rounds),
its glTF export, the dossier's build input (`build/facts.json`, `build/sources.json`, `build/import-report.json`),
the dossier's sources (`dossier/sources.json`; one the build input left out is listed as such),
`dossier/photos/credits.json` and the pictures it lists, `dossier/open_questions.md`, `dossier/plans.json` and
`dossier/open_data.json` when the research step wrote them, `calibration.json` (`ground-truth/` or
`verification/`), `ground-truth/map.json` and `metrics.json`. It never opens `heldout/` or
`dossier/ground_truth.json`; a dossier with a ground truth shows its figures only once `construct dossier import`
has split them from the held-out check.

**Plain words come from the research step**, never written by hand into the board:

- a fact's `label`: what is measured in plain words, the same for every publication of it ("Stylobate length"), and
  `about`: the part or group it is about ("platform"); both pass through `dossier import` into the scene;
- a source's `cite`: its short citation ("Powell 1905");
- each line of `dossier/open_questions.md` as `- [about] A plain question? Where it stands, naming the sources.`

Without them the board derives what it can: a fact's quantity in plain words (its period in brackets, "(today)"
or "(as built)", a survey year as "(measured 2007)", abbreviations spelt out, an axis-to-axis reading as a spacing:
"Spacing, west central, first bay (today)"), its group from the words of its key, "Author year" from a source's
author and year or title, the question up to its question mark.

### Pictures

The board fetches nothing. A picture is on the page only when it is already on disk: saved into `dossier/photos/`
at research by `construct fetch`, which writes its credit entry (the research step's rule: no asking, no licence
filter). Large
pictures are shrunk to 1600 pixels for the page in a headless browser when one is present (else they stay links);
`--no-images` leaves them all off. `--remove-images` deletes the downloaded files and keeps `credits.json`: every
link, credit, date and viewpoint stays, and the board shows links instead. A reference image that is
reference-only is never put on the page.

### Its colours

The board's colours are the construct page's own: read when the board is made from `viewer/hologram.js` (the house
palette: near-black, the light tones, cyan and violet) and `viewer/template.html` (its ink, dim and accent, its
warning colour), so the two never drift apart. The page itself holds no colour of its own (a test says so).

### The page

`window.BOARD` holds the data; `window.BOARD_API` drives it (`tab(id)`, `period(id)`, `source(id)`, `photo(i)`,
`construct(n)`, `fact(key)`, `home()`); `window.BOARD_STATE` and the body's `data-ready` and `data-period` say where
it is. three.js r180 (MIT) with its GLTFLoader and OrbitControls is the Hermes plugin's own bundle
(`viewer/three-bundle.min.js`); the line types are a dash pattern on its line material.
