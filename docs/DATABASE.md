# The construct database and gallery

`database/` holds every construct that passes Construct's checks, each with its honest record. The database and the
gallery are one thing: the database is the Construct site,
[rtmandreyev.github.io/construct](https://rtmandreyev.github.io/construct/), and the gallery is its featured view, the
entries marked `featured`. **Every entry opens live on the site**: its page (`db/<id>/`, a world's `db/worlds/<id>/`)
shows its stills and its record, and the live construct is one click away, to turn, replay and examine. The whole
list, with a still for each featured entry and the licence of each, is [database/README.md](../database/README.md).
The gallery's folders (`examples/`, listed in `examples.json`) keep what a featured construct's page is built from: its
artwork, its README, its kit. The long-run aim is an open, measured model of the world made of constructs, so an
entry can say when the thing it shows stands and where on Earth.

## An entry

`database/<id>/`, the folder named by the entry's id:

| file | what it is |
| --- | --- |
| `scene.json` | the construct, frozen: the scene as it was judged |
| `scene.materials.json` | its finish map, when it has one (each part's paint, for exports, kits and the website) |
| `entry.json` | its record (below) |
| one or two stills | `hero.jpg` and `thumb.jpg` usually, from `construct review`; listed in `stills` |
| `defects.md` | a reason for each solid-view warning that stays: `- <part id> (<code>): <reason>` |
| `refs/` | reference photographs, each listed in `photos` with its author and licence (optional) |
| `LICENSE` | only for an entry under another licence than CC BY 4.0 |

Nothing else goes in: no build output, review folders, dossiers or source texts.

The database holds **finished, original constructs, each once**: work still being made comes in when it is finished,
and a copy or a draft of a construct already here stays out. Where the same subject was built twice in genuinely
different ways (the Eames chair by two models, KESTREL v1 and v2), both are entries: they are different constructs.

A **world** is `database/worlds/<id>/`, for a world made as a world: its constructs were built for it. A world that
only arranges constructs already in the database (the gallery's Villa Savoye lived in, say) is not an entry; its
constructs are. A world holds its `world.json`, its finish map `world.materials.json` when it has one, `entry.json`,
stills, `refs/`, `LICENSE` when it needs one, and `members/<id>/` for each construct built for it, each an entry of its
own as above (with `"world": "<id>"`). A construct that is also a single entry is not copied: the world places it by
name, `../../<id>/scene.json`, so every construct is in the database once. `world.json` places only
`members/<id>/scene.json` and `../../<id>/scene.json`, and builds as it is (`construct build
database/worlds/<id>/world.json`). The database reads those two kinds of path itself (`database.resolver`), each from
its entry's own folder, so a proprietary world in the private folder finds the single entries it names there too.

**A world too big for one page** (over the 2 million solid triangles a world's page holds, or the 65,535 styles one
page can index: a city) is published as several pages. Its `pages.json`, beside `world.json` (in the private folder for
a proprietary world), lists them: `{"format": "construct-world-pages", "version": 1, "pages": [{id, title, summary,
detail, whole, placements, views}]}`, where `placements` are the ids of the world's placements the page draws, in the
order it draws them (all of them when absent), `detail` is `full` or `overview` (each construct without its detail
parts, whole on a double-click), `whole` builds a page over the solid budget anyway, and `views` are view objects or
the ids of the world's own views. The first page is the world's own (a city's overview); the others are its district
pages. Every placement is on at least one page. The entry lists the same pages, in the same order, as `pages`:
`{id, title, placements (how many), detail, still, note}`, each `still` a file in the world's folder. `world.json`
stays the whole world: its members, its check and its audit are the world's.

`entry.json` (schema: [construct_hologram/database-entry.schema.json](../construct_hologram/database-entry.schema.json)):

| field | |
| --- | --- |
| `format`, `version` | `"construct-database-entry"`, `1` |
| `id`, `title` | lowercase words joined by hyphens, the folder's name; the title as the scene gives it |
| `author` | who made the construct, as they want to be credited |
| `licence`, `training` | `"CC BY 4.0"` and `true`; `"proprietary"` (under [LICENSE-PROPRIETARY](../database/LICENSE-PROPRIETARY)) and `false`; any other licence needs a `LICENSE` file and `training: false` |
| `group` | required for a single construct: its curated browsing group from the list below; not required for world members, which stay under their world |
| `category`, `accuracy` | the scene's own subject category and how well it is known (optional); not the curated group |
| `made_with` | `model` (the AI model or models that wrote the scene, or what made it), `tier`, `rounds`; optional `construct` (the version) and `note`. `null` where it is not recorded |
| `verdict`, `scores` | the independent critic's verdict and its scores (0 to 3 a criterion), `null` when it had none |
| `period` | `{label, from, to}`: when the thing shown stands, years negative before the common era; `null` if timeless or unknown |
| `place` | `{latitude, longitude, height, heading, source}`: where its origin stands (WGS84, metres above sea level, the compass bearing its front faces); `null` when it stands nowhere in particular |
| `sources` | the public references it was made from, as the scene cites them: `{id, title, url, kind}` |
| `photos` | each reference photograph: `{file, url, author, licence, date, note, modified}`; a row with no `file` is cited only |
| `stills` | the stills' file names |
| `featured`, `gallery` | whether it is also in the gallery, and its folder there |
| `curation` | a curator's verdict on showing it, apart from the critic's: `{date, verdict: SHIP, MAYBE or NO, note}` |
| `world` | a world's member only: the world's id |
| `added`, `notes` | the date it went in; anything a reader should know |

A world's `entry.json` (schema: [construct_hologram/database-world.schema.json](../construct_hologram/database-world.schema.json))
has the same record except `group`, and `members`: each `{id, title, entry, placements, note}`, where `entry` is `members/<id>` or
`../../<id>` (a single entry) and `placements` how many times the world places it.

The closed list of groups, in browsing order:

1. Buildings and places
2. Cars and motorcycles
3. Spacecraft
4. Space
5. Music and sound
6. Watches, clocks and instruments
7. Furniture
8. Characters and fiction
9. Uneen:Seen film
10. Simulations

World members do not need a `group`: they are shown only inside their world's toggle.

A draft is written for you; check what it says, and fill in what the scene does not record.

## Adding one

```sh
python3 scripts/database.py add path/to/project --author "Your Name" --group "Buildings and places" --model "GPT-6.1 Sol"
python3 scripts/database.py check <id>
```

`add` takes a project folder (its `scene.json`) or a scene file; a single construct requires `--group` from the list
above. It copies the scene, its finish map (wherever
Construct keeps one), `defects.md`, the stills beside it (or the newest review's hero) and the photographs in
`dossier/photos/` (or `--refs DIR`) that `credits.json` lists with an open licence, and it writes `entry.json` from
what the scene records: title, tier, rounds, the critic's verdict and scores, sources, a historical construct's
periods. It prints what is left to fill in. Options: `--id`, `--title`, `--licence`, `--not-for-training`, `--tier`,
`--rounds`, `--construct-version`, `--period "..." --from YEAR --to YEAR`, `--place LAT LON [HEIGHT [HEADING]]
--place-source "..."`, `--still FILE` (twice at most), `--featured --gallery examples/<slug>`, `--notes`, `--force`.

Freeze the construct first, and only once it is finished: the database holds the version that was judged.

Given a world (a world project folder or its `world.json`), `add` does not require `--group` and adds the world and every construct it places: a
construct with the same bytes as a single entry is named, any other becomes a member. A world that only places
constructs already in the database is refused.

## The check

Every pull request runs [.github/workflows/database.yml](../.github/workflows/database.yml):

- **Sign-off.** Every commit carries a `Signed-off-by:` line with its author's email
  (`python3 scripts/database.py signoff origin/main`); see [CONTRIBUTING.md](../CONTRIBUTING.md).
- **Each entry the pull request adds or changes** (`check --changed-since origin/main`):
  - `entry.json` holds to the schema; the id is its folder's name and unique (whatever its case);
  - a licence: CC BY 4.0, or another with its own `LICENSE` and `training: false`;
  - only the files above, within their sizes: `scene.json` 2 MB, each still 1 MB, each photograph 2 MB, the rest
    0.5 MB each, the entry 12 MB in all, at most 40 photographs;
  - the licence filter: every file in `refs/` has a row in `photos`, and a file is published only under a licence
    that allows redistribution (public domain, CC0, CC BY or CC BY-SA, any version or port), with its attribution
    carried through (a CC BY or BY-SA file names its author and its source url, unless it is the entry author's own);
    a scene may embed only a generated picture (rights `synthetic`). Anything else (non-commercial, no-derivatives, all
    rights reserved, Construct's own `permitted` or `reference only`, or no licence known) stays a cited row with no
    file: its source (url and credit) and `withheld`, why. The database never republishes someone else's copyright;
  - `construct check` finds no errors, and the solid-view gate passes: every solid-view warning (see-through-by-name,
    curve-bulge, open-roof, source-skin, repeat-anchor, off-centre-opening, lopsided-gable) is fixed, or given a
    reason in the entry's `defects.md`.
- **Each world the pull request adds or changes:** its entry against the world schema, its files and sizes (120 MB
  for a world with its members), every member as an entry, the member list against its folders and against the
  placements in `world.json`, at least one member built for it, `construct check` of `world.json` with no errors, and
  every member's audit and gate.
- **One entry per construct:** no two entries (single or a world's member) hold the same `scene.json`.
- **Every other entry** gets the quick checks (everything but the audit), so a change elsewhere cannot break one.

Then a person reviews it: the stills, the record, the sources and the photographs' licences.

Run it all locally with `python3 scripts/database.py check` (every entry, about four minutes) or name the entries.

## Browsing it: the site and its gallery

```sh
python3 scripts/database.py site --out ../database-site        # the database's pages alone
python3 scripts/build_site.py --out site --films DIR            # the whole published site (PUBLISHING.md)
python3 scripts/check_links.py --site site                      # no dead links, in the documents or the site
```

The site is one site: its front page is the browsing page, with every entry as a card. The gallery view (the
default) shows the `featured` entries; Everything shows them all, and a world's members when searched for or
filtered as World members. Search (<kbd>/</kbd>) covers titles, makers, models, places and periods; the filters are
the group, the licence, the period and the model, and the sort is curated (the groups in the order above), A to Z,
newest, or oldest period. The view, search and filters stay in the address, so a filtered view can be shared.

Every entry has a page at `db/<id>/` (a world `db/worlds/<id>/`, its members `db/worlds/<id>/members/<id>/`): its
still with the live construct one click away (a world's page loads in pieces, nearest first), its record beside it
(author, licence, model, tier and rounds, the critic's verdict and scores, period, place), then its notes, members,
stills, sources and photographs with their credits. A world published as several pages has its first page there, and
each other page at `db/worlds/<id>/pages/<page>/` (its still, its live page in pieces, the world's other pages);
every page lists them all. An overview page's double-click opens the construct's own database page. On a phone the still comes first and the construct loads on
request. A featured construct's page is built from its gallery folder (its artwork, any original render); the
gallery's old addresses (`examples/<slug>/`, `worlds/rain-harbour/`, `worlds/stortorget/`) send the reader on to it.
The films, the model kits, the full pipeline and the models that come alive keep their pages, gathered in the tour
(`tour.html`). An open entry's page offers its scene; a proprietary entry's page says it is all rights reserved and
offers nothing to download.

## Licence

Entries are under [CC BY 4.0](../database/LICENSE): anyone may use them, commercially too, and to train models, with
credit to the entry's author. Entries that cannot be CC BY keep their own licence and are marked not for training:
the seven NetLogo-derived entries are under CC BY-NC-SA 3.0, as the models they come from are, and the Stortorget
world is under CC BY-SA 4.0, as the photograph it was made to match is.

**Proprietary entries.** The author's own projects are in the database to be seen, not reused: the LYRA studio,
the Kagerō, The Complex, CANTICLE's hall, Canticle's districts and street pieces and the constructs of the album film
Uneen:Seen are `"licence": "proprietary"`, under
[LICENSE-PROPRIETARY](../database/LICENSE-PROPRIETARY): all rights reserved, viewable on the Construct site for
personal, non-commercial use, and no redistribution, adaptation, use in other websites, films, games, products or
datasets, or model training without written permission. Their pages say so and offer no download; `training-set`
leaves them out, and the check refuses one marked for training. CANTICLE's hall was published earlier under CC BY
4.0; that cannot be taken back, so a copy taken then stays under CC BY 4.0 for whoever took it. The proprietary
licence applies to it from 4 December 2026.

**Where a proprietary entry's files are.** Not in this repository. A public repository shows its files to anyone, and
a licence restricts use without hiding anything, so a proprietary entry's scene files (`scene.json`,
`scene.materials.json`, a world's `world.json` and its members' scenes, and `defects.md`) live in a private folder
beside the repository: `~/construct-private-db/<id>/` (a world's members under `<world id>/members/<id>/`), or the
folder named by the environment variable `CONSTRUCT_PRIVATE_DB`. It is a local git repository and is never pushed;
its owner decides where it is kept. The public `database/<id>/` keeps only the record (`entry.json`), the stills and
the licence (`LICENSE-PROPRIETARY` above it), and the check refuses a proprietary entry that holds a scene file. What
that changes:

- `python3 scripts/database.py check` checks the private copies (the audit, the solid-view gate and `defects.md`) when
  the private folder is there, and passes without it (the record, the stills and the licence are still checked).
- `python3 scripts/database.py add --licence proprietary` copies the construct and moves its scene files straight
  into the private folder.
- The site build reads the private folder to make a proprietary entry's live page. Without it the build and the tests
  still pass, and the entry's page shows its still with "Live view not built here". The published site of the
  project is built where the private folder is, so its live pages show the constructs; a fork or a clone without it
  gets the records and stills only.

```sh
python3 scripts/database.py training-set --out ../training   # CC BY 4.0 entries marked for training, with credits.json
```

Photographs keep their own licences. Construct's code stays Apache 2.0. (Not legal advice.)

**The licence filter.** Research keeps every photograph, drawing and reference with its source, date and licence when
known, with no filter; licences are checked when publishing, and the database is the publishing step. `add` copies a
file only under a licence that allows redistribution and keeps every other one as a cited source, saying why
(`withheld`); the check refuses an entry that would publish one. `python3 scripts/database.py licences` lists, per
entry, what is published and what is withheld.

## What is in it

- **The 1.4 gallery:** its 50 constructs (objects, buildings, the two then and now constructs with their photographs,
  the three films, the seven NetLogo runs), each marked `featured`, with the gallery's own curation verdicts where it
  made them; and its two worlds made as worlds, Stortorget at Christmas and Rain Harbour. The gallery's other four
  worlds arrange gallery constructs (the Villa Savoye lived in, the shed and the things around it, a street of
  landmarks, KESTREL at Saturn): their constructs are here, the arrangements are not.
- **Built, not in the gallery:** the Temple of Poseidon at Sounion and the Stari Most, then and now; VIGIL (the mask,
  without its fins), CANTICLE (the hall) and the skull cyborg; and constructs once in the gallery, back from the
  repository's history (the Apollo Lunar Module, a black hole, the Porsche 911 (964), the K6 kiosk). The films' brass
  refractor and Soyuz are featured again.
- **Added for 1.4:** the measured world of Dresden's Neumarkt with the Frauenkirche (33 constructs, CC BY 4.0), and,
  proprietary, the Kagerō, the LYRA studio (22 constructs), The Complex (18 constructs, its layout reconstructed
  from a website's plan) and the album film Uneen:Seen's frozen constructs (the group "Uneen:Seen film", 22
  constructs; their solid-view warnings are lines the film draws as light lines, answered in `defects.md`).
- **Added for 1.4.6 (unreleased), proprietary:** two districts of Canticle, the author's invented 2070s Central
  European old town, as worlds: Kostnice Sedlec 2070 (11 constructs) and SŌRIN pagoda HQ (10), as their final builds
  of 22 December stand; and the finished street pieces and vehicles made for Canticle (13 props, the VELDRUN SÁL 08
  car and the VŘETEN SVOR 72 motorcycle). Their records say what their runs say: no masterpiece run of theirs met the
  masterpiece floor, the fast props were self-reviewed with no critic, and the changes made after the rounds are
  named.
- **Not yet:** Golden Lane 2071, Canticle itself and the whole city. Golden Lane fails the check: twelve of its 49
  constructs (the second author's retrofit kits and tower links) record no research, which `construct check` refuses
  since 1.4.6; and the six Canticle street props it places are the same scenes Sedlec places, so once it comes in
  they become single entries both worlds name (a proprietary world's `../../<id>/scene.json` does not yet resolve
  in the private folder, whose worlds sit one level higher than in `database/worlds/`). Canticle's own district
  compiles to 2.7 million solid triangles even as an overview (4.0 million whole), over the 2 million a world's page
  holds, and the whole city of 384 placements is past the 65,535 styles one page can index, so neither has a page
  the site can build; they wait for that. Prague's Old Town Square is not in 1.4.
