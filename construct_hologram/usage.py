"""What a project cost in tokens, on every surface: Hermes, Claude Code, Codex and Antigravity, read from each host's
own records on this machine, plus the project's time and rounds.

Opt-in, host by host: nothing is read until the user agrees for that host (the agent asks first, in plain words,
with ask_text(); the answer is stored in Construct's config, ~/.config/construct/config.json or
%APPDATA%\\construct\\config.json, by `construct metrics --usage on|off [--host X]`, and can be taken back). Without a
yes only the time and the rounds are recorded. Read only, local, no network. Of each record only the usage numbers
are read (tokens in, cached, written to the cache, out and reasoning, the number of model calls where the host
counts them, and the tool calls with each tool's name) with the model id, the session id, the parent session (a
Hermes subagent), the working folder and the time needed to match it to a project; the conversation text is never kept,
copied or sent anywhere. CONSTRUCT_USAGE=off turns every host off for a process.

Which sessions count toward a project:
- a session whose working folder is the project's folder (or inside it);
- a session whose id the project records (metrics.json "sessions": `construct metrics --session host:id`, or the
  critic's session given to `rounds record --critic-session`), for runs started elsewhere: an Antigravity critic, a
  world's builders, a Hermes subagent;
- in Hermes, also a session whose Construct calls named the project (split by those calls when it named several),
  and a subagent with no Construct call of its own counts with the session that started it.

Tokens and tool calls come first, with what helps judge the cost without dollars: tokens per round and per
accepted round, the builder and critic split, the largest consumers, and the plan-quota share a user read on a
host's own page (host-reported). Money only when asked (`--estimate`): every figure comes from prices.json (API
list prices, dated) and is "an estimate at API list prices, not a bill"; a Hermes session keeps Hermes's own figure
(estimated or actual) and its "included" and "unknown"; a model with no public price shows tokens only.

This module is standard library only: the Hermes plugin ships a copy of it (hosts/hermes/construct/usage.py,
kept identical by a test), since the plugin never imports the engine.
"""

import json
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from pathlib import Path

PRICES = Path(__file__).with_name("prices.json")
METRICS = "metrics.json"
PAGE = "metrics.html"
HOSTS = ("hermes", "claude-code", "codex", "antigravity")
ROLES = ("builder", "critic")
BUILD = re.compile(r"^(\d{8})-(\d{6})-[0-9a-f]{4}$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
SESSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
OFF = ("off", "0", "false", "no")
PAID = ("estimated", "actual")
EFFORT_SUFFIX = re.compile(r"-(?:low|medium|high|xhigh|max)$")
TOKENS = ("new", "cached", "cache_write", "cache_write_1h", "output", "reasoning")
_SESSION_COLS = ("id", "parent_session_id", "model", "billing_provider", "cost_status", "estimated_cost_usd",
                 "actual_cost_usd", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
                 "reasoning_tokens", "started_at", "last_activity_at", "cwd", "api_call_count")
_lock = threading.Lock()
_scans = {}   # Hermes db path -> {"last": newest message id read, "calls": {session: Counter(project)}}


# ---------------------------------------------------------------------------- consent, host by host

# what each host's reader opens, for the question the agent asks before any reading
HOST_FILES = {
    "hermes": "Hermes's session database (the profile's state.db, ~/.hermes/state.db by default; opened read only)",
    "claude-code": "Claude Code's session logs (~/.claude/projects/*/*.jsonl)",
    "codex": "Codex's session logs (~/.codex/sessions/**/*.jsonl)",
    "antigravity": "Antigravity's conversation logs (~/.gemini/antigravity/brain/<conversation>/.system_generated/"
                   "logs/transcript_full.jsonl), only for conversations a project records",
}


def config_path():
    base = os.environ.get("APPDATA") if os.name == "nt" else os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base or "~").expanduser() / "construct" / "config.json"


def _config():
    doc = _read(config_path())
    return doc if isinstance(doc, dict) else {}


def consent(hermes_db=None):
    """{host: True or False}: which hosts' records the user agreed may be read. Off unless the user said yes (stored
    in Construct's config by `construct metrics --usage on --host X`). CONSTRUCT_USAGE=off turns every host off;
    CONSTRUCT_USAGE=on (or a list of hosts) turns them on for one process (tests, a host's own setting).
    Hermes's yes belongs to one Hermes database, the profile's it was given in: with `hermes_db`, Hermes's answer is
    that database's own (see hermes_allowed); without, whether any Hermes yes is stored."""
    env = str(os.environ.get("CONSTRUCT_USAGE", "")).strip().lower()
    if env in OFF:
        return {h: False for h in HOSTS}
    if env in ("on", "1", "true", "yes", "all"):
        return {h: True for h in HOSTS}
    named = {h.strip() for h in env.split(",") if h.strip() in HOSTS}
    stored = _stored()
    out = {h: h in named or stored.get(h) is True for h in HOSTS}
    if "hermes" not in named:
        out["hermes"] = hermes_allowed(hermes_db) if hermes_db is not None else bool(
            stored.get("hermes") is True or _hermes_yes(stored))
    return out


def _stored():
    stored = _config().get("usage")
    return stored if isinstance(stored, dict) else {}


def _hermes_yes(stored):
    """The Hermes databases the user said yes for (resolved paths)."""
    dbs = stored.get("hermes_dbs")
    return [d for d in dbs if isinstance(d, str)] if isinstance(dbs, list) else []


def _db_key(path):
    try:
        return str(Path(path).expanduser().resolve())
    except (OSError, RuntimeError, ValueError):
        return None


def default_hermes_db():
    """The database a machine-wide yes names: $HERMES_HOME's, or ~/.hermes's (what HOST_FILES tells the user)."""
    return hermes_db()


def hermes_allowed(db_path):
    """Whether this Hermes database may be read: the user said yes for it (in its own profile), or for every host in
    this process (CONSTRUCT_USAGE). A yes stored before 1.4.5, which named no profile, counts for ~/.hermes's only.
    No database is opened to decide."""
    env = str(os.environ.get("CONSTRUCT_USAGE", "")).strip().lower()
    if env in OFF:
        return False
    if env in ("on", "1", "true", "yes", "all") or "hermes" in {h.strip() for h in env.split(",")}:
        return True
    key = _db_key(db_path) if db_path else None
    if not key:
        return False
    stored = _stored()
    if key in _hermes_yes(stored):
        return True
    return stored.get("hermes") is True and key == _db_key(_home(".hermes", "state.db"))


def enabled(host=None, hermes_db=None):
    """Whether a host's records may be read (any host's, with no host given); Hermes's for `hermes_db`, if given."""
    c = consent(hermes_db)
    return c.get(host, False) if host else any(c.values())


