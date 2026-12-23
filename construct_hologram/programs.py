"""The outside programs Construct's commands start, in one table: a headless browser (Chrome, Chromium or Edge, started
by render.Browser), ffmpeg, FreeCAD and Blender.

A host that asks its user before a program runs reads this table rather than keeping its own list: the Hermes plugin
loads this file by path in its own process (it imports nothing, so nothing else of the engine comes with it).
test_outside_programs.py holds the table to the code: it follows every command to the places that start a program,
and fails when a command can reach one the table does not name (or the table names one it cannot reach).
"""

BROWSER, FFMPEG, FREECAD, BLENDER = "browser", "ffmpeg", "freecad", "blender"
NAMES = {BROWSER: "a headless browser", FFMPEG: "ffmpeg", FREECAD: "FreeCAD", BLENDER: "Blender"}

# command: [(programs, when)]. `when` None: every run of the command. Otherwise {option: values}, and the entry holds
# when any one option matches: True, the flag is given at all; a tuple, its value is one of them; for "--out", the
# file's extension is one of them. Options are whole names (Construct's parser refuses prefixes).
RUNS = {
    "review": [((BROWSER,), None)],                       # the contact sheets and stills
    "video": [((BROWSER, FFMPEG), None)],                 # frames in the browser, encoded by ffmpeg
    "audio": [((FFMPEG,), None)],                         # the music decoded by ffmpeg
    "critique": [((BROWSER,), None)],                     # the critic's packet: renders beside the references
    "rounds": [((BROWSER, FFMPEG), None)],                # a packet's captures; record shrinks old rounds' pictures
    "author": [((BROWSER,), None)],                       # the critic's pictures of each draft
    "board": [((BROWSER,), None)],                        # the dossier's pictures shrunk for the page
    "compact": [((FFMPEG, BROWSER), None)],               # previews by ffmpeg, else by the browser
    "trace-photo": [((BROWSER,), None)],                  # a photo that is not a PNG is read by the browser
    "check": [((BROWSER,), {"--verify-traces": True})],   # each traced photo read again
    "export": [((BLENDER,), {"--format": ("fbx", "usd", "usdz"), "--out": ("fbx", "usd", "usdz")})],
    "freecad": [((FREECAD,), None)],
    "netlogo-film": [((BLENDER,), None)],
}


def _given(argv, option):
    """The values given to `option` in argv (`--opt value` or `--opt=value`); True for a flag given without one."""
    out = []
    for i, a in enumerate(argv):
        if a == option:
            nxt = argv[i + 1] if i + 1 < len(argv) else None
            out.append(nxt if isinstance(nxt, str) and not nxt.startswith("-") else True)
        elif isinstance(a, str) and a.startswith(option + "="):
            out.append(a[len(option) + 1:])
    return out


def _holds(argv, when):
    if when is None:
        return True
    for option, values in when.items():
        for got in _given(argv, option):
            if values is True:
                return True
            if isinstance(got, str):
                v = got.lower().rsplit(".", 1)[-1] if option == "--out" else got.lower()
                if (option != "--out" or "." in got) and v in values:
                    return True
    return False


def for_argv(argv):
    """The programs a command line (`argv`, the words after `construct`) can start, in a fixed order; [] for none."""
    if not isinstance(argv, (list, tuple)) or not argv or not isinstance(argv[0], str):
        return []
    rest = [a for a in argv[1:] if isinstance(a, str)]
    found = []
    for programs, when in RUNS.get(argv[0], ()):
        if _holds(rest, when):
            found += [p for p in programs if p not in found]
    return [p for p in (BROWSER, FFMPEG, FREECAD, BLENDER) if p in found]
