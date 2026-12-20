"""The /construct slash command: what is there to open, start from and learn, in a few lines, on every surface.

    /construct                    the short commands, the projects (newest first) and how to go on
    /construct make <thing>       "make me a construct of <thing>" sent as your message (also: world, measured,
                                  then-and-now); when the host does not let a command send it, the phrase to send
    /construct open <project>     one project: its newest build, kits and files (Hermes Desktop opens it on the
                                  Constructs page)
    /construct examples           the constructs the plugin ships, to start from
    /construct learn [n]          the tutorials; with a number or name, the message that starts one
    /construct jobs               background work: films, NetLogo runs, long exports
    /construct worlds             your worlds and the worlds the plugin ships
    /construct arrange <world> <changes>   moves and turns made by hand on a world's page (the Desktop half sends
                                  these: a JSON list of {id, move, turn, pivot}); checked, saved and rebuilt
    /construct place <world> <construct>   put a construct into a world (the card's Add a construct)
    /construct open-world <example> [new]  a shipped world as your own (the Worlds page's Open): your copy if
                                  you have one, a new copy only when you have none or say new
    /construct settle             publish the builds that ended while no page followed them (the pages' first look)
    /construct remove <world> <placement>  take one out (the card's Remove)
    /construct duplicate <world> <placement>   another beside it (the card's Duplicate)
    /construct finish <project> <change>   a colour and finish chosen on the card (its Finish mode)
    /construct undo <project>     the world (or a construct's colours) as it was before its last change
    /construct open-example <name> [new]   a shipped construct as your own, built (the Start from page's Open):
                                  your copy if you have one, a new copy only when you have none or say new; a
                                  then-and-now's evidence board is made with it
    /construct thumbs [n]         stills for tiles that have none
    /construct export <project> glb|godot  an export without a model turn (the card's Export)
    /construct still <project> <build> <camera>   a picture from where the camera is (the card's Picture)
    /construct save-view <world> <name> <camera>  the camera where it is, a named view (the card's Save view)
    /construct favourite|archive|rename|group <project> [title|group]   tidying the Constructs page
    /construct delete <project>             an archived construct or world, for good (the page asks first)
    /construct prune <project>              keep only its newest build (older builds removed)
    /construct job <id>           one background job's state (an ended build is published here)
    /construct board <project>    its evidence board, made in the background (the project view's Evidence board)
    /construct explain <project>  a historical construct's report, written in the background (the view's Report)
    /construct usage on|off <host>   let Construct read a host's usage records, or stop (the info panel's Turn on,
                                  after its own question; the same answer `construct metrics --usage` stores)
"""

from pathlib import Path

import json
import shutil
import re

from . import jobs, runtime, world_tools

SHORT = ("Say: \"make me a construct of <thing>\", \"make me a world of <place>\", \"make me a measured world of "
         "<place>\" or \"then and now: <thing or place>\" (add fast, masterpiece, \"as it was in 1900\", \"no pictures\" "
         "or go). Or /construct make|world|measured|then-and-now <it>.")
# a short command's verb and the phrase it sends (the skill reads the phrase; nothing else differs)
PHRASES = {"make": "make me a construct of %s", "world": "make me a world of %s",
           "measured": "make me a measured world of %s", "measured-world": "make me a measured world of %s",
           "then-and-now": "then and now: %s"}
HELP = ("Also: /construct (your constructs), /construct open <project>, /construct examples, /construct learn [n], "
        "/construct jobs, /construct worlds, /construct undo <world>")