def set_consent(on, hosts=None, hermes_db=None):
    """Store the user's answer for some hosts (all, with none named): what `construct metrics --usage on|off` does.
    Hermes's answer is stored for one database: `hermes_db` (the profile the user answered in), else the default."""
    hosts = list(hosts or HOSTS)
    bad = [h for h in hosts if h not in HOSTS]
    if bad:
        raise ValueError("unknown host %s (hosts: %s)" % (", ".join(bad), ", ".join(HOSTS)))
    path = config_path()
    doc = _config()
    stored = doc.get("usage") if isinstance(doc.get("usage"), dict) else {}
    for h in hosts:
        if h == "hermes":
            key = _db_key(hermes_db or default_hermes_db())
            dbs = [d for d in _hermes_yes(stored) if d != key]
            if on and key:
                dbs.append(key)
            stored["hermes_dbs"] = dbs
            if not on and (not hermes_db or key == _db_key(_home(".hermes", "state.db"))):
                stored.pop("hermes", None)   # the pre-1.4.5 yes, which meant ~/.hermes's
            continue
        stored[h] = bool(on)
    doc["usage"] = stored
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, doc)
    return consent(hermes_db)


def ask_text(hosts=None):
    """The question the agent puts to the user before any reading, in plain words, host by host."""
    hosts = [h for h in (hosts or HOSTS) if h in HOSTS]
    lines = ["To show what this project used in tokens, Construct can read the usage numbers in this machine's own "
             "records of these hosts:"]
    lines += ["- %s: %s" % (h, HOST_FILES[h]) for h in hosts]
    lines.append("Only token counts, tool calls (how many, and which tool), model calls, the model, the session id, the "
                 "working folder and the time are read; no conversation text is kept, and nothing leaves this machine. Say yes for any of them "
                 "(`construct metrics --usage on --host <host>`; in Hermes, type `/construct usage on <host>`); `--usage off` "
                 "takes it back at any time. Without a yes, only the time and the rounds are recorded.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------- small helpers

def _read(path):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts)) if ts else None


def _inside(path, folder):
    if not path or not folder:
        return False
    try:
        p, f = Path(path).expanduser(), Path(folder).expanduser()
        for a in (p, p.resolve()):
            for b in (f, f.resolve()):
                if a == b or b in a.parents:
                    return True
    except (OSError, ValueError, RuntimeError):
        return False
    return False


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0


TOOL_NAME = re.compile(r"^[A-Za-z0-9_.:/-]{1,80}$")


def _named(counts, names):
    """Tool calls counted by the tool's name (a name that is not a plain identifier is not kept)."""
    for n in names:
        if isinstance(n, str) and TOOL_NAME.match(n):
            counts[n] = counts.get(n, 0) + 1
    return counts


def _tokens(**kw):
    t = {k: 0 for k in TOKENS}
    t.update({k: _num(v) for k, v in kw.items() if k in t})
    return t


def _home(*parts):
    return Path.home().joinpath(*parts)


