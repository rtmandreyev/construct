# Worlds: constructs placed together

A world places whole constructs in one scene: your chair, clock and synthesizer in your house, your cars under it, a ship
overhead, a planet in the sky. It's a room, a street, a city, or a game map. Each placed construct stays whole. Its
parts, its sources, how each part is known, its critic's verdict and its joints all stay with it, under its placement's
id (`eames/seat-shell`, `vespa/photo-front`). A world is not a bigger construct. A construct keeps a construct's
budgets and checks, and a world has its own, for many constructs at once.

```json
{"format": "construct-world", "version": 1, "id": "my-villa", "title": "My Villa Savoye",
 "placements": [
   {"id": "villa", "construct": "villa-savoye"},
   {"id": "eames", "construct": "eames-lounge-chair", "on": "villa/living-floor-east", "at": [3.2, 0, -1.5], "yaw": 30},
   {"id": "fj62", "construct": "toyota-land-cruiser-fj62", "on": "villa/drive-through-ground", "at": [7.8, 0, -2.2]},
   {"id": "saturn", "construct": "saturn", "sky": {"diameter_m": 1.20536e8, "of": "globe", "distance_m": 3.844e8,
                                                   "azimuth": 120, "elevation": 25}}],
 "presentation": {"views": [{"id": "salon", "label": "Salon", "target": "villa/living-floor-east", "pitch": 30}]}}
```

Build and export it as you would a construct:

```sh
python3 construct_hologram/cli.py check my-villa.json                           # what overlaps, collides or floats
python3 construct_hologram/cli.py build my-villa.json --out out/my-villa        # the page, live, every placement whole
python3 construct_hologram/cli.py export my-villa.json --out my-villa.glb --pieces glued   # one file for Godot or Blender
```

## Examples

Seven worlds ship in [examples/worlds](../examples/worlds/): Dresden's Neumarkt, a measured world of a real square
then and now; four made of the constructs the plugin ships (the Villa adds a table designed for it); and two made in
Hermes from a single picture each, which bring their own constructs and artwork with them. In Hermes, `construct_world`
with `op: new` and `example` makes one the user's own, Dresden too. A world whose page would be over 32 MB (Dresden's
is 206 MB as one file) is built in pieces in Hermes, and its card loads them one file at a time, nearest the camera
first.

