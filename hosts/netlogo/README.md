# Construct for NetLogo

A NetLogo 7 extension that records a model's run and draws it as a construct: a hologram of the
run in which height is time. Recording needs nothing but NetLogo; drawing runs Construct, which
the extension carries, with Python 3.10 or newer.

**Start with the demo:** open `Construct Demo.nlogox` (in the extension's folder; in Construct's source,
[hosts/netlogo/demo](demo/)) and save a copy of your own. A rumour spreads through a
network of friends; each button calls one of the extension's primitives (one button to run, record and draw;
start, go, finish and draw step by step; the five views, a 3D model, a film; where the recording is; which Python
draws), and its Info tab explains each primitive and its arguments.

**The quickest way:** add `extensions [construct]` at the top of the model's Code tab, then type
in the Command Center:

```
construct:run
```

It runs the model's own setup and go (as its buttons do), records what is worth recording (each
turtle, its true-or-false variables, each breed's count, the patches' colours), lets the run go
until the model stops by itself, picks the view the data suits and opens the construct. A model
that never stops is drawn after 1000 runs of go, and says so; `construct:run-for 3000` runs it as
long as you like.

**To choose what is recorded and how it is drawn,** use the commands one by one:

```
extensions [construct]

to setup
  clear-all
  ...
  reset-ticks
  construct:start "Wolf Sheep Predation"
  construct:track-reporter "sheep" [-> count sheep]
  construct:track-reporter "wolves" [-> count wolves]
  construct:record
end

to go
  ...
  tick
  construct:record
end
```

Run the model, then type `construct:draw "phase"` in the Command Center. The construct is written
beside the model (`wolf-sheep-predation-construct/construct.html`) and opens in the browser, with
its legend, a **How to read it** panel and a replay bar that draws the run up to any tick, with the
tracked counts at that tick.

## Primitives

| Primitive | What it does |
| --- | --- |
| `construct:start title` or `(construct:start title file)` | begins a recording (after `reset-ticks`); the file defaults to `<title>-run.jsonl` beside the model |
| `construct:seed n` | notes the random seed the run used, so it can be repeated |
| `construct:every n` | records every n ticks (default 1) |
| `construct:track-turtles ["var" ...]` | turtle (or breed) variables to record with each turtle's position and colour |
| `construct:track-reporter name [-> ...]` | a whole-model quantity, such as `"sheep" [-> count sheep]`; once for each |
| `construct:track-patches "var" n` | a patch variable, every n ticks |
| `construct:skip-turtles` | records no turtles or links (for models with very many) |
| `construct:record` | records this tick (after `tick`) |
| `construct:finish` | marks the end of the run and closes the file |
| `construct:file` | reports the recording's path |
| `construct:draw view` or `(construct:draw view option value ...)` | draws the recording so far and opens it, such as `(construct:draw "phase" "smooth" 25)` |
| `construct:run` | setup, a recording of everything worth recording, go until the model stops (or 1000 runs), then the view the data suits, opened |
| `construct:run-for n` | the same, for n runs of go |
| `construct:set-python path` | the Python to draw with (default `python3`, `python` on Windows) |

`construct:draw` options include `"model" true` (a 3D model of the run, `run.glb`, beside the page)
and `"film" true` (the run as a film in Blender, `film.blend`, beside the page, silent, at 30 ticks a
second; needs Blender).

Views: `"auto"` (the one the data suits: a network where a variable turned, patches that changed,
two counts that move together, else the agents' paths), `"space-time"` (every turtle's path rising through time), `"network-time"` (the network
on the floor, each turtle risen to when its state changed: `(construct:draw "network-time" "state"
"infected?")`), `"phase"` (two tracked reporters against each other, rising through time) and
`"field"` (a tracked patch variable as stacked layers). `"time" "sqrt"` stretches the early ticks.
`"model" true` also writes `run.glb` beside the page: a 3D model of the run for Blender or a game
engine, in the run's own colours (each turtle a sphere, a cycle as a tube, a spread as a surface).

The recording is the same JSON Lines file `construct netlogo-instrument` writes, so everything in
Construct's command line works on it too: `construct netlogo run.jsonl --view ...`, art
direction with `--art art.json`, and the data lock that keeps an art layer from changing the run's
data. See [docs/NETLOGO.md](../../docs/NETLOGO.md).

## Good to know

- Drawing needs Python 3.10 or newer (`python3`, `python` on Windows; `construct:set-python` names another). Recording
  needs only NetLogo.
- The recording and the construct are written beside the model, so save a model before you record it (the demo
  included: save a copy of your own first).
- `construct:draw` draws the recording of this NetLogo session: after reopening a model, record again (or draw the
  saved `-run.jsonl` with Construct's command line: `construct netlogo rumour-run.jsonl --view network-time`).

## Building

```
python3 scripts/build_netlogo_extension.py --netlogo "/Applications/NetLogo 7.0.4"
```

needs a Java 17 or newer `javac`, and writes `dist/construct-<version>.zip` (construct.jar, the part of Construct
the draw runs, the demo model, README, LICENSE and NOTICE). Unzip it into a folder called `construct` in NetLogo's
`extensions` folder, or beside your model.

Apache-2.0, like the rest of Construct (NetLogo itself is GPL-2.0-or-later, which allows it).