def _lines(path, need=None):
    """A JSONL file's objects, skipping lines that do not hold `need` (cheaper than parsing every line)."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if need and need not in line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    yield obj
    except OSError:
        return


# ---------------------------------------------------------------------------- time (every host)

def _build_time(name):
    m = BUILD.match(name)
    try:
        return _iso(time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S"))) if m else None
    except ValueError:
        return None


# folders inside a project that are never a run of its own (a world's members keep theirs in constructs/<key>/)
NOT_A_RUN = {"builds", "review", "exports", "films", "stills", "work", "kit", "kits", "checkpoints", "packets", "dossier",
             "constructs", "heldout", "build", "ground-truth", "verification", "attachments", "data", "__pycache__"}


def _run_state(path):
    st = _read(Path(path) / "state.json")
    return st if isinstance(st, dict) and st.get("format") == "construct-rounds" else None


def run_dir(folder):
    """Where a project's rounds keep their state: the folder itself, or a run folder inside it (`construct rounds
    start scene.json --dir run` keeps state.json, ledger.json and rounds.md in run/ while budget.json, the scene
    and the builds stay at the project's top). Several runs inside: the one stepped last. None: no run here."""
    folder = Path(folder)
    if _run_state(folder):
        return folder
    found = []
    try:
        subs = [d for d in folder.iterdir() if d.is_dir() and d.name not in NOT_A_RUN and not d.name.startswith(".")
                and not any((d / n).is_file() for n in ("project.json", "world.json"))]   # a project of its own
    except OSError:
        subs = []
    for d in subs:
        st = _run_state(d)
        if st:
            try:
                at = float(st.get("last_step_at") or 0.0)
            except (TypeError, ValueError):
                at = 0.0
            found.append((at, d.name, d))
    return max(found)[2] if found else None


def time_of(folder):
    """Rounds and builds from a project's folder (the same numbers the engine writes into metrics.json); its rounds
    wherever they keep their state (run_dir)."""
    folder = Path(folder)
    out = {"rounds": 0, "best_round": None, "active_seconds": 0.0, "critic_seconds": 0.0, "status": None,
           "builds": 0, "first_build": None, "last_build": None}
    st = _read((run_dir(folder) or folder) / "state.json")
    if st and st.get("format") == "construct-rounds":
        hist = st.get("history") if isinstance(st.get("history"), list) else []
        try:
            active, critic = float(st.get("active_seconds") or 0.0), float(st.get("critic_seconds") or 0.0)
        except (TypeError, ValueError):
            active, critic = 0.0, 0.0
        out.update(rounds=len(hist), best_round=st.get("best_round"), status=st.get("stop") or st.get("status"),
                   tier=st.get("tier"), active_seconds=round(active, 1), critic_seconds=round(critic, 1))
    builds = folder / "builds"
    names = sorted(p.name for p in builds.iterdir() if p.is_dir() and BUILD.match(p.name)) if builds.is_dir() else []
    if names:
        out.update(builds=len(names), first_build=_build_time(names[0]), last_build=_build_time(names[-1]))
    return out


def rounds_of(folder):
    """Each recorded round's minutes: the author's, the critic's, and whether it was kept."""
    st = _read((run_dir(folder) or Path(folder)) / "state.json") or {}
    out = []
    for h in st.get("history") or []:
        if isinstance(h, dict):
            out.append({"round": h.get("round"), "result": "baseline" if h.get("baseline") else "kept" if h.get("kept")
                        else "reverted", "minutes": h.get("active_minutes", h.get("minutes")),
                        "critic_minutes": h.get("critic_minutes"), "best": h.get("round") == st.get("best_round")})
    return out


def add_times(times):
    """A world's time with its constructs': seconds, rounds and builds added; first and last build kept."""
    out = {"rounds": 0, "active_seconds": 0.0, "critic_seconds": 0.0, "builds": 0, "first_build": None,
           "last_build": None}
    for t in times:
        for k in ("rounds", "builds"):
            out[k] += int(t.get(k) or 0)
        for k in ("active_seconds", "critic_seconds"):
            out[k] = round(out[k] + float(t.get(k) or 0.0), 1)
        if t.get("first_build") and (not out["first_build"] or t["first_build"] < out["first_build"]):
            out["first_build"] = t["first_build"]
        if t.get("last_build") and (not out["last_build"] or t["last_build"] > out["last_build"]):
            out["last_build"] = t["last_build"]
    return out


# ---------------------------------------------------------------------------- what the project records

def recorded(folder):
    """The sessions a project records ([{host, id, model?, role?}]) and its host-reported notes."""
    doc = _read(Path(folder) / METRICS) or {}
    sessions = [s for s in doc.get("sessions") or [] if isinstance(s, dict) and s.get("host") in HOSTS
                and isinstance(s.get("id"), str) and SESSION_ID.match(s["id"])]
    notes = [n for n in doc.get("host_reported") or [] if isinstance(n, dict) and isinstance(n.get("text"), str)]
    return sessions, notes


def parse_session(text):
    """"host:id" (as `construct metrics --session` and `rounds record --critic-session` take it)."""
    host, sid, _, _ = parse_session_spec(text)
    return host, sid


def parse_session_spec(text):
    """"host:id[=model[:role]]": a session with its model and role in one go (antigravity:<id>=gemini-4-hydrogen-high:critic),
    so a builder can record a dozen critics in one call. Returns (host, id, model or None, role or None)."""
    host, _, rest = str(text or "").strip().partition(":")
    sid, _, spec = rest.partition("=")
    host, sid = host.strip().lower(), sid.strip()
    if host not in HOSTS or not SESSION_ID.match(sid):
        raise ValueError("a session is host:id[=model[:role]], host one of %s (got %r)" % (", ".join(HOSTS), text))
    model, role = spec.strip() or None, None
    if model and model.rsplit(":", 1)[-1] in ROLES and ":" in model:
        model, role = model.rsplit(":", 1)
    elif model in ROLES:
        model, role = None, model
    return host, sid, model or None, role


def sessions_file(path):
    """A sessions file: one host:id[=model[:role]] a line; blank lines and # comments are skipped."""
    out = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            out.append(parse_session_spec(line))
        except ValueError as exc:
            raise ValueError("%s line %d: %s" % (path, n, exc))
    return out


def add_session(folder, host, sid, model=None, role=None):
    """Record a session the project ran elsewhere (once; a later call may add its model or role)."""
    if host not in HOSTS or not SESSION_ID.match(str(sid)):
        raise ValueError("unknown host or session id: %r %r" % (host, sid))
    if role is not None and role not in ROLES:
        raise ValueError("role is builder or critic")
    path = Path(folder) / METRICS
    doc = _read(path) or {"format": "construct-metrics", "version": 1}
    rows = [s for s in doc.get("sessions") or [] if isinstance(s, dict)]
    row = next((s for s in rows if s.get("host") == host and s.get("id") == sid), None)
    if row is None:
        row = {"host": host, "id": sid, "added": _iso(time.time())}
        rows.append(row)
    if model:
        row["model"] = str(model)[:120]
    if role:
        row["role"] = role
    doc["sessions"] = rows
    _write(path, doc)
    return row


def add_note(folder, text, host=None):
    """A figure the user or the run read on a host's own page ("Antigravity weekly Gemini quota: 6%")."""
    text = " ".join(str(text or "").split())[:200]
    if not text:
        raise ValueError("a host-reported note needs its text")
    path = Path(folder) / METRICS
    doc = _read(path) or {"format": "construct-metrics", "version": 1}
    notes = [n for n in doc.get("host_reported") or [] if isinstance(n, dict)]
    notes.append({"text": text, "host": host if host in HOSTS else None, "when": _iso(time.time())})
    doc["host_reported"] = notes[-20:]
    _write(path, doc)


def _write(path, doc):
    tmp = Path(str(path) + ".tmp-%d" % os.getpid())
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------- Hermes

def _calls(obj, out):
    """Construct calls anywhere in a message's tool calls: direct ones, and ones a model sent through a wrapper
    call (`tool_call` with `calls: [{name, arguments}]`, its arguments a JSON string)."""
    if isinstance(obj, dict):
        name = obj.get("name")
        if isinstance(name, str) and name.startswith("construct_"):
            args = obj.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            if isinstance(args, dict):
                target = args.get("world") if name == "construct_world" and args.get("world") else args.get("project")
                if isinstance(target, str) and SLUG.match(target):
                    out.append(target)
        for key, value in obj.items():
            if key == "arguments" and isinstance(value, str) and "construct_" in value:
                try:
                    _calls(json.loads(value), out)
                except ValueError:
                    pass
            elif isinstance(value, (dict, list)):
                _calls(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _calls(value, out)


def _hermes(db_path):
    """(sessions by id, Construct calls by session) from Hermes's state.db, opened read only. Its messages are read
    once for their tool calls (only the project a call names is kept), then only the ones added since."""
    db = sqlite3.connect("file:%s?mode=ro" % Path(db_path), uri=True, timeout=5)
    try:
        key = str(Path(db_path).resolve())
        with _lock:
            scan = _scans.setdefault(key, {"last": 0, "calls": {}, "tools": Counter(), "names": {}})
            have = {r[1] for r in db.execute("pragma table_info(messages)")}
            name = "tool_name" if "tool_name" in have else "null"   # which tool: only where Hermes records it
            if "role" in have:
                rows = db.execute(r"select id, session_id, role, tool_calls, %s from messages where id > ? and (role = 'tool' "
                                  r"or tool_calls like '%%construct\_%%' escape '\') order by id" % name,
                                  (scan["last"],)).fetchall()
            else:   # an older database: the Construct calls only
                rows = db.execute(r"select id, session_id, null, tool_calls, null from messages where id > ? and tool_calls "
                                  r"like '%construct\_%' escape '\' order by id", (scan["last"],)).fetchall()
            for mid, session, role, raw, tool in rows:
                scan["last"] = max(scan["last"], mid)
                if role == "tool":   # one tool result: one tool call
                    scan["tools"][session] += 1
                    if isinstance(tool, str) and TOOL_NAME.match(tool):
                        scan["names"].setdefault(session, Counter())[tool] += 1
                    continue
                try:
                    found = []
                    _calls(json.loads(raw), found)
                except (TypeError, ValueError):
                    continue
                if found:
                    scan["calls"].setdefault(session, Counter()).update(found)
            calls = {s: Counter(c) for s, c in scan["calls"].items()}
            tools = Counter(scan["tools"])
            names = {s: dict(c) for s, c in scan["names"].items()}
        db.row_factory = sqlite3.Row
        have = {r[1] for r in db.execute("pragma table_info(sessions)")}
        cols = ", ".join(c if c in have else "null as " + c for c in _SESSION_COLS)
        sessions = {r["id"]: dict(r) for r in db.execute("select %s from sessions" % cols)}
    finally:
        db.close()
    for sid, row in sessions.items():
        row["tool_calls"] = tools.get(sid, 0)
        row["tool_names"] = names.get(sid, {})
    return sessions, calls


def _hermes_record(row, share, role=None):
    calls = row.get("api_call_count")
    return {"host": "hermes", "id": row["id"], "model": row.get("model"), "role": role or "builder", "share": share,
            "tool_calls": row.get("tool_calls") or 0, "tools": dict(row.get("tool_names") or {}),
            "api_calls": int(calls) if isinstance(calls, (int, float)) and not isinstance(calls, bool) else None,
            "parent": row.get("parent_session_id"),
            "started": _iso(row["started_at"]) if isinstance(row.get("started_at"), (int, float)) and row["started_at"] else None,
            "last": _iso(row["last_activity_at"]) if isinstance(row.get("last_activity_at"), (int, float))
            and row["last_activity_at"] else None,
            "tokens": _tokens(new=row.get("input_tokens"), cached=row.get("cache_read_tokens"),
                              cache_write=row.get("cache_write_tokens"), output=row.get("output_tokens"),
                              reasoning=row.get("reasoning_tokens")),
            "cost_status": row.get("cost_status") if row.get("cost_status") in PAID + ("included", "unknown") else "unknown",
            "host_usd": row.get("actual_cost_usd") if row.get("cost_status") == "actual" and row.get("actual_cost_usd")
            is not None else row.get("estimated_cost_usd"),
            "billing_provider": row.get("billing_provider")}


def hermes_attribute(db_path):
    """{project slug: [(session row, share)]} by Construct calls (the Hermes dashboard's view of every project)."""
    if not db_path or not Path(db_path).is_file():
        return {}
    sessions, calls = _hermes(db_path)

    def shares(sid, seen=()):
        own = calls.get(sid)
        if own:
            total = sum(own.values())
            return {p: n / total for p, n in own.items()}
        parent = (sessions.get(sid) or {}).get("parent_session_id")
        if parent and parent not in seen and len(seen) < 32:   # a subagent with no Construct call: its parent's
            return shares(parent, seen + (sid,))
        return {}

    out = {}
    for sid, row in sessions.items():
        for project, share in shares(sid).items():
            out.setdefault(project, []).append((row, share))
    return out


def hermes_sessions(db_path, folder=None, slug=None, ids=(), roles=None, attributed=None):
    """A project's Hermes sessions: by its Construct calls (slug), by working folder, or by recorded id."""
    if not db_path or not Path(db_path).is_file():
        return []
    roles = roles or {}
    by_calls = (attributed if attributed is not None else hermes_attribute(db_path)).get(slug, []) if slug else []
    out, seen = [], set()
    for row, share in by_calls:
        out.append(_hermes_record(row, share, roles.get(row["id"])))
        seen.add(row["id"])
    if folder or ids:
        sessions, _ = _hermes(db_path)
        for sid, row in sessions.items():
            if sid in seen:
                continue
            if sid in ids or (folder and _inside(row.get("cwd"), folder)):
                out.append(_hermes_record(row, 1.0, roles.get(sid)))
                seen.add(sid)
    return out


# ---------------------------------------------------------------------------- Claude Code

def claude_slug(path):
    """The folder name Claude Code keeps a working folder's sessions under (every other character a dash)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def claude_code_sessions(folder=None, ids=(), roles=None, root=None):
    """Claude Code sessions (~/.claude/projects/<folder>/<session>.jsonl, and their subagents'): each assistant
    message's `usage` and model, counted once per message id; a session counts where its working folder is the
    project's, or wholly when its id is recorded."""
    root = Path(root) if root else _home(".claude", "projects")
    if not root.is_dir():
        return []
    roles, ids = roles or {}, set(ids)
    files = set()
    if folder:
        slugs = {claude_slug(Path(folder).expanduser()), claude_slug(Path(folder).expanduser().resolve())}
        for d in root.iterdir():
            if d.is_dir() and any(d.name == s or d.name.startswith(s + "-") for s in slugs):
                files |= set(d.rglob("*.jsonl"))
    for sid in ids:
        files |= set(root.glob("*/%s.jsonl" % sid)) | set(root.glob("*/%s/subagents/*.jsonl" % sid))
    agg, seen, tools = {}, set(), set()
    for f in sorted(files):
        owner = f.parent.parent.name if f.parent.name == "subagents" else f.stem   # a subagent counts with its session
        whole = owner in ids
        for d in _lines(f, '"usage"'):
            if d.get("type") != "assistant" or not isinstance(d.get("message"), dict):
                continue
            m = d["message"]
            u = m.get("usage")
            if not isinstance(u, dict) or m.get("model") in (None, "<synthetic>"):
                continue
            if not whole and not _inside(d.get("cwd"), folder):
                continue
            sid = d.get("sessionId") or owner
            sid = owner if f.parent.name == "subagents" else sid
            key = (sid, m["model"])
            calls = [b for b in m.get("content") or [] if isinstance(b, dict) and b.get("type") == "tool_use"]
            fresh = [c for c in calls if c.get("id") not in tools]
            tools.update(c.get("id") for c in fresh)
            if fresh and key in agg:
                agg[key]["tool_calls"] += len(fresh)
                _named(agg[key]["tools"], (c.get("name") for c in fresh))
            mid = m.get("id") or d.get("requestId") or d.get("uuid")
            if mid in seen:   # one message is written once per content block, with the same usage
                continue
            seen.add(mid)
            split = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else None
            w1h = _num((split or {}).get("ephemeral_1h_input_tokens"))
            w5m = _num((split or {}).get("ephemeral_5m_input_tokens")) if split else _num(u.get("cache_creation_input_tokens"))
            t = _tokens(new=u.get("input_tokens"), cached=u.get("cache_read_input_tokens"), cache_write=w5m,
                        cache_write_1h=w1h, output=u.get("output_tokens"))
            rec = agg.get(key)
            if rec is None:
                rec = agg[key] = {"host": "claude-code", "id": sid, "model": m["model"], "role": roles.get(sid, "builder"),
                                  "share": 1.0, "tokens": _tokens(), "cost_status": None, "tool_calls": len(fresh),
                                  "tools": _named({}, (c.get("name") for c in fresh)), "api_calls": 0}
            rec["api_calls"] += 1   # one model response, one call (its blocks are written as several lines)
            for k in TOKENS:
                rec["tokens"][k] += t[k]
    return list(agg.values())


# ---------------------------------------------------------------------------- Codex

def codex_sessions(folder=None, ids=(), roles=None, root=None):
    """Codex sessions (~/.codex/sessions/**/*.jsonl): the session's id and working folder from its first lines, its
    model from turn_context, and the last cumulative token_count; matched by folder or recorded id."""
    root = Path(root) if root else _home(".codex", "sessions")
    if not root.is_dir():
        return []
    roles, ids, out = roles or {}, set(ids), []
    for f in sorted(root.rglob("*.jsonl")):
        meta = None
        for d in _lines(f, '"session_meta"'):
            if d.get("type") == "session_meta":
                meta = d.get("payload") if isinstance(d.get("payload"), dict) else None
                break
        if not meta:
            continue
        sid = str(meta.get("id") or meta.get("session_id") or f.stem)
        if sid not in ids and not (folder and _inside(meta.get("cwd"), folder)):
            continue
        models, last, calls, named = Counter(), None, 0, {}
        for d in _lines(f):
            p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
            if d.get("type") == "turn_context" and p.get("model"):
                models[p["model"]] += 1
            elif d.get("type") == "response_item" and p.get("type") in ("function_call", "custom_tool_call", "local_shell_call"):
                calls += 1
                _named(named, [p.get("name") or ("shell" if p.get("type") == "local_shell_call" else None)])
            elif p.get("type") == "token_count" and isinstance(p.get("info"), dict):
                total = p["info"].get("total_token_usage")
                if isinstance(total, dict):
                    last = total
        if not last:
            continue
        inp, cached, write = _num(last.get("input_tokens")), _num(last.get("cached_input_tokens")), \
            _num(last.get("cache_write_input_tokens"))
        out.append({"host": "codex", "id": sid, "model": models.most_common(1)[0][0] if models else None,
                    "role": roles.get(sid, "builder"), "share": 1.0, "cost_status": None, "tool_calls": calls,
                    "tools": named, "api_calls": None,
                    "tokens": _tokens(new=max(0, inp - cached - write), cached=cached, cache_write=write,
                                      output=last.get("output_tokens"), reasoning=last.get("reasoning_output_tokens"))})
    return out


# ---------------------------------------------------------------------------- Antigravity

def antigravity_sessions(ids=(), models=None, roles=None, root=None):
    """Antigravity conversations (~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript_full.jsonl):
    each step's input, cache-read and output tokens. They name no working folder and no model, so only recorded
    conversations count, with the model the run recorded."""
    root = Path(root) if root else _home(".gemini", "antigravity", "brain")
    models, roles, out = models or {}, roles or {}, []
    for sid in ids:
        f = root / sid / ".system_generated" / "logs" / "transcript_full.jsonl"
        if not f.is_file():
            continue
        t, calls, named = _tokens(), 0, {}
        for d in _lines(f, "_tokens"):
            for k, src in (("new", "input_tokens"), ("cached", "cache_read_tokens"), ("output", "output_tokens")):
                t[k] += _num(d.get(src))
            if isinstance(d.get("tool_calls"), list):
                calls += len(d["tool_calls"])
                _named(named, (c.get("name") for c in d["tool_calls"] if isinstance(c, dict)))
        out.append({"host": "antigravity", "id": sid, "model": models.get(sid), "role": roles.get(sid, "builder"),
                    "share": 1.0, "cost_status": None, "tokens": t, "tool_calls": calls, "tools": named, "api_calls": None})
    return out


# ---------------------------------------------------------------------------- one project, every host

def hermes_db(folder=None):
    """Hermes's state.db: $HERMES_HOME's, the one a Hermes project folder sits under, or ~/.hermes's."""
    home = os.environ.get("HERMES_HOME")
    if home:
        return Path(home).expanduser() / "state.db"
    if folder:
        f = Path(folder).resolve()
        for parent in f.parents:
            if parent.name == "plugin-data" and (parent.parent / "state.db").is_file():
                return parent.parent / "state.db"
    return _home(".hermes", "state.db")


def state_db(data_dir):
    """Hermes's session records for the profile whose plugin data this is (<home>/plugin-data/construct)."""
    return Path(data_dir).resolve().parent.parent / "state.db"


def project_sessions(folder, slug=None, db_path=None, roots=None, attributed=None, allowed=None):
    """Every session that counts toward the project, from every host's records (nothing when usage reading is
    off). `roots` overrides where each host keeps them (tests). `allowed`: the consent already resolved by the
    caller (the Hermes plugin resolves it for the active profile); Hermes's records are read only from a database
    the user said yes for."""
    roots = roots or {}
    folder = Path(folder)
    hermes_path = roots.get("hermes") or db_path or hermes_db(folder)
    allowed = dict(allowed if allowed is not None else consent(hermes_path))
    allowed["hermes"] = bool(allowed.get("hermes")) and hermes_allowed(hermes_path)
    if not any(allowed.values()):
        return []
    rec, _ = recorded(folder)
    by = {h: {s["id"]: s for s in rec if s["host"] == h} for h in HOSTS}
    roles = {h: {i: s["role"] for i, s in by[h].items() if s.get("role")} for h in HOSTS}
    slug = slug if slug is not None else (folder.name if SLUG.match(folder.name) else None)
    out = []
    readers = (
        ("hermes", lambda: hermes_sessions(hermes_path, folder, slug,
                                           set(by["hermes"]), roles["hermes"], attributed)),
        ("claude-code", lambda: claude_code_sessions(folder, set(by["claude-code"]), roles["claude-code"],
                                                     roots.get("claude-code"))),
        ("codex", lambda: codex_sessions(folder, set(by["codex"]), roles["codex"], roots.get("codex"))),
        ("antigravity", lambda: antigravity_sessions(list(by["antigravity"]), {i: s.get("model") for i, s in
                                                                               by["antigravity"].items()},
                                                     roles["antigravity"], roots.get("antigravity"))))
    for host, read in readers:
        if not allowed[host]:   # no yes from the user for this host: its records are never opened
            continue
        try:
            got = read()
        except (OSError, sqlite3.Error, ValueError):
            got = []
        for r in got:   # a model the run recorded wins over none
            if not r.get("model") and by[host].get(r["id"], {}).get("model"):
                r["model"] = by[host][r["id"]]["model"]
        out += got
    return out


# ---------------------------------------------------------------------------- prices and the sums

def price_list(path=PRICES):
    doc = _read(path) or {}
    return doc if isinstance(doc.get("models"), dict) else {"models": {}}


def price(model, path=PRICES):
    """What a million tokens of this model cost at the API's list prices, with the date of those prices; None when
    the list has no price for it."""
    if not model:
        return None
    models = price_list(path)["models"]
    base = model
    if base not in models:   # a host's id with an effort suffix (Antigravity: claude-opus-5-5-high) is the base model's
        base = EFFORT_SUFFIX.sub("", model)
    row = models.get(base)
    if not isinstance(row, dict) or not isinstance(row.get("input"), (int, float)) or not isinstance(row.get("output"), (int, float)):
        return None
    inp = float(row["input"])
    write = float(row.get("cache_write", inp))
    return {"input": inp, "cached_input": float(row.get("cached_input", inp)), "cache_write": write,
            "cache_write_1h": float(row.get("cache_write_1h", write)), "output": float(row["output"]),
            "date": str(row.get("date") or "undated"), "priced_as": base}


def estimate(tokens, p):
    return (tokens["new"] * p["input"] + tokens["cached"] * p["cached_input"] + tokens["cache_write"] * p["cache_write"]
            + tokens.get("cache_write_1h", 0) * p["cache_write_1h"] + tokens["output"] * p["output"]) / 1e6


def summarise(records, prices=PRICES):
    """The sums of session records: tokens, and money by kind: Hermes's own figures (paid), estimates at list
    prices (for a subscription's use and for hosts that report no money), tokens only (no price, or unknown)."""
    tok = {k: 0.0 for k in TOKENS}
    tool_calls = 0.0
    cost = {"paid_usd": None, "paid_status": [], "included_sessions": 0, "api_equivalent_usd": None,
            "unpriced_sessions": 0, "unpriced_models": [], "price_dates": [], "unknown_sessions": 0,
            "unknown_models": [], "estimate_sessions": 0}
    groups, models, seen, shared = {}, set(), set(), set()
    for r in records:
        share = r.get("share", 1.0)
        if share <= 0:
            continue
        key = (r["host"], r["id"])
        first = key not in seen
        seen.add(key)
        if share < 0.999:
            shared.add(key)
        if r.get("model"):
            models.add(r["model"])
        g = groups.setdefault((r["host"], r.get("model") or "", r.get("role") or "builder"),
                              {"host": r["host"], "model": r.get("model"), "role": r.get("role") or "builder",
                               "sessions": 0, "tokens": {k: 0.0 for k in TOKENS}, "tool_calls": 0.0,
                               "estimate_usd": None, "note": None, "api_calls": None, "api_calls_missing": 0,
                               "tools": {}, "subagents": 0, "host_usd": None, "cost_status": {}})
        g["sessions"] += first
        g["tool_calls"] += (r.get("tool_calls") or 0) * share
        # the detail "how it was made" shows: model calls where the host counts them, tools by name, subagents
        if isinstance(r.get("api_calls"), (int, float)):
            g["api_calls"] = (g["api_calls"] or 0.0) + r["api_calls"] * share
        elif first:
            g["api_calls_missing"] += 1
        for name, n in (r.get("tools") or {}).items():
            g["tools"][name] = g["tools"].get(name, 0.0) + n * share
        g["subagents"] += bool(first and r.get("parent"))
        if first and r.get("cost_status"):
            g["cost_status"][r["cost_status"]] = g["cost_status"].get(r["cost_status"], 0) + 1
        tool_calls += (r.get("tool_calls") or 0) * share
        for k in TOKENS:
            tok[k] += r["tokens"].get(k, 0) * share
            g["tokens"][k] += r["tokens"].get(k, 0) * share
        status = r.get("cost_status")
        if status in PAID:
            cost["paid_usd"] = (cost["paid_usd"] or 0.0) + float(r.get("host_usd") or 0.0) * share
            if status not in cost["paid_status"]:
                cost["paid_status"].append(status)
            g["note"] = "Hermes's own %s figure" % status
            g["host_usd"] = (g["host_usd"] or 0.0) + float(r.get("host_usd") or 0.0) * share
            continue
        if status == "unknown":
            cost["unknown_sessions"] += first
            if r.get("model") and r["model"] not in cost["unknown_models"]:
                cost["unknown_models"].append(r["model"])
            g["note"] = "unknown (Hermes recorded no cost)"
            continue
        if status == "included":
            cost["included_sessions"] += first
        p = price(r.get("model"), prices)
        if p is None:
            cost["unpriced_sessions"] += first
            why = "%s: no public list price" % r["model"] if r.get("model") else "model not recorded"
            if why not in cost["unpriced_models"]:
                cost["unpriced_models"].append(why)
            g["note"] = "tokens only (%s)" % why
            continue
        usd = estimate(r["tokens"], p) * share
        cost["api_equivalent_usd"] = (cost["api_equivalent_usd"] or 0.0) + usd
        cost["estimate_sessions"] += first and status != "included"
        g["estimate_usd"] = (g["estimate_usd"] or 0.0) + usd
        if p["date"] not in cost["price_dates"]:
            cost["price_dates"].append(p["date"])
        if p["priced_as"] != r.get("model"):
            cost.setdefault("priced_as", {})[r["model"]] = p["priced_as"]
    cost["price_dates"].sort()
    for k in ("paid_usd", "api_equivalent_usd"):
        if cost[k] is not None:
            cost[k] = round(cost[k], 4)
    tokens = {k: int(round(v)) for k, v in tok.items()}
    tokens.update(sessions=len(seen), shared_sessions=len(shared), models=sorted(models), tool_calls=int(round(tool_calls)))
    by = []
    for g in groups.values():
        g["tokens"] = {k: int(round(v)) for k, v in g["tokens"].items()}
        g["tool_calls"] = int(round(g["tool_calls"]))
        g["estimate_usd"] = round(g["estimate_usd"], 4) if g["estimate_usd"] is not None else None
        g["host_usd"] = round(g["host_usd"], 4) if g["host_usd"] is not None else None
        g["api_calls"] = int(round(g["api_calls"])) if g["api_calls"] is not None else None
        g["tools"] = dict(sorted(((k, int(round(v))) for k, v in g["tools"].items() if round(v)),
                                 key=lambda kv: (-kv[1], kv[0])))
        by.append(g)
    by.sort(key=lambda g: (g["host"], g["role"], g["model"] or ""))
    return {"tokens": tokens, "cost": cost, "by": by}


# ---------------------------------------------------------------------------- words

def count(n):
    n = n or 0
    return "%.1fM" % (n / 1e6) if n >= 1e6 else "%dk" % round(n / 1e3) if n >= 1e3 else str(int(n))


def minutes(seconds):
    m = int((seconds or 0) / 60 + 0.5)
    return "%dh %02dm" % (m // 60, m % 60) if m >= 60 else "%d min" % m


def _s(n):
    return "" if n == 1 else "s"


def estimate_label(dates):
    return "estimate at API list prices (%s), not a bill" % ", ".join(dates or ["undated"])


def cost_lines(cost):
    """The money in words, each kind under its own label."""
    out = []
    if cost.get("paid_usd") is not None:
        out.append("Paid: $%.2f (Hermes's own %s figure)" % (cost["paid_usd"], " and ".join(cost.get("paid_status") or ["estimated"])))
    if cost.get("api_equivalent_usd") is not None:
        n_inc, n_est = cost.get("included_sessions", 0), cost.get("estimate_sessions", 0)
        bits = []
        if n_inc:
            bits.append("%d included in a subscription" % n_inc)
        if n_est:
            bits.append("%d with no figure from their host" % n_est)
        out.append("Cost: $%.2f, %s%s" % (cost["api_equivalent_usd"], estimate_label(cost.get("price_dates")),
                                          " (%s)" % ", ".join(bits) if bits else ""))
        for host_id, base in sorted((cost.get("priced_as") or {}).items()):
            out.append("  %s priced as %s (its effort suffix dropped)" % (host_id, base))
    elif cost.get("included_sessions"):
        out.append("Included in your subscription (%d session%s); no list price known for an estimate"
                   % (cost["included_sessions"], _s(cost["included_sessions"])))
    if cost.get("unpriced_sessions"):
        out.append("Tokens only for %d session%s (%s)" % (cost["unpriced_sessions"], _s(cost["unpriced_sessions"]),
                                                          "; ".join(cost.get("unpriced_models") or [])))
    if cost.get("unknown_sessions"):
        n, models = cost["unknown_sessions"], ", ".join(cost.get("unknown_models") or [])
        out.append("Unknown for %d session%s%s (Hermes recorded no cost)" % (n, _s(n), ": " + models if models else ""))
    return out


def total(k):
    """Every token a session moved: new and cached input, cache writes, output."""
    return k["new"] + k["cached"] + k["cache_write"] + k.get("cache_write_1h", 0) + k["output"]


def judge(usage, rounds):
    """What helps a user judge the cost without dollars: tokens per round and per accepted round, the builder and
    critic split, the largest consumers."""
    if not usage or not usage["tokens"]["sessions"]:
        return {}
    every = total(usage["tokens"])
    n = len(rounds or [])
    accepted = sum(1 for r in rounds or [] if r.get("result") in ("baseline", "kept"))
    split = {}
    for g in usage["by"]:
        split[g["role"]] = split.get(g["role"], 0) + total(g["tokens"])
    top = sorted(usage["by"], key=lambda g: -total(g["tokens"]))[:3]
    return {"per_round": every / n if n else None, "per_accepted_round": every / accepted if accepted else None,
            "rounds": n, "accepted": accepted, "split": split,
            "largest": [{"host": g["host"], "model": g["model"], "role": g["role"], "tokens": total(g["tokens"]),
                         "share": total(g["tokens"]) / every if every else 0} for g in top]}


def lines(time_, usage, notes=(), rounds=(), estimate=False, off=None):
    """The panel's lines: rounds and time for every host, then tokens and tool calls from the host records, what
    helps judge the cost, and, only with `estimate`, money (Hermes's own figures and the list-price estimate)."""
    out = []
    t = time_ or {}
    if t.get("rounds"):
        out.append("Rounds: %d%s" % (t["rounds"], " (best: round %s)" % t["best_round"] if t.get("best_round") else ""))
    if t.get("active_seconds") or t.get("critic_seconds"):
        out.append("Time: %s active, %s critic" % (minutes(t.get("active_seconds")), minutes(t.get("critic_seconds"))))
    if t.get("builds"):
        out.append("Builds: %d" % t["builds"])
    if usage is None:
        out.append("Tokens: not read (no host's records may be read yet: `construct metrics --usage on --host <host>` "
                   "after the user agrees; in Hermes the user types `/construct usage on <host>`)" if off is None
                   else "Tokens: not read (%s)" % off)
    elif not usage["tokens"]["sessions"]:
        out.append("Tokens: none found (no host session is recorded for this project)")
    else:
        k = usage["tokens"]
        out.append("Tokens: %s in (%s new, %s cached), %s out, %d tool calls (%d session%s: %s)" % (
            count(k["new"] + k["cached"] + k["cache_write"] + k["cache_write_1h"]), count(k["new"]), count(k["cached"]),
            count(k["output"]), k.get("tool_calls", 0), k["sessions"], _s(k["sessions"]),
            ", ".join(k["models"]) or "model not recorded"))
        hosts = sorted({g["host"] for g in usage.get("by", [])})
        if hosts:
            out.append("Hosts: " + ", ".join(hosts))
        j = judge(usage, rounds)
        if j.get("per_round"):
            out.append("Per round: %s tokens; per accepted round: %s (%d of %d accepted)" % (
                count(j["per_round"]), count(j["per_accepted_round"]) if j.get("per_accepted_round") else "none",
                j["accepted"], j["rounds"]))
        if len(j.get("split") or {}) > 1:
            out.append("Builder / critic: %s" % " / ".join("%s %s" % (r, count(j["split"].get(r, 0))) for r in ROLES))
        if j.get("largest"):
            out.append("Largest: " + "; ".join("%s %s (%s) %d%%" % (x["host"], x["model"] or "model not recorded",
                                                                   x["role"], round(x["share"] * 100))
                                               for x in j["largest"]))
        if k.get("shared_sessions"):
            out.append("%d session%s also worked on other projects: split by their Construct calls"
                       % (k["shared_sessions"], _s(k["shared_sessions"])))
        if estimate:
            out += cost_lines(usage["cost"])
    for n in notes or ():
        out.append("Host-reported: %s (%s)" % (n["text"], (n.get("when") or "")[:10]))
    return out


def one_line(usage, page=None, estimate=False, off=None):
    """A run's usage in one line (tokens and tool calls; money only with `estimate`), with the page that shows it."""
    if usage is None:
        head = "Usage: not read (%s)" % (off or "no host's records may be read yet; ask the user first")
    elif not usage["tokens"]["sessions"]:
        head = "Usage: no host session found for this project"
    else:
        k, c = usage["tokens"], usage["cost"]
        head = "Usage: %d session%s, %s tokens in (%s cached), %s out, %d tool calls" % (
            k["sessions"], _s(k["sessions"]), count(k["new"] + k["cached"] + k["cache_write"] + k["cache_write_1h"]),
            count(k["cached"]), count(k["output"]), k.get("tool_calls", 0))
        if estimate and c.get("api_equivalent_usd") is not None:
            head += "; about $%.2f, %s" % (c["api_equivalent_usd"], estimate_label(c.get("price_dates")))
        if estimate and c.get("paid_usd") is not None:
            head += "; Hermes's own figure $%.2f" % c["paid_usd"]
    return head + ("; details: %s" % page if page else "")


# ---------------------------------------------------------------------------- the record and the page

def measure(folder, slug=None, db_path=None, roots=None, attributed=None, estimate=False):
    """{time, rounds, usage (None when no host may be read), notes, lines, consent} for a project folder."""
    folder = Path(folder)
    t, rs = time_of(folder), rounds_of(folder)
    _, notes = recorded(folder)
    allowed = consent((roots or {}).get("hermes") or db_path or hermes_db(folder))
    usage = summarise(project_sessions(folder, slug, db_path, roots, attributed, allowed)) if any(allowed.values()) else None
    off = "CONSTRUCT_USAGE=off" if str(os.environ.get("CONSTRUCT_USAGE", "")).strip().lower() in OFF else None
    return {"time": t, "rounds": rs, "usage": usage, "notes": notes, "consent": allowed, "estimate": estimate,
            "lines": lines(t, usage, notes, rs, estimate, off), "off": off}


def write(folder, html=True, slug=None, db_path=None, roots=None, estimate=False):
    """Write the usage section into metrics.json (keeping every other key) and, with `html`, metrics.html beside it.
    Returns (measure, the page's path or None)."""
    folder = Path(folder)
    m = measure(folder, slug, db_path, roots, estimate=estimate)
    path = folder / METRICS
    doc = _read(path) or {"format": "construct-metrics", "version": 1}
    doc.update(format="construct-metrics", version=doc.get("version", 1), updated=_iso(time.time()), time=m["time"])
    u = m["usage"] or {}
    doc["usage"] = {"read_at": _iso(time.time()), "off": m["usage"] is None,
                    "read_hosts": sorted(h for h, ok in m["consent"].items() if ok),
                    "sessions": u.get("tokens", {}).get("sessions", 0), "tokens": u.get("tokens"), "by": u.get("by"),
                    "judge": judge(m["usage"], m["rounds"]) or None, "lines": m["lines"]}
    if estimate:
        doc["usage"]["estimate"] = u.get("cost")
    for old in ("tokens", "cost"):   # the 1.4 drafts kept Hermes's numbers at the top: now under usage
        doc.pop(old, None)
    _write(path, doc)
    page = None
    if html:
        page = folder / PAGE
        page.write_text(render_html(folder.name, m), encoding="utf-8")
    return m, page


def _esc(v):
    return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render_html(title, m):
    """A small self-contained page: tokens and tool calls by host, model and role, time per round, what helps judge
    the cost, and the list-price estimate only when asked for."""
    u, est = m["usage"], m.get("estimate")
    rows = []
    for g in (u or {}).get("by") or []:
        k = g["tokens"]
        money = ("<td class=n>%s</td>" % ("$%.2f" % g["estimate_usd"] if g.get("estimate_usd") is not None else
                                         _esc(g.get("note") or ""))) if est else ""
        rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td class=n>%d</td><td class=n>%s</td><td class=n>%s</td>"
                    "<td class=n>%s</td><td class=n>%s</td><td class=n>%d</td>%s</tr>" % (
                        _esc(g["host"]), _esc(g["model"] or "not recorded"), _esc(g["role"]), g["sessions"],
                        count(k["new"]), count(k["cached"]), count(k["cache_write"] + k.get("cache_write_1h", 0)),
                        count(k["output"]), g.get("tool_calls", 0), money))
    rounds = "".join("<tr><td class=n>%s</td><td>%s%s</td><td class=n>%s</td><td class=n>%s</td></tr>" % (
        r["round"], _esc(r["result"]), " (best)" if r.get("best") else "",
        "%.1f" % r["minutes"] if isinstance(r.get("minutes"), (int, float)) else "",
        "%.1f" % r["critic_minutes"] if isinstance(r.get("critic_minutes"), (int, float)) else "")
        for r in m.get("rounds") or [])
    head = "<th>Host</th><th>Model</th><th>Role</th><th>Sessions</th><th>New in</th><th>Cached</th><th>Cache write</th>" \
           "<th>Out</th><th>Tool calls</th>" + ("<th>Estimate</th>" if est else "")
    foot = ("Money figures are estimates at API list prices, never a bill: a subscription or a host's own plan may cost "
            "nothing per token, or something else. " if est else "") + \
        "Only usage numbers are read, from hosts the user agreed to; `construct metrics --usage off` takes it back."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s: usage</title><style>
:root{color-scheme:light dark;--ink:#1d1d1f;--dim:#6e6e73;--rule:#d2d2d7;--bg:#fff}
@media (prefers-color-scheme:dark){:root{--ink:#f1e9f7;--dim:#a597b3;--rule:#2a1d30;--bg:#0b0710}}
body{margin:0;padding:20px 16px;background:var(--bg);color:var(--ink);font:14px/1.45 -apple-system,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:920px;margin:0 auto}h1{font-size:18px;margin:0 0 4px}h2{font-size:13px;color:var(--dim);margin:22px 0 6px;font-weight:600}
p{margin:4px 0}.dim{color:var(--dim);font-size:12px}table{border-collapse:collapse;width:100%%;font-size:13px}
th{text-align:left;color:var(--dim);font-weight:600;font-size:12px;padding:4px 10px 4px 0}
td{border-top:1px solid var(--rule);padding:5px 10px 5px 0;vertical-align:top}td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.wrap{overflow-x:auto}</style></head><body><main>
<h1>%s</h1><p class=dim>Read %s from this machine's own host records.</p>
<h2>Summary</h2>%s
<h2>By host, model and role</h2><div class=wrap><table><tr>%s</tr>%s</table></div>
<h2>Rounds</h2><div class=wrap><table><tr><th>Round</th><th>Result</th><th>Author min</th><th>Critic min</th></tr>%s</table></div>
<p class=dim>%s</p>
</main></body></html>
""" % (_esc(title), _esc(title), _esc(_iso(time.time())), "".join("<p>%s</p>" % _esc(x) for x in m["lines"]),
       head, "".join(rows) or "<tr><td colspan=10>none</td></tr>", rounds or "<tr><td colspan=4>no rounds recorded</td></tr>",
       _esc(foot))


# ---------------------------------------------------------------------------- the Hermes plugin's record

def record(folder, project, db_path):
    """The Hermes plugin's record after a build or a rounds command: metrics.json's usage section (no page)."""
    return write(folder, html=False, slug=project, db_path=db_path)[0]


def record_later(folder, project, db_path):
    """record() in the background: the first read of a large state.db takes a few seconds, never the tool's."""
    def run():
        try:
            record(folder, project, db_path)
        except Exception:
            pass
    threading.Thread(target=run, name="construct-metrics", daemon=True).start()
