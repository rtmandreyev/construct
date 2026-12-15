# Security

## Reporting a vulnerability

Construct is a small single-author project with no security team. If you find a
security-relevant problem, please report it **privately** rather than in a public issue:

- Preferred: GitHub's private vulnerability reporting on this repository (*Security* →
  *Report a vulnerability*), which keeps the report and the fix out of public view until a fix
  exists.
- If that is unavailable, open a public issue that says only that you have a security-sensitive
  report and how to reach you, with no details.

There is no security email address. Please do not send credentials or private files to any
address you find in this repository.

## What Construct does that is security-relevant

- **A construct is a static page.** `construct.html` is one self-contained file: plain WebGL2,
  no external scripts, fonts or styles, and no network calls. It runs no code from the scene: a
  scene is data that the compiler validates, and text in it is escaped before it is embedded.
  The one exception to "no calls" is film mode: a construct built for film (`build --film`, or
  `video` with a film option) and opened with `?audio=features.json` reads that one file of
  numbers beside the page, and nothing else. A construct built without film mode makes no calls.
- **The toolkit is local.** It reads and writes files you point it at. It never installs anything, and it uses
  only Python's standard library. It downloads only what `construct fetch` is given: each picture or page into the
  project's `dossier/`, at most 20 MB, never replacing a file, with a generic User-Agent and nothing about you.
  It fetches only public web addresses: an address that leads to this machine, a private or link-local network, a
  multicast or reserved address is refused, for every address a name resolves to and at every redirect, and the
  connection is made to an address that was checked.
- **A pack is checked before it is resumed.** `construct resume` restores a project only as a single safe folder
  name directly under the folder you chose, and refuses a pack that names a file outside itself (`..`, an absolute
  path, a drive) or holds a link; nothing is written until the whole pack verifies.
- **One library is bundled, never fetched:** three.js r180 (MIT) with GLTFLoader and OrbitControls, as one file
  (`construct_hologram/viewer/three-bundle.min.js`), used only by viewers that read an exported glTF: the evidence
  board (`construct board`, also a self-contained page that makes no network calls) and the Hermes plugin's glTF
  viewer. The construct page above never loads it.
- **Review captures** start a local Chromium-family browser you already have, headless, on the
  pages Construct built.
- **Model calls happen only when you ask for them**: `construct author`, `critique --base-url`
  and `rounds run` send the scene and its renders to the OpenAI-compatible endpoint you name.
  The API key is read from the environment variable you give (`--key-env`) and is never written
  to disk.
- **The MCP server** offers read-only tools: check, expand, compile and look up limits.
- **Token usage: opt-in, host by host, read locally as numbers only.** To show what a project used, `construct
  metrics` (and `rounds report`, `explain` and the Hermes plugin's Metrics) can read this machine's own host
  records: Hermes's `state.db` (opened read only), Claude Code's `~/.claude/projects/*/*.jsonl`, Codex's `~/.codex/sessions/**/*.jsonl` and Antigravity's `~/.gemini/antigravity/brain/<conversation>/.system_generated/logs/transcript_full.jsonl` (the last only for conversations a project records). Nothing is read for a host until the user says yes to it: the agent first says which files it
  would read, and the answer is stored in Construct's config (`~/.config/construct/config.json`,
  `%APPDATA%\construct\config.json` on Windows) by `construct metrics --usage on --host <host>`; `--usage off`
  takes it back, and `CONSTRUCT_USAGE=off` turns every host off for a process. In Hermes the yes is only the
  user's: `/construct usage on <host>` (or Turn on in the info panel), which a tool call cannot do. Without a yes only the time and
  the rounds are recorded. Of each record only the token counts, the number of tool calls, the model, the session
  id, the working folder and the time are read; the conversation text is never kept, copied or sent, and nothing
  leaves the machine. The numbers go into the project's `metrics.json` and `metrics.html`. No money is shown
  unless asked for (`--estimate`): then an estimate at API list prices (`construct_hologram/prices.json`,
  dated), never a bill.

## Please do not include in a report or an issue

- API keys, tokens, passwords or private keys.
- Scenes, references or renders you are not allowed to share.
