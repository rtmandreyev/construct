# Construct

**Give your agent the thing, not another picture of it.**

The website: **[constrvct.dev](https://constrvct.dev)**.

https://github.com/user-attachments/assets/8c39a196-9910-46a0-9746-4f15965adf15

<p align="center"><sub>Construct in Hermes Agent, in 90 seconds. It works the same way in Claude Code, any MCP client, any OpenAI-compatible endpoint, or the Claude and ChatGPT apps.</sub></p>

**Construct is a tool for AI agents. It turns everything that can be found out about a thing into one exact,
checked description of it: its named parts at their real sizes, how they fit together, open and move, and how
each one is known, measured or guessed.** An agent does the research and writes the description. Construct
checks it and builds from it, and the same description always gives the same result. Put constructs together and
they make a **world**: a room, a street, a whole game level. Inside a world every construct is still whole, with
its own parts, sources and joints, so you can move, reuse or open any of it.

**Describe a thing, or show a place, and your agent makes one construct of it: an object it can keep working
with.** Everything else is a use of that one object: an animated model in lines of light, in the **Measured Light**
style (a single web page you can open anywhere, honest about what is known), a 3D model with named parts and working
joints, stills and films, a print, a model kit, a CAD file, or one piece of a world made with others. Change a part
and rebuild, and every one of them follows.

A world can be asked for in plain words, put together from constructs you already have, or made from a single
picture. Given one picture of a place, it builds the place zero-shot. [Stortorget](examples/worlds/stortorget/),
Stockholm's old square, was made from a single photograph and stands almost exactly as the photograph shows it.
[Dresden's Neumarkt](examples/worlds/dresden-neumarkt/) goes further: a real square measured house by house, on
surveyed footprints, as it was around 1930 and as it stands now, set beside photographs of both.
[Rain Harbour](examples/worlds/rain-harbour/) is a game level made from one concept picture, ready to open in Godot,
Unity or Unreal. And a world comes apart again, construct by construct: rearrange it by hand in Hermes, or take any
one construct out to open, export or reuse on its own.

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/sainte-chapelle/"><img src="docs/media/assembly-sainte-chapelle.gif" width="32%" alt="The Sainte-Chapelle construct assembling itself"></a>
  <a href="https://rtmandreyev.github.io/construct/db/kestrel/"><img src="docs/media/assembly-kestrel.gif" width="32%" alt="KESTREL, an invented ice tug, assembling itself, its cradle arms opening and radiator wings folding"></a>
  <a href="https://rtmandreyev.github.io/construct/db/toyota-land-cruiser-fj62/"><img src="docs/media/assembly-toyota-land-cruiser-fj62.gif" width="32%" alt="The Toyota Land Cruiser FJ62 construct assembling itself"></a>
</p>
<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/worlds/rain-harbour/"><img src="docs/media/world-rain-harbour.gif" width="32%" alt="Rain Harbour assembling as a world: the towers of a night street, its neon signs in English and Chinese, then the hero car"></a>
  <a href="https://rtmandreyev.github.io/construct/worlds/the-shed/"><img src="docs/media/world-shed.gif" width="32%" alt="The shed and the things around it assembling as a world: the shed with its deck and log store, the VW T1 Samba and the Vespa"></a>
  <a href="https://rtmandreyev.github.io/construct/db/worlds/stortorget-at-christmas/"><img src="docs/media/world-stortorget.gif" width="32%" alt="Stortorget assembling as a world from the photograph's viewpoint: the gabled houses, the Christmas tree, the lamp and the rows of market stalls"></a>
</p>
<p align="center"><sub><b>Constructs</b> (top): the Sainte-Chapelle and the Toyota Land Cruiser FJ62 by Claude Opus 5.5, KESTREL, an
invented ice tug, by GPT-6.1 Sol, each in masterpiece mode. <b>Worlds</b> (below): Rain Harbour, a game level, and Stortorget at
Christmas, each made by GPT-6.1 Sol from one picture; the shed and the things around it, made of constructs from the
gallery. <a href="https://rtmandreyev.github.io/construct/">Open the gallery</a>, the featured view of the construct
database, where every construct opens live to orbit, replay and examine, with its record (<a href="#database-and-gallery">Database and gallery</a>); <a href="docs/for/invent-from-what-exists.md">how KESTREL was made</a>,
<a href="examples/worlds/stortorget/">how Stortorget was made</a>.</sub></p>

- **Construct for Hermes.** A native Hermes plugin. Ask for a thing in plain words and the construct appears live in the chat, with its 3D model, kit and NetLogo runs beside it. You can also place your constructs together into worlds. `hermes plugins install rtmandreyev/construct#hermes/construct` ([what it does](hosts/hermes/construct/README.md), [Villa Savoye in Hermes, step by step](docs/for/hermes-walkthrough.md), [worlds, step by step](docs/for/worlds-walkthrough.md)).
- **Every piece stays separate.** In a world made from one picture you can still handle each construct on its own: move a car, turn a tower, swap the signs, open a door on its hinge, export it to Blender or Godot, or reuse a building in another level ([Rain Harbour, before and after](examples/worlds/rain-harbour/#changed-by-hand)).
- **Any agent, any model.** Claude Code, Hermes, any MCP client or any OpenAI-compatible endpoint, or by hand.
- **Honest about what is known.** Every part says how it is known, for its size and its shape separately, and every guess is shown in a shade of how firmly it is held. [What each mark means](docs/PROVENANCE.md).
- **One house style.** Models never choose the colours, so every construct looks like it belongs with the rest.
- **It repairs itself.** Every problem comes back with where it is and how to fix it.
- **Nothing to install.** It needs only Python's standard library and a browser. There are no API keys and no network service inside Construct.

## Find your path

| You… | Construct gives you | Start here |
| --- | --- | --- |
| ***Everyday*** | | |
| want a model of **anything you can describe** | A thing you describe, as a construct you can turn, replay and share | [Make a construct](docs/for/anyone.md) |
| want a **digital copy of something you own** | Your chair, guitar, camera or heirloom in 3D from your photos and whatever its maker publishes, showing what was measured and what was guessed | [Copy your thing](docs/for/copy-your-thing.md) |
| are planning a change to your **home or garden** | Your shed, room or garden as a model to try the change on first: a deck, shelves, an extension, a new layout. A planning model, not a survey | [Try it on a copy](docs/for/home-and-garden.md) |
| want to customise or restore a **vehicle** | Your car, bike or scooter from its published sizes and your photos, your parts told apart from the factory's: try wheels or a new colour, plan a restoration, make a model of it | [Your vehicle](docs/for/your-vehicle.md) |
| need a part that is **missing or broken** | A knob, bracket or cover drawn to the thing it fits, as a print or a CAD file someone can make | [Make the part](docs/for/replace-a-part.md) |
| want **a place from a photo**: a square, a street, a building, your neighbourhood | One photograph is enough to start (Stortorget, from one); more pictures make it closer, up to a measured world, house by house, each part saying how it is known ([Dresden's Neumarkt](https://rtmandreyev.github.io/construct/db/worlds/dresden-neumarkt/): 33 constructs on surveyed footprints, then and now, published in pieces that load nearest first) | [Stortorget, start to finish](examples/worlds/stortorget/) |
| want **your things together in one place** | Your house with your furniture, your car and scooter under it, a ship over the roof: whole constructs placed at real size, arranged by asking or by hand | [Worlds, step by step](docs/for/worlds-walkthrough.md) |
| want a **model kit of your own thing** | Your scooter, house or guitar as a kit to print, glue and paint, with a booklet ([one to open](https://rtmandreyev.github.io/construct/examples/vespa-gs150/kit/assembly.html)) | [A kit of your own](docs/for/a-kit-of-your-own.md) |
| want to **show someone what you mean** | A model a builder, a fabricator or a friend can turn and measure, and a file for their own tools | [Show what you mean](docs/for/show-what-you-mean.md) |
| ***Professionals and creators*** | | |
| are a **maker** with a printer or CAD | A construct as one checked print at your printer's largest size (Tompion's clock: 21 cm on a desktop printer, 10½ hours in PrusaSlicer), a model kit with plates, a booklet and its steps in 3D ([five to open](https://rtmandreyev.github.io/construct/tour.html#kits)), and true CAD shapes in FreeCAD and STEP | [Print, kit, CAD](docs/for/makers.md) |
| create **new ships, creatures or places** for a game, film or story | New things designed from real ones: a construct, a 3D model with working parts, a film ([see KESTREL](https://rtmandreyev.github.io/construct/db/kestrel/), an invented ice tug) | [New things from real ones](docs/for/invent-from-what-exists.md) |
| have **software or a documented system** you wish were a physical product | Its documented functions mapped to controls, displays and the parts inside, what the documents fix kept apart from what is designed (one worked example: a software synthesizer as a 61-key instrument) | [Documentation → product](docs/for/documentation-to-product.md) |
| are a **game developer** | Props in named parts at their real size, with doors and lids on working hinges in Godot, FBX for Unity and Unreal; models of what your game needs instead of stock ones; a whole level from one concept picture ([Rain Harbour](examples/worlds/rain-harbour/): 21 constructs placed 50 times, a hero car, one command to a Godot map) | [Into a game engine](docs/for/game-developers.md) |
| are a **3D artist** | A construct or a whole world in Blender with its build, joints, metal and finish on sliders, painted from a small material map ([the Villa Savoye](examples/villa-savoye/), 396 parts, and [the Villa lived in](https://rtmandreyev.github.io/construct/worlds/villa-savoye-lived-in/), a world of 13, rendered in Cycles); OBJ in quads to model over; FBX and USD | [Into Blender](docs/for/3d-artists.md) |
| make **images or a visual identity** | Designed objects that stay the same from every camera and in every medium, instead of being redrawn for each picture, and that can be combined: stills, profile pictures, loops, a film's sets and screens ([Sonastra](docs/MADE-WITH-CONSTRUCT.md#sonastra): the starship ARGUS in Spotify images and Canvas loops, and in a film as a hologram, a technical drawing and a studio model) | [Made with Construct](docs/MADE-WITH-CONSTRUCT.md) |
| build a **website or a 3D web experience** | Constructs and worlds drawn live in the browser, each still a scene you can open, check and change: the Construct website itself ([constrvct.dev](https://constrvct.dev): its Earth with measured places, the Canticle world and every construct shown there) | [constrvct.dev](https://constrvct.dev) |
| work in **film and motion** | A construct that assembles across your track, pausing, surging and flaring with the music, shimmering with a vocal stem ([three films](https://rtmandreyev.github.io/construct/tour.html#films); the album film [*Unseen/Seen*](https://www.youtube.com/watch?v=941vift2JRg), whose sets and screens are constructs); keyed reveals in Blender; a world's named views as shots | [Film mode](docs/for/film-and-motion.md) |
| are an **educator or researcher** | An agent-based model's run drawn as a construct, compared, printed, filmed | [Models come alive](docs/for/educators-and-researchers.md) |
| work in a **museum or archive** | Reconstructions where every part says how it is known (measured, traced, seen in a photo, designed), sources cited and the critic's verdict kept: [Tompion's clock](https://rtmandreyev.github.io/construct/db/tompion-year-going-clock/) from the Royal Collection's record, [Stortorget](examples/worlds/stortorget/) house by house. A building or a place then and now, with competing readings of what is lost, a check against figures held back from the build, and an Evidence Board of its sources ([the Parthenon](examples/parthenon-then-and-now/), [Dresden's Neumarkt](https://rtmandreyev.github.io/construct/db/worlds/dresden-neumarkt/)) | [Honest reconstructions](docs/for/museums-and-archives.md), [Historical mode](docs/HISTORICAL.md) |
| are a **developer** | A scene contract that is data, a check that returns each problem with its path and a fix (a gap the outside sees into among them, which no masterpiece round keeps), the same scene always built the same; a command line, an MCP server, skills, and a Hermes plugin with thirteen tools (`construct_world`, `construct_export`…); work packed and resumed on another host; an open database of 84 constructs and 5 worlds to add to by pull request | [Build on it](docs/for/developers.md) |

## New in 1.4

Every change with pictures and the commands to try it: **[What's new in 1.4, a walkthrough](docs/NEW-IN-1.4.md)**.

<p align="center">
  <a href="examples/parthenon-then-and-now/"><img src="examples/parthenon-then-and-now/dossier/photos/parthenon-ne-2021.jpg" width="49%" alt="The photograph: the Parthenon from the north-east in June 2021, the east front on the left, the north colonnade running away to the right"></a>
  <a href="examples/parthenon-then-and-now/"><img src="examples/parthenon-then-and-now/blender-ne-2021.jpg" width="49%" alt="The Parthenon construct at NOW, in Blender, from the same place"></a>
</p>
<p align="center"><sub>The Parthenon from the north-east. Left, the photograph, 21 June 2021 (George E. Koronaios, CC BY-SA
4.0); right, the construct at NOW, rendered in Blender from where it was taken, the camera solved from points picked in
the photograph (within 0.27 % of the picture's width on average). <a href="examples/parthenon-then-and-now/">The construct
and its record</a>.</sub></p>

- **Dresden's Neumarkt, a real square then and now.** 33 constructs, the Frauenkirche among them, on footprints
  surveyed in the city's open data and its 1 m terrain, as the square was around 1930 and as it stands in 2026.
  Switch the period and the houses that were lost or rebuilt change. Ten dated photographs from 1898 to 2024 are in
  its record, and it loads in pieces, nearest first. It was made almost entirely by Gemini 4 Hydrogen, a small model:
  every construct and the world's four rounds. Claude Opus 5.5 made the last three of the Frauenkirche's fifteen
  rounds (the shell and dormer fixes) and small fixes to four other constructs. It is less detailed than the
  photographs (plain fronts where they show carving, one even stone colour), and still close where it was measured.
  [The example](examples/worlds/dresden-neumarkt/) and
  [the world on the site](https://rtmandreyev.github.io/construct/db/worlds/dresden-neumarkt/)
- **Then and now.** Ask for a building as it was and as it stands, and get one construct with both. Switch periods
  and the lost parts sink and come back. Each part says whether it survives, was lost, restored or added later, and
  how it is known; competing readings of what is lost stay side by side. A check against figures the build never
  saw says how close it came: [the Parthenon](examples/parthenon-then-and-now/), 10 of 12 within band, and
  [the Temple of Apollo at Corinth](examples/apollo-at-corinth-then-and-now/) ship to try. [Historical mode](docs/HISTORICAL.md)
- **The Evidence Board.** One page that shows what a construct stands on, drawn as a drawing sheet: click a source
  and every part resting on it lights up; figures are drawn as dimensions; a line type shows how each part is known;
  stand where a photograph was taken and lay it over the drawing. `construct board <project>`, or Evidence board in
  Hermes. [The Evidence Board](docs/BOARD.md)
- **One site for every construct.** The construct database is now the site: 84 constructs and 5 worlds, each with
  its record (the model and rounds that made it, the critic's scores, its sources and licences) and its own page,
  where the construct opens live to turn and examine. Search it, filter it; the gallery is its featured view. Add
  yours by pull request. [Database and gallery](#database-and-gallery), [the construct database](docs/DATABASE.md)
- **No gap the outside sees into.** `construct check` looks at every construct from about 240 directions and names
  each slit you could see inside through, with the parts on each side; a real door or window is declared as one.
  Masterpiece rounds never keep a version with such a gap, or one the audit fails, and the critic sees the construct
  from all round. Every construct that ships was checked, and the gaps found were closed or declared. [The walkthrough](docs/NEW-IN-1.4.md#5-no-gap-the-outside-sees-into)
- **Big worlds, whole and quick.** A world's page draws every part of every construct and skips what is off screen.
  `construct build world.json --out build --pieces` writes it as a folder for any static web host that draws at once
  and fills in nearest the camera first. [Worlds](docs/WORLDS.md#limits)
- **Take work anywhere.** `construct pack` packs a construct or a whole world with its rounds and state, and
  `construct resume` picks it up with another agent, model or host. [Portable work](docs/PORTABLE.md)
- **In Hermes Desktop.** Then and now, the Evidence Board and How it was made (your rounds, time, and, if you say
  yes, the tokens each host used), with no new tab and no new tool. The plugin is prepared for Desktop's redesigned
  shell. [Construct for Hermes](hosts/hermes/construct/README.md)

<details>
<summary><b>New in 1.3</b></summary>

Every change with pictures and the commands to try it: **[What's new in 1.3, a walkthrough](docs/NEW-IN-1.3.md)**.

- **Worlds.** Whole constructs placed together in one scene, each keeping its own parts. Put your chair, clock and
  synthesizer in your house, your cars under it and a ship over the roof, or build a street, a market square or a game
  level. The world's audit says what overlaps, what runs into the house it stands in, and what stands where a door
  opens. Six worlds ship to start from. [Worlds, step by step](docs/for/worlds-walkthrough.md) and [the format](docs/WORLDS.md)
- **A world from a picture, in masterpiece mode.** Attach a photo or a concept picture. Hermes plans the pieces,
  builds each new construct in its own masterpiece rounds with a fresh critic and places them at real size. Then it
  runs the world itself through rounds against the picture. Two worlds were made this way, each from one picture:
  [Rain Harbour](examples/worlds/rain-harbour/), a game level, and [Stortorget](examples/worlds/stortorget/),
  Stockholm's old square at Christmas.
- **Arranged by hand in Hermes.** Use Arrange on a world's card to drag a construct onto any floor, table or roof,
  turn it or lift it, add one from the library, and save, all without calling a model. There is a Worlds tab, with
  groups of your own and previews. The plugin ships 24 constructs (16 in 1.2.1) and all six worlds, the two from pictures with their artwork. A level
  made from one prompt can be remade by hand: [Rain Harbour, before and after](examples/worlds/rain-harbour/#changed-by-hand).
- **More ways out.** FBX, USD and USDZ (through Blender); a Godot game map, where everything that stays put is one
  static body and every hinged or sliding part moves on its own joint; and the Blender add-on imports a world. Every construct now finishes with its own material map, which every export uses by
  default, and its artwork (signs, labels, screens) exports as textures in glTF and OBJ.
- **Sturdier masterpiece rounds**, from two long runs: ties recorded, artwork kept in checkpoints, references
  carried from round to round, more time on request (`rounds extend`), colour judged in the solid view.

</details>

<details>
<summary><b>New in 1.2</b></summary>

Every change with pictures and the commands to try it: **[What's new in 1.2, a walkthrough](docs/NEW-IN-1.2.md)**.

- **Construct for Hermes.** A native Hermes plugin: ask for a thing in plain words, and the construct appears live in
  the chat; the 3D model turns in it, a kit steps through in 3D, exports are read back and summarised, long work runs
  in the background. `hermes plugins install rtmandreyev/construct#hermes/construct` ([what it does](hosts/hermes/construct/README.md)).
  Tested on Villa Savoye, from the request to a printable kit: [step by step →](docs/for/hermes-walkthrough.md)
- **New things from real ones.** [KESTREL](docs/for/invent-from-what-exists.md), an invented 120 m ice tug, from
  its brief to its joints in Godot: the studies it reasoned from, thirteen masterpiece rounds, then a more detailed
  version that kept all 256 parts and added 242. Both in the gallery, Apache-2.0, with every brief.
- **Documentation → product.** A software synthesizer's 354-page manual made into a 61-key instrument concept in one
  64-minute session, with the prompt and the documents it wrote, and plainly what it showed and what it did not.
  [The walkthrough →](docs/for/documentation-to-product.md)
- **Designed to a requirement.** A designed part names the requirement it realises (what you asked for, or what a
  document says it does) and stays honestly designed; a new design is captioned ORIGINAL DESIGN.
- **Checked harder.** A part that would tip over (`tips`), a pillar through a window (`crosses-glass`), a solid
  left open (`open`), a number in the text that no longer matches its fact (`stale-number`), and pokes confirmed
  four times finer.
- **A critic that stands apart.** Sealed critic packets with only the renders, the references and your request; a
  blind verdict cannot be rewritten.
- **Cleaner 3D, bigger constructs.** Solids wound outward, so Blender's normals and booleans agree; up to 1,024
  parts and 48,000 lines; glued joints inside joints for Godot; kit boards that lie flat.

</details>

<details>
<summary><b>New in 1.1</b></summary>

Every feature with pictures and the commands to try it: **[What's new in 1.1, a walkthrough](docs/NEW-IN-1.1.md)**.
And one construct taken through all of it, step by step: **[A longcase clock, end to end](docs/END-TO-END.md)**.

- **Your own formats.** Adapters: what a construct holds, where to read it and the rules that keep an adapter
  honest, with a template that writes a parts sheet and an STL per part. [Write your own →](docs/ADAPTERS.md)
- **Honest in finer shades.** A part's size and its shape known apart, every guess in a shade of how firmly it is
  held. Press **P**.
- **See it as a solid.** Press **S** in any construct; `check --fit` names what pokes through or floats.
- **Contact you can trust.** `check` follows support through the solids, not their boxes: a part that only seems
  to rest on another, or hangs on a wire-thin strut, is named with the gap and the part to rest it on. Found from a
  desk fan two models built; it closed three gaps in the gallery.
- **Cleaner 3D.** Smoother solids, OBJ that subdivides cleanly, triangle quality reports, for Blender and any
  3D program.
- **Ready for game engines.** Glued pieces with working hinges for Godot, pieces that break apart and settle,
  colliders, seeded variants.
- **CAD.** True CAD shapes in FreeCAD, with their joints, and STEP for any CAD program.
- **Prints.** One checked print at the largest size your printer takes, voxel or exact, with engraved line art.
- **Model kits.** A construct as a kit to print, glue and paint: numbered plates, a booklet drawn as a kit sheet,
  the same steps in 3D, every piece printable on its own. A first version, not yet built by a person.
- **Models come alive.** A NetLogo extension: one command in NetLogo turns a run into a construct, with a replay
  bar, a legend and a *How to read it* panel, in views chosen for the data. Runs side by side for a lesson, a
  printable worksheet, CSV and *Cite this run*; a run as a film or a 3D model in Blender, or as plates you can
  stack. 388 of the Models Library's 445 models record with no edits.

</details>

## Database and gallery

<a id="examples"></a>Every construct that passes Construct's checks goes into one open database, and the database is
the [Construct site](https://rtmandreyev.github.io/construct/): 84 constructs and 5 worlds, each with its record (who
made it, with which model and in how many rounds, the critic's verdict and scores, its sources, the licence of each
photograph). **Every entry has its own page there, where the construct opens live** to turn, replay and examine. The
gallery is the database's featured view, and what follows is a part of it; every picture opens the construct it
shows. The whole list, grouped as the site groups it, with each entry's licence: [database/README.md](database/README.md).
To add yours: [the construct database](docs/DATABASE.md).

**The Kagerō.** A 2077 ground-effect hypercar made from a written brief: Gemini 4 Argon as builder and critic, 14
rounds, its side windows and dorsal fin edited by Claude afterwards. Finished in Blender with Construct's add-on. It is
one of the author's own projects, all rights reserved: its record, stills and live page are on the site, its scene is
not in this repository.

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/kagero/"><img src="docs/media/kagero/blender-hero.jpg" width="98%" alt="The Kagero in Blender at dusk from the front three-quarter: the low carbon nose with its cyan light strips, the bubble canopy, the rear wing"></a>
</p>
<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/kagero/"><img src="docs/media/kagero/blender-rear.jpg" width="32%" alt="The Kagero from the rear three-quarter at dusk: the red light bar across the tail, the diffuser, the rear wing and the dorsal fin"></a>
  <a href="https://rtmandreyev.github.io/construct/db/kagero/"><img src="docs/media/kagero/blender-open.jpg" width="32%" alt="The Kagero with its dihedral doors and canopy open, the two seats and the yoke inside"></a>
  <a href="https://rtmandreyev.github.io/construct/db/kagero/"><img src="docs/media/kagero/blender-wheel.jpg" width="32%" alt="A front wheel of the Kagero close: the split spokes of the centre-lock wheel and the yellow brake caliper behind them"></a>
</p>
<p align="center"><sub>The Kagerō at dusk from the front and the rear, with its doors and canopy open, and a front wheel
close. <a href="https://rtmandreyev.github.io/construct/db/kagero/">Its page on the site</a>; the side and the top are in
<a href="docs/media/kagero/">docs/media/kagero</a>.</sub></p>

**Then and now.** [Dresden's Neumarkt](examples/worlds/dresden-neumarkt/) is a real square as one world of 33
constructs, around 1930 and in 2026, on surveyed footprints and measured ground, set beside photographs of the square
from 1898 to 2024. Gemini 4 Hydrogen, a small model, built almost all of it. [The Parthenon](examples/parthenon-then-and-now/) is the temple as built in 432 BC and as it
stands, checked against figures the build never saw: 10 of 12 within band. [The Temple of Apollo at
Corinth](examples/apollo-at-corinth-then-and-now/) holds two readings of its lost cella side by side.
[What's new in 1.4 →](docs/NEW-IN-1.4.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/worlds/dresden-neumarkt/"><img src="examples/worlds/dresden-neumarkt/blender-then-square.jpg" width="98%" alt="Dresden's Neumarkt around 1930 in Blender, from high over the south-west: the Frauenkirche's dome in the middle of the square, the Baroque houses around it"></a>
</p>
<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/parthenon-then-and-now/"><img src="examples/parthenon-then-and-now/blender-then.jpg" width="49%" alt="The Parthenon as built in 432 BC, in Blender"></a>
  <a href="https://rtmandreyev.github.io/construct/db/parthenon-then-and-now/"><img src="examples/parthenon-then-and-now/blender-now.jpg" width="49%" alt="The Parthenon as it stands today, from the same place"></a>
</p>
<p align="center"><sub>Dresden's Neumarkt at THEN; the Parthenon at THEN and NOW from the same place. Each exported for one
period and rendered in Blender with Construct's add-on, finished with its own material maps. Each picture opens the
live world or construct; how they were made: <a href="examples/worlds/dresden-neumarkt/">Dresden</a>,
<a href="examples/parthenon-then-and-now/">the Parthenon</a>, <a href="examples/apollo-at-corinth-then-and-now/">Corinth</a>.</sub></p>

**Worlds.** Rain Harbour and Stortorget were each made in Hermes from one picture and one request, zero-shot. Rain
Harbour is a game level from a concept picture: 21 constructs placed 50 times, every sign in real English and
Chinese, and a drivable hero car. Stortorget comes from one photograph of Stockholm's old square: eight real houses
researched one by one, one market stall placed 41 times, and the tree, all standing almost exactly as the photograph
shows them. The Villa Savoye, lived in, is made of your own constructs: the house with its furniture, a Braun, a
Revox, a Leica, SERUM, an FJ62 and a DB5 under the pilotis, and KESTREL far off over the roof. [Worlds, step by step →](docs/for/worlds-walkthrough.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/worlds/rain-harbour/"><img src="examples/worlds/rain-harbour/blender-street.jpg" width="98%" alt="Rain Harbour in Blender at night: a wet street between towers, neon signs in English and Chinese reflected in the road, the yellow hero car"></a>
</p>
<p align="center">
  <a href="examples/worlds/stortorget/"><img src="examples/worlds/stortorget/reference.jpg" width="49%" alt="The photograph Stortorget was made from: the red and orange gabled houses over rows of red Christmas market stalls and a tall spruce"></a>
  <a href="https://rtmandreyev.github.io/construct/db/worlds/stortorget-at-christmas/"><img src="examples/worlds/stortorget/blender-photo.jpg" width="49%" alt="Stortorget made from that photograph, in Blender at dusk: the same houses, stalls and spruce from the same place"></a>
</p>
<p align="center"><sub>Left, the one photograph Stortorget was asked from (Ximonic, CC BY-SA 4.0); right, the world made from
it, rendered from the same place (its camera solved from points picked in the photograph, on average 1.4 % of the
width off). How they were made: <a href="examples/worlds/rain-harbour/">Rain Harbour</a>,
<a href="examples/worlds/stortorget/">Stortorget</a>.</sub></p>
<p align="center">
  <a href="https://rtmandreyev.github.io/construct/worlds/villa-savoye-lived-in/"><img src="docs/media/worlds/blender-villa-dusk.jpg" width="49%" alt="The Villa Savoye, lived in, in Blender at dusk: the Land Cruiser and the DB5 under its pilotis, KESTREL high over the roof"></a>
  <a href="https://rtmandreyev.github.io/construct/worlds/villa-savoye-lived-in/"><img src="docs/media/worlds/blender-villa-table.jpg" width="49%" alt="Inside the Villa: a Revox A77, a Braun SK 4 and a Leica M3 on a table in the salon"></a>
</p>
<p align="center"><sub>Every world as it ships, imported into Blender with Construct's add-on, each construct finished
with its own material map.</sub></p>

**Provenance and solids.** On the left, the Duomo di Milano in provenance shades (**P**): verified sizes in cyan, traced
shapes in blue, and every guess a deeper amber the more firmly it is held. On the right, the same Duomo as a solid (**S**),
the way a modelling program shows it. [Museums and archives →](docs/for/museums-and-archives.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/duomo-di-milano/"><img src="docs/media/provenance-shades-duomo.jpg" width="49%" alt="The Duomo di Milano in the provenance view: verified sizes in cyan, traced parts in blue, inferred parts in shades of amber, with the legend counting each"></a>
  <a href="https://rtmandreyev.github.io/construct/db/duomo-di-milano/"><img src="docs/media/solid-duomo.jpg" width="49%" alt="The Duomo di Milano as a solid in its marble, the Madonnina gilded, from the same view"></a>
</p>

**Film mode.** A construct assembling across a piece of music. [Film and motion →](docs/for/film-and-motion.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/films/james-webb-space-telescope/"><img src="docs/media/film-james-webb-space-telescope.gif" width="32%" alt="The James Webb Space Telescope assembling across a piece of music"></a>
  <a href="https://rtmandreyev.github.io/construct/films/voyager-1/"><img src="docs/media/film-voyager-1.gif" width="32%" alt="Voyager 1 assembling across a piece of music"></a>
  <a href="https://rtmandreyev.github.io/construct/films/arecibo-observatory/"><img src="docs/media/film-arecibo-observatory.gif" width="32%" alt="The Arecibo Observatory assembling across a piece of music"></a>
</p>

**Game engines and Blender.** The FJ62 in Godot, knocked apart into its pieces, and the same car going from light to a finished model. [Game developers →](docs/for/game-developers.md), [3D artists →](docs/for/3d-artists.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/toyota-land-cruiser-fj62/"><img src="docs/media/godot-fj62-pieces.gif" width="49%" alt="The Toyota Land Cruiser FJ62 in Godot, falling apart into its pieces and settling"></a>
  <a href="https://rtmandreyev.github.io/construct/examples/light-to-metal/"><img src="docs/media/pipeline-fj62.gif" width="49%" alt="The FJ62 from lines of light to a plain model of named parts, then the finished model in paint, chrome and glass"></a>
</p>

**Prints and CAD.** An exact print of the FJ62 beside its voxel print; the Yamaha CFX and the Leica M3 in FreeCAD. [Makers →](docs/for/makers.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/toyota-land-cruiser-fj62/"><img src="docs/media/print-exact-fj62.jpg" width="49%" alt="The FJ62 printed as voxels and as an exact print"></a>
  <img src="docs/media/freecad-piano-leica.jpg" width="49%" alt="The Yamaha CFX and the Leica M3 in FreeCAD as true CAD shapes">
</p>

**Model kits.** Four constructs as kits to print, glue and paint: the Yamaha CFX piano (1:12, 54 pieces), Tompion's year-going clock (1:12, 34 pieces), the VW T1 Samba (1:16, 98 pieces) and an owner's Vespa GS 150 (1:12, 28 pieces), each with its steps in 3D and a booklet to print. Open them in your browser, or download their plates: [the kits in the gallery](https://rtmandreyev.github.io/construct/tour.html#kits). [Makers →](docs/for/makers.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/examples/yamaha-cfx/kit/assembly.html"><img src="docs/media/kit-cfx-guide.gif" width="32%" alt="The Yamaha CFX piano kit's 3D guide at 1:12: the keyboard built at the bench, the piano ghosted around it"></a>
  <a href="https://rtmandreyev.github.io/construct/examples/tompion-year-going-clock/kit/assembly.html"><img src="docs/media/tompion-kit-guide.gif" width="32%" alt="Tompion's year-going clock as a 1:12 kit: its fifteen steps in 3D, the dial plate built at the bench"></a>
  <a href="https://rtmandreyev.github.io/construct/examples/volkswagen-t1-samba/kit/assembly.html"><img src="docs/media/kit-vw-guide.gif" width="32%" alt="The Volkswagen T1 Samba as a 1:16 kit: from the floor pan, through the cab and body at the bench, to the finished bus"></a>
</p>
<p align="center">
  <a href="https://rtmandreyev.github.io/construct/examples/yamaha-cfx/kit/booklet.html"><img src="docs/media/kit-cfx-booklet.jpg" width="49%" alt="Step 3 of the CFX kit in the paper booklet: the keybed built at the bench, each piece numbered and painted polished ebony, drawn exploded"></a>
</p>

**NetLogo runs.** A simulation's whole run as a construct, time as its height. [Educators and researchers →](docs/for/educators-and-researchers.md)

<p align="center">
  <a href="https://rtmandreyev.github.io/construct/db/netlogo-flocking/"><img src="docs/media/netlogo-flocking.gif" width="32%" alt="Flocking: each bird's track rising with time, random near the floor and in parallel streams higher up"></a>
  <a href="https://rtmandreyev.github.io/construct/db/netlogo-wolf-sheep/"><img src="docs/media/netlogo-wolf-sheep.gif" width="32%" alt="Wolf Sheep Predation: the predator-prey cycle rising in time"></a>
  <a href="https://rtmandreyev.github.io/construct/db/netlogo-fire/"><img src="docs/media/netlogo-fire.gif" width="32%" alt="Fire: the fire's front rising as it crosses the forest"></a>
</p>

**Beyond objects.** The same visual language works for ideas and data. Here a classic NetLogo agent-based model, Uri
Wilensky's *Simple Viral Marketing*, was rebuilt to run live in the browser and drawn as a construct: five hundred
people, one product, word of mouth and a little advertising. The floor is the social network, and each person rises
to the moment they adopted, so you can watch an idea spread and see who it reaches last, and why.

<p align="center"><a href="https://rtmandreyev.github.io/construct/examples/netlogo-viral-marketing/"><img src="docs/media/netlogo-viral-marketing.gif" width="100%" alt="The Simple Viral Marketing model running: adoptions spread through the social network on the floor and rise as lines of light, the gold ring marking now, while the counters climb to 500 of 500"></a></p>
<p align="center"><sub><a href="https://rtmandreyev.github.io/construct/examples/netlogo-viral-marketing/">Open the live model</a> to build new networks, run them tick by tick and compare a hundred runs with NetLogo's own. The model is © 2012 Uri Wilensky; this example is under CC BY-NC-SA 3.0 (see <a href="#license">License</a>).</sub></p>

## Used beyond the gallery

- **[Sonastra](https://open.spotify.com/artist/2sZD4kxpyZt6QhkxhXZLEt)** is the author's music project, and Construct
  runs through its visual identity for the album *Unseen/Seen* and its film. The same constructs appear in the
  Spotify gallery, the Canvas loops and the film's Blender scenes, as holograms, technical drawings and on-screen
  graphics. The starship ARGUS shows it best: one construct, seen as a gallery image, a hologram over a cabin
  projector, a general-arrangement drawing on the wall, a studio model on a lab bench and a ship on the film's
  displays. Its lander docks to it and stays a construct of its own. Every picture is a new camera on the same object,
  not a new generation. The gallery, the Canvas loops and the film are all on the
  [Made with Construct](docs/MADE-WITH-CONSTRUCT.md#sonastra) page.
- **[CUDA Compatibility](https://cudacompat.com)** runs newer CUDA on older NVIDIA GPUs. The project is about GPUs, not
  Construct, but its site opens on a construct of its GM200 reference card assembling itself, part by part.

<p align="center"><a href="docs/MADE-WITH-CONSTRUCT.md#sonastra"><img src="docs/media/sonastra-argus.jpg" width="100%" alt="Sonastra's starship ARGUS, one construct six ways: a Spotify gallery image in lines of light, its general-arrangement drawing, a hologram over a cabin projector, a studio model on a lab bench, VELA's recon display, and docked with its lander over a planet's rim"></a></p>
<p align="center"><sub>One ARGUS, six ways. Top: a Spotify gallery image, the general-arrangement drawing and the hologram
from <i>Void Drift</i>. Below: the studio model in <i>Arrival</i>, the recon display in <i>The Source</i> and the gallery's
<i>Safe Harbor</i>, docked with its lander.</sub></p>

## How it works

A scene is data, never code: the agent says what the thing is, and Construct decides how it
looks. That split is what keeps every construct honest and in one style. In masterpiece mode the
review becomes a loop, judged by a critic that never saw the authoring.

```mermaid
flowchart LR
    A["you ask"] --> S["the agent writes<br/>a scene"]
    S --> C["Construct<br/>checks it"]
    C -- "problems, with fixes" --> S
    C --> B["Construct builds<br/>construct.html"]
    B --> R["the agent reviews<br/>its pictures"]
    R -- "masterpiece: another round" --> K["the critic compares<br/>with the best so far"]
    K -- "better: keep it" --> S
    K -- "not better: keep the best" --> S
    R --> D["you get the best version"]
```

- **You can see how each part is known.** Press **P** in any construct and every part is coloured
  by whether it is verified, supplied by you, inferred or decorative. Press **S** to see it as a solid,
  the way a modelling program or a print shows it.
- **The check runs to zero.** Floating parts, claims without evidence and details too fine to see
  are reported, with fixes, before anything is built.
- **The critic is independent.** It is a fresh model that compares each new version with the best
  so far without knowing which is which. Only a better version is kept.
- **Masterpiece stops when it stops improving:** after two rounds without a better version (not
  while a major axis is below 3 or a major defect is open: the masterpiece floor; after five without one, even
  below it, as stuck, never as a finished masterpiece), when a winning
  round scores every criterion 3, after 12 rounds, or after two hours. In the author's own blind comparisons, on two subjects, there was
  no visible improvement after about round 12, so more rounds mostly cost time.

<p align="center"><img src="docs/media/rounds-sainte-chapelle.jpg" alt="The Sainte-Chapelle at round 1, round 8 and round 15 of a long run: the flèche gains its tiers, and the window tracery, buttresses and pinnacles fill in"></p>
<p align="center"><sub>The critic at work: the Sainte-Chapelle at rounds 1, 8 and 15 of a run by Claude Opus 5.5, made before masterpiece had its 12-round cap. The flèche gains its tiers, and the window tracery, buttresses and pinnacles fill in.</sub></p>

The whole process, with a construct improving round by round, is in
**[How a construct is made](docs/HOW-IT-IS-MADE.md)**. What you see in a construct, and why
models never choose its colours, is in **[The Measured Light style](docs/STYLE.md)**.

## Install

Construct runs from a copy of this repository. There is nothing to install system-wide. Clone it
and build the skills for your agent:

```sh
git clone https://github.com/rtmandreyev/construct.git
cd construct
python3 construct_hologram/package.py --out dist    # builds the Claude Code and Hermes skills
```

Then add the skill to your agent, or use Construct directly:

| Host | How to add it |
| --- | --- |
| Claude Code | `claude --plugin-dir dist/claude-code/construct` for one session, or copy `dist/claude-code/construct/skills/construct` into `.claude/skills/` |
| Hermes, the plugin | `hermes plugins install rtmandreyev/construct#hermes/construct`: thirteen tools, the construct live in the chat, worlds, 3D models, kits and NetLogo runs in Hermes Desktop ([Construct for Hermes](hosts/hermes/construct/README.md)) |
| Hermes, the skill alone | `hermes skills install rtmandreyev/construct/skills/construct`, or copy `dist/hermes/construct` into `~/.hermes/skills/` |
| Any MCP client | Add `{"mcpServers": {"construct": {"command": "python3", "args": ["/path/to/construct/construct_hologram/server.py"]}}}`; add `"--workdir", "/a/folder"` to the args for exports to files, review renders and masterpiece rounds (read-only without it) |
| Claude Desktop, the MCP server | Open the `.mcpb` file from the [latest release](https://github.com/rtmandreyev/construct/releases/latest): Claude Desktop installs it with a double-click (Python 3.10 or newer) |
| Any OpenAI-compatible model | `python3 construct_hologram/cli.py author "..." --base-url ... --model ... --key-env ... --out scene.json` |
| By hand | The command line below; no model needed |
| Blender | `python3 scripts/build_blender_extension.py`, then **Edit → Preferences → Get Extensions → Install from Disk** with the zip in `dist/` |

The MCP server is listed on Glama and in the official MCP Registry as `io.github.rtmandreyev/construct`:

[![rtmandreyev/construct MCP server](https://glama.ai/mcp/servers/rtmandreyev/construct/badges/score.svg)](https://glama.ai/mcp/servers/rtmandreyev/construct)

## Quick start

**In the Claude or ChatGPT app, no terminal.** Download Construct, give the app its folder and your photos, and ask.
The Claude app's Cowork and the ChatGPT app's Codex both read the skill and build the construct for you.
[Construct in the Claude or ChatGPT app →](docs/for/in-the-apps.md)

**In your agent,** just ask in plain words: *"a masterpiece of the Sydney Opera House"*, or *"a masterpiece
construct of my guitar from these photos"*. The agent does the rest and tells you what it is doing. The
constructs at the top of this page were all made in masterpiece mode, rounds judged by a second, independent model:
ask for it for anything you care about.

To try Construct without a model, fill in a ready-made template by hand:

```sh
C=construct_hologram/cli.py
python3 $C params book --variant paperback --output book.json   # fill in the facts you know
python3 $C check book.json             # audit: PASS, or paths and fix hints
python3 $C build book.json --out out   # out/construct.html: open it in any browser
python3 $C review book.json --out out  # out/review/*.png: stills to judge it by
```

Once a construct is open, drag to orbit and scroll to zoom. **R** replays the assembly, **L** shows
the labels, **T** hides the text on its surfaces, **P** shows how each part is known, **S** shows it as a solid,
and **1**–**6** move between views.

## Modes

A mode sets how much effort goes into a construct. Say one in your request, or say nothing and
the skill picks one and tells you why before it starts.

| Mode | What it does | When it stops | Rough cost | Use it for |
| --- | --- | --- | --- | --- |
| **fast** | One pass with self-review | About 10 minutes (30 for a richer subject) | Cents with DeepSeek V4.1 Flash | Generic subjects, simple objects, quick requests |
| **masterpiece** | Rounds judged by an independent critic, each version compared with the best so far | Two rounds without a win once nothing major is left (every major axis at 3, no major defect open), 12 rounds, or 2 hours of active work | Up to 2 hours of frontier-model tokens | A named car, landmark or building whose likeness matters |
| **timeboxed** | Masterpiece in 2 hours in all: the critic's time counts too | As masterpiece, with 2 hours in all | Up to 2 hours, fewer rounds when the critic is slow | When you want masterpiece done within two hours |
| **unbounded** | The same rounds, with no cap and no time limit | Only after two rounds without a win | Many rounds and hours, a high token cost | Only when you ask for it by name |

Masterpiece's two hours count only the agent's own work. The critic's turns come on top, so a
run with a slow critic can take three hours or more. **timeboxed** stops at two hours in all. The
skill never picks timeboxed or unbounded on its own, because the critic finds an improvement almost every
round, so a run can go on for hours. Every round is reported, so you can stop it whenever you like.

## Models

Any capable model can make a construct, but some subjects need a stronger one. From the
evaluation runs:

- **Named subjects in masterpiece mode** (a car model, a landmark): a Sol or Opus class model
  (tested: GPT-6.1 Sol, Claude Opus 5.5). A smaller model given such a subject says so and
  recommends them.
- **Simpler objects in fast mode:** DeepSeek V4.1 Flash does as well as those on objects such as a
  tape deck, a watch or a camera (a toy xylophone with its own finish map: about nine minutes).
- **Worlds:** placing and arranging works with any of the models above. A world from a picture in
  masterpiece mode is long work for a strong model: Rain Harbour and Stortorget were each about a day
  of GPT-6.1 Sol, every construct built by its own subagent. Say "fast" for one pass each. Worlds were
  also tested in Hermes Desktop with DeepSeek V4 Pro.
- **Small models** (tested: MiniMax M3.1 Flash, Thinking Machines Inkling, NVIDIA Nemotron 3.5
  Super VL) are not recommended: in about half of their runs they did not save a scene, and they
  made scale errors.

## Requirements

Construct is deliberately small. You need:

- Python 3.10 or newer. Nothing else to install: no packages, no virtual environment.
- For review stills, a Chromium-family browser you already have (Chrome, Chromium, Edge, Brave).
- For video, ffmpeg.
- For the Blender add-on, Blender 4.2 or newer (the film of a run: checked in Blender 5.2); for the
  NetLogo bridge, NetLogo 6 or 7 (the extension: NetLogo 7, and NetLogo 3D 7).
- For CAD, FreeCAD 1.0 or newer (STEP needs nothing more); for game engines, any glTF 2.0 importer
  (glued joints and worlds as game maps: tested in Godot 4.7). FBX and USD come through Blender.
- For Hermes, the Construct plugin needs Hermes 0.22 or newer; a world from a picture in masterpiece
  mode needs `delegation.max_spawn_depth: 2` in Hermes's config (an orchestrator subagent per
  construct).

### Token usage

`construct metrics <project> --html` shows what a project used: its time and rounds, and, for the hosts you
agree to, its tokens and tool calls on every host (Hermes, Claude Code, Codex, Antigravity), with tokens per
round and per accepted round, the builder and critic split and the largest consumers. It is opt-in, host by
host: nothing is read until you say yes (`construct metrics --usage on --host claude-code`; `--usage off`
takes it back). It reads only the usage numbers in this machine's own host records (Hermes's `state.db` (opened read only), Claude Code's `~/.claude/projects/*/*.jsonl`, Codex's `~/.codex/sessions/**/*.jsonl` and Antigravity's `~/.gemini/antigravity/brain/<conversation>/.system_generated/logs/transcript_full.jsonl` (the last only for conversations a project records)); no conversation text
is kept and nothing leaves the machine. A session counts when its working folder is the project's, or when the
project records its id (`metrics --session antigravity:<id>`, `rounds record --critic-session ...`). Dollars
only when asked (`--estimate`), as an estimate at API list prices, never a bill ([Security](SECURITY.md)).

### What is tested where

Every change runs the whole test suite (about 1,100 tests) on macOS, Linux and Windows, with Python 3.10 and the
current Python, in continuous integration. What needs an outside program is tested where that program is:

| Path | Needs | Tested |
| --- | --- | --- |
| Checking, building, exports (glTF, OBJ, 3MF, STL), kits, worlds, the MCP server | Python only | CI on macOS, Linux and Windows |
| Review stills, gallery images, world captures | a Chromium-family browser | CI on macOS, Linux and Windows (headless Chrome) |
| Films | a browser and ffmpeg | on macOS, before each release |
| FreeCAD files and STEP | FreeCAD 1.0+ | on macOS, before each release |
| The Blender add-on, FBX and USD | Blender 4.2+ | on macOS, before each release |
| The NetLogo bridge and extension | NetLogo 7 | CI on Linux and Windows with NetLogo 7.0.4 |
| The Hermes plugin | Hermes 0.22+ | its tests in CI on all three; end to end in Hermes Desktop on macOS |

A path marked "on macOS" has no known platform problem elsewhere; it is just not run on the others before a
release. If it fails for you on Linux or Windows, please open an issue.

## Documentation

| If you want to… | read |
| --- | --- |
| see everything new in 1.4: then and now, Dresden, the Evidence Board, the database, the shell check | [What's new in 1.4](docs/NEW-IN-1.4.md) |
| see everything new in 1.3, the worlds one by one | [What's new in 1.3](docs/NEW-IN-1.3.md) |
| make a world, in Hermes or by hand, and the format | [Worlds, step by step](docs/for/worlds-walkthrough.md) and [Worlds](docs/WORLDS.md) |
| rebuild something as it was and as it stands (then and now), and check it against a source held back | [Historical mode](docs/HISTORICAL.md) |
| see how a world was made from one picture | [Rain Harbour](examples/worlds/rain-harbour/) and [Stortorget](examples/worlds/stortorget/) |
| use constructs and whole levels in a game | [Construct for game developers](docs/for/game-developers.md) |
| see everything new in 1.2, with examples | [What's new in 1.2](docs/NEW-IN-1.2.md) |
| see everything new in 1.1, with examples | [What's new in 1.1](docs/NEW-IN-1.1.md) |
| see how a construct is made, step by step | [How a construct is made](docs/HOW-IT-IS-MADE.md) |
| know what you are looking at, and the keys | [The Measured Light style](docs/STYLE.md) |
| run it every way, from a first construct by hand to Claude Code and Hermes | [Using Construct](docs/USING.md) |
| fix something that went wrong | [Troubleshooting](docs/TROUBLESHOOTING.md) |
| start from a ready-made template (a book, a CD, a guitar, a car) | [Archetypes](docs/ARCHETYPES.md) |
| make mountains, routes and planets from real elevation data | [Terrain](docs/TERRAIN.md) |
| turn a construct into a film with music | [Film mode](docs/FILM.md) |
| see work made with Construct beyond the gallery: a music project's visual identity and film, a research project's site | [Made with Construct](docs/MADE-WITH-CONSTRUCT.md) |
| export a 3D model or a world, plain or finished from its own material map | [3D export](docs/EXPORT.md) and the [Blender add-on](hosts/blender/README.md) |
| print it, or make it a model kit | [3D printing and kits](docs/PRINTING.md) |
| open it in CAD | [FreeCAD and STEP](docs/FREECAD.md) |
| put it in a game engine | [Godot](docs/GODOT.md) |
| draw a NetLogo model's run | [The NetLogo bridge](docs/NETLOGO.md) and [the extension](hosts/netlogo/README.md) |
| teach with it, or show it in a museum | [In a classroom and a museum](docs/CLASSROOM.md) |
| compare models, or score your own | [Evaluation](docs/EVALUATION.md) |
| build on it or test the code | [Development](docs/DEVELOPMENT.md) and [the scene contract](CONTRACT.md) |
| write your own adapter (a format, an engine, a machine) | [Adapters](docs/ADAPTERS.md) |
| use it in Hermes, from the request to a printable kit | [Villa Savoye in Hermes, step by step](docs/for/hermes-walkthrough.md) and [Construct for Hermes](hosts/hermes/construct/README.md) |
| design something new from real things (a ship, a creature, a vehicle) | [New things from real ones](docs/for/invent-from-what-exists.md) |
| design a physical product from a system's documentation | [Documentation → product](docs/for/documentation-to-product.md) |
| see how reconstructing, modifying and inventing are one pipeline | [The design-freedom continuum](docs/for/documentation-to-product.md#the-design-freedom-continuum) |
| know where the method comes from | [About](docs/ABOUT.md) |
| browse every construct and world, each live on the site, with its licence | [Database and gallery](database/README.md) |
| add a construct of yours to the open database, by pull request | [The construct database](docs/DATABASE.md) |
| see what changed | [CHANGELOG.md](CHANGELOG.md) and the [1.4.0](docs/releases/v1.4.0.md), [1.3.0](docs/releases/v1.3.0.md), [1.2.0](docs/releases/v1.2.0.md), [1.1.0](docs/releases/v1.1.0.md) and [1.0.0](docs/releases/v1.0.0.md) release notes |

The full index is in [docs/README.md](docs/README.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Constructs are welcome too: add yours to the
[database](database/) by pull request ([docs/DATABASE.md](docs/DATABASE.md)). Every commit is signed off. Run the tests with
`python3 -m unittest discover -s construct_hologram -t . -p 'test_*.py'`. Security reports:
[SECURITY.md](SECURITY.md).

## License

[Apache-2.0](LICENSE) — Copyright (c) 2026 Artyom Andreyev (see [NOTICE](NOTICE)); versions up to 0.3.0 were MIT. The NetLogo example folders
(`examples/netlogo-*`: [viral marketing](examples/netlogo-viral-marketing/), [flocking](examples/netlogo-flocking/),
[wolf sheep](examples/netlogo-wolf-sheep/), [fire](examples/netlogo-fire/), [fireflies](examples/netlogo-fireflies/),
[virus on a network](examples/netlogo-virus-on-a-network/) and [virus compare](examples/netlogo-virus-compare/)) derive from Uri
Wilensky's NetLogo models and are under CC BY-NC-SA 3.0 instead (see each LICENSE). The
[Stortorget](examples/worlds/stortorget/) world, made from a CC BY-SA 4.0 photograph that it includes, is under CC BY-SA
4.0 (see its [LICENSE](examples/worlds/stortorget/LICENSE)). The [Blender
add-on](hosts/blender/) is under GPL-3.0-or-later, as Blender's extensions platform requires; what
you make with it is yours. The construct [database](database/) is under CC BY 4.0 (see its [LICENSE](database/LICENSE)), its
NetLogo-derived entries under CC BY-NC-SA 3.0, and its reference photographs under their own licences. Its
proprietary entries (the author's own projects: the LYRA studio, the Kagerō, The Complex, CANTICLE's hall, Canticle's
districts and street pieces, the album film Uneen:Seen) are all rights reserved,
under [LICENSE-PROPRIETARY](database/LICENSE-PROPRIETARY): viewable on the site, not for reuse or training.

Construct's working method is inspired by [Anatomy](https://github.com/wheresryan22/anatomy)'s
truth-first construction (MIT); it shares the method, not code. Product, vehicle and place names
in the examples belong to their owners: each example is an independent reconstruction from
public references, not an official model. See [NOTICE](NOTICE).