def _plugin_api():
    import importlib.util
    spec = importlib.util.spec_from_file_location("construct_plugin_api_for_command",
                                                  Path(__file__).resolve().parent / "dashboard" / "plugin_api.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _when(iso):
    return str(iso or "")[:16].replace("T", " ")


def short(verb, rest, inject=None):
    """A short command: its phrase sent as the user's message (the turn starts), or, when the host does not let a
    command send one, the phrase to send."""
    if not rest.strip():
        return "Of what? /construct %s <%s>" % (verb, "place" if "world" in verb or verb == "measured" else "thing")
    phrase = PHRASES[verb] % rest.strip()[:300]
    if inject is not None and inject(phrase):
        return "Starting: " + phrase
    return ("Send this to start it: %s\n(For /construct to send it itself in Hermes Desktop or a messaging chat, set "
            "plugins.entries.construct.allow_gateway_injection: true in Hermes's config.)" % phrase)


def handle(raw_args="", event=None, inject=None, **kwargs):
    words = str(raw_args or "").split()
    verb = words[0].lower() if words else ""
    if verb in PHRASES:
        return short(verb, str(raw_args).strip()[len(words[0]):], inject)
    try:
        api = _plugin_api()
        root = runtime.data_dir()
        if verb in ("", "list", "projects"):
            rows = api.projects(root)
            if not rows:
                return "No constructs yet. " + SHORT + "\nOr start from an example: /construct examples\n" + HELP
            lines = [SHORT, "Constructs (%d), newest first:" % len(rows)]
            for r in rows[:20]:
                n = r.get("newest") or {}
                bits = [r["project"], "\"%s\"" % r["title"], _when(r.get("updated"))]
                if n.get("parts"):
                    bits.append("%d parts" % n["parts"])
                more = ["%d build%s" % (len(r["builds"]), "" if len(r["builds"]) == 1 else "s")] if r["builds"] else []
                more += ["%d kit%s" % (len(r["kits"]), "" if len(r["kits"]) == 1 else "s")] if r["kits"] else []
                more += ["%d file%s" % (len(r["items"]), "" if len(r["items"]) == 1 else "s")] if r["items"] else []
                if r.get("changed_since"):
                    more.append("scene changed since the last build")
                lines.append("  " + ", ".join(bits) + ("  (" + ", ".join(more) + ")" if more else ""))
            lines.append(HELP)
            return "\n".join(lines)
        if verb == "open":
            if len(words) < 2:
                return "Which one? /construct open <project> (the names /construct lists)"
            name = words[1].lower()
            try:
                r = api.project(root, name)
            except api.NotFound:
                near = [p["project"] for p in api.projects(root) if name in p["project"]][:6]
                return "No project %r.%s" % (name, (" Did you mean: " + ", ".join(near)) if near else "")
            if event is not None:
                try:
                    event("open", {"project": name})
                except Exception:   # no Desktop listening: the text below still answers
                    pass
            lines = ["%s (\"%s\"), last changed %s%s" % (name, r["title"], _when(r.get("updated")),
                                                        "; the scene changed since its newest build" if r.get("changed_since") else "")]
            n = r.get("newest")
            if n:
                lines.append("  newest build %s: %s parts; page: %s" % (n["build"], n.get("parts"), n.get("page")))
            for k in r["kits"][:3]:
                lines.append("  kit %s: %s pieces on %s plates, booklet: %s" % (k["kit"], k.get("pieces"), k.get("plates"),
                                                                              k.get("booklet")))
            for i in r["items"][:10]:
                lines.append("  %s %s: %s%s" % (i["kind"], i["name"], i.get("path"), (" (" + i["summary"] + ")") if i.get("summary") else ""))
            lines.append("In Hermes Desktop it opens on the Constructs page; ask \"show the construct %s\" to see it in the chat." % name)
            return "\n".join(lines)
        if verb in ("examples", "start"):
            lines = ["Constructs to start from (ask \"start from <name>\" or \"show me <name>\"):"]
            for e in runtime.catalog():
                lines.append("  %s: %s, %d parts%s" % (e["name"], e["title"], e["parts"],
                                                        (", " + e["use"]) if e.get("use") else ""))
            return "\n".join(lines)
        if verb in ("learn", "tutorials", "tutorial"):
            rows = api.tutorials(Path(__file__).resolve().parent)
            if len(words) > 1:
                key = words[1].lower()
                pick = next((t for t in rows if key == str(t["order"]) or key == "%02d" % t["order"] or key == t["id"]), None)
                if not pick:
                    return "No tutorial %r: /construct learn lists them" % key
                return "%s\nSend this to start it:\n\n%s" % (pick["title"], pick["prompt"])
            lines = ["Tutorials (/construct learn <number> gives the message that starts one):"]
            group = None
            for t in rows:
                if t["group"] != group:
                    group = t["group"]
                    lines.append(group + ":")
                lines.append("  %2d  %s: %s%s" % (t["order"], t["title"], t["summary"],
                                                  " (placeholder)" if t["status"] == "placeholder" else ""))
            return "\n".join(lines)
        if verb == "worlds":
            mine = [r for r in api.projects(root) if r.get("world")]
            lines = ["Your worlds (%d):" % len(mine) if mine else "No worlds yet: ask for one, or start from an example."]
            for r in mine[:20]:
                n = r.get("newest") or {}
                lines.append("  %s \"%s\"%s" % (r["project"], r["title"], ", %d placed" % n["placements"] if n.get("placements") else ""))
            lines.append("Worlds to start from (ask \"start the world <name>\"):")
            for name, w in sorted(runtime.example_worlds().items()):
                lines.append("  %s: %s" % (name, w["title"]))
            return "\n".join(lines)
        if verb == "arrange":
            parts = str(raw_args or "").strip().split(None, 2)
            if len(parts) < 3:
                return "Usage: /construct arrange <world> <changes: a JSON list of {id, move, turn, pivot}>"
            try:
                changes = json.loads(parts[2])
            except ValueError:
                return "Construct could not read those changes (a JSON list of {id, move, turn, pivot})."
            r = world_tools.arrange_by_hand(parts[1].lower(), changes)
            warn = r.get("warnings") or []
            return ("Arranged %s by hand: %s. Rebuilding (build %s, job %s)%s" % (r["world"], ", ".join(r["moved"]), r["build"], r["job_id"],
                    (". The check says: " + "; ".join(warn[:4])) if warn else "; the check found nothing in the way."))
        if verb == "place":   # the card's Add a construct: it stands in the middle of the world, to be dragged
            parts = str(raw_args or "").strip().split(None, 2)
            if len(parts) < 3:
                return "Usage: /construct place <world> <construct: your project, a shipped construct or a gallery name>"
            r = world_tools.place_by_hand(parts[1].lower(), parts[2].strip())
            warn = r.get("warnings") or []
            return ("Placed %s in %s. Rebuilding (build %s, job %s); drag it where it belongs%s" % (
                r["placed"], r["world"], r["build"], r["job_id"], (". The check says: " + "; ".join(warn[:3])) if warn else "."))
        if verb in ("remove", "duplicate"):   # the card's buttons for the construct chosen while arranging
            if len(words) < 3:
                return "Usage: /construct %s <world> <placement>" % verb
            if verb == "remove":
                r = world_tools.remove_by_hand(words[1].lower(), words[2])
                return "Removed %s from %s. Rebuilding (build %s, job %s)." % (r["removed"], r["world"], r["build"], r["job_id"])
            r = world_tools.duplicate_by_hand(words[1].lower(), words[2])
            return "Placed %s in %s. Rebuilding (build %s, job %s); drag it where it belongs." % (r["placed"], r["world"], r["build"], r["job_id"])
        if verb == "export":   # the card's Export: a model for any tool, a Godot game map, a print; no model turn
            kinds = {"glb": "glTF", "godot": "Godot", "obj": "OBJ", "fbx": "FBX", "usd": "USD", "usdz": "USDZ", "stl": "STL", "3mf": "3MF"}
            if len(words) < 3 or words[2] not in kinds:
                return "Usage: /construct export <project> %s" % "|".join(kinds)
            from . import tools
            args = {"project": words[1].lower(), "format": "glb" if words[2] == "godot" else words[2]}
            if words[2] == "godot":
                args.update(pieces="glued", colliders=True)
            if words[2] in ("stl", "3mf"):
                args.update(fit=True)   # the largest that fits the desktop printer's bed
            r = tools._export(args, 0)
            if r.get("job_id") and r.get("state") == "running":
                return "Exporting %s for %s (job %s)." % (words[1].lower(), kinds[words[2]], r["job_id"])
            return "Exported %s (file %s)." % (words[1].lower(), r.get("file_path"))
        if verb == "still":   # the card's Picture: the page from where the camera is, a PNG in the project
            parts = str(raw_args or "").strip().split(None, 3)
            if len(parts) < 4:
                return "Usage: /construct still <project> <build> <camera json>"
            r = world_tools.still(parts[1].lower(), parts[2], json.loads(parts[3]))
            return "Saved a picture of %s (file %s)." % (parts[1].lower(), r)
        if verb == "save-view":   # the card's Save view: the camera where it is, a named view of the world
            parts = str(raw_args or "").strip().split(None, 3)
            if len(parts) < 4:
                return "Usage: /construct save-view <world> <name> <camera json>"
            r = world_tools.save_view(parts[1].lower(), parts[2], json.loads(parts[3]))
            return "Saved the view %s in %s. Rebuilding (build %s, job %s)." % (r["view"], r["world"], r["build"], r["job_id"])
        if verb in ("favourite", "unfavourite", "archive", "unarchive", "rename", "group"):   # tidying the Constructs page
            if len(words) < 2:
                return "Usage: /construct %s <project>%s" % (verb, {"rename": " <title>", "group": " <group name, or - for its kind>"}.get(verb, ""))
            slug = words[1].lower()
            folder = runtime.projects_root() / slug
            if runtime.SLUG.match(slug) and not folder.is_dir() and (runtime.shown_root() / slug).is_dir():
                folder.mkdir(parents=True)   # a build still shown whose project was removed: its marks need a home
            folder = runtime.project_dir(slug)
            info = json.loads((folder / "project.json").read_text(encoding="utf-8")) if (folder / "project.json").is_file() else {}
            if verb == "rename":
                title = str(raw_args or "").strip().split(None, 2)
                if len(title) < 3 or not title[2].strip() or len(title[2]) > 120:
                    return "Usage: /construct rename <project> <title, at most 120 characters>"
                info["title"] = title[2].strip()
            elif verb == "group":   # the user's own group on the Constructs page; "-" gives it back to its kind
                name = str(raw_args or "").strip().split(None, 2)
                name = name[2].strip() if len(name) > 2 else ""
                if not name or len(name) > 40 or not re.match(r"^[^\x00-\x1f<>]+$", name):
                    return "Usage: /construct group <project> <group name, at most 40 characters, or - for its kind>"
                if name == "-":
                    info.pop("group", None)
                else:
                    info["group"] = name
            else:
                info["favourite" if "favourite" in verb else "archived"] = not verb.startswith("un")
            runtime.write_json(folder / "project.json", info)
            return "%s: %s." % (words[1].lower(), {"favourite": "a favourite", "unfavourite": "no longer a favourite", "archive": "archived",
                                                  "unarchive": "back from the archive", "rename": "now \"%s\"" % info.get("title"),
                                                  "group": "in \"%s\"" % info["group"] if info.get("group") else "back with its kind"}[verb])
        if verb == "prune":   # the page's Keep only the newest: a project's older builds go (its scene and kits stay)
            if len(words) < 2:
                return "Usage: /construct prune <project>"
            slug = words[1].lower()
            folder = runtime.project_dir(slug)
            builds = folder / "builds"
            had = len([p for p in builds.iterdir() if p.is_dir() and runtime.BUILD.match(p.name)]) if builds.is_dir() else 0
            runtime.prune(builds, keep=1)
            runtime.prune(runtime.shown_root() / slug, keep=1)
            return "%s: kept the newest build, removed %d older." % (slug, max(0, had - 1))
        if verb == "delete":   # the page's Delete, for what is archived only: the project and its shown builds, for good
            if len(words) < 2:
                return "Usage: /construct delete <project> (archive it first)"
            slug = words[1].lower()
            folder = runtime.project_dir(slug)
            info = json.loads((folder / "project.json").read_text(encoding="utf-8")) if (folder / "project.json").is_file() else {}
            if info.get("archived") is not True:
                return "%s is not archived: only an archived construct or world can be deleted (archive it first)." % slug
            jobs.stop_project(slug)   # a rebuild still running would write into the folder and bring it back
            shown = runtime.shown_root() / slug
            for d in (folder, shown):
                if d.is_dir():
                    runtime.remove_tree(d)
            if folder.exists():
                return "%s could not be deleted completely; what is left is in %s." % (slug, folder)
            return "%s: deleted." % slug
        if verb == "open-world":   # the Worlds page's Open: your copy of a shipped world, or (none yet, or new) a new one
            if len(words) < 2:
                return "Which world? /construct open-world <example> [new] (/construct worlds lists them)"
            r = world_tools.open_example(words[1].lower(), new=len(words) > 2 and words[2].lower() == "new")
            if r["yours"] and not r["job_id"]:
                return "Yours already: %s (shown)." % r["project"]
            if r["yours"]:
                return "Building yours: %s (build %s, job %s)." % (r["project"], r["build"], r["job_id"])
            return "Opened %s as %s. Building (build %s, job %s)." % (words[1].lower(), r["project"], r["build"], r["job_id"])
        if verb == "settle":   # a page's first look: builds that ended unfollowed are published (no model turn)
            n = world_tools.settle()
            return "Settled %d ended build%s." % (len(n), "" if len(n) == 1 else "s")
        if verb == "thumbs":   # stills for the Constructs page's tiles built without one (a few each call)
            n, built = 0, 0
            for j in jobs.recent(24):   # builds asked for earlier (a picture's build) are published once ended
                if j.get("kind") == "build" and j.get("state") != "running":
                    jobs.status(j["job_id"])
            for r in api.projects(root):
                b = r.get("newest") or {}
                if r.get("unbuilt") and not r.get("archived") and built < 2:   # only files so far: built once, for its picture
                    folder = runtime.projects_root() / r["project"]
                    world_tools._rebuild_later(r["project"], folder, folder / "scene.json")
                    built += 1
                    continue
                if b.get("has_thumb") or not b.get("build"):
                    continue
                folder = root / "shown" / r["project"] / b["build"]
                code, _, _ = runtime.run_child("thumb", str(folder / "construct.html"), timeout=90)
                if code == 0 and (folder / "thumb.png").is_file():
                    card = json.loads((folder / "card.json").read_text(encoding="utf-8"))
                    card["has_thumb"] = True
                    runtime.write_json(folder / "card.json", card)
                    n += 1
                if n >= (int(words[1]) if len(words) > 1 and words[1].isdigit() else 4):
                    break
            return "Made %d thumbnail%s." % (n, "" if n == 1 else "s") + (" Building %d for a picture." % built if built else "")
        if verb == "open-example":   # the Start from page's Open: a shipped construct as the user's own, no model turn
            if len(words) < 2:
                return "Which construct? /construct open-example <name> (/construct examples lists them)"
            r = world_tools.open_shipped_construct(words[1].lower(), new=len(words) > 2 and words[2].lower() == "new")
            board = " Making its evidence board (board job %s)." % r["board_job"] if r.get("board_job") else ""
            if r["yours"] and not r["job_id"]:
                return "Yours already: %s (shown).%s" % (r["project"], board)
            if r["yours"]:
                return "Building yours: %s (build %s, job %s).%s" % (r["project"], r["build"], r["job_id"], board)
            return "Opened %s as %s. Building (build %s, job %s).%s" % (words[1].lower(), r["project"], r["build"], r["job_id"], board)
        if verb == "finish":   # the card's Finish: a colour and a finish for a part (or a pattern), no model turn
            parts = str(raw_args or "").strip().split(None, 2)
            if len(parts) < 3:
                return "Usage: /construct finish <project> <{placement?, parts, color, finish}>"
            r = world_tools.finish_by_hand(parts[1].lower(), json.loads(parts[2]))
            rule = r["rule"]
            name = str(rule.get("name", ""))
            what = name[len("Repainted by hand (was "):-1] if name.startswith("Repainted by hand (was ") else \
                ", ".join(rule["parts"]) if name.startswith("Chosen by hand") else name
            return "Finished %s in %s: %s %s (%s). Rebuilding (build %s, job %s)." % (
                what, r["project"], rule["finish"], rule["color"], r["map"], r["build"], r["job_id"])
        if verb == "undo":
            if len(words) < 2:
                return "Which world? /construct undo <world>"
            r = world_tools.undo(words[1].lower())
            what = " ".join(x for x in (r["undid"], r["placement"]) if x)
            return "Undid the last change to %s (%s). Rebuilding (build %s, job %s)." % (r["world"], what, r["build"], r["job_id"])
        if verb == "job":   # one job's state; an ended job's result is made here (a build is published)
            jid = words[1] if len(words) > 1 else ""
            if not re.match(r"^[0-9a-f]{12}$", jid):
                return "Which job? /construct job <id> (/construct jobs lists them)"
            st = jobs.status(jid)
            if st.get("state") == "running":
                prog = st.get("progress") or {}
                return "Job %s is running%s." % (jid, " (%s%%)" % prog["percent"] if prog.get("percent") is not None else "")
            return "Job %s %s%s." % (jid, jobs.STATE_WORDS.get(st.get("state"), "failed"),
                                     " (build %s)" % st["build"] if st.get("build") else
                                     " (file %s)" % st["file_path"] if st.get("file_path") else
                                     (": " + str(st.get("error"))[:300] if st.get("error") else ""))
        if verb == "board":   # the project view's Evidence board: made in the background, shown as a board build
            if len(words) < 2:
                return "Which project? /construct board <project>"
            from . import tools
            build, job_id = tools.board_later(words[1].lower())
            return "Making the evidence board of %s (build %s, job %s)." % (words[1].lower(), build, job_id)
        if verb == "explain":   # the project view's Report: `construct explain`, kept for the Constructs page
            if len(words) < 2:
                return "Which project? /construct explain <project>"
            from . import tools
            job_id = tools.explain_later(words[1].lower())
            return "Writing the report of %s (job %s)." % (words[1].lower(), job_id)
        if verb == "usage":   # the info panel's Turn on: the user's own yes, for one host, after the panel's question
            from . import usage
            if len(words) < 3 or words[1] not in ("on", "off") or words[2] not in usage.HOSTS:
                return "Usage: /construct usage on|off <host> (hosts: %s)" % ", ".join(usage.HOSTS)
            # Hermes's yes is for this profile's database only
            usage.set_consent(words[1] == "on", [words[2]], hermes_db=usage.state_db(runtime.data_dir()))
            return ("Construct may now read %s's usage records: %s. /construct usage off %s takes it back." % (
                words[2], usage.HOST_FILES[words[2]], words[2]) if words[1] == "on" else
                "Construct no longer reads %s's usage records." % words[2])
        if verb == "jobs":
            rows = jobs.recent()
            if not rows:
                return "No background work."
            return "\n".join(["Background work, newest first:"] + ["  %s %s: %s" % (j["job_id"], j["label"], j["state"])
                                                                   for j in rows])
        return HELP
    except Exception as exc:   # a command must answer, never raise into the gateway
        return "Construct could not answer that: %s: %s" % (type(exc).__name__, exc)