| World | What it holds |
|---|---|
| [Dresden's Neumarkt](../examples/worlds/dresden-neumarkt/) | The square around the Frauenkirche around 1930 and in 2026: 33 constructs on surveyed footprints and the 1 m terrain, two periods, ten dated photographs in its record and four set beside renders from the same places; opens in pieces, nearest first |
| [Rain Harbour, a night street](../examples/worlds/rain-harbour/) | A game level from a concept picture: a 60 m wet street, its towers, eight bilingual neon signs and a drivable hero car; 21 constructs placed 50 times, made in masterpiece rounds, then 12 world rounds |
| [Stortorget at Christmas](../examples/worlds/stortorget/) | Stockholm's old square at its Christmas market, from a photograph: eight houses researched one by one, one stall placed 41 times, the spruce, the lamp |
| [The shed and the things around it](https://rtmandreyev.github.io/construct/worlds/the-shed/) | The garden shed with its planned deck and log store, a VW T1 Samba by the log store, a Vespa GS 150 by the door, State Bench and Rietveld's Red-Blue Chair inside, the chair by the door |
| [The Villa Savoye, lived in](https://rtmandreyev.github.io/construct/worlds/villa-savoye-lived-in/) | The salon with an Eames chair, a Tompion clock and two tables (designed for this world) carrying a Braun SK 4, a Revox A77, a Leica M3 and SERUM 2 / 61; a Jackson by the studio table; a Land Cruiser and an Aston Martin DB5 under the pilotis; KESTREL far off over the roof |
| [A street of landmarks](https://rtmandreyev.github.io/construct/worlds/a-street-of-landmarks/) | The Duomo di Milano, the Sainte-Chapelle and the Sagrada Família on one street at their real sizes, Neuschwanstein across it |
| [KESTREL at Saturn](https://rtmandreyev.github.io/construct/worlds/kestrel-at-saturn/) | KESTREL at work by Saturn's rings, the planet at its real size from about 350,000 km |

## Placements

| Key | What it does |
|---|---|
| `construct` | A scene's path (relative to the world's file), another world's path (a district in a city), or a name a resolver knows: the gallery's constructs, or the Hermes plugin's projects and stock constructs |
| `at` | metres. With `on`, x and z are on the host and y is a lift above its top |
| `yaw`, `rotate` | degrees: about up, then about x, y, z |
| `on` | an earlier placement (it stands on that placement's ground) or `placement/part-id` (on that part's top: a floor, a deck, a table) |
| `scale` | 1 is real size. Anything else is disclosed by the world's audit and wherever it is shown |
| `floating` | it's meant to hover: a ship, a hanging lamp |
| `sky` | `{diameter_m, distance_m, of, azimuth, elevation}`: far away, at its real angular size (a planet, a moon). `of` names the part `diameter_m` belongs to (Saturn's `globe`), so its rings and moons come at the same scale; without it, `diameter_m` is the whole construct's size. Never what a view fits |
| `label` | the name shown for it (by default its construct's title) |
| `note` | why it is there |
| `building` | an id the placements of one building share, when it is built in pieces (a nave and a choir, a block's houses). Shell closure checks them as one shell across their seams; placements whose boxes touch are checked so without it (`check`, below) |

A world's `presentation.views` name its own views (`{id, label, target, yaw, pitch, distance, cutaway}`; `target` is a
placement or `placement/part-id`, such as a room's floor). `fov` is a view's lens, its vertical field of view in
degrees (more than 0, less than 180: the projection 1/tan(fov/2) exists only between them); without it a view has the
page's 34. A camera given as where the eye stands, the point it looks at and its lens (a review camera, a photograph's
viewpoint) is a view `{id, label, eye: [x, y, z], target: [x, y, z], fov}`: drawn from exactly there, with no
fitting, in the page, `review`, stills, sheets, boards and films; it takes no yaw, pitch, distance or fit, and its eye
stays within 88 degrees of the horizon (past that the page turns the picture north-up). The page lists them (in Hermes, the card's **Views…**) after the
whole world and before each placement. A view whose id is a period's (`now`, or `now-west`) shows that period too,
on the page, from a host and in `review`, stills and films (a `--period` given to a capture holds it).

The solid view cuts away what stands between the eye and a view's target only when the view looks into something:
its target stands under another placement's part (a bench in a shed, a car under the pilotis), or its camera does
(a camera saved in a room). A view from outside, down a street or across a market, keeps its foreground: the
façades are what it shows. A view says otherwise with `"cutaway": true` or `false`.

The same construct placed many times is compiled once. A world can place worlds, up to eight levels deep: a city
holds districts, a district holds buildings, a building holds rooms. Ids join with `/` at each level. Coordinates
reach 1,000 km from the origin, and an optional `origin: {lat, lon}` ties the world to a place on Earth.

## What reads a world

- **The page** draws it like a construct.
  - The caption says how many constructs it holds.
  - Provenance (P) shows every part's evidence across the world, and the solid view (S) works too, and cuts away what stands between you and the room a view looks into.
  - A view frames each placement.
  - Every joint opens: the viewer keeps joint and motion poses in a texture, so a world's dozens of doors, lids
    and hinges are not limited to a construct's sixteen.
- **The world's audit** (and `construct check`) says:
  - when placements overlap;
  - when one runs into the construct it stands in: each of its parts is checked against the host's, all but the
    part it stands on, so a car parked under a house must clear the columns;
  - when a placement stands where another's door, lid or cowl opens (each joint's open pose is checked too);
  - when one stands on nothing, and when one isn't at real size;
  - shell closure: each gap in a member's shell the outside sees into (`shell-leak`: where, how wide, from which
    yaws, the parts on each side), every member's own check moved into the world, and across the seams of members
    that form one building: two placements whose boxes touch (within 5 cm; never the site or a placement others
    stand on as a whole) or that share `building` are checked as one shell, and a gap at their seam is reported once,
    by the pair (a member open at its seam alone is closed by its neighbour, or the slot between them is found). A
    gap between one member's own parts is that member's when it has an inside of its own and its own check looks at
    least 2.5 times closer than the pair's: listed under it if that check finds it, else not at all (a terrace's
    houses keep their seam gaps: a side closed only by the neighbour). A pair with a much smaller member (a radio on a
    table) is checked at twice the cells.
    Each result is cached by what the members are made of and where they stand, so a world checked again is
    checked at once; `check --no-shell` leaves it out.

  Each placed construct's own audit stays its own.
- **Exports:**
  - **glTF:** one file. Each placement is a group named after it. Each construct's own material map (the
    `scene.materials.json` beside its scene) is merged in under its id. Every joint is in the `open` animation.
    Each construct's artwork is a textured quad under its part, in glTF and OBJ.
  - **Godot:** with `--pieces glued`, the world is a game map. Its fixed body stays put; doors, lids and wheels
    swing on their joints through `construct_joints.gd`.
  - **Blender:** the add-on imports a world (`.json`) with the usual build, open, metal and finish sliders.

## From the command line

`construct world <op> <folder>` does the same as Hermes' `construct_world` on any host with a shell (Claude Code,
Codex, Antigravity, an MCP client's terminal, the Hermes skill's `scripts/cli.py`). The folder holds `world.json` and
`constructs/`; each change is validated, compiled and audited before it is written (nothing is written when it would
not be valid), and the world as it was is kept in `edits/`, so `undo` takes the last change back.

```bash
construct world new yard --title "The yard" --construct examples/garden-shed
construct world place yard --construct examples/eames-lounge-chair --id chair --on garden-shed/floor-deck --at 1,0,0 --yaw 30
construct world place yard --batch placements.json      # several at once: [{construct, id?, on?, at?, yaw?, ...}]
construct world move yard --id chair --at 1.4,0,-0.1
construct world list yard --id garden-shed               # the placements, the audit, and where things can stand
construct world view yard --label "By the door" --target chair --distance 3
construct world view yard --label "From the gate" --eye=-4,1.7,9 --target 0,1,0 --fov 70   # a camera: eye, target, lens
construct world record yard --approach '{"mode": "measured", "place": "Athens"}' --sources sources.json
construct world refresh yard                              # the placed constructs copied in again from their sources
construct world undo yard
construct build yard/world.json --out yard/build
```

`--construct` takes a scene, a world.json (a world placed whole) or a folder holding one. `world record <folder>
--members a,b` keeps the world's plan, its members built for it and not placed yet (`authoring.members`: names
beside the world, or paths): a pack of the world carries them ([PORTABLE.md](PORTABLE.md)). A building (category
architecture) is placed, or refreshed, only with its solid view answered: every solid-view or opening warning
(`no-surface` among them: a part drawn only as lines, clear of every surface) fixed
(`construct check` gives each one's fix), or given a reason in `defects.md` beside its scene (one line per
warning, `- <part id> (<code>): <reason>`); otherwise `place` refuses and names each open warning, its part and its
fix. The owner (only the owner: an agent never does this on its own) can override it in words,
`--accept-open-warnings "<why>"`, kept in the world's `authoring.accepted_open_warnings`. The Hermes world tool
(`new`, `place`, its batch `placements`, `refresh`) and the Desktop's place by hand refuse on the same terms with
the same text; they have no override (it is the owner's, on the command line). `--period-map
THEN=c540bc` says which of a member's own periods shows in a world period (left out: the same id, then the same
kind, then the nearest date). `--json` prints the result for a program.

**Masterpiece mode.** `world new|record --mode masterpiece` (or timeboxed, unbounded) keeps the mode the world was
asked for in `authoring.mode`, and `--judged a,b` (or `all`) the members the user named (`authoring.judged`). Such a
world is finished only when its own rounds run (`rounds start world.json --dir <world>/rounds`: a critic on its renders
and saved views) and the runs of its judged members, members that carry likeness and members whose own tier is
masterpiece have reached a stop rule on the versions placed. Until then `build`, `check`, `explain` and `world
record` say NOT FINISHED, list what is missing and the next command, and exit 3; the built world's outcome reads
`unfinished`. Only the owner lowers the mode, `--accept-mode-change "<why>"`, kept in `authoring.mode_changes`.
The rules: the skill's [rounds](../skills/construct/references/rounds.md) reference, The masterpiece gate.

`construct board yard` makes the world's [evidence board](BOARD.md): a tag per construct (one for a construct
placed many times), lines by what each rests on or how well it is documented, the world's sources and the
photograph it was built from with their licences, each construct's own board on a click, and then and now for a
world with periods. In Hermes, `construct_inspect` with `board=true`.

### Building the members: a lean round

A world's members are built in rounds like any construct, and a world has many of them, so each round is built
cheaply (finding 52: Prague's builders re-read 4,848 M cached tokens against 147 M new input). Every `rounds record`
writes the next round's `brief.md` in the member's run folder: what the round must fix (at most four ledger items),
the files and the steps, never the history. Start each round's builder in a fresh session from it; let it look at
renders through a short side call that answers in text, read the scene by `construct rounds parts --item D3` (or
`--part`, `--match`, `--index`) and the audit by `construct check --summary`; end the session after `record`. The
quality rules are unchanged: at most four items a round, one fresh blind critic, the stop rules. `python3
scripts/round_tokens.py <run folder>...` measures what a round sends today and lean, with no model: on eight Prague
and Dresden members, a round's own reading fell from 40 to 218 thousand tokens to 4 to 15 thousand, and the context
each turn re-reads by 9 to 13 times ([rounds](../construct_hologram/skill/references/rounds.md)).

### Running many members at once: the scheduler

`construct world schedule <world> --runs 'members/*'` says what a world run starts now (finding 45: Prague's run
averaged about 3 jobs over 38 hours, its builders idle while their critics judged, its memory guard stepping down
and never back up, a full re-verification after every batch). It reads each member's own `state.json` and a reading
of the machine (free memory, swap, free disk), and writes only the world's `schedule.json`:

- how many jobs at once, down under memory, swap or disk pressure and back up after a few calm readings;
- which ready members get a builder (the least advanced first, from each run's `brief.md`); a builder that has
  handed its round to a critic takes another member, so one round is in flight per member and builders stay busy
  (`--building a,b` when you start them, `--free a` when one ends without a packet);
- which packets wait for ONE fresh critic;
- light acceptance of a member that stopped (its rounds result and a placement check), with the world's full
  verification at a checkpoint (every six acceptances, and at the end; `--verified a,b` after it passes);
- `construct rounds extend --rounds 2` for a member stopped at its round cap while still improving (its best is its
  last round or the one before), up to 18 rounds; after a round that did not win, the next goes to a fresh builder
  that carries nothing over (a second round without a win still stops the member, as ever).

Each is a switch kept in `schedule.json` (`--set pipeline=false`, `adaptive`, `light_accept`, `extend_improving`,
`fresh_on_plateau`; `max_jobs`, `checkpoint_every`, ...): false is the old behaviour, so any of them can be taken
back. The quality rules are the runs' own and unchanged. In Hermes, `construct_command` runs it. Tested with a
simulated builder and critic and no model (test_scheduler: 24 members on a machine whose memory another program takes
for two hours): the world finished in 1,305 simulated minutes against 4,225 the old way, at 8.1 jobs at once on
average against 1.9, with 4 full verifications against 23, and the guard stepped back up once the memory was free.

## In Hermes

`construct_world` places, moves and removes constructs in a world from the chat, and shows each change live:

- `op: new` with a title and the construct that holds the rest;
- `op: place` with `construct`, plus `on`, `at`, `yaw`, `scale`, `floating`, `sky` or `note`; or `placements`, a
  list of these, placed together with one check and one rebuild;
- `op: move` and `op: remove` by placement id;
- `op: list`, with an id to list the surfaces things can stand on;
- `op: view` with a label and a target (an id, or one made from the label): a named view on the page (`remove: true`
  drops it);
- `op: refresh`, with an id or for all: the placed constructs copied in again from their own projects as they are
  now (after improving them), checked and rebuilt; a check that fails leaves the copies as they were;
- `op: tidy` with `projects`: scratch projects made on the way archived (kept, off the Constructs page);
- `op: record` with `approach` and `sources`: how the world is made and what it rests on (below), kept in the
  world (`authoring.approach`, `sources`); `op: new` takes them too, and `op: list` shows them. `mode` and `judged`
  record a masterpiece world (above); while its rounds have not reached a stop rule, `record`, `list` and every
  rebuild say `status: NOT FINISHED` with what is missing and the next command. The tool never lowers a recorded
  masterpiece mode (the owner does, on the command line).

In Hermes Desktop a world's card has **Arrange**. Click a construct and drag it, and it rides on whatever is under the
pointer (a floor, a table, a roof; a wall stops it; Alt keeps its level). Shift-drag or Q/E turns it, the arrows
nudge it, Page Up/Down lift it, Backspace puts it back; Duplicate and Remove are on its bar. What stands on it (on it, or on one of
its parts) goes with it, as a table carries what is on it. **Save** runs `/construct arrange <world> <changes>`
in the gateway, without calling a model. The world is checked with the moves, written back as each placement was
placed (absolute, or on its host), logged as the user's in `edits/log.jsonl` and rebuilt. `/construct undo <world>`
steps back one saved change, the agent's or the user's. Any world page does the same with A; outside Hermes,
`HOLO.arrange.changes()` gives the moves.

**Quality.** A world asked for from a picture or a description is made to a masterpiece's standard: each missing
construct in its own subagent, in masterpiece rounds with a fresh critic each round, and the whole world judged
against the picture at the end. Every building is brought to that bar, seen from the main views or not, since a
world is a sandbox whose buildings get moved: everything is placed first, and blocks are scaffolding, counted in the
report until none is left. In Hermes this takes an orchestrator subagent per construct, so it needs
`delegation.max_spawn_depth: 2` in Hermes's config. Say "fast" for one pass each, much quicker and cheaper.

**A real place: a world, or a measured world.** When the agent recognises a real place (named in the request,
or seen in the pictures), its plan names the place, which lets you check it recognised the right one, and asks once:
"A world, or a measured world (about an hour or two more, on the city's survey data)?"

| | A world ("make me a world of …") | A measured world ("make me a measured world of …") |
| --- | --- | --- |
| What it is | the workflow above: the pictures set the look, each building identified and researched by name; what has no data (stalls, a tree) designed from the pictures | the same, plus open footprints, heights or a 3D city model and terrain (each licence recorded), and a short dossier per building |
| Where each building stands | where the pictures put it | on its real footprint (`construct footprints`), its position verified with a band |
| How parts are graded | the sizes the research found by their source (a published height verified), only the rest inferred; never all inferred | by axis, as the T1 Samba is: size verified or traced where known, shape traced or inferred |
| What the critic judges against | the pictures | the pictures and the data: the data wins on size and position, the pictures on appearance |
| The check | none | a held-out check when independent data exists (`calibrate`) |
| The report (`construct explain world.json`) | how it was made, the world's measure, each building's grade, the licences | the same, with the check and what is unknown |

Either can be **fast** (one pass per construct, a stated draft). A measured world costs more, never by taking time
from the rounds. If no usable data exists, it says so (`approach.data: "none"`) and goes on from the pictures. Only
"measured" or "not measured" in the request chooses without the question; "from these photos" or "make me a world
of …" alone still gets it. A concept picture or an invented place gets no question: it is a world. A then and now of
a place is always a measured world. The choice is kept in the world (`approach.mode`: `standard` or `measured`), so
later changes keep it. In a measured world the world is warned when it holds measured data that no placement stands
on (`all-inferred`), or records no data at all and does not say so (`measured-no-data`). The support check applies to both.

**Pictures.** Pictures you attach anchor the date and the views: the agent copies them into the world's folder,
records each as a source with its photographer's credit, and gives them to every critic. It also researches every
photograph of each building it can find online, without asking, and lists each construct's faces with the picture
that shows it, or says the face is inferred (see [Historical](HISTORICAL.md#photographs-in-either-kind-of-world)).
Say "only these photos" to keep it to yours.

What a world places comes from three sources:
- the user's own projects;
- the constructs the plugin ships;
- the whole gallery, fetched by name from this release on GitHub.

Each placed construct is copied into the world's folder (`constructs/<name>/`, named after its project or its
scene's id, with `.source.json` saying where it came from), so a world travels whole and can be shared. A change
to the original shows only after `op: refresh`.
`construct_check` checks a world, and `construct_export` exports it, as they do a construct.

## Limits

| Budget | A construct | A world |
|---|---|---|
| Lines (page) | 48,000 | none: the page draws what is on screen |
| Triangles (page) | 64,000 | none: the page draws what is on screen |
| Triangles (solid, exports) | 267,000 | 2,000,000 |
| Joints | 16 | none (the viewer's texture holds them) |
| Placements | — | 4,096 |
| Extent | 500 m | 1,000 km |
| A file of a world in pieces | — | under 25 MiB (a placement's piece is split before 24 MiB) |

A world's page grows with what it holds. The thirteen placements of the Villa Savoye example come to about
120,000 lines and 125,000 triangles; Stortorget's 53 to about 210,000 lines and 275,000 triangles.

**A world drawn whole, as the camera needs it.** A world's page carries every part of every construct: no line or
triangle cap switches it to an overview any more (a cap of 400,000 did, and threw Prague's faces and details away).
Each frame draws what the camera needs: each placement is a piece of the page (its runs of lines, fills, points
and surfaces, and its box), and a piece wholly outside the view is not drawn. That changes no pixel: on Rain
Harbour's 41 views, light and solid, none differs from the page drawn whole. `?lod=0` on the page's address draws
every piece, always. A finer skip, a part whose largest copy would come to less than one device pixel, is in the
viewer but off; `?lod=1` turns it on (it changes a few light-view pixels where parts are under a pixel). The
world's checks, audit, exports and picking work on the whole world either way.
Measured on a copy of Dresden (25 members: 715,699 lines, 760,036 triangles, a 202 MB page) back to
back with the same page under the old viewer (headless Chrome on a shared Retina Mac, 1280 x 800 at 2x, six
alternating runs each): first picture 3.6 s (3.9), JS heap 176.5 MB either way, a frame over the world's 38 views
21.3 ms in light and 11.2 ms solid (26.2 and 9.8), the runs' spread wider than the difference; with the sub-pixel
skip on, 22.1 and 9.7 ms, so it buys no frame time there.
The page carries those lines, fills and points packed: little-endian Float32 in base64, one chunk per run of a
placement's records (`packed` in the page's geometry), which the viewer turns back into the same arrays before it
draws. Nothing drawn changes (Rain Harbour and Stortorget, 48 views each, light and solid: no pixel differs); the
page is 12 to 14% smaller and its JS heap a third to a half of what it was (35.3 to 10.9 MB, 41.7 to 21.9 MB),
first picture 0.52 to 0.49 s and 0.47 to 0.43 s (five alternating runs each on this Mac).

**A world in pieces, for a web host.** `construct build world.json --out build --pieces` also writes the world as a
folder a static web host serves, `build/site/`: `index.html` (the page's code), `pieces/geometry.json.gz` and
`pieces/solid.json.gz` (what the page carries, without the bytes its placements own) and one gzip piece a placement
in `pieces/` (its lines, fills and points and its share of the solid view; split before 24 MiB, so every file stays
under a host's 25 MiB). Opened over http, the page fetches its JSON, draws at once (the ground, the grid and what no
placement owns) and fills in nearest the camera first, six pieces at a time, each placement drawn when its piece is
in; the solid view (S) and a world's evidence outlines come once the last piece is in. Then the page is the single
page, byte for byte: every piece goes back where the single page holds it, and the environment, buffers and solid
view are made again as the single page makes them, so no pixel differs (Dresden, 49 views, light and solid; Rain
Harbour, 48 views, light and solid). `construct.html` stays one file, for offline use and for small worlds: a
browser does not fetch pieces from a page opened as a file.

Measured on the copy of Dresden (33 members, 930,958 lines, 1,005,868 triangles) on stock 1.4 and in pieces, three
alternating runs each (headless Chrome, 1280 x 800 at 2x, a shared Mac): the single page is 204.8 MB and draws its
first picture in 3.4 to 4.0 s; in pieces it is a 0.2 MB `index.html`, 2.3 MB of JSON and 33 pieces of 26.1 MB in
all (the largest 1.3 MB, gzip), first picture 1.0 to 1.5 s and every piece in by 2.2 to 3.3 s, served from
this Mac. JS heap after a GC 47.0 MB either way; frame times over the 49 views within the runs' spread.

To publish a world folder: copy `build/site/` as it is to any static host (Cloudflare Pages takes 25 MiB a file
and 20,000 files; Dresden is 36 files) and open its `index.html`. To look at it on this machine first:
`python3 -m http.server -d build/site 8000` and open `http://localhost:8000/`.

**An overview of full-detail constructs, when asked.** An **overview** draws each construct without its
`detail` parts (a part drawn in the `identity` tone stays), so its masses, structure and identity features stand
where they are, and the world's audit counts what is drawn. Each construct is still compiled and
checked whole, and the build writes each one's own page, whole, beside the world's (`members/<its folder>/`):
double-click a construct on the world's page and it opens whole over the world (← WORLD, or Esc, comes back; in
Hermes the card shows it, with **Back to the world**). Measured on a Retina Mac, the ten houses as an overview are a
27 MB page (104 MB whole), first frame in 0.2 s (0.8 s), 60 fps orbiting (48). The switch is
`presentation.world_detail` in `world.json`, or `construct build --world-detail`:

- `auto` (the default) and `full`: every construct whole (auto was an overview over the old page cap);
- `overview`: always an overview.

Exports are always whole: an overview is the page's, never the model's. The caption says when a world is an overview,
and the build's report gives the lines drawn and whole.

**A world over the budget.** A world's solid surfaces are capped at 2,000,000 triangles, for the page and for an
export alike. Past that, `construct build` and `construct export` refuse it and say so. Build it at
`--world-detail overview` instead (each construct whole on its own page), or, if you want it whole anyway, add
`--whole`: you get one page or one file, which may be slow to open, or not open, on a smaller machine.

**Instancing.** A construct placed at least eight times (Stortorget's 41 market stalls, Prague's 34, a row of
lamps) is written to the page once and drawn by the GPU in one draw for all its copies: its lines, fills and points in
a texture, its solid surfaces in one indexed buffer, and a table of copies (rotation, scale, offset, first style,
assembly span) the shaders apply exactly as the world placed it. Every placement keeps its own parts, styles, audit
and provenance; the geometry the audit and exports read is unchanged. Fewer copies stay as they were: their extra
draws cost more than the shared vertices save. `presentation.instancing: false` in `world.json` writes every copy
out. Measured in headless Chrome on a Mac's GPU (1280x800; frame times the median of six runs of 240 frames, the
code before against this; the drawing is the same to a few pixels of rounding):

| World | Repeated | Page | Load | Frame, light | Frame, solid |
|---|---|---|---|---|---|
| Stortorget | 41 stalls | 61.2 to 24.0 MB | 1.38 to 0.84 s | 18.2 to 17.9 ms | 17.5 to 17.2 ms |
| Prague | 34 market stalls | 77.2 to 67.1 MB | 0.81 to 0.73 s | 6.86 to 6.87 ms | 5.56 to 5.58 ms |
| Rain Harbour | two to six of each | unchanged | unchanged | 0.144 to 0.145 ms | within noise |

Larger worlds (a city) will need what a construct page never needed:
- drawing each repeated construct once, instanced;
- leaving out what is off screen;
- far placements as outlines;
- loading in chunks as the camera needs them (the page already carries its numbers packed per placement, all
  decoded before the first frame).

The format already carries what these need: repeated placements of one construct, and placements that are
themselves worlds.
