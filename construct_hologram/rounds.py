"""The improvement rounds of a Masterpiece (or Showcase) run: a defect ledger, a pairwise gate,
small batches, stop rules and a log a person can read, steer and resume.

One round:

1. Work on at most MAX_ITEMS ledger items, most severe first (regressions first), and tag every
   edit: `construct rounds change D3 "lowered the bonnet 40 mm"`.
2. `construct rounds packet scene.json --reference side=photo.jpg ...` checks the scene in to
   `checkpoints/round-NN/` and writes ONE packet for ONE fresh critic: part 1 judges this version
   alone (it never sees the history before it has written that judgement), part 2 sets it beside
   the best version so far from the same views, unlabelled and in a random A/B order, part 3
   reconciles the ledger.
3. `construct rounds record answer.json` un-blinds the pair and decides: the new version is kept
   when it wins overall (its regressions go to the top of the ledger: repair, don't revert), and
   only a version that loses overall is reverted. It updates the ledger, the state and
   `rounds.md`, prints the round's short report and says whether a stop rule fired.

Absolute scores are recorded but decide nothing: every score below 3 must cite a defect of its
criterion, and a score that moves with no defect added or fixed counts as no change. What the
renderer cannot do (the medium) is seeded as known limits; an ask the critic itself files under
one of them never enters the ledger. Each round's log also says whether a 4-round finish cap
would stop there (log only: it stops nothing).

The critic is kept apart from the author: a packet holds only the scene's renders, the reference pictures and the
user's request (never the author's notes or rationale); once written it is sealed (read-only, and its hash in the
state), `record` refuses an answer when the packet changed, and a packet is answered once: its blind verdict cannot
be rewritten (a new answer needs a new packet).

Files (the run's memory; every command saves them, so a usage limit loses at most one step):
`state.json`, `ledger.json`, `rounds.md`, `metrics.json` (the run's time and rounds, for the project), `checkpoints/round-NN/` (the scene, its artwork, its renders, the
critic's answer and the A/B key, which the critic never sees), `checkpoints/references/` (the reference pictures,
kept for every later packet) and `packets/round-NN/` (each round's packet, kept). Renders stay for at most three
rounds (compact.py): the best whole, the newest recorded as previews, one not yet recorded untouched; every other
round's images go, and its kept scene draws them again with `construct review`.
"""

import hashlib
import json
import os
import random
import re
import shutil
import stat
import sys
import tempfile
import time
import zlib
from pathlib import Path

from . import metrics, tiers

STATE = "state.json"
LEDGER = "ledger.json"
RESUMED = "resumed.json"   # beside the state of a run restored from a pack (portable.py): it resumes paused
LOG = "rounds.md"
ANSWER = "construct-round"
MAX_ITEMS = 4  # ledger items worked on in one round: small batches say which edit did what
NO_GAIN = 2  # rounds in a row that do not beat the best end the run
# the stuck rule (owner, 2026-12-16, after Sedlec Ossuary's pillar kept round 3 as its best through round 12): below
# the masterpiece floor, this many rounds in a row without a win end the run as stuck, never as a finished masterpiece
STUCK = 5
STUCK_STOP = "stuck: %d rounds in a row did not beat round %d"
KNOWN_LIMIT = 3  # kept rounds that attempted a fix without progress make a known limit
IDLE = 10 * 60  # nothing written for longer than this before a command: the run was left alone
LONG = 45 * 60  # a silence between two writes longer than this is an interruption (a usage limit)
SEVERITY = {"critical": 0, "major": 1, "minor": 2}
STATUSES = ("open", "fixed", "regressed", "known-limit")
# what the renderer cannot do: seeded as known limits; an ask the critic files under one never enters the ledger
MEDIUM = [
    {"id": "L1", "criterion": "depth", "title": "hidden lines show faintly through solid parts (the x-ray style)"},
    {"id": "L2", "criterion": "identity", "title": "glass cannot be tinted or coloured (the house palette)"},
    {"id": "L3", "criterion": "motion", "title": "stills show the still pose: when it is closed, an opening shows only in "
                                                 "the scene's \"open\" view, if it has one"},
]
FINISH_CAP = 4  # logged only: would a cap of this many finish rounds stop the run here?
RELEASED = ("A wait for a critic of another model family, saved by an earlier 1.4 build, was released: this run "
            "did not ask for it (`rounds start --confirm-family`).")
LIKENESS = ("silhouette", "proportions", "identity")  # finish starts once none has a critical or major item open
# the masterpiece floor (owner, 2026-11-14, after a Sol run stopped at round 4 of 12 with 29 active minutes): two
# rounds without a win do not end a masterpiece run while the best round is below 3 on one of these, or a critical
# or major defect is open, as long as rounds and time remain in its budget (the cap and the ceilings still stop it)
FLOOR_AXES = ("silhouette", "proportions", "identity", "depth", "density", "assembly", "honesty")
FLOOR_TIERS = ("masterpiece", "timeboxed")   # unbounded has no budget to run on: its stop rules stand


class RoundsError(ValueError):
    pass


# ---------------------------------------------------------------------------- the files

def _load(folder, name, default):
    p = Path(folder, name)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _save(folder, name, doc):
    if name == STATE and isinstance(doc, dict) and "resumed" in doc:
        doc = {k: v for k, v in doc.items() if k != "resumed"}
    p = Path(folder, name)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)  # never half a file: a usage limit can stop any step
    if name == STATE:   # the run's time and rounds, kept beside it so they travel with the construct
        Path(folder, RESUMED).unlink(missing_ok=True)   # a resumed run is taken up by its first saved step
        try:
            metrics.record(folder)
        except (OSError, ValueError, TypeError):
            pass


def state(folder):
    st = _load(folder, STATE, None)
    if st is None:
        raise RoundsError("no rounds here: start with `construct rounds start scene.json`")
    r = _load(folder, RESUMED, None)
    if isinstance(r, dict) and r.get("format") == "construct-resumed" and st.get("status") == "running":
        st["paused"] = True   # restored from a pack: the time since it was packed is not the author's
        st["resumed"] = {k: r.get(k) for k in ("pack", "packed", "at")}
        st["resumed"]["engine"] = (r.get("engine") or {}).get("version")
    return st


def ledger(folder):
    return _load(folder, LEDGER, {"format": "construct-ledger", "version": 1, "items": []})


def _activity(paths, since, now):
    """When anything under these folders (or these files) was last written, between since and now."""
    out = []
    for p in paths:
        p = Path(p)
        files = [p] if p.is_file() else (p.rglob("*") if p.is_dir() else [])
        for f in files:
            try:
                t = f.stat().st_mtime
            except OSError:
                continue
            if since < t <= now:
                out.append(t)
    return sorted(out)


def _worked(since, now, moments):
    """Seconds of work between since and now, from the moments the run's files were written. A
    file shows only its last write (a generator rewrites the scene every few minutes), so a quiet
    stretch BETWEEN writes counts unless it is longer than LONG (a usage limit lasts hours); the
    stretch after the last write counts only up to IDLE: a run left alone (a pause, a stall, an
    unattended wait) stops counting there."""
    points = [since] + [t for t in moments if since < t < now]
    inner = sum(b - a for a, b in zip(points, points[1:]) if 0 <= b - a <= LONG)
    tail = now - points[-1]
    return inner + (tail if 0 <= tail <= IDLE else 0.0)


def tick(st, now=None, folder=None, extra=()):
    """Add the author's time since the last step. With the run's folder, the time between steps
    is measured from the folder's own activity (edits, a generator writing the scene, builds), so
    authoring done between `rounds` commands counts and an interruption does not; without it,
    only a gap of at most IDLE counts. The critic's turn (packet to record) is not the author's."""
    now = time.time() if now is None else now
    last = st.get("last_step_at", now)
    if st.get("step") == "packet" and folder is not None:
        return st  # the critic's turn: `record` measures it, from the packet on
    if st.pop("paused", False):  # `rounds pause`: the time since is an interruption
        st["last_step_at"] = now
        return st
    if folder is not None:
        paths = [folder] + [Path(folder, st["scene"])] + list(extra)
        add = _worked(last, now, _activity(paths, last, now))
    else:
        add = now - last if 0 <= now - last <= IDLE else 0.0
    st["active_seconds"] = round(st.get("active_seconds", 0.0) + max(0.0, add), 1)
    st["last_step_at"] = now
    return st


def step(folder, st, name, now=None):
    tick(st, now, folder)
    st["step"] = name
    _save(folder, STATE, st)


def pause(folder, now=None):
    """Mark an interruption: the time until the next command is not counted."""
    st = state(folder)
    tick(st, now, folder)
    st["paused"] = True
    _save(folder, STATE, st)
    return st


def _budget_pause(folder, st, now=None, pause=True):
    """Pause the run at its budget (budget.py), its resume point recorded; returns why, or None. A run paused at its
    budget resumes by itself once the budget allows another round (the person raised it). With pause False (`rounds
    status`, a read) a running run is never paused: the reason is only returned."""
    from . import budget
    why = budget.check(folder)
    if why is None:
        if st.get("status") == "paused" and (st.get("pause") or {}).get("kind") == "budget":
            st["status"] = "running"
            st["resumed_from_budget"] = st.pop("pause")
            _save(folder, STATE, st)
            with open(Path(folder, LOG), "a", encoding="utf-8") as f:
                f.write("\n**Resumed: the budget allows another round.**\n")
        return None
    if st.get("status") == "running" and pause:
        tick(st, now, folder)
        st["paused"] = True   # the time until it is taken up again is not counted
        st["status"] = "paused"
        st["pause"] = {"kind": "budget", "why": why, "round": st["round"], "step": st.get("step"),
                       "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                       "resume": "the person raises the budget (`construct budget <folder> --rounds N`), then "
                                 "`construct rounds status` resumes round %d at step %s" % (st["round"], st.get("step"))}
        _save(folder, STATE, st)
        with open(Path(folder, LOG), "a", encoding="utf-8") as f:
            f.write("\n**Paused at round %d: %s.** Resume point: round %d, step %s.\n" % (
                st["round"], why, st["round"], st.get("step")))
    return why


def holdout_note(scene_path, folder=None):
    """For a then-and-now scene, a line when there is nothing to calibrate against (no held-out file beside it, or
    one with no checks), so the person hears it at the start of the rounds, not first at `calibrate`."""
    doc = _load(Path(scene_path).parent, Path(scene_path).name, None) if Path(scene_path).is_file() else None
    if not isinstance(doc, dict) or not (doc.get("history") or {}).get("periods"):
        return None
    places = [Path(scene_path).resolve().parent] + ([Path(folder).resolve()] if folder else [])
    places += [p.parent for p in places]
    found = next((p / "heldout" / "holdout.json" for p in places if (p / "heldout" / "holdout.json").is_file()), None)
    checks = None
    if found:
        try:
            got = json.loads(found.read_text(encoding="utf-8"))
            checks = got.get("checks") if isinstance(got, dict) else None
        except (OSError, ValueError):
            checks = None
    if found and isinstance(checks, list) and checks:
        return None
    return ("nothing to calibrate against: %s, so the final check will be 0 of 0. If an independent source exists (a "
            "later survey, the site's GIS, a rebuild's figures), add it to the dossier and import again before the "
            "rounds" % ("%s holds no checks" % found if found else "no heldout/holdout.json beside the scene"))


def extend_rounds(folder, rounds, now=None):
    """More rounds, at the person's explicit request, for a run stopped on its round cap: the cap is raised by that
    many rounds and the run resumes (the time ceiling and the quality stops still apply). Time alone never raises a
    cap (`extend` refuses it)."""
    st = state(folder)
    if not (isinstance(rounds, int) and not isinstance(rounds, bool) and 1 <= rounds <= 12):
        raise RoundsError("extend by 1 to 12 rounds")
    _refuse_requested_stop(st)
    stuck = st["status"] == "stopped" and str(st.get("stop", "")).startswith("stuck:")
    if st["status"] == "stopped" and not stuck and not re.match(r"the \d+-round cap\b", str(st.get("stop", ""))):
        raise RoundsError("the run stopped on %s: only a run stopped on its round cap, or stuck, takes more rounds"
                          % st.get("stop"))
    if stuck:   # the person tries again (a stronger model, a new idea): the stuck count starts over
        st["no_gain"] = 0
        if st.get("max_rounds"):
            st["max_rounds"] = max(int(st["max_rounds"]), st["round"] - 1 + rounds)
    elif not st.get("max_rounds"):
        raise RoundsError("this run has no round cap to raise")
    else:
        st["max_rounds"] = int(st["max_rounds"]) + rounds
    if st["status"] == "stopped":
        st["status"] = "running"
        st.pop("stop", None)
        st.pop("stop_command", None)
    st["extension_reason"] = "%d more round%s at the person's request%s: the cap is now %s" % (
        rounds, "" if rounds == 1 else "s", " after a stuck stop" if stuck else "", st.get("max_rounds") or "none")
    st["last_step_at"] = time.time() if now is None else now
    _save(folder, STATE, st)
    with open(Path(folder, LOG), "a", encoding="utf-8") as f:
        f.write("\n**%s.** The time ceiling and the quality stops still apply.\n" % st["extension_reason"].capitalize())
    return st


def extend(folder, minutes, now=None):
    """Add requested working time, or resume an old no-gain stop below the masterpiece floor.

    An extension never raises the round cap or bypasses a genuine quality stop. Legacy no-gain
    stops may resume only while the floor is unmet and the extended budget has time and rounds left.
    """
    st = state(folder)
    if not (isinstance(minutes, (int, float)) and not isinstance(minutes, bool) and 1 <= minutes <= 600):
        raise RoundsError("extend by 1 to 600 minutes")
    limit = (st.get("limit_seconds") or 0) + int(minutes * 60)
    reason = None
    if st["status"] == "stopped":
        _refuse_requested_stop(st)
        stop = str(st.get("stop", ""))
        floor = _floor(st, ledger(folder)) if st["tier"] in FLOOR_TIERS else None
        legacy_no_gain = re.fullmatch(r"\d+ rounds in a row did not beat round \d+", stop)
        if legacy_no_gain and floor:
            reason = "Resumed legacy no-gain stop below the masterpiece floor: %s" % floor
        elif "ceiling" not in stop:
            raise RoundsError("the run stopped on %s, which more time does not change" % st.get("stop"))
        if st.get("max_rounds") and st["round"] > st["max_rounds"]:
            raise RoundsError("the %d-round cap is already reached; more time does not raise it" % st["max_rounds"])
        used = st.get("active_seconds", 0) + (st.get("critic_seconds", 0) if st["tier"] in tiers.IN_ALL else 0)
        if used >= limit:
            raise RoundsError("the extended time ceiling is still exhausted; request enough time to continue")
        st["status"] = "running"
        st.pop("stop", None)
        st.pop("stop_command", None)
    st["limit_seconds"] = limit
    if reason:
        st["extension_reason"] = reason
    else:
        st.pop("extension_reason", None)
    st["last_step_at"] = time.time() if now is None else now   # the time it stood stopped is not counted
    _save(folder, STATE, st)
    with open(Path(folder, LOG), "a", encoding="utf-8") as f:
        f.write("\n**Extended by %d minutes at the person's request: the ceiling is now %d minutes.**\n"
                % (minutes, st["limit_seconds"] // 60))
        if reason:
            f.write(reason + ". The round cap and time ceiling still apply.\n")
    return st


REQUESTED = "stopped at the person's request: "   # the stop a person asked for (`rounds stop --reason`)


def _refuse_requested_stop(st):
    """`extend` reopens a stop a budget made, never one the person asked for: that is their decision, not a budget."""
    if st.get("status") == "stopped" and (st.get("stop_command") or {}).get("kind") == "request":
        raise RoundsError("the run %s; more time or rounds do not reopen it" % st.get("stop"))


def _round_budget(folder):
    """The round budget (budget.json, the project's or its world's) when it is spent, in the words `rounds stop`
    stops with, or None. A token budget is not a round budget: it pauses the run, it does not close it."""
    from . import budget
    for owner, b, kind in budget.governing(folder):
        if b.get("rounds") and budget.spent(owner)["rounds"] >= b["rounds"]:
            return "the %sround budget of %d rounds was spent" % ("" if kind == "own" else "world's ", b["rounds"])
    return None


def exhausted(st, folder=None):
    """The budget a running run has used up, in the words `record` stops with, or None. The same arithmetic as
    record: the round cap once its last round is judged, then the time ceiling (the author's and the critic's time
    where the tier counts both, else the active time), on the clocks as they stand; with the run's folder, then the
    round budget the person set (budget.json)."""
    lim = st.get("limit_seconds")
    if st.get("max_rounds") and st["round"] > st["max_rounds"]:
        return "the %d-round cap (best: round %s)" % (st["max_rounds"], st.get("best_round"))
    if lim and st["tier"] in tiers.IN_ALL and st.get("active_seconds", 0.0) + st.get("critic_seconds", 0.0) >= lim:
        return "the %d-minute ceiling on working time, the critic's included" % (lim // 60)
    if lim and st.get("active_seconds", 0.0) >= lim:
        return "the %d-minute ceiling on active time" % (lim // 60)
    return _round_budget(folder) if folder is not None else None


def stop(folder, reason=None, scene_path=None, now=None):
    """Close a run that record cannot close: its budget ran out in the middle of a round (the packet issued, the
    critic never judged it), or the person ends it. Returns (state, message).

    With a budget exhausted (`exhausted`), the stop is the one `record` would have written, and `extend` reopens a
    ceiling or cap stop as it does theirs. With none exhausted, only a reason stops it ("stopped at the person's
    request: <reason>"), and `extend` never reopens that. Either way the best round stays the result: a round in
    flight is recorded as not judged (never a loss or a win), and the working scene goes back to the best checkpoint
    when that round changed it, as a lost round is reverted. Caps, clocks, ledger and history are left as they are.
    A run already stopped is left as it is.

    Nothing unjudged is lost on the way back (1.4.6): the working file is first kept beside itself as
    `<name>.before-stop-<time>` (a world's member constructs the revert overwrites too), and the message says how
    many placements and parts it replaced and where the copy is (_keep_before_stop)."""
    from . import diagnose
    st = state(folder)
    if st["status"] == "stopped":
        return st, "the run has already stopped (%s): nothing to do" % st.get("stop", "stopped")
    reason = " ".join(str(reason or "").split())[:200]
    budget = exhausted(st, folder)
    if budget is None and not reason:
        raise RoundsError("no budget is exhausted (round %d of %s, %s): the stop rules still run. To end it anyway, "
                          "at the person's request: `construct rounds stop --reason \"why\"`" % (
                              st["round"], st.get("max_rounds") or "no cap", _clock_text(st)))
    scene_path = Path(scene_path) if scene_path else Path(folder, st["scene"])
    n, best, step_was = st["round"], st.get("best_round"), st.get("step")
    flight = step_was in ("checkpointed", "packet") or bool(st.get("changes"))
    restored, kept_work = False, None
    if best is not None:
        bdir = _round_dir(folder, best)
        sc = json.loads((bdir / "scene.json").read_text(encoding="utf-8"))
        try:
            doc, _ = diagnose.parse_text(scene_path.read_text(encoding="utf-8"))
        except OSError:
            doc = None
        if not isinstance(doc, dict) or tiers.critic_hash(doc) != tiers.critic_hash(sc):   # reverted, as a lost round
            flight = True
            # what never reached a judged round is kept beside the file first, and said (canticle-2, 2026-12: 92
            # placements added by `world place` after its best round, reset without a word from 116 to 24)
            kept_work = _keep_before_stop(scene_path, doc, sc, best, bdir, now)
            _world_files(sc, bdir, scene_path.parent, materials=False)
            _copy_assets(sc, bdir, scene_path.parent)
            _restore_map(sc, bdir, scene_path, _round_dir(folder, n))
            sc.setdefault("authoring", {"tier": st["tier"], "research": "skipped"})["rounds"] = timeline(st)
            scene_path.write_text(_scene_text(sc), encoding="utf-8")
            restored = True
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() if now is None else now))
    cmd = {"kind": "budget" if budget else "request", "at": when, "round": n, "step": step_was}
    if reason:
        cmd["reason"] = reason
    if flight:   # not judged: its packet is spent (a resumed run makes the round's packet again), its tags kept here
        cmd["unjudged_round"] = n
        st.setdefault("unjudged", []).append({"round": n, "step": step_was, "changes": st.get("changes", []),
                                              "packet": st.get("packet"), "packet_sha256": st.get("packet_sha256"),
                                              "restored": restored, "at": when})
        st["changes"] = []
        st["step"] = "authoring"
        st.pop("packet_at", None)
    cmd["restored"] = restored
    if kept_work:
        cmd["kept_work"] = {k: kept_work[k] for k in ("backup", "members", "said")}
    st.update({"status": "stopped", "stop": budget or REQUESTED + reason, "stop_command": cmd})
    st.pop("paused", None)
    st.pop("pause", None)
    _save(folder, STATE, st)
    note = _unjudged_text(st)
    lines = ["", "## Stopped with `rounds stop` (round %02d, step %s)" % (n, step_was)]
    if note:
        lines.append(note)
    if kept_work:
        lines.append(kept_work["said"])
    if budget and reason:
        lines.append("The person's note: %s" % reason)
    floor_report = _floor_report(st, ledger(folder))
    if floor_report:
        lines.append(floor_report)
    lines.append("**Stopped: %s.**" % st["stop"])
    with open(Path(folder, LOG), "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    out = ["STOP: %s. `construct rounds report` writes the final report." % st["stop"]]
    if kept_work:
        out.insert(0, kept_work["said"])
    if note:
        out.insert(0, note)
    if best is None:
        out.insert(0, "No round was judged: there is no best round, and the working scene stays as it is.")
    elif budget and "ceiling" in budget:
        out.append("More time only at the person's request: `construct rounds extend MINUTES`.")
    elif budget and "cap" in budget:
        out.append("More rounds only at the person's request: `construct rounds extend --rounds N`.")
    elif st["tier"] in FLOOR_TIERS and not budget:
        out.append("NOTE: A stop by request never finishes a masterpiece and requires the person's explicit words "
                   "(it stays NOT FINISHED, exit 3).")
    return st, "\n".join(out)


def _items_changed(now, best, key):
    """How a list of placements or parts (`key`) differs between the working scene and the best checkpoint:
    (count now, count in the best, added, removed, changed), matched by id (by content where an item has none)."""
    def by_id(doc):
        out = {}
        for k, item in enumerate(doc.get(key) or [] if isinstance(doc, dict) else []):
            ident = item.get("id") if isinstance(item, dict) and isinstance(item.get("id"), str) else None
            out[ident or "#%d %s" % (k, json.dumps(item, sort_keys=True))] = json.dumps(item, sort_keys=True)
        return out
    a, b = by_id(now), by_id(best)
    return (len(a), len(b), len(set(a) - set(b)), len(set(b) - set(a)),
            sum(1 for k in set(a) & set(b) if a[k] != b[k]))


def _keep_before_stop(scene_path, doc, best_doc, best, best_dir, now=None):
    """Before `rounds stop` puts the best round back, keep what it replaces: the working scene, copied beside itself
    as `<name>.before-stop-<time>`, and each member construct (a world's) whose file the revert overwrites, copied
    beside itself the same way. The revert itself stands (the run's result is a judged round, as a lost round is
    reverted; a lost round's later edits are kept in after-packet.json, these in the backup). Returns
    {"backup", "members", "said"}, `said` the plain sentence for the person, or None when there is no file."""
    scene_path = Path(scene_path)
    if not scene_path.is_file():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time() if now is None else now))

    def keep(path):
        dst = path.with_name("%s.before-stop-%s" % (path.name, stamp))
        k = 2
        while dst.exists():
            dst = path.with_name("%s.before-stop-%s-%d" % (path.name, stamp, k))
            k += 1
        shutil.copy2(path, dst)
        return dst
    backup = keep(scene_path)
    members = []
    if isinstance(best_doc, dict) and best_doc.get("format") == "construct-world":
        base = scene_path.parent
        for p in best_doc.get("placements", []):
            c = p.get("construct") if isinstance(p, dict) else None
            if isinstance(c, str) and c.endswith(".json") and not Path(c).is_absolute() and ".." not in Path(c).parts:
                mine, theirs = base / c, Path(best_dir) / c
                if mine.is_file() and theirs.is_file() and mine.read_bytes() != theirs.read_bytes() and \
                        Path(c).as_posix() not in [m[0] for m in members]:
                    members.append((Path(c).as_posix(), keep(mine).name))
    if not isinstance(doc, dict):
        what = "it did not read as a scene"
    else:
        world = "construct-world" in (doc.get("format"), best_doc.get("format"))
        rows = []
        for key in ("placements", "parts") if world else ("parts",):
            if key == "parts" and world and not (doc.get("parts") or best_doc.get("parts")):
                continue
            n_now, n_best, added, removed, changed = _items_changed(doc, best_doc, key)
            rows.append("%d %s where round %d has %d: %d added, %d removed, %d changed" % (
                n_now, key, best, n_best, added, removed, changed))
        what = "; ".join(rows) or "its other fields changed"
    said = ("The working %s had changes no round judged (%s). It is round %d's again, and what it held is kept as "
            "%s%s: copy it back to carry that work on." % (
                scene_path.name, what, best, backup,
                "; member constructs the revert overwrote are kept beside themselves: %s" % ", ".join(
                    "%s as %s" % m for m in members) if members else ""))
    return {"backup": str(backup), "members": [m[0] for m in members], "said": said}


def _clock_text(st):
    lim = st.get("limit_seconds")
    used = st.get("active_seconds", 0.0) + (st.get("critic_seconds", 0.0) if st["tier"] in tiers.IN_ALL else 0.0)
    return "%.1f of %d minutes" % (used / 60, lim // 60) if lim else "no time ceiling"


def _unjudged_text(st, after=""):
    """The line `rounds stop` leaves for the round it closed in flight, or None. At step recorded no packet was
    issued and no round begun: the last judged round stands (the working scene, changed since, goes back to the best)."""
    cmd = st.get("stop_command") or {}
    n = cmd.get("unjudged_round")
    if n is None:
        return None
    u = next((x for x in reversed(st.get("unjudged", [])) if x["round"] == n), {})
    if (u.get("step") or cmd.get("step")) == "recorded":
        last = max((h["round"] for h in st.get("history", [])), default="none")
        return "No round was in flight: round %d had not begun (step recorded, no packet issued), and the last " \
               "judged round, round %s, stands%s%s." % (n, last, "; the working scene, changed since, is round %s "
                                                        "again" % st.get("best_round") if u.get("restored") else "", after)
    return "Round %d was in flight (step %s) and was not judged: not a loss or a win%s%s." % (
        n, u.get("step") or cmd.get("step"), "; the working scene is round %s again" % st.get("best_round")
        if u.get("restored") else "", after)


def start(scene_path, tier="masterpiece", folder=None, now=None, max_rounds=None, references=(), request=None,
          builder_model=None, confirm_family=False):
    """Start a run. References and the request given here are kept for every packet (as if given to the first)."""
    import os
    scene_path = Path(scene_path).resolve()
    folder = Path(folder or scene_path.parent).resolve()
    if Path(folder, STATE).exists():
        raise RoundsError("%s already holds a run: `construct rounds status` resumes it" % (folder / STATE))
    if references and list(references) != [CLEAR]:
        from . import diagnose
        doc, _ = diagnose.parse_text(scene_path.read_text(encoding="utf-8"))
        if doc is None:
            raise RoundsError("cannot read %s" % scene_path)
        _check_references(doc, references)   # refused before anything is written
    tier = tiers.tier_of(tier)
    if tier not in tiers.ROUNDS:
        raise RoundsError("the rounds loop is the masterpiece and unbounded modes; %s is fast mode: one pass with "
                          "self-review" % tier)
    from . import diagnose
    try:
        doc, _ = diagnose.parse_text(scene_path.read_text(encoding="utf-8"))
    except OSError:
        doc = None
    gap = tiers.research_gap(doc, scene_path.parent)
    if gap:   # refused before anything is written: research comes before the rounds (1.4.6)
        raise RoundsError("%s cannot start its rounds yet: %s" % (scene_path.name, gap))
    lim = dict(tiers.limits(tier))
    if max_rounds is not None:   # a lower cap than the mode's: a prop seen small and many times in a world
        if not isinstance(max_rounds, int) or max_rounds < 2:
            raise RoundsError("--max-rounds is at least 2 (a baseline and one round to beat it)")
        lim["review_rounds"] = min(max_rounds, lim.get("review_rounds") or max_rounds)
    now = time.time() if now is None else now
    st = {"format": "construct-rounds", "version": 2, "scene": os.path.relpath(scene_path, folder), "tier": tier, "round": 1,
          "step": "authoring", "active_seconds": 0.0, "critic_seconds": 0.0, "last_step_at": now,
          "limit_seconds": lim["wall_clock_s"], "max_rounds": lim["review_rounds"], "best_round": None, "no_gain": 0, "status": "running", "changes": [],
          "history": []}
    if builder_model:   # whose own family's critic cannot confirm a quality stop (with --confirm-family)
        st["builder_model"] = str(builder_model)[:120]
    if confirm_family:   # opt-in: an all-3 verdict waits for a critic of another model family before the run stops
        st["confirm_family"] = True
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "checkpoints").mkdir(exist_ok=True)
    _inputs(folder, st, references, request)
    _save(folder, STATE, st)
    _save(folder, LEDGER, {"format": "construct-ledger", "version": 1, "items": [
        {"id": m["id"], "title": m["title"], "criterion": m["criterion"], "severity": "major", "parts": [],
         "first_round": 0, "status": "known-limit", "medium": True, "rounds_attempted": 0,
         "reason": "the medium: the renderer cannot do it (not a defect of this construct)", "history": []}
        for m in MEDIUM]})
    Path(folder, LOG).write_text("# Rounds: %s\n\nTier %s. One section per round, appended; checkpoints in "
                                 "`checkpoints/round-NN/`.\n" % (scene_path.name, tier), encoding="utf-8")
    _record_mode(scene_path, tier)
    return st


def _record_mode(scene_path, tier):
    """The mode becomes the subject's recorded fact when its run starts (the masterpiece gate reads it): a world's
    authoring.mode, a construct's authoring.tier. Only the authoring block changes (the critic's hash leaves it out)."""
    try:
        doc = json.loads(Path(scene_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(doc, dict):
        return
    if doc.get("format") == "construct-world":
        a = doc.setdefault("authoring", {})
        if a.get("mode") == tier:
            return
        a["mode"] = tier
    else:
        a = doc.get("authoring")
        if not isinstance(a, dict) or a.get("tier") == tier:
            return
        a["tier"] = tier
    Path(scene_path).write_text(_scene_text(doc), encoding="utf-8")


# ---------------------------------------------------------------------------- authoring a round

def change(folder, item, text, now=None):
    """Tag one edit of this round with its ledger id (or "draft" in round 1)."""
    st = state(folder)
    if st["status"] != "running":
        raise RoundsError("the run has stopped (%s)" % st.get("stop", st["status"]))
    items = {i["id"]: i for i in ledger(folder)["items"]}
    if item != "draft":
        if item not in items:
            raise RoundsError("%r is not in the ledger (ids: %s)" % (item, ", ".join(sorted(items)) or "none yet"))
        if items[item]["status"] == "known-limit":
            raise RoundsError("%s is a known limit: leave it" % item)
    worked = {c["ledger"] for c in st["changes"]} | {item}
    worked.discard("draft")
    if len(worked) > MAX_ITEMS:
        raise RoundsError("a round works on at most %d ledger items (this one: %s): check it in and let the critic "
                          "judge first" % (MAX_ITEMS, ", ".join(sorted(worked))))
    if st.get("step") in ("checkpointed", "packet"):   # the round is out for judging: the tag is the next round's
        st.setdefault("next_changes", []).append({"ledger": item, "change": str(text)[:300]})
        _save(folder, STATE, st)
        return st
    st["changes"].append({"ledger": item, "change": str(text)[:300]})
    step(folder, st, "authoring", now)
    return st


def _round_dir(folder, n):
    return Path(folder, "checkpoints", "round-%02d" % n)


def _solid_view_gate(folder, rd):
    """Why a round that scored every criterion at 3 is not yet a quality stop: the solid-view and opening warnings
    on the judged version (checkpoints/round-NN/scene.json) that defects.md beside the run gives no reason for, as a
    sentence; None when there are none (or the scene is a world, which its own placements answer for)."""
    from . import audit, params
    try:
        doc = json.loads(Path(rd, "scene.json").read_text(encoding="utf-8"))
        doc = params.expand(doc) if params.is_params(doc) else doc
        rows = audit.open_solid_view(doc, audit.read_reasons(Path(folder, "defects.md")))
    except Exception:   # noqa: BLE001 (a scene the audit cannot read is the critic's to judge, not this gate's)
        return None
    if not rows:
        return None
    return ("every criterion at 3, but not a quality stop yet: " + audit.gate_text(rows, "defects.md beside the run")
            + "; the run goes on")


PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def _digest(folder):
    """The hash of a folder's files: their paths and their bytes."""
    h = hashlib.sha256()
    for f in sorted(q for q in Path(folder).rglob("*") if q.is_file()):
        h.update(f.relative_to(folder).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def _seal(folder):
    """Make a written packet read-only; returns its hash."""
    for f in Path(folder).rglob("*"):
        if f.is_file():
            os.chmod(f, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    return _digest(folder)


def _remove(folder):
    """Remove a folder, its read-only files too (Windows will not delete them as they are)."""
    def again(fn, path, _):
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        fn(path)
    if Path(folder).exists():
        shutil.rmtree(folder, **({"onexc": again} if sys.version_info >= (3, 12) else {"onerror": again}))


def _scene_text(sc):
    """A scene as the round writes it back: indented for reading, compact when indenting would take it past a
    scene's 1 MB (a tree's thousands of needles written compactly stay under it; indented they would not)."""
    from . import hologram
    text = json.dumps(sc, indent=2, ensure_ascii=False) + "\n"
    if len(text.encode("utf-8")) > hologram.MAX_INPUT_BYTES * 0.9:
        text = json.dumps(sc, separators=(",", ":"), ensure_ascii=False) + "\n"
    return text


def _world_files(doc, src, dst, materials=True, scene_name=None, guard=None):
    """What a round carries beside its scene: a world's constructs (the folders it places by path) and its material
    map, so a checkpoint is the whole world as it was judged and a reverted round puts the constructs back too; a
    construct's own finish map (`<scene>.materials.json` or `scene.materials.json`, export.map_beside), so its
    checkpoint's solid renders show its colours (Golden Lane, 2026-12). Copied to the checkpoint as
    `scene.materials.json`, the name a checkpoint's `scene.json` reads.

    `guard` (a revert: the losing round's checkpoint): a construct whose working copy is no longer the one that
    round judged was changed by something else meanwhile (its own run) and is left as it is. Returns the folders
    left so."""
    src, dst = Path(src), Path(dst)
    kept = []
    if not (isinstance(doc, dict) and doc.get("format") == "construct-world"):
        if materials and scene_name:
            from . import export
            m = export.map_beside(src / scene_name)
            if m is not None:
                shutil.copyfile(m, dst / "scene.materials.json")
        return kept
    seen = set()
    skip = shutil.ignore_patterns("builds", "review", "packets", "checkpoints", "exports", "films", "stills",
                                  "work", "kit", "rounds", "__pycache__", ".DS_Store", "*.before-stop-*",
                                  "metrics.html")
    for p in doc.get("placements", []):
        c = p.get("construct") if isinstance(p, dict) else None
        if isinstance(c, str) and c.endswith(".json") and not Path(c).is_absolute() and ".." not in Path(c).parts:
            if (src / c).is_file() and (src / c).parent.resolve() != src.resolve():
                rel_dir = Path(c).parent.as_posix()
                if guard is not None and (dst / c).is_file() and (Path(guard) / c).is_file() and \
                        _crit(dst / c) != _crit(Path(guard) / c):
                    if rel_dir not in kept:
                        kept.append(rel_dir)   # portable: the run files are read on any system
                    continue
                if rel_dir in seen:
                    continue
                seen.add(rel_dir)
                shutil.copytree(src / Path(c).parent, dst / Path(c).parent, dirs_exist_ok=True, ignore=skip)
    for name in ("world.materials.json", "scene.materials.json") if materials else ():
        if (src / name).is_file():
            shutil.copyfile(src / name, dst / "scene.materials.json")
            break
    return kept


REVERTED_MAP = "reverted.materials.json"   # a lost round's working finish map, kept beside its checkpoint


def _working_map(doc, scene_path):
    """Where the working scene's finish map is (or would be): a world's world.json-side map, a construct's
    export.map_beside, else scene.materials.json beside it."""
    folder = Path(scene_path).parent
    if isinstance(doc, dict) and doc.get("format") == "construct-world":
        for name in ("world.materials.json", "scene.materials.json"):
            if (folder / name).is_file():
                return folder / name
        return folder / "scene.materials.json"
    from . import export
    return export.map_beside(scene_path) or folder / "scene.materials.json"


def _restore_map(doc, best_dir, scene_path, keep):
    """On a revert, put the best checkpoint's finish map back as the working one, as the scene and its artwork go
    back (Sedlec's pillar, 2026-12: a lost round's colour fix stayed in the working copy, unjudged). The working map,
    when it differs, is moved to `keep` (the lost round's checkpoint) as reverted.materials.json. A checkpoint with
    no map leaves the working one alone (checkpoints made before 1.4.3 never carried a construct's map). Returns a
    note, or None when nothing changed."""
    saved = Path(best_dir) / "scene.materials.json"
    if not saved.is_file():
        return None
    target = _working_map(doc, scene_path)
    best = saved.read_bytes()
    kept = None
    if target.is_file():
        if target.read_bytes() == best:
            return None
        Path(keep).mkdir(parents=True, exist_ok=True)
        kept = Path(keep) / REVERTED_MAP
        shutil.copyfile(target, kept)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(best)
    return "the finish map went back with the scene (%s, from %s)%s" % (
        target.name, Path(best_dir).name, "; the one that lost is kept as %s" % kept if kept else "")

def _crit(path):
    """A scene file's critic hash (None when it does not read)."""
    try:
        return tiers.critic_hash(json.loads(Path(path).read_text(encoding="utf-8")))
    except Exception:   # noqa: BLE001
        return None


def _asset_paths(doc):
    """The files a scene's assets (its artwork) name, relative to the scene's folder: only plain relative paths."""
    from . import scene as scene_mod
    out = set()
    for a in (doc.get("assets") if isinstance(doc, dict) and isinstance(doc.get("assets"), list) else []):
        c = scene_mod._Check()
        path = a.get("path") if isinstance(a, dict) else None
        scene_mod._asset_path(path, "asset", c)
        if not c.items:
            out.add(path)
    return sorted(out)


def _file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.digest()


def _same(a, b):
    a, b = Path(a), Path(b)
    return a.is_file() and b.is_file() and a.stat().st_size == b.stat().st_size and _file_sha(a) == _file_sha(b)


def _copy_assets(doc, src, dst, earlier=()):
    """The scene's artwork, from src to dst at the same relative paths, so a checkpoint builds as it was judged and a
    reverted round puts its pictures back. A file unchanged since an earlier checkpoint is hard-linked to it there
    (checkpoints are never written in place) rather than copied again; one already the same at dst is left alone."""
    for rel in _asset_paths(doc):
        s, d = Path(src, rel), Path(dst, rel)
        if not s.is_file() or (d.is_file() and _same(s, d)):
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        if d.exists() or d.is_symlink():
            d.unlink()   # never write through a link into an earlier checkpoint
        for e in earlier:
            if _same(Path(e, rel), s):
                try:
                    os.link(Path(e, rel), d)
                    break
                except OSError:
                    pass
        else:
            shutil.copyfile(s, d)


CLEAR = "none"   # `--reference none` drops the run's kept references


def _check_references(doc, references):
    """Refuse what is not a reference picture, or names a view this scene lacks, before anything is built."""
    from . import critic
    refs = critic.parse_references(references)
    for view, ref in refs:
        if ref.startswith(("http://", "https://")):
            continue
        if Path(ref).suffix.lower() not in PICTURES:
            raise RoundsError("a reference is a picture of the subject (%s): %s is not one. The author's notes and "
                              "rationale stay out of the critic's packet" % (", ".join(PICTURES), ref))
        if not Path(ref).is_file():
            raise RoundsError("no reference picture at %s" % ref)
    try:
        critic.check_views(doc, refs)
    except critic.CriticError as exc:
        raise RoundsError(str(exc))
    return refs


def _inputs(folder, st, references, request):
    """What the critic is given besides the renders: the references and the user's request. Given once, they are kept
    in the run (the pictures copied to checkpoints/references/) and every later packet reuses them; a new value
    replaces them, `--reference none` drops the references and an empty request drops the request. Returns
    (references as view=path, request) to use now."""
    from . import critic
    if references:
        kept = []
        if list(references) != [CLEAR]:
            store = Path(folder, "checkpoints", "references")
            for view, ref in critic.parse_references(references):
                if not ref.startswith(("http://", "https://")):
                    store.mkdir(parents=True, exist_ok=True)
                    dst, k = store / Path(ref).name, 1
                    while dst.exists() and not _same(dst, ref) and Path(ref).resolve() != dst.resolve():
                        k += 1
                        dst = store / ("%s-%d%s" % (Path(ref).stem, k, Path(ref).suffix))
                    if Path(ref).resolve() != dst.resolve() and not dst.exists():
                        shutil.copyfile(ref, dst)
                    ref = "checkpoints/references/" + dst.name
                kept.append("%s=%s" % (view, ref) if view else ref)
        st["references"] = kept
    if request is not None:
        st["request"] = str(request).strip() or None
    out = []
    for view, ref in critic.parse_references(st.get("references", [])):
        if not ref.startswith(("http://", "https://")):
            ref = str(Path(folder, ref))
        out.append("%s=%s" % (view, ref) if view else ref)
    return out, st.get("request")


def _packet_dir(folder, scene_path, n, out):
    """Where the round's packet goes: packets/round-NN/ in the run's folder (kept after `record`), or --out. A folder
    that holds the run or the scene, the checkpoints, or files that are not a packet is refused: it is replaced."""
    run = Path(folder).resolve()
    if not out:
        return run / "packets" / ("round-%02d" % n)
    p = Path(out).resolve()
    if p in (run, Path(scene_path).resolve().parent) or run.is_relative_to(p) or \
            Path(scene_path).resolve().is_relative_to(p) or p.is_relative_to(run / "checkpoints"):
        raise RoundsError("--out %s would replace the run or its scene: name a folder of its own (the default is "
                          "packets/round-NN/ in the run)" % out)
    if p.exists() and (not p.is_dir() or (any(p.iterdir()) and not (p / "packet.md").exists())):
        raise RoundsError("--out %s already holds other files, and a packet folder is replaced: name a new or empty "
                          "folder" % out)
    return p


def contact_sheet(out_png, panels, cols=2, browser=None, box=(640, 400)):
    """One picture of labelled panels in a grid ([(label, image path)]), drawn by the headless browser; True when
    written. A or B on every panel of a pair sheet, the left column always A (found in a Corinth run: a critic read a
    four-column A|B|A|B grid the wrong way and voted for the version it had just praised the other)."""
    import html as html_mod
    from . import render
    if not panels:
        return False
    w, h = box
    rows = (len(panels) + cols - 1) // cols
    cells = []
    for label, path in panels:   # by file address: 42 full-size renders inlined made a page that never became ready
        cells.append('<figure><figcaption>%s</figcaption><img src="%s"></figure>' % (
            html_mod.escape(label), html_mod.escape(Path(path).resolve().as_uri())))
    page = ("<!doctype html><html><head><meta charset=utf-8><style>html,body{margin:0;background:#0b0710;color:#f1e9f7;"
            "font:600 18px -apple-system,Arial,sans-serif}main{display:grid;grid-template-columns:repeat(%d,%dpx);gap:8px;"
            "padding:8px}figure{margin:0}figcaption{height:26px;line-height:26px;padding-left:4px}img{display:block;"
            "width:%dpx;height:%dpx;object-fit:contain;background:#050205}</style></head><body><main>%s</main><script>"
            "Promise.all([...document.images].map(i=>i.decode().catch(()=>0))).then(()=>document.body.setAttribute("
            "'data-ready','1'))</script></body></html>" % (cols, w, w, h, "".join(cells)))
    tmp = Path(tempfile.mkdtemp(prefix="construct-sheet-"))
    name = Path(out_png).name
    try:
        (tmp / "sheet.html").write_text(page, encoding="utf-8")
        b = render.Browser(cols * (w + 8) + 8, rows * (h + 34) + 8, browser=browser, gpu=False)
        try:   # each call bounded: a sheet the browser cannot draw fails in SHEET_WAIT seconds, named, not in 900 s
            b.open((tmp / "sheet.html").as_uri(), timeout=SHEET_WAIT, what=name)
            b.shot(out_png, timeout=SHEET_WAIT, what=name)
        finally:
            b.close()
        return True
    except Exception as exc:   # no browser, or it failed: the separate pictures still carry the same views
        print("construct: %s was not drawn (%d panels, %d px tall): %s" % (name, len(panels), rows * (h + 34) + 8, exc),
              file=sys.stderr)
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# A contact sheet's size, at most. A GPU-off headless Chrome draws a sheet up to about 3,700 px tall reliably (the
# pair sheets: 11 rows of 334 px), failed on 21 pairs on one sheet (7,000 px, Parthenon round 13), and never answered
# its frame or its screenshot for a compact sheet-1 of about 55 panels (about 12,000 px, Golden Lane rounds 10 and 11;
# SwiftShader's largest surface is 8,192 px). So a sheet stays under 4,096 px, a margin under half that limit, and holds
# 18 panels at most (six rows of three), which also bounds the pictures decoded at once.
SHEET_HEIGHT = 4096
SHEET_PANELS = 18
SHEET_WAIT = 120   # seconds a sheet's browser call may take: a few seconds normally, on a busy machine a minute


def sheet_split(n, cols=2, box=(640, 400)):
    """How many panels go on each of the sheets that hold `n` panels: as few sheets as keep each within
    SHEET_PANELS and SHEET_HEIGHT, the panels spread evenly. A list of counts (empty for none)."""
    if n <= 0:
        return []
    rows = max(1, (SHEET_HEIGHT - 8) // (box[1] + 34))
    most = max(1, min(SHEET_PANELS, rows * cols))
    k = -(-n // most)
    return [n // k + (1 if i < n % k else 0) for i in range(k)]


def sheet_name(out, k):
    """The k-th (0-based) of several sheets for `out`: sheet-1.png, then sheet-1b.png, sheet-1c.png, ... (a letter,
    never a number that reads as another part)."""
    out = Path(out)
    return out if k == 0 else out.with_name("%s%s%s" % (out.stem, chr(ord("a") + k) if k < 26 else "-%d" % (k + 1),
                                                        out.suffix))


def contact_sheets(out_png, panels, cols=2, browser=None, box=(640, 400)):
    """Panels on as many contact sheets as keep each within SHEET_PANELS and SHEET_HEIGHT (sheet_split), named by
    sheet_name. Returns [(path, its panels, drawn)] in order, one for each sheet, drawn or not."""
    out, start = [], 0
    for k, count in enumerate(sheet_split(len(panels), cols, box)):
        part = panels[start:start + count]
        start += count
        path = sheet_name(out_png, k)
        out.append((path, part, contact_sheet(path, part, cols, browser, box)))
    return out


# part 1's pictures that are sheets of their own (the solid view from all around, the shell's gaps close up): never paired
ONE_ONLY = {"around.png", "shell.png"}
PAIR_ROWS = 11   # a pair sheet's rows at most (3,682 px); more pairs go on further sheets, PAIR_ROWS rows each at most


def pair_sheets(two, out, browser=None):
    """step-2's pairs (A-<tag>-<view>, B-<tag>-<view>) as one contact sheet, or more when there are more than
    PAIR_ROWS views: one view a row, A always left, B always right, labelled on every panel. Returns the files
    written (Parthenon round 13: 21 pairs on one sheet failed, and the packet said there was no best to compare;
    two sheets at most, as before 1.4.6, made a sheet past SHEET_HEIGHT for more than 22 views)."""
    pairs = []
    for a in Path(two).glob("A-*"):
        b = Path(two) / ("B-" + a.name[2:])
        if b.is_file() and a.suffix.lower() in PICTURES:
            pairs.append((Path(a.name[2:].split("-", 1)[-1]).stem, a, b))
    pairs.sort()
    if not pairs:
        return []
    n = -(-len(pairs) // PAIR_ROWS)
    per = -(-len(pairs) // n)
    box = (640, 400) if per <= 8 else (480, 300)
    out = Path(out)
    files = []
    for k in range(n):
        path = out if k == 0 else out.with_name("%s-%d%s" % (out.stem, k + 1, out.suffix))
        panels = [x for name, a, b in pairs[k * per:(k + 1) * per] for x in (("A: " + name, a), ("B: " + name, b))]
        if contact_sheet(path, panels, 2, browser, box):
            files.append(path)
    return files


def _and(words):
    """a, b and c."""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _compact_packet(pk_dir, digest, pairs, shown, browser=None):
    """A packet a critic reads in few files, for hosts that ask before every file read, with part 1 kept blind:
    packet.md holds the round's instructions and part 1 alone (write part 1's scores before opening anything
    else), sheet-1.png part 1's pictures with the references; part2.md holds parts 2 and 3 and the ledger,
    sheet-2-AB.png the pairs. The step folders stay, for the record; the critic need not open them. (Found twice
    when builders made their own bundles: part 1 written with the history already in view.) Part 1's pictures go on
    as many sheets as keep each drawable (contact_sheets: sheet-1.png, sheet-1b.png, ...), and part 1's text names
    the sheet each picture is on."""
    from . import prompts
    one = Path(pk_dir, "step-1")
    pics = [(Path(p).stem, p) for p in sorted((one / "renders").glob("*.png")) if Path(p).name not in ONE_ONLY]
    own = []   # the all-around sheet and the gaps' close-ups: whole pictures beside sheet-1 (two files at most)
    for name in sorted(ONE_ONLY):
        if (one / "renders" / name).is_file():
            dst = Path(pk_dir, "sheet-" + name)
            shutil.copyfile(one / "renders" / name, dst)
            own.append(dst.name)
    pics += [("reference: " + Path(p).stem, p) for p in sorted((one / "references").glob("*"))
             if Path(p).suffix.lower() in PICTURES]
    pics += [("likeness: " + Path(p).stem, p) for p in sorted((one / "likeness").glob("*"))
             if Path(p).suffix.lower() in PICTURES]
    # part 1's pictures on as many sheets as keep each one drawable (a world's 55 panels on one sheet never drew)
    sheets1 = contact_sheets(Path(pk_dir, "sheet-1.png"), pics, 3, browser)
    made1 = [path.name for path, _, drawn in sheets1 if drawn]
    where = {}   # each picture's place: the sheet it is on, or its own file in step-1/ when its sheet was not drawn
    for path, part, drawn in sheets1:
        for label, pic in part:
            rel = Path(pic).relative_to(one).as_posix()
            kind = {"references": "reference ", "likeness": "likeness "}.get(rel.split("/", 1)[0], "")
            where[rel] = "%s: %s%s" % (path.name, kind, Path(pic).name) if drawn else "step-1/" + rel
    missed = [path.name for path, _, drawn in sheets1 if not drawn]
    # part 2 is there whenever a best round is (`pairs`), whether or not a sheet could be drawn
    sheets2 = []
    if pairs:
        made = sorted(Path(pk_dir, "step-2").glob("sheet-AB*.png"))
        for src in made:
            dst = Path(pk_dir, src.name.replace("sheet-AB", "sheet-2-AB"))
            shutil.copyfile(src, dst)
            sheets2.append(dst)
        if not sheets2:
            sheets2 = pair_sheets(Path(pk_dir, "step-2"), Path(pk_dir, "sheet-2-AB.png"), browser)
    names2 = _and(["`%s`" % p.name for p in sheets2]) if sheets2 else ""
    part1 = (one / "packet.md").read_text(encoding="utf-8") if (one / "packet.md").is_file() else ""
    items = json.dumps({"items": [{k: i[k] for k in ("id", "title", "criterion", "severity", "status")} for i in shown]},
                       indent=1, ensure_ascii=False)
    first = [prompts.build()["round.md"], "", "## This packet, in few files", "",
             "- scene_sha256 `%s`" % digest,
             "- **Now: this file and %s only.** %s part 1's pictures (this version alone), "
             "each labelled, with the references labelled \"reference\"%s%s." % (
                 _and(["`%s`" % x for x in (made1 or ["sheet-1.png"]) + own]),
                 "`%s` holds" % made1[0] if len(made1) == 1 else "%s hold" % _and(["`%s`" % x for x in made1])
                 if made1 else "`sheet-1.png` would hold",
                 " (not made here: open step-1/renders/ and step-1/references/ instead)" if not made1 else
                 " (%s could not be drawn here: the pictures it would hold are named below by their files in step-1/, "
                 "open those too)" % _and(["`%s`" % x for x in missed]) if missed else "",
                 "; %s" % " and ".join("`%s` %s" % (x, "the solid view from all around (8 yaws at eye level, 8 raised)"
                                                     if "around" in x else "the gaps shell closure measured, close up")
                                        for x in own) if own else ""),
             "- **Write part 1's scores and defects now, before you open `part2.md`.** Do not change them afterwards.",
             "- Then open `part2.md` (parts 2 and 3, the ledger)%s." % (
                 (" and " + names2) if sheets2 else ""),
             "", "## Part 1: this version's packet", "", _sheet_refs(part1.replace(
                 "renders/around.png", "sheet-around.png").replace("renders/shell.png", "sheet-shell.png"), where), ""]
    second = ["# Parts 2 and 3", "", "Open this only after part 1 is written down.", ""]
    second += (["## Part 2: against the best so far", "",
                "%s: one view a row, **A in the left column, B in the right**, labelled on every panel (%d views%s). "
                "Answer `pairwise` as the instructions in packet.md say." % (
                    names2, len(pairs), ", on %d sheets" % len(sheets2) if len(sheets2) > 1 else ""), ""] if sheets2 else
               ["## Part 2: against the best so far", "",
                "The pairs could not be drawn on a sheet here: open `step-2/`, where each view is two pictures under one "
                "tag, `A-<tag>-<view>` and `B-<tag>-<view>` (%d views). Answer `pairwise` as the instructions in "
                "packet.md say." % len(pairs), ""] if pairs else
               ["## Part 2", "", "None: this is the first version, leave `pairwise` out.", ""])
    second += ["## Part 3: the ledger", "", "```json", items, "```", ""]
    Path(pk_dir, "packet.md").write_text("\n".join(first), encoding="utf-8")
    Path(pk_dir, "part2.md").write_text("\n".join(second), encoding="utf-8")


def _sheet_refs(text, where):
    """Part 1's text with each picture it names (renders/x.png, references/y.jpg, likeness/z.png) pointed at the
    sheet that holds it (`sheet-1b.png: x.png`), or at its own file in step-1/ when its sheet was not drawn or it is on
    no sheet (part 1's text is read from the packet's folder, not from step-1/)."""
    def one(m):
        rel, end = m.group(0), ""
        while rel.endswith("."):   # a sentence's full stop is not the file's
            rel, end = rel[:-1], end + "."
        return where.get(rel, "step-1/" + rel) + end
    return re.sub(r"(?<![\w/.-])(?:renders|references|likeness)/[^\s,;:)`'\"]+", one, text)


def vote_contradiction(answer):
    """A pairwise vote its own lines do not support: the winner is named by no criterion and no difference, while
    the other version is (the round-11 Corinth critic praised B in its prose and voted A). Blind: it never needs
    the key. Returns a sentence, or None."""
    pw = answer.get("pairwise") if isinstance(answer, dict) else None
    if not isinstance(pw, dict) or pw.get("winner") not in ("A", "B"):
        return None
    w = pw["winner"]
    o = "B" if w == "A" else "A"
    crit = pw.get("criteria") if isinstance(pw.get("criteria"), dict) else {}
    diffs = [d for d in pw.get("differences") or [] if isinstance(d, dict)]
    for_w = sum(1 for v in crit.values() if v == w) + sum(1 for d in diffs if d.get("better") == w)
    for_o = sum(1 for v in crit.values() if v == o) + sum(1 for d in diffs if d.get("better") == o)
    if for_w == 0 and for_o > 0:
        return ("the vote is %s, but every criterion and difference that names a version favours %s (%d of them): "
                "check the pictures again (A is always the left column) and correct the winner or the lines"
                % (w, o, for_o))
    return None


def packet(folder, scene_path, references=(), request=None, out=None, browser=None, seed=None, now=None, compact=False):
    """Check the scene in and write the round's one-critic packet. Returns (packet folder, key). The references and
    the request are the run's kept ones unless new ones are given (see _inputs)."""
    from . import critic, diagnose
    st = state(folder)
    if st["status"] in ("running", "paused") and _budget_pause(folder, st, now):
        raise RoundsError("paused, not stopped: %s. Resume point: round %d, step %s; %s" % (
            st["pause"]["why"], st["round"], st["pause"]["step"], st["pause"]["resume"]))
    if st["status"] != "running":
        raise RoundsError("the run has stopped (%s)" % st.get("stop", st["status"]))
    text = Path(scene_path).read_text(encoding="utf-8")
    doc, _ = diagnose.parse_text(text)
    if doc is None:
        raise RoundsError("cannot read %s" % scene_path)
    n = st["round"]
    # checked before anything is written or built: the references (only pictures: the author's notes and rationale
    # stay out of what the critic sees; each view one this scene has) and the packet's folder
    if references and list(references) != [CLEAR]:
        _check_references(doc, references)
    pk_dir = _packet_dir(folder, scene_path, n, out)
    references, request = _inputs(folder, st, references, request)
    _check_references(doc, references)   # kept ones too: the scene may have dropped a view since
    _save(folder, STATE, st)
    rd = _round_dir(folder, n)
    rd.mkdir(parents=True, exist_ok=True)
    (rd / "scene.json").write_text(text, encoding="utf-8")
    _world_files(doc, Path(scene_path).parent, rd, scene_name=Path(scene_path).name)   # a world's constructs; a finish map
    best = st.get("best_round")
    _copy_assets(doc, Path(scene_path).parent, rd,   # its artwork: the packet is built from the checkpoint
                 [e for e in {_round_dir(folder, k) for k in (n - 1, best) if k} if e != rd])
    step(folder, st, "checkpointed", now)
    digest = tiers.critic_hash(doc)
    rng = random.Random(seed if seed is not None else digest)
    _remove(pk_dir)
    refs = []   # the references travel with the packet: a critic opens only its own folder
    for view, ref in critic.parse_references(references):
        if not ref.startswith(("http://", "https://")) and Path(ref).exists():
            dst = Path(pk_dir, "step-1", "references", Path(ref).name)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ref, dst)
            ref = str(dst)
        refs.append((view, ref))
    one = critic.packet(str(rd / "scene.json"), str(pk_dir / "step-1"), ["%s=%s" % vr if vr[0] else vr[1] for vr in refs],
                        request, browser=browser, summary=False, shell_sites=st.get("shell_sites", []))
    sites = _shell_sites(doc, n, st.get("shell_sites", []))
    _localise(pk_dir / "step-1")
    for png in Path(pk_dir, "step-1", "renders").glob("*.png"):  # this version's renders, kept with its checkpoint
        shutil.copyfile(png, rd / png.name)
    _likeness(doc, Path(scene_path).parent, pk_dir / "step-1", rd)
    shutil.rmtree(Path(pk_dir, "step-1", "build"), ignore_errors=True)
    key = None
    if best is not None:
        new_is = rng.choice(("A", "B"))
        key = {"A": "new" if new_is == "A" else "best", "B": "best" if new_is == "A" else "new", "best_round": best,
               "round": n}
        tmp = Path(tempfile.mkdtemp(prefix="construct-pair-"))
        try:
            best_scene = _round_dir(folder, best) / "scene.json"
            best_doc, _ = diagnose.parse_text(best_scene.read_text(encoding="utf-8"))
            has = critic.views_of(best_doc) if best_doc is not None else set(critic.VIEWS)
            # a view this version added that the best lacks: the best is rendered without it (the pair is the views
            # both have)
            other = critic.packet(str(best_scene), str(tmp), ["%s=%s" % (v, r) if v else r for v, r in refs
                                                              if v is None or v in has],
                                  request, browser=browser, summary=False, closure=False)
            two = Path(pk_dir, "step-2")
            two.mkdir(parents=True, exist_ok=True)
            views = sorted(({Path(r).name for r in one["renders"]} & {Path(r).name for r in other["renders"]}) - ONE_ONLY)
            old_is = "B" if new_is == "A" else "A"
            for v in views:  # the same picture in other bytes, under a name that says nothing
                tag = "%04x" % rng.getrandbits(16)
                _reencode(Path(pk_dir, "step-1", "renders", v), two / ("%s-%s-%s" % (new_is, tag, v)), rng)
                _reencode(Path(tmp, "renders", v), two / ("%s-%s-%s" % (old_is, tag, v)), rng)
            # the pairs on one sheet (two when many): each row one view, A always left, B always right, labelled
            pair_sheets(two, two / "sheet-AB.png", browser)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        _save(rd, "key.json", key)
    led = ledger(folder)
    shown = [i for i in led["items"] if i["status"] != "known-limit"]
    Path(pk_dir, "step-3").mkdir(parents=True, exist_ok=True)
    _save(Path(pk_dir, "step-3"), LEDGER, {"items": [{k: i[k] for k in ("id", "title", "criterion", "severity", "status")}
                                                     for i in shown]})
    from . import prompts
    pairs = [] if key is None else views
    sheet_ab = Path(pk_dir, "step-2", "sheet-AB.png")
    more_ab = sorted(Path(pk_dir, "step-2").glob("sheet-AB-*.png"))
    Path(pk_dir, "packet.md").write_text(prompts.build()["round.md"] + "\n## This packet\n\n- scene_sha256 `%s`\n"
                                          "- part 1: step-1/packet.md (this version alone; the references are in "
                                          "step-1/references/)\n- part 2: %s\n"
                                          "- part 3: step-3/ledger.json (%d items)\n" % (
                                              digest, "step-2/: A-*.png and B-*.png, the same views (%s)%s" % (
                                                  ", ".join(pairs), "; all of them in step-2/sheet-AB.png%s, one view "
                                                  "a row, A in the left column, B in the right" % "".join(
                                                      " and step-2/" + m.name for m in more_ab)
                                                  if sheet_ab.is_file() else "")
                                              if pairs else "none: this is the first version, leave `pairwise` out",
                                              len(shown)), encoding="utf-8")
    if compact:
        _compact_packet(pk_dir, digest, pairs, shown, browser)
    st = state(folder)
    if sites is not None:
        st["shell_sites"] = sites
    st["packet"] = str(pk_dir)
    st["packet_sha256"] = _seal(pk_dir)   # sealed: `record` refuses an answer if it changed
    st.pop("packet_temp", None)   # kept after its answer is recorded (packets of older runs were in the temp folder)
    step(folder, st, "packet", now)
    st["packet_at"] = st["last_step_at"]
    _save(folder, STATE, st)
    return pk_dir, key


def _likeness(doc, base, one, rd):
    """The likeness gate's measure for this version (stage 2): `compare` for each traced view, its overlay and the
    picture traced beside it in step-1/likeness/, a section in step-1/packet.md asking the critic for silhouette
    defects against it, and the numbers in the round's likeness.json (read by `record`)."""
    from . import compare as compare_mod
    try:
        rows, skipped = compare_mod.likeness(doc, base)
    except Exception as exc:   # the measure never stops a round: it is said instead
        rows, skipped = [], ["the comparison could not be made: %s" % exc]
    if not rows and not skipped:
        return None
    lk = one / "likeness"
    lines = ["", "## Likeness: the outline against its trace", "",
             "Each traced view's overlay: the reference amber, this version violet, where they agree white. Name every "
             "silhouette defect where the colours show (criterion silhouette: a horn too short, a waist too shallow, a "
             "corner the reference does not have), as defects in part 1. The masterpiece mark: %s." % compare_mod.mark_text(), ""]
    views = []
    for r in rows:
        lk.mkdir(parents=True, exist_ok=True)
        (lk / ("%s-overlay.png" % r["view"])).write_bytes(r["overlay"])
        ref = None
        if r["photo"] is not None:
            ref = "%s-reference%s" % (r["view"], Path(r["photo"]).suffix.lower())
            shutil.copyfile(r["photo"], lk / ref)
        lines.append("- %s: `likeness/%s-overlay.png`%s; IoU %.3f, outline distance %.2f%% (%s)" % (
            r["view"], r["view"], (", the picture traced `likeness/%s`" % ref) if ref else "", r["iou"], r["edge"] * 100,
            "meets the mark" if r["mark"] else ("below the mark" if r["mark"] is False else "no mark set")))
        views.append({k: r[k] for k in ("view", "trace", "iou", "edge", "edge_p95", "mark")})
    lines += ["- not compared: %s" % s for s in skipped]
    md = one / "packet.md"
    if md.is_file():
        md.write_text(md.read_text(encoding="utf-8").rstrip("\n") + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    doc_out = {"views": views, "skipped": skipped, "mark": (list(compare_mod.MASTERPIECE_MARK) if compare_mod.MASTERPIECE_MARK else None)}
    _save(rd, "likeness.json", doc_out)
    return doc_out


def _outline_lock(st, views):
    """What the round lost against the outline lock (the best numbers of the rounds that met the mark), or []."""
    from . import compare as compare_mod
    if compare_mod.LOCK_IOU is None:   # no lock until its tolerances are derived from tests
        return []
    lock, out = st.get("likeness_lock") or {}, []
    for v in views:
        best = lock.get(v["view"])
        if not best:
            continue
        if v["iou"] < best["iou"] - compare_mod.LOCK_IOU:
            out.append("%s IoU %.3f against %.3f" % (v["view"], v["iou"], best["iou"]))
        if v["edge"] > best["edge"] + compare_mod.LOCK_EDGE:
            out.append("%s outline distance %.2f%% against %.2f%%" % (v["view"], v["edge"] * 100, best["edge"] * 100))
    return out


def _reencode(src, dst, rng):
    """The same picture in different bytes: the IDAT stream recompressed at another level, plus a
    random comment chunk, so a byte comparison cannot tell which pair image is a step-1 render."""
    import struct
    data = Path(src).read_bytes()
    out, i, idat = bytearray(data[:8]), 8, bytearray()
    chunks = []
    while i < len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        kind, body = data[i + 4:i + 8], data[i + 8:i + 8 + n]
        i += 12 + n
        if kind == b"IDAT":
            idat += body
            if not chunks or chunks[-1][0] != b"IDAT":
                chunks.append((b"IDAT", None))
        else:
            chunks.append((kind, body))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    raw = zlib.decompress(bytes(idat))
    for kind, body in chunks:
        if kind == b"IDAT":
            out += chunk(b"tEXt", b"Comment\x00" + ("%016x" % rng.getrandbits(64)).encode())
            out += chunk(b"IDAT", zlib.compress(raw, rng.choice((1, 2, 3, 4, 5, 7, 8))))
        else:
            out += chunk(kind, body)
    Path(dst).write_bytes(bytes(out))


def _localise(step_dir):
    """The critic packet's reference paths, relative to its own folder and written with `/` (on Windows too, where
    the folder's path uses `\\`, escaped again in packet.json)."""
    seps = sorted({"/", os.sep})

    def forms(t, json_text):   # as written, and as JSON writes it (either way it escapes non-ASCII)
        return sorted({t, json.dumps(t)[1:-1], json.dumps(t, ensure_ascii=False)[1:-1]} if json_text else {t},
                      key=len, reverse=True)
    for name in ("packet.md", "packet.json"):
        p = Path(step_dir, name)
        if p.exists():
            s = p.read_text(encoding="utf-8")
            for base in (str(Path(step_dir).resolve()), str(step_dir)):
                for sep in seps:
                    for f in forms(base + sep, name.endswith(".json")):
                        s = s.replace(f, "")
            for sep in seps:
                for f in forms("references" + sep, name.endswith(".json")):
                    s = s.replace(f, "references/")
            p.write_text(s, encoding="utf-8")


# ---------------------------------------------------------------------------- the answer

# an extra key named like these would read as a second judgement beside the validated one: refused, never a note
JUDGEMENT = {"winner", "verdict", "vote", "votes", "preferred", "preference", "choice", "better", "result", "outcome",
             "score", "scores", "severity", "status", "rank", "grade", "pairwise", "criteria"}
NOTE_MAX = 8000   # characters of one note (its JSON)


def notes(obj, allowed, where, c):
    """`obj` without the critic's own extra keys, which stay in the answer as written and are never read: a note
    never changes a score, a winner, a ledger result or any validated field (Prague: `pairwise.evidence_scope`,
    `evidence_notes` and `inspection` stalled a loop when refused). Refused instead, on `c`: an extra key that
    looks like a mistyped field (`winer`), one named like a judgement (`verdict` where a winner is the judgement),
    and one longer than NOTE_MAX. A key that extends a field's name (`evidence_scope`) is a note."""
    import difflib
    if not isinstance(obj, dict):
        return obj
    clean = {}
    for k, v in obj.items():
        if k in allowed:
            clean[k] = v
            continue
        name = str(k).lower()
        bare = "".join(ch for ch in name if ch.isalpha())
        one = bare[:-3] + "y" if bare.endswith("ies") else bare[:-1] if bare.endswith("s") else bare   # one of many
        typo = next((a for a in sorted(allowed) if a not in name
                     and difflib.SequenceMatcher(None, name, a).ratio() >= 0.8), None)
        if bare in JUDGEMENT or one in JUDGEMENT:
            c.err(where, "unknown key %r: it would read as a second judgement beside the validated fields" % k,
                  "unknown-key", "Remove %r; the judgement goes in %s." % (k, ", ".join(sorted(allowed))))
        elif typo:
            c.err(where, "unknown key %r (did you mean %r?)" % (k, typo), "unknown-key",
                  "Name it %r, or give the note a name of its own." % typo)
        elif len(json.dumps(v, ensure_ascii=False)) > NOTE_MAX:
            c.err("%s.%s" % (where, k), "a note of at most %d characters" % NOTE_MAX, "type")
    return clean


def _critique(answer, c=None):
    """The answer's critique without the critic's own extra keys at any level (an "assessment_basis", a defect's
    "evidence", say): informational, kept in the round's answer, never read. The fields that matter are validated
    as strictly as ever."""
    from . import critic, scene as scene_mod
    c = c if c is not None else scene_mod._Check()
    crit = answer.get("critique") if isinstance(answer, dict) else None
    if not isinstance(crit, dict):
        return crit
    out = notes(crit, critic.KEYS, "critique", c)
    if isinstance(out.get("scores"), dict):
        out["scores"] = notes(out["scores"], set(tiers.CRITERIA), "critique.scores", c)
    if isinstance(out.get("checklist"), list):
        out["checklist"] = [notes(x, {"feature", "present", "quality", "comment"}, "critique.checklist[%d]" % i, c)
                            for i, x in enumerate(out["checklist"])]
    if isinstance(out.get("defects"), list):
        out["defects"] = [notes(x, {"rank", "severity", "criterion", "parts", "view", "problem", "fix"},
                                "critique.defects[%d]" % i, c) for i, x in enumerate(out["defects"])]
    return out


def validate(doc, first=False, ids=()):
    from . import critic, scene as scene_mod
    c = scene_mod._Check()
    keys = {"format", "version", "scene_sha256", "critique", "pairwise", "reconcile", "model"}
    if not c.keys(notes(doc, keys, "scene", c), keys, {"format", "version", "scene_sha256", "critique", "reconcile"} |
                  (set() if first else {"pairwise"}), "scene"):
        return c.items
    if doc.get("format") != ANSWER:
        c.err("scene.format", "must be %r" % ANSWER, "choice")
    crit = _critique(doc, c)
    items = list(c.items) + [dict(i, where="critique." + i["where"]) for i in critic.validate_items(crit)]
    c = scene_mod._Check()
    PW = {"winner", "criteria", "differences", "reasons", "evidence", "summary", "notes"}
    pw = notes(doc.get("pairwise"), PW, "pairwise", c) if doc.get("pairwise") is not None else None
    # a critic's own notes beside the verdict (evidence, a summary, any key of its own) are kept, not refused
    if pw is not None and c.keys(pw, PW,
                                 {"winner", "criteria", "differences"},
                                 "pairwise"):
        c.choice(pw.get("winner"), ("A", "B", "same"), "pairwise.winner")   # a tie keeps the best: the round did not beat it
        if c.keys(pw.get("criteria"), set(tiers.CRITERIA), set(tiers.CRITERIA), "pairwise.criteria"):
            for k, v in pw["criteria"].items():
                c.choice(v, ("A", "B", "same"), "pairwise.criteria." + k)
        for i, d in enumerate(pw.get("differences") if isinstance(pw.get("differences"), list) else []):
            w = "pairwise.differences[%d]" % i
            DIFF = {"better", "criterion", "parts", "evidence", "notes"}
            if c.keys(notes(d, DIFF, w, c), DIFF, {"better", "evidence"}, w):
                c.choice(d.get("better"), ("A", "B"), w + ".better")
                if "criterion" in d:
                    c.choice(d["criterion"], tiers.CRITERIA, w + ".criterion")
                c.text(d.get("evidence"), w + ".evidence", 2000)
    RC = {"items", "new", "limits"}
    rc = notes(doc.get("reconcile"), RC, "reconcile", c)
    if c.keys(rc, RC, {"items", "new"}, "reconcile"):
        seen = set()
        for i, it in enumerate(rc["items"] if isinstance(rc["items"], list) else []):
            w = "reconcile.items[%d]" % i
            ITEM = {"id", "status", "evidence", "notes"}
            if c.keys(notes(it, ITEM, w, c), ITEM, {"id", "status"}, w):
                c.choice(it.get("status"), ("fixed", "open", "regressed", "inexpressible"), w + ".status")
                if it.get("id") not in ids:
                    c.err(w + ".id", "not an open item of the packet's ledger", "choice")
                seen.add(it.get("id"))
        missing = [i for i in ids if i not in seen]
        if missing:
            c.err("reconcile.items", "judge every ledger item of the packet: missing %s" % ", ".join(missing), "rule")
        n = len(doc["critique"].get("defects", [])) if isinstance(doc.get("critique"), dict) else 0
        if not (isinstance(rc["new"], list) and all(isinstance(r, int) and 1 <= r <= max(n, 0) for r in rc["new"])):
            c.err("reconcile.new", "the ranks (1..%d) of the part-1 defects that are genuinely new" % n, "type")
        if "limits" in rc and not (isinstance(rc["limits"], dict) and all(
                str(r).isdigit() and v in {m["id"] for m in MEDIUM} for r, v in rc["limits"].items())):
            c.err("reconcile.limits", "expected {rank: \"L1\"|\"L2\"|\"L3\"}", "type")
    return items + c.items


def _hash_slip(got, want):
    """A copied hash with characters dropped or a few mistyped: at least 48 of the 64, in order."""
    if not (48 <= len(got) <= 64 and all(ch in "0123456789abcdef" for ch in got.lower())):
        return False
    got = got.lower()
    if len(got) == len(want):
        return sum(a != b for a, b in zip(got, want)) <= 4
    it = iter(want)
    return all(ch in it for ch in got)


def _new_id(led):
    return "D%d" % (1 + max([int(i["id"][1:]) for i in led["items"] if i["id"].startswith("D") and i["id"][1:].isdigit()]
                            or [0]))


def _sorted(items):
    order = {"regressed": 0, "open": 1, "fixed": 2, "known-limit": 3}
    return sorted(items, key=lambda i: (order[i["status"]], SEVERITY.get(i["severity"], 3), i["first_round"]))


def _shell_sites(doc, n, earlier):
    """The gaps shell closure finds in this version, added to those found before (each kept with the round it was
    first seen in), so every later packet looks at them again; None when shell closure does not read this scene."""
    from . import params, scene as scene_mod, shell
    try:
        sc = params.expand(doc) if params.is_params(doc) else doc
        if sc.get("format") not in scene_mod.FORMATS:
            return None
        res = shell.cached(sc)
    except (ValueError, KeyError, TypeError, scene_mod.SceneError):
        return None
    out = list(earlier)
    for s in res["leaks"] + res.get("courts", []):
        if not shell.same_site(s, out):
            out.append({"round": n, "period": s.get("period"), "at": s["at"], "box": s["box"], "best": s["best"],
                        "left": s.get("left"), "right": s.get("right")})
    return out[-24:]


SHELL_ITEM = "shell"   # the ledger item shell closure keeps (one, updated each round)


def shell_mod_describe(gap):
    from . import shell
    return shell.describe(gap)


def _shell_gate(rd):
    """The undeclared gaps in the shell of the judged version (checkpoints/round-NN/scene.json), as shell.check
    lists them; [] when it is closed; None when it is not a construct shell closure reads (a world's members are checked
    by its own check) or could not be read."""
    from . import params, scene as scene_mod, shell
    try:
        doc = json.loads(Path(rd, "scene.json").read_text(encoding="utf-8"))
        doc = params.expand(doc) if params.is_params(doc) else doc
        if doc.get("format") not in scene_mod.FORMATS:
            return None
        res = shell.cached(doc)
    except (OSError, ValueError, KeyError, TypeError, scene_mod.SceneError):
        return None
    return list(res["leaks"]) + list(res.get("courts", [])) + [{"more": res["more"]}] * bool(res.get("more"))


AUDIT_ITEM = "audit"   # the ledger item the audit's errors keep (one, updated each round)


def _audit_gate(rd):
    """The audit's errors in the judged version (a part floating, a roof on nothing: what `construct check` fails
    on), as [{"code", "path", "message"}]; [] when it passes; None when it is not a construct the audit reads."""
    from . import diagnose, params, scene as scene_mod
    try:
        doc = json.loads(Path(rd, "scene.json").read_text(encoding="utf-8"))
        doc = params.expand(doc) if params.is_params(doc) else doc
        if doc.get("format") not in scene_mod.FORMATS:
            return None
        rep = diagnose.diagnose(doc)
    except (OSError, ValueError, KeyError, TypeError, scene_mod.SceneError):
        return None
    out = []
    for d in rep["diagnostics"]:
        if d["severity"] == "error":
            m = re.search(r"parts\[(\d+)\]", d["path"])
            k = int(m.group(1)) if m else -1
            part = doc["parts"][k].get("id") if 0 <= k < len(doc.get("parts") or []) and \
                isinstance(doc["parts"][k], dict) else None
            out.append({"code": d["code"], "path": d["path"], "message": d["message"], "part": part})
    return out


def _audit_text(errors):
    return "%d audit error%s (%s)" % (len(errors), "" if len(errors) == 1 else "s", "; ".join(
        "%s %s: %s" % (e["code"], e["path"], e["message"][:140]) for e in errors[:3]))


def _audit_item(led, n, errors, judged):
    """Keep the ledger's audit item: open (critical) with the errors the judged version has, fixed once a kept version
    has none. Returns a ledger line ("+id" when added), or None."""
    item = next((i for i in led["items"] if i.get("source") == AUDIT_ITEM), None)
    if not errors:
        if item and judged and item["status"] != "fixed":
            item["status"] = "fixed"
            item["history"].append("r%02d fixed: the audit finds no error" % n)
            return "%s -> fixed (audit passes)" % item["id"]
        return None
    title = ("the audit fails: %s (`construct check` lists them)" % _audit_text(errors))[:600]
    parts = sorted({e["part"] for e in errors if e.get("part")})[:12]
    fix = "answer each error `construct check` gives (a part that floats is set on what holds it); a round is never " \
          "kept while one is open"
    if item is None:
        item = {"id": _new_id(led), "title": title, "criterion": "assembly", "severity": "critical", "parts": parts,
                "fix": fix, "first_round": n, "status": "open", "rounds_attempted": 0, "source": AUDIT_ITEM,
                "history": ["r%02d new (audit): %s" % (n, title[:200])]}
        led["items"].append(item)
        return "+" + item["id"]
    before = item["status"]
    item.update({"title": title, "parts": parts, "status": "open" if before != "regressed" else before})
    if before == "fixed":
        item["status"] = "regressed"
    item["history"].append("r%02d audit: %s" % (n, _audit_text(errors)[:200]))
    return "%s %s -> %s" % (item["id"], before, item["status"]) if item["status"] != before else None


def _held(gaps, errors):
    """Why a version is never kept (the gaps in its shell, the audit's errors), or None."""
    why = []
    if errors:
        why.append(_audit_text(errors))
    if gaps:
        rows = [g for g in gaps if "more" not in g]
        k = len(rows) + sum(g["more"] for g in gaps if "more" in g)
        why.append("%d gap%s in its shell the outside sees into (%s)" % (k, "" if k == 1 else "s", "; ".join(
            shell_mod_describe(g) for g in rows[:2])))
    return "; ".join(why) or None


def _shell_item(led, n, gaps, judged):
    """Keep the ledger's shell item: open with the gaps the version shows (critical: the outside sees in), fixed
    once a kept version has none. Returns a ledger line ("+id" when added), or None."""
    from . import shell
    item = next((i for i in led["items"] if i.get("source") == SHELL_ITEM), None)
    rows = [g for g in gaps if "more" not in g]
    more = sum(g["more"] for g in gaps if "more" in g)
    if not gaps:
        if item and judged and item["status"] != "fixed":
            item["status"] = "fixed"
            item["history"].append("r%02d fixed: shell closure finds no gap" % n)
            return "%s -> fixed (shell closed)" % item["id"]
        return None
    title = ("the outside sees in through %d gap%s in the shell: %s%s" % (
        len(rows) + more, "" if len(rows) + more == 1 else "s", "; ".join(shell.describe(g) for g in rows[:2]),
        " (`construct check` lists them all)" if len(rows) + more > 2 else ""))[:600]
    parts = sorted({p for g in rows for p in (g.get("left"), g.get("right")) if p})[:12]
    fix = "close each gap (walls, roofs, cornices that meet, a piece that fills it, or glass), or declare a real " \
          "opening with \"opening\" on the part that frames it; shell closure is measured, a reason does not answer it"
    if item is None:
        item = {"id": _new_id(led), "title": title, "criterion": "identity", "severity": "critical", "parts": parts,
                "fix": fix, "first_round": n, "status": "open", "rounds_attempted": 0, "source": SHELL_ITEM,
                "history": ["r%02d new (shell closure): %s" % (n, title[:200])]}
        led["items"].append(item)
        return "+" + item["id"]
    before = item["status"]
    item.update({"title": title, "parts": parts, "status": "open" if before != "regressed" else before})
    if before == "fixed":
        item["status"] = "regressed"
    item["history"].append("r%02d shell closure: %d gap%s" % (n, len(rows) + more, "" if len(rows) + more == 1 else "s"))
    return "%s %s -> %s" % (item["id"], before, item["status"]) if item["status"] != before else None


def _checked(folder, answer):
    """Every check `record` makes of an answer before it writes anything (`record --dry-run` makes them alone).
    Returns (state, round, checkpoint folder, scene, ledger, key, sealed hash, hash slip)."""
    st = state(folder)
    if st["status"] != "running":
        raise RoundsError("the run has stopped (%s)" % st.get("stop", st["status"]))
    n = st["round"]
    rd = _round_dir(folder, n)
    if not (rd / "scene.json").exists():
        raise RoundsError("round %d is not checked in: `construct rounds packet` first" % n)
    if st.get("step") != "packet" and any(u.get("round") == n for u in st.get("unjudged", [])):
        raise RoundsError("round %d's packet was closed unjudged by `rounds stop`: make the round's packet again "
                          "(`construct rounds packet`)" % n)
    sealed = st.get("packet_sha256")
    if not sealed:
        # a packet made by hand (md files, no renders, no all-around sheet: the machiya fault test, 6 Dec 2026) is
        # not a round: a critic judges only what `rounds packet` wrote and sealed
        raise RoundsError("round %d has no packet made by `construct rounds packet` (the run holds no seal for it): a "
                          "critic judges only a sealed packet. Make the round's packet (`construct rounds packet`) and "
                          "give it to a fresh critic" % n)
    if sealed and "%d:%s" % (n, sealed) in st.get("answered", []):
        raise RoundsError("this packet's answer is recorded: a blind verdict is not rewritten. A new answer needs a "
                          "new packet (`construct rounds packet`)")
    if sealed and (not Path(st.get("packet", "")).is_dir() or _digest(st["packet"]) != sealed):
        raise RoundsError("the packet changed (or is gone) after it was written: the critic must judge what the "
                          "packet held. Make the round's packet again and give it to a fresh critic")
    doc = json.loads((rd / "scene.json").read_text(encoding="utf-8"))
    led = ledger(folder)
    ids = [i["id"] for i in led["items"] if i["status"] != "known-limit"]
    key = _load(rd, "key.json", None)
    # a critic that copied the 64-character scene hash with a slip (a run of characters dropped) judged this packet
    # all the same when the packet's seal holds: its judgement stands and the hash is written as it should be
    want, slip = tiers.critic_hash(doc), False
    if sealed and isinstance(answer, dict):
        for holder in (answer, answer.get("critique") if isinstance(answer.get("critique"), dict) else {}):
            got = holder.get("scene_sha256")
            if isinstance(got, str) and got != want and _hash_slip(got, want):
                holder["scene_sha256"], slip = want, True
    items = validate(answer, first=key is None, ids=ids)
    if items:
        from . import scene as scene_mod
        raise RoundsError("not a valid round answer:\n" + "\n".join("%s: %s" % (scene_mod.named(i["where"], "answer"), i["message"])
                                                                     for i in items))
    if answer["scene_sha256"] != tiers.critic_hash(doc):
        raise RoundsError("the answer is for another version: make the round's packet again")
    return st, n, rd, doc, led, key, sealed, slip


def check(folder, answer):
    """`rounds record --dry-run`: the answer checked exactly as `record` checks it; nothing is written. Raises
    RoundsError with every problem; returns a line saying it would be accepted (never the verdict: the pair stays
    blind until it is recorded)."""
    answer = json.loads(json.dumps(answer))
    st, n, rd, _, _, key, _, slip = _checked(folder, answer)
    vote = vote_contradiction(answer)
    if vote and n not in st.get("vote_returned", []):
        raise RoundsError("record would send this answer back once: " + vote)
    # the gates record runs on the judged version (the machiya and pagoda tests, 6 Dec 2026: a dry run that skipped
    # them said a leaky round would be accepted)
    held = _held(_shell_gate(rd), _audit_gate(rd))
    lk = _load(rd, "likeness.json", None) or {}
    locked = _outline_lock(st, lk.get("views") or []) if key is not None else []
    text = "the answer is valid: `rounds record` would record it for round %d%s" % (
        n, "; its scene hash has a slip, which record corrects" if slip else "")
    if key is None and held:
        text += (", as the baseline (the first version stands), but the baseline is NOT CLEAN: %s; they would open "
                 "critical items in the ledger, and no later round is kept until they are closed" % held)
    elif held:
        text += (", but it would NOT keep this version, whatever the critic picked: %s (round %d stays the best)" % (
            held, st["best_round"]))
    elif locked:
        text += (", but it would not keep this version even if the critic picked it: the outline lock (%s)" %
                 "; ".join(locked))
    return text + " (dry run: nothing written)"


def record(folder, answer, scene_path=None, model=None, now=None, compact=True, critic_session=None, critic_model=None):
    """See below; the critic's model (named with the stop, and for --confirm-family) is `model` (a direct call), the answer's own
    "model", or `critic_model`."""
    return _record(folder, answer, scene_path, model, now, compact, critic_session, critic_model)


def _record(folder, answer, scene_path=None, model=None, now=None, compact=True, critic_session=None, critic_model=None):
    """Judge the round from the critic's answer; returns the round's summary dict. With `compact` (the default),
    renders stay for at most three rounds: the best whole, the newest recorded as small previews, one not yet recorded
    untouched; every other round's images go (compact.py: every text file, scene, answer and reference stays as it
    is, and a round's scene draws its pictures again)."""
    from . import critic
    st, n, rd, doc, led, key, sealed, slip = _checked(folder, answer)
    vote = vote_contradiction(answer)
    if vote and n not in st.get("vote_returned", []):   # sent back once, like any rejected answer
        st.setdefault("vote_returned", []).append(n)
        _save(folder, STATE, st)
        raise RoundsError("sent back once: %s. Relay only this message to the same critic; an answer that keeps the "
                          "same vote is then recorded as given, the contradiction noted in the log" % vote)
    if sealed:
        st.setdefault("answered", []).append("%d:%s" % (n, sealed))
    if (rd / "round.json").exists():
        os.chmod(rd / "round.json", stat.S_IWRITE | stat.S_IREAD)
    _save(rd, "round.json", answer)
    os.chmod(rd / "round.json", stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    answered = hashlib.sha256((rd / "round.json").read_bytes()).hexdigest()
    # the critic's wait is not the author's time: packet to record, measured from the activity in
    # the run and the packet folders, without idle stretches
    now = time.time() if now is None else now
    since = st.get("packet_at", now)
    st.pop("paused", None)
    extra = [Path(st["packet"])] if st.get("packet") else []
    critic_s = _worked(since, now, _activity([folder] + extra, since, now))
    if st.pop("packet_temp", False):   # its renders are kept with the checkpoint: the packet itself is spent
        _remove(st.pop("packet"))
    st["critic_seconds"] = round(st.get("critic_seconds", 0.0) + critic_s, 1)
    st["last_step_at"] = now
    crit = _critique(answer)
    worked = sorted({c["ledger"] for c in st["changes"]} - {"draft"})
    if key is None:  # the first version stands
        won, improvements, regressions = True, [], []
    else:
        new = "A" if key["A"] == "new" else "B"
        won = answer["pairwise"]["winner"] == new
        diffs = answer["pairwise"]["differences"]
        improvements = [d for d in diffs if d["better"] == new]
        regressions = [d for d in diffs if d["better"] != new]
    lk = _load(rd, "likeness.json", None) or {}
    lk_views = lk.get("views") or []
    locked = _outline_lock(st, lk_views) if won and key is not None else []
    if locked:   # detail rounds must not undo the shape: the critic's pick is recorded, the best stays
        won = False
    gaps = _shell_gate(rd)   # gaps in the shell the outside sees into, on the judged version (shell.py)
    errors = _audit_gate(rd)   # and the audit's errors (what `construct check` fails on)
    shell_held = bool(gaps) and won and key is not None
    audit_held = bool(errors) and won and key is not None
    if shell_held or audit_held:   # never kept while the outside sees in or the audit fails: the best stays, they lead
        won = False                # the ledger
    byid = {i["id"]: i for i in led["items"]}
    line = []
    for it in answer["reconcile"]["items"]:
        item = byid[it["id"]]
        before = item["status"]
        if won:  # a lost round is reverted: its verdicts are about a version that is gone
            item["status"] = {"fixed": "fixed", "open": "open", "regressed": "regressed",
                              "inexpressible": "known-limit"}[it["status"]]
            if it["status"] == "inexpressible":
                item["reason"] = "the critic: the tools cannot express it (%s)" % it.get("evidence", "")[:160]
        if won and it["id"] in worked:
            item["rounds_attempted"] = item.get("rounds_attempted", 0) + 1
            if it["status"] == "open":
                item["no_progress"] = item.get("no_progress", 0) + 1
                if item["no_progress"] >= KNOWN_LIMIT:
                    item["status"] = "known-limit"
                    item["reason"] = "%d kept rounds attempted it without progress" % item["no_progress"]
            else:
                item["no_progress"] = 0
        item["history"].append("r%02d %s%s: %s" % (n, it["status"], "" if won else " (round reverted)",
                                                   it.get("evidence", "")[:200]))
        if item["status"] != before:
            line.append("%s %s -> %s" % (item["id"], before, item["status"]))
    added, medium = [], []
    if won:
        defects = crit.get("defects", [])
        said_limit = {int(r): v for r, v in answer["reconcile"].get("limits", {}).items()}
        first = key is None and not [i for i in led["items"] if not i.get("medium")]
        for rank in (range(1, len(defects) + 1) if first else answer["reconcile"]["new"]):
            d = defects[rank - 1]
            if said_limit.get(rank):  # the critic's own word that it asks for the medium's limit
                medium.append("%s (%s)" % (said_limit[rank], d["problem"][:80]))
                continue
            nid = _new_id(led)
            led["items"].append({"id": nid, "title": d["problem"][:200], "criterion": d.get("criterion", "identity"),
                                 "severity": d["severity"], "parts": d.get("parts", []), "fix": d["fix"][:300],
                                 "first_round": n, "status": "open", "rounds_attempted": 0,
                                 "history": ["r%02d new: %s" % (n, d["problem"][:200])]})
            added.append(nid)
        for d in regressions:  # repair, don't revert: the local regression leads the next round
            nid = _new_id(led)
            led["items"].append({"id": nid, "title": "regressed: " + d["evidence"][:190],
                                 "criterion": d.get("criterion", "identity"), "severity": "major",
                                 "parts": d.get("parts", []), "fix": "repair this regression, keep the round's gains",
                                 "first_round": n, "status": "regressed", "rounds_attempted": 0,
                                 "history": ["r%02d regressed against round %d: %s" % (n, key["best_round"], d["evidence"][:200])]})
            added.append(nid)
    if gaps is not None:
        shell_line = _shell_item(led, n, gaps, won or key is None)
        if shell_line:
            (added if shell_line.startswith("+") else line).append(shell_line.lstrip("+"))
    if errors is not None:
        audit_line = _audit_item(led, n, errors, won or key is None)
        if audit_line:
            (added if audit_line.startswith("+") else line).append(audit_line.lstrip("+"))
    led["items"] = _sorted(led["items"])
    _save(folder, LEDGER, led)
    started = st.get("round_started_active", 0.0)
    minutes = round((st["active_seconds"] - started) / 60, 1)
    scores = crit["scores"]
    prev = next((h for h in reversed(st["history"]) if h["kept"]), None)
    moved = {}
    for k in tiers.CRITERIA:  # a score change with no defect added or fixed for its criterion is no change
        if prev and scores[k] != prev["scores"][k]:
            evidence = any(i["criterion"] == k and (i["id"] in added or any(h.startswith("r%02d fixed" % n) for h in i["history"]))
                           for i in led["items"])
            moved[k] = "%d->%d%s" % (prev["scores"][k], scores[k], "" if evidence else " (noise: no defect added or fixed)")
    if won:
        st["best_round"] = n
        st["no_gain"] = 0
        restored = None
    else:
        st["no_gain"] = st.get("no_gain", 0) + 1
        restored = st["best_round"]  # the working scene goes back to the best version (below)
    top = [d["problem"][:160] for d in sorted(crit.get("defects", []), key=lambda d: (SEVERITY[d["severity"]], d["rank"]))[:3]]
    # logged only: finish starts at the first round with no critical or major silhouette,
    # proportions or identity item open; would a FINISH_CAP-round finish cap stop the run here?
    likeness = ["%s %s %s" % (i["id"], i["severity"], i["criterion"]) for i in led["items"]
                if i["status"] in ("open", "regressed") and i.get("criterion") in LIKENESS
                and i.get("severity") in ("critical", "major") and not i.get("medium")]
    if not likeness and st.get("finish_from") is None:
        st["finish_from"] = n
    if st.get("finish_from") is None:
        cap = "finish not started (%s open)" % "; ".join(likeness[:3])
    else:
        k = n - st["finish_from"] + 1
        cap = "finish round %d (finish from round %d): a %d-round finish cap would %s" % (
            k, st["finish_from"], FINISH_CAP, "stop here" if k == FINISH_CAP else "have stopped at round %d" % (
                st["finish_from"] + FINISH_CAP - 1) if k > FINISH_CAP else "not stop yet")
    entry = {"round": n, "kept": won, "baseline": key is None, "minutes": minutes,
             "critic_minutes": round(critic_s / 60, 1), "finish_cap": cap, "medium": medium,
             "active_minutes": round(st["active_seconds"] / 60, 1), "scores": scores, "verdict": crit["verdict"],
             "against": None if key is None else key["best_round"], "changes": st["changes"], "requests": top,
             "tie": key is not None and answer["pairwise"]["winner"] == "same", "hash_slip": slip,
             "improvements": [d["evidence"][:160] for d in improvements][:4],
             "regressions": [d["evidence"][:160] for d in regressions][:4], "ledger": line, "added": added,
             "vote_contradiction": vote,
             "critic_model": model or (answer.get("model") if isinstance(answer.get("model"), str) else None) or critic_model,
             "moved": moved, "answer_sha256": answered}
    if lk_views or lk.get("skipped"):
        entry["likeness"] = lk_views
        if lk.get("skipped"):
            entry["likeness_skipped"] = lk["skipped"]
    if locked:
        entry["outline_lock"] = "the critic preferred it, but it loses against the outline lock (%s): round %d stays " \
                                "the best" % ("; ".join(locked), st["best_round"])
    if shell_held:
        entry["shell_held"] = True
    if audit_held:
        entry["audit_held"] = True
    if errors:
        entry["audit"] = _audit_text(errors) + (": not kept, round %d stays the best" % st["best_round"]
                                                if audit_held else "")
    if key is None and (gaps or errors):   # the first version stands (there is nothing to go back to), but not clean
        entry["unclean"] = ("the baseline is not clean: %s. They are open critical items in the ledger, and no later "
                            "round is kept until they are closed" % _held(gaps, errors))
    if gaps:
        entry["shell"] = ("%d gap%s in the shell the outside sees into (%s)%s" % (
            len(gaps), "" if len(gaps) == 1 else "s", "; ".join(shell_mod_describe(g) for g in gaps[:3]),
            ": not kept, round %d stays the best" % st["best_round"] if shell_held else
            ": the first version stands, the gaps lead the ledger" if key is None else ""))
    if won and lk_views and all(v["mark"] for v in lk_views):   # the outline lock holds the best numbers met
        lock = st.setdefault("likeness_lock", {})
        for v in lk_views:
            old = lock.get(v["view"])
            lock[v["view"]] = {"iou": max(v["iou"], old["iou"]) if old else v["iou"],
                               "edge": min(v["edge"], old["edge"]) if old else v["edge"], "round": n}
    picked_new = key is not None and answer["pairwise"]["winner"] == ("A" if key["A"] == "new" else "B")
    if not won and key is not None and not picked_new:   # the pick and the scores disagree: the loser scored higher
        best = next((h for h in st["history"] if h["round"] == st["best_round"]), None)
        if best and sum(scores.values()) >= sum(best["scores"].values()) + 2 and \
                all(scores[k] >= best["scores"][k] for k in FLOOR_AXES):
            entry["contradiction"] = "scored %d against round %d's %d, no major axis lower, yet lost the pick" % (
                sum(scores.values()), st["best_round"], sum(best["scores"].values()))
            st["contradictions"] = st.get("contradictions", 0) + 1
    st["history"].append(entry)
    stop = None
    floor = _floor(st, led) if st["tier"] in FLOOR_TIERS else None
    if floor:
        entry["floor"] = floor
    quality = all(v == 3 for v in scores.values())   # 1.3's rule: the floor holds back only the no-gain stop
    if quality and lk_views and any(v["mark"] is False for v in lk_views):   # a masterpiece meets the likeness mark
        from . import compare as compare_mod
        quality = False
        entry["likeness_gate"] = "every criterion at 3, but the likeness mark (%s) is not met: %s" % (
            compare_mod.mark_text(), "; ".join("%s IoU %.3f, outline %.2f%%" % (v["view"], v["iou"], v["edge"] * 100)
                                               for v in lk_views if not v["mark"]))
    if quality and (gaps or errors):   # never a clean stop while the outside sees in or the audit fails
        quality = False
        entry["gate"] = "every criterion at 3, but not a quality stop yet: %s" % "; ".join(
            x for x in (entry.get("audit"), entry.get("shell")) if x)
        st["gate"] = {"round": n, "text": entry["gate"]}
    gate = _solid_view_gate(folder, rd) if quality else None
    if gate:   # every criterion at 3, but what the solid view shows is not answered: the run goes on (finding 51)
        quality = False
        entry["gate"] = gate
        st["gate"] = {"round": n, "text": gate}
    elif quality:
        st.pop("gate", None)
    # The quality stop (the 1.3 rule): a winning all-3 stops the run, whatever the critic's model; the model is named,
    # and a weak or unrecorded one is a warning only. A run started with --confirm-family waits for a critic of another
    # model family first (finding 31); a wait saved by an earlier 1.4 build in a run that did not ask is released.
    optin = bool(st.get("confirm_family"))
    awaiting = st.get("awaiting_confirmation")
    who = entry["critic_model"] or "not recorded"
    strength = tiers.critic_strength(entry["critic_model"])
    if strength != "strong":   # recorded with the round, whatever it scored; never holds the stop back
        entry["critic_strength"] = strength
        entry["critic_note"] = ("the critic's model is not recorded (`rounds record --critic-model <id>` names it)"
                                if strength == "unknown" else "the critic (%s) is a small or free model, on the weak "
                                "list" % who) + ": a warning only, its verdict counts"
    confirmer = optin and awaiting and tiers.confirms(entry["critic_model"], awaiting["families"], st.get("builder_model"))
    if quality and (won or awaiting):
        if confirmer:   # another family agrees: the stop stands
            stop = "every criterion at 3 (critic: %s), confirmed by a critic of another model family (%s)" % (
                awaiting.get("critic", "not recorded"), who)
            st.pop("awaiting_confirmation", None)
        elif optin:   # the run asked for a second family: wait for one
            a = awaiting or {"round": n, "families": [], "critic": who}
            fam = tiers.model_family(entry["critic_model"]) or "unknown"
            if fam not in a["families"]:
                a["families"].append(fam)
            st["awaiting_confirmation"] = a
            entry["awaiting_confirmation"] = ("every criterion at 3 from %s: awaiting a critic of another model family "
                                              "(the run asked for it with --confirm-family) before the run stops" % who)
        else:
            stop = "every criterion at 3 (critic: %s)" % who
            if awaiting:
                st.pop("awaiting_confirmation", None)
                entry["released"] = True
    elif confirmer:   # the confirming critic disagrees: its defects open
        st.pop("awaiting_confirmation", None)
        entry["confirmation"] = "not confirmed by %s (scores below 3): its defects are open and the run goes on" % who
    elif awaiting and not optin:   # a wait from an earlier 1.4 build: released, the run goes on
        st.pop("awaiting_confirmation", None)
        entry["released"] = True
    if stop:
        pass
    elif st["no_gain"] >= NO_GAIN and not floor and not st.get("awaiting_confirmation"):
        stop = "%d rounds in a row did not beat round %d" % (NO_GAIN, st["best_round"])
    elif st["no_gain"] >= STUCK and not st.get("awaiting_confirmation"):   # below the floor: stuck, not finished
        stop = STUCK_STOP % (STUCK, st["best_round"])
    elif st.get("max_rounds") and n >= st["max_rounds"]:
        stop = "the %d-round cap (best: round %d)" % (st["max_rounds"], st["best_round"])
    elif st.get("limit_seconds") and st["tier"] in tiers.IN_ALL and \
            st["active_seconds"] + st.get("critic_seconds", 0.0) >= st["limit_seconds"]:
        stop = "the %d-minute ceiling on working time, the critic's included" % (st["limit_seconds"] // 60)
    elif st.get("limit_seconds") and st["active_seconds"] >= st["limit_seconds"]:
        stop = "the %d-minute ceiling on active time" % (st["limit_seconds"] // 60)
    st.update({"round": n + 1, "changes": st.pop("next_changes", []), "round_started_active": st["active_seconds"]})
    st.pop("packet_at", None)
    if stop:
        st.update({"status": "stopped", "stop": stop})
    entry["floor_continues"] = bool(floor and not stop and st["no_gain"] >= NO_GAIN)
    entry["floor_report"] = _floor_report(st, led)
    _write_log(folder, entry, led, stop)
    st["step"] = "recorded"
    _save(folder, STATE, st)
    if not stop and _budget_pause(folder, st, now):   # checked before each round: paused, never stopped
        entry["paused"] = "%s; resume point: round %d. %s" % (st["pause"]["why"], st["round"], st["pause"]["resume"])
    # State holds the full history; the adjacent sidecar is its portable page/export timeline.
    # Both survive a generator replacing scene.json (the embedded timeline remains a legacy mirror).
    _save_history(folder, st, scene_path)
    # the working scene is now the judged version (kept) or the best one (reverted), with the critic's
    # record bound to it and the round history (the timeline in construct.html and review). Edits made after the
    # packet (while the critic judged) are never thrown away: on a kept round they stay the working scene (the next
    # round's work, built on the version that won); on a reverted one they are saved beside the round
    after = None
    if scene_path:
        try:
            working = json.loads(Path(scene_path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            working = None
        if isinstance(working, dict) and tiers.critic_hash(working) != tiers.critic_hash(doc):
            (rd / "after-packet.json").write_text(_scene_text(working), encoding="utf-8")
            after = working
            entry["after_packet"] = (
                "the scene changed after the packet: those edits stay the working scene, the next round's work (tag "
                "them with `rounds change`; a copy is in %s)" % _rel(rd / "after-packet.json", folder) if won else
                "the scene changed after the packet, on the version that lost: the working scene is round %d again; "
                "those edits are saved in %s (take what still fits)" % (st["best_round"], _rel(rd / "after-packet.json",
                                                                                              folder)))
    if won:
        sc, _ = critic.record(json.loads((rd / "scene.json").read_text(encoding="utf-8")), crit, entry["critic_model"],
                              round=n)   # the model the round recorded, so check can read it
        (rd / "scene.json").write_text(_scene_text(sc), encoding="utf-8")
        if after is not None:
            sc = after
    else:
        sc = json.loads((_round_dir(folder, restored) / "scene.json").read_text(encoding="utf-8"))
        if scene_path:
            kept = _world_files(sc, _round_dir(folder, restored), Path(scene_path).parent, materials=False,
                                guard=rd)   # its constructs go back too, unless their own runs changed them since
            if kept:
                entry["kept_members"] = kept
            _copy_assets(sc, _round_dir(folder, restored), Path(scene_path).parent)   # and its artwork
            mnote = _restore_map(sc, _round_dir(folder, restored), scene_path, rd)   # and its finish map
            if mnote:
                entry["reverted_map"] = mnote
    notes = [x for x in (entry.get("after_packet"), entry.get("reverted_map"), entry.get("kept_members") and "left as their own runs made them "
                         "since the packet: %s" % ", ".join(entry["kept_members"])) if x]
    if notes:   # said in the round's section of the log too
        with open(Path(folder, LOG), "a", encoding="utf-8") as f:
            f.write("".join("Note: %s.\n" % x for x in notes))
    if scene_path:
        sc.setdefault("authoring", {"tier": st["tier"], "research": "skipped"})["rounds"] = timeline(st)
        Path(scene_path).write_text(_scene_text(sc), encoding="utf-8")
    out = dict(entry, stop=stop, restored=restored, best_round=st["best_round"])
    if critic_session:   # the critic ran in a session of its own (an Antigravity conversation, a subagent): it counts
        from . import usage
        try:
            host, sid = usage.parse_session(critic_session)
            usage.add_session(folder, host, sid, critic_model, "critic")
            out["critic_session"] = "%s:%s" % (host, sid)
        except (ValueError, OSError):
            pass
    if compact:
        from . import compact as compact_mod
        done = compact_mod.after_record(folder)
        if done and done.get("saved"):
            out["compacted"] = {"files": done["files"], "saved_bytes": done["saved"],
                                "rounds_removed": done.get("dropped_rounds") or []}
    return out


def history_path(scene_path):
    """The portable timeline beside a scene; no absolute paths or generator edits are needed."""
    return Path(scene_path).with_suffix(".rounds.json")


def _save_history(folder, st, scene_path=None):
    target = Path(scene_path) if scene_path is not None else Path(folder, st["scene"])
    path = history_path(target)
    _save(path.parent, path.name, {"format": "construct-round-history", "version": 1,
                                  "tier": st["tier"], "rounds": timeline(st), "run": _rel_posix(folder, target.parent)})


def _rel_posix(path, base):
    """`path` relative to `base` with forward slashes, the same on every system (absolute across Windows drives)."""
    try:
        return Path(os.path.relpath(Path(path).resolve(), Path(base).resolve())).as_posix()
    except ValueError:
        return Path(path).resolve().as_posix()


def with_history(doc, scene_path):
    """Overlay a file's external round timeline without mutating its generated scene.

    File-based hosts call this after loading/expanding a scene or world, before compiling it.
    The sidecar wins over embedded authoring.rounds. Legacy runs without a sidecar recover from
    adjacent state.json only when its scene path matches exactly; embedded-only scenes still work.
    This reads only fixed adjacent files, never a path supplied by a sidecar. Critic packets must
    still strip authoring as before; checkpoint scenes have no sidecar of their own.
    """
    if not isinstance(doc, dict):
        return doc
    path = history_path(scene_path)
    try:
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(saved, dict) or saved.get("format") != "construct-round-history" or saved.get("version") != 1:
                raise RoundsError("%s: expected construct-round-history version 1" % path)
            history, tier = saved.get("rounds"), saved.get("tier", "masterpiece")
        else:
            source = Path(scene_path).resolve()
            legacy = _load(source.parent, STATE, None)
            if not (isinstance(legacy, dict) and legacy.get("format") == "construct-rounds"
                    and isinstance(legacy.get("scene"), str)
                    and Path(source.parent, legacy["scene"]).resolve() == source):
                return doc
            history, tier = timeline(legacy), legacy.get("tier", "masterpiece")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RoundsError("cannot read round history beside %s: %s" % (scene_path, exc)) from exc
    from . import scene as scene_mod
    c = scene_mod._Check()
    tiers.check(c, {"tier": tier, "research": "unavailable", "rounds": history}, set(), [])
    if c.items:
        raise RoundsError("invalid round history beside %s: %s" % (
            scene_path, "; ".join(i["message"] for i in c.items)))
    authoring = doc.get("authoring", {})
    if not isinstance(authoring, dict):   # leave malformed scene data for its ordinary validator
        return doc
    return dict(doc, authoring={"tier": tier, "research": "skipped", **authoring, "rounds": history})


def timeline(st):
    """The compact round history a page shows: round, kept or not, minutes, what changed."""
    return [{"round": h["round"], "result": "baseline" if h.get("baseline", h["round"] == 1) else "kept" if h["kept"] else "reverted",
             "minutes": h.get("minutes", 0), "changes": sorted({c["ledger"] for c in h.get("changes", [])})[:8],
             "summary": _summary_line(h)} for h in st.get("history", [])][-40:]


def _summary_line(h):
    """A round's one line on the page: the critic's top request, or, with none, its verdict (never blank: the scene
    schema wants 1 to 200 characters)."""
    top = next((r.strip() for r in h.get("requests", []) if isinstance(r, str) and r.strip()), "")
    return (top or "no requests (verdict: %s)" % (h.get("verdict") or "not given"))[:140]


def _floor_why(st, led):
    """Why the masterpiece floor is not met, or None: the best round below 3 on a major axis, or a critical or
    major defect open."""
    best = next((h for h in st.get("history", []) if h["round"] == st.get("best_round")), None)
    low = [k for k in FLOOR_AXES if best and best.get("scores", {}).get(k, 3) < 3]
    open_major = [i["id"] for i in led["items"] if i["status"] in ("open", "regressed")
                  and i.get("severity") in ("critical", "major") and not i.get("medium")]
    why = (["round %s is below 3 on %s" % (st.get("best_round"), ", ".join(low))] if low else []) + (
        ["open major defects: " + ", ".join(open_major[:6])] if open_major else [])
    return "; ".join(why) or None


def _floor(st, led):
    """Why a masterpiece run goes on after two rounds without a win, or None (the cap and the time ceilings still
    end it; a winning all-3 round stops it whatever the floor, 1.3's quality stop)."""
    why = _floor_why(st, led)
    return "the masterpiece floor: " + why if why else None


STUCK_TEXT = ("Stuck, not masterpiece completion: round %s stays the best, with its open defects. Try a stronger model "
              "(the builder, or the critic) or ask the user how to go on; only at the person's request, `rounds extend "
              "--rounds N` resumes it.")


def _floor_report(st, led):
    """Quality and budget are separate: reaching a cap is not reaching the floor."""
    if st.get("tier") not in FLOOR_TIERS:
        return None
    if not st.get("best_round"):
        return "Masterpiece floor: not assessed (no judged best round)."
    floor = _floor_why(st, led)
    if not floor:
        return "Masterpiece floor: met."
    stop = str(st.get("stop", ""))
    budget = st.get("status") == "stopped" and ("cap" in stop or "ceiling" in stop or "round budget" in stop) and \
        (st.get("stop_command") or {}).get("kind") != "request"
    stuck = st.get("status") == "stopped" and stop.startswith("stuck:")
    return "Masterpiece floor: NOT MET — %s.%s" % (
        floor, " Budget exhausted, not masterpiece completion; deliver the best round with its open defects." if budget
        else " " + STUCK_TEXT % st.get("best_round") if stuck else "")


def _write_log(folder, e, led, stop):
    kept = "baseline" if e["baseline"] else "kept (won against round %d)" % e["against"] if e["kept"] else \
        "reverted by the outline lock (round %d stays the best)" % e["against"] if e.get("outline_lock") else \
        "not kept: gaps in its shell (round %d stays the best)" % e["against"] if e.get("shell_held") else \
        "not kept: the audit fails (round %d stays the best)" % e["against"] if e.get("audit_held") else \
        ("reverted (tied with round %d, which stays the best)" if e.get("tie") else "reverted (lost to round %d)") % e["against"]
    lines = ["", "## Round %02d: %s%s, %.1f min, %.1f min active, critic %.1f min" % (
        e["round"], kept, " (NOT CLEAN)" if e.get("unclean") else "", e["minutes"], e["active_minutes"],
        e.get("critic_minutes", 0.0)),
             "Scores: " + ", ".join("%s %d%s" % (k, v, " (%s)" % e["moved"][k] if k in e["moved"] else "")
                                    for k, v in e["scores"].items()),
             "Verdict: %s" % e["verdict"],
             "Changed: " + ("; ".join("[%s] %s" % (c["ledger"], c["change"]) for c in e["changes"]) or "nothing tagged"),
             "Critic asks: " + (" | ".join(e["requests"]) or "nothing")]
    if e["improvements"]:
        lines.append("Better than the best: " + " | ".join(e["improvements"]))
    if e["regressions"]:
        lines.append("Worse than the best: " + " | ".join(e["regressions"]))
    lines.append("Ledger: " + ("; ".join(e["ledger"]) or "no status changed") + ("; new " + ", ".join(e["added"]) if e["added"] else ""))
    lines.append("Asks about the medium (not worked on): " + ("; ".join(e.get("medium", [])) or "none"))
    lines.append("Critic: %s%s" % (e.get("critic_model") or "model not recorded",
                                   " (%s)." % e["critic_note"] if e.get("critic_note") else "."))
    if e.get("likeness"):
        lines.append("Likeness: " + "; ".join("%s IoU %.3f, outline %.2f%%%s" % (
            v["view"], v["iou"], v["edge"] * 100, " (below the mark)" if v["mark"] is False else "") for v in e["likeness"]))
    if e.get("outline_lock"):
        lines.append("Not accepted as best: %s." % e["outline_lock"])
    if e.get("unclean"):
        lines.append("**%s.**" % (e["unclean"][0].upper() + e["unclean"][1:]))
    if e.get("audit"):
        lines.append("Audit: %s." % e["audit"])
    if e.get("shell"):
        lines.append("Shell closure: %s." % e["shell"])
    if e.get("likeness_gate"):
        lines.append("Not stopped: %s." % e["likeness_gate"])
    if e.get("hash_slip"):
        lines.append("The critic copied the scene hash with a slip; its packet's seal held, so its judgement was recorded.")
    lines.append("Would a %d-round finish cap stop here? %s (log only)" % (FINISH_CAP, e["finish_cap"]))
    limits = [i["id"] for i in led["items"] if i["status"] == "known-limit" and not i.get("medium")]
    if limits:
        lines.append("Known limits: " + ", ".join(limits))
    if e.get("contradiction"):
        lines.append("The pick contradicts the scores: %s. The pick stands (scores decide nothing): round %s stays "
                     "the best and the working scene is back to it. Next: work from round %s on this critic's requests "
                     "(its regressions first) and let the next round's fresh critic settle it; do not re-apply the lost "
                     "version whole." % (e["contradiction"], e.get("against"), e.get("against")))
    if e.get("vote_contradiction"):
        lines.append("The vote contradicted the critic's own lines and was kept after being sent back once: %s." % e["vote_contradiction"])
    if e.get("awaiting_confirmation"):
        lines.append("Not a stop yet: %s (`rounds packet`, a critic of another model family, `rounds record "
                     "answer.json --critic-model <its model>`)." % e["awaiting_confirmation"])
    if e.get("released"):
        lines.append(RELEASED)
    if e.get("confirmation"):
        lines.append("The quality stop was %s." % e["confirmation"])
    if e.get("floor_continues"):
        lines.append("Not stopped after two rounds without a win: %s; rounds and time remain, so the run goes on." % e["floor"])
    if e.get("floor_report"):
        lines.append(e["floor_report"])
    if stop:
        lines.append("**Stopped: %s.**" % stop)
    with open(Path(folder, LOG), "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def summary(e):
    """The short chat report after a round."""
    head = "Round %d: %s, %.1f min (%.1f active; critic %.1f min)." % (
        e["round"], "baseline" if e["baseline"] else "kept: won against round %d" % e["against"] if e["kept"]
        else "reverted by the outline lock (the working scene is round %d again)" % e["best_round"] if e.get("outline_lock")
        else "not kept: the outside sees in through gaps in its shell (the working scene is round %d again)" % e["best_round"]
        if e.get("shell_held")
        else "not kept: the audit fails (the working scene is round %d again)" % e["best_round"] if e.get("audit_held")
        else "reverted: %s round %d (the working scene is round %d again)" % ("tied with" if e.get("tie") else "lost to",
                                                                            e["against"], e["best_round"]),
        e["minutes"], e["active_minutes"], e["critic_minutes"])
    if e.get("unclean"):
        head += " " + e["unclean"][0].upper() + e["unclean"][1:] + "."
    if e.get("after_packet"):   # edits made while the critic judged: kept, or saved beside the round
        head += " " + e["after_packet"][0].upper() + e["after_packet"][1:] + "."
    if e.get("kept_members"):
        head += " Left as their own runs made them since the packet: %s." % ", ".join(e["kept_members"])
    out = [head, "Changed: " + (", ".join("[%s] %s" % (c["ledger"], c["change"][:70]) for c in e["changes"]) or "nothing tagged")]
    out.append("The critic (%s) asks: " % (e.get("critic_model") or "model not recorded")
               + ("; ".join(r[:110] for r in e["requests"]) or "nothing"))
    if e["regressions"] and e["kept"]:
        out.append("To repair next (top of the ledger): " + "; ".join(r[:100] for r in e["regressions"]))
    elif e["regressions"]:
        out.append("Worse than round %d: %s" % (e["against"], "; ".join(r[:100] for r in e["regressions"])))
    if e.get("audit"):
        out.append("Audit: %s; answer each (`construct check` lists them)." % e["audit"])
    if e.get("shell"):
        out.append("Shell closure: %s; close them or declare real openings (`construct check` lists them)." % e["shell"])
    if e.get("contradiction"):
        out.append("The pick contradicts the scores: %s." % e["contradiction"])
    if e.get("floor_continues"):
        out.append("Not stopped: %s; rounds and time remain, so the run goes on." % e["floor"])
    if e.get("paused"):
        out.append("Paused at the budget: %s." % e["paused"])
    if e.get("critic_note"):
        out.append("Note: %s." % e["critic_note"])
    if e.get("likeness"):
        out.append("Likeness: " + "; ".join("%s IoU %.3f, outline %.2f%%%s" % (
            v["view"], v["iou"], v["edge"] * 100, " (below the mark)" if v["mark"] is False else "") for v in e["likeness"]))
    if e.get("outline_lock"):
        out.append("Not accepted as best: %s." % e["outline_lock"])
    if e.get("likeness_gate"):
        out.append("Not stopped: %s." % e["likeness_gate"])
    if e.get("gate"):   # every criterion at 3, held back by the solid view (finding 51): what to answer
        out.append("Not stopped: %s." % e["gate"])
    if e.get("awaiting_confirmation"):
        out.append("Not stopped: %s. Make the next packet (no change needed) and give it to a critic of another model "
                   "family; record its answer with --critic-model." % e["awaiting_confirmation"])
    if e.get("released"):
        out.append(RELEASED)
    if e.get("confirmation"):
        out.append("The quality stop was %s." % e["confirmation"])
    if e["stop"] and e.get("floor_report"):
        out.append(e["floor_report"])
    out.append("STOP: %s. `construct rounds report` writes the final report." % e["stop"] if e["stop"]
               else "Paused (not stopped)." if e.get("paused")
               else "Next: round %d, at most %d ledger items." % (e["round"] + 1, MAX_ITEMS))
    return "\n".join(out)


def status(folder, now=None):
    from . import budget
    st = state(folder)
    resumed = st.get("resumed")
    if st["status"] != "stopped":   # a stopped run's clock stands: files written after it (a build) are not rounds
        tick(st, now, folder)   # shown, not saved: a read never changes a run (the next step counts the same time)
    if resumed:   # a run resumed from a pack is taken up by the first `rounds` command, this one (portable.py)
        _save(folder, STATE, st)
    if st["status"] == "paused":   # the person raised the budget: the run paused at it resumes (that pause's own rule)
        _budget_pause(folder, st, now, pause=False)
    led = ledger(folder)
    nxt = {"authoring": "edit the scene on at most %d ledger items, tag each edit (`rounds change`), then `rounds packet`"
                        % MAX_ITEMS,
           "checkpointed": "the round is checked in: `rounds packet` again to write its critic packet",
           "packet": "give the packet to ONE fresh critic (or run it as a direct call), then `rounds record answer.json`",
           "recorded": "the next round: edit, tag, `rounds packet`"}
    lim, critic_s = st.get("limit_seconds"), st.get("critic_seconds", 0.0)
    if not lim:
        ceiling = " (no time ceiling)"
    elif st["tier"] in tiers.IN_ALL:  # timeboxed: the critic's time counts too
        ceiling = "; %.1f of %d minutes in all" % ((st["active_seconds"] + critic_s) / 60, lim // 60)
    else:
        ceiling = ""
    active = " of %d" % (lim // 60) if lim and st["tier"] not in tiers.IN_ALL else ""   # the ceiling is the author's
    lines = ["Run: %s, tier %s, %s%s." % (st["scene"], st["tier"], st["status"], " (%s)" % st["stop"] if st.get("stop") else ""),
             "Round %d, step %s; best round %s; %.1f active minutes%s, critic %.1f minutes%s." % (
                 st["round"], st["step"], st["best_round"], st["active_seconds"] / 60, active, critic_s / 60, ceiling),
             "Ledger: %s." % ", ".join("%d %s" % (sum(1 for i in led["items"] if i["status"] == s), s) for s in STATUSES)]
    floor_report = _floor_report(st, led)
    if floor_report:
        lines.append(floor_report)
    if st.get("awaiting_confirmation"):
        a = st["awaiting_confirmation"]
        lines.append(("Awaiting a second critic: round %d scored every criterion at 3, from %s; a critic of another "
                      "model family confirms it (or its defects open)." % (a["round"], ", ".join(a["families"])))
                     if st.get("confirm_family") else
                     "Round %d scored every criterion at 3 under an earlier 1.4 build, which held the stop for a critic "
                     "of another family; this run did not ask for that (--confirm-family), so the next recorded round "
                     "settles it, whatever its critic's family: every criterion at 3 stops the run." % a["round"])
    if st.get("extension_reason") and st["status"] != "stopped":
        lines.append(st["extension_reason"] + ". The round cap and time ceiling still apply.")
    if st.get("gate"):
        lines.append("Round %d: %s." % (st["gate"]["round"], st["gate"]["text"]))
    lines += budget.lines(folder)
    if resumed:
        lines.append("Resumed from a pack (%s, packed %s by Construct %s): it was going on, so it resumed paused; the "
                     "time since was not counted, and it runs again from here." % (
                         resumed.get("pack"), resumed.get("packed"), resumed.get("engine")))
    if st["status"] == "paused":
        p = st.get("pause") or {}
        lines.append("Paused (not stopped): %s. Resume point: round %d, step %s. %s." % (
            p.get("why", "paused"), p.get("round", st["round"]), p.get("step", st["step"]),
            (p.get("resume") or "")[:1].upper() + (p.get("resume") or "")[1:]))
    if st["status"] == "stopped" and _unjudged_text(st):
        lines.append(_unjudged_text(st, " (closed by `rounds stop`)"))
    spent = _spent_text(st, folder)
    if spent:
        lines.append(spent)
    if st["status"] == "running" and not spent:
        lines.append("Next: " + nxt.get(st["step"], "continue"))
        if (Path(folder) / "brief.md").is_file() and st["step"] in ("authoring", "recorded"):
            lines.append("The round's brief: brief.md (`construct rounds brief` writes it again); a fresh builder "
                         "session starts from it.")
    return "\n".join(lines)


def _spent_text(st, folder):
    """For a run not stopped whose budget is spent: the line status and report show (neither writes the run)."""
    spent = exhausted(st, folder) if st["status"] in ("running", "paused") else None
    if not spent:
        return None
    flight = st.get("step") in ("checkpointed", "packet") or bool(st.get("changes"))
    return ("Budget spent, not stopped: %s. No round is left to judge; stop it with `construct rounds stop` (the best "
            "round, %s, stays the result%s)." % (spent, st["best_round"],
                                                  ", and the round in flight is recorded as not judged" if flight else ""))


def report(folder):
    """The final report: the best round, the curve, the minutes and the known limits as skill gaps."""
    st = state(folder)
    led = ledger(folder)
    stopped = "Stopped: %s." % st.get("stop") if st.get("status") == "stopped" else "Not stopped (%s)." % st["status"]
    lines = ["## Final report", "",
             "Best: round %s. %s %.1f active minutes (critic %.1f more) over %d rounds." % (
                 st["best_round"], stopped, st["active_seconds"] / 60,
                 st.get("critic_seconds", 0.0) / 60, len(st["history"])), "",
             "| round | result | minutes | min score | sum |", "|---|---|---|---|---|"]
    floor_report = _floor_report(st, led)
    if floor_report:
        lines[4:4] = [floor_report, ""]
    if st.get("status") == "stopped" and _unjudged_text(st):   # `rounds stop` closed a round in flight
        lines[3:3] = [_unjudged_text(st, " (closed by `rounds stop`)")]
    if _spent_text(st, folder):   # spent but not stopped: said, never written into the run
        lines[3:3] = [_spent_text(st, folder)]
    for h in st["history"]:
        lines.append("| %d | %s | %.1f | %d | %d |" % (h["round"], "baseline" if h["baseline"] else "kept" if h["kept"]
                                                    else "reverted", h["minutes"], min(h["scores"].values()),
                                                    sum(h["scores"].values())))
    answers = {h["round"]: _round_dir(folder, h["round"]) / "round.json" for h in st["history"] if h.get("answer_sha256")}
    missing = [r for r, f in answers.items() if not f.is_file()]   # a checkpoint deleted or never copied: said, not fatal
    edited = [h["round"] for h in st["history"] if h["round"] in answers and h["round"] not in missing and
              hashlib.sha256(answers[h["round"]].read_bytes()).hexdigest() != h["answer_sha256"]]
    if edited:   # a recorded verdict is not rewritten; the decision stands on what was recorded
        lines += ["", "Edited after recording (the run kept the answer as recorded): round %s"
                  % ", ".join(str(n) for n in edited)]
    if missing:
        lines += ["", "Missing since recording (the run kept the answer as recorded): round %s's round.json"
                  % ", ".join(str(n) for n in missing)]
    held = ["round %d: %s" % (h["round"], h["gate"]) for h in st["history"] if h.get("gate")]
    if held:   # a quality stop held back by open solid-view warnings, said plainly
        lines += ["", "Held back from a quality stop: " + " | ".join(held[-3:])]
    contra = ["round %d (%s)" % (h["round"], h["contradiction"]) for h in st["history"] if h.get("contradiction")]
    if contra:   # the pick decides; a pick that keeps contradicting the scores is said, not hidden
        lines += ["", "The pick contradicted the scores in %s." % "; ".join(contra)]
    open_ = [i for i in led["items"] if i["status"] in ("open", "regressed")]
    limits = [i for i in led["items"] if i["status"] == "known-limit" and not i.get("medium")]
    lines += ["", "Open: " + ("; ".join("%s %s" % (i["id"], i["title"][:100]) for i in open_) or "none"), "",
              "Known limits (skill gaps): " + ("; ".join("%s %s (%s)" % (i["id"], i["title"][:100], i.get("reason", ""))
                                                       for i in limits) or "none"), "",
              "The medium (what the renderer cannot do): " + "; ".join(m["title"] for m in MEDIUM)]
    text = "\n".join(lines) + "\n"
    with open(Path(folder, LOG), "a", encoding="utf-8") as f:
        f.write("\n" + text)
    return text


# ---------------------------------------------------------------------------- the critic as direct calls

def run(pk_dir, base_url, model, key=None, log=None):
    """The round's critic as ONE conversation with a fresh model (no child agent): part 1 is
    asked and answered before parts 2 and 3 are shown, so the blind judgement comes first."""
    from . import critic, diagnose, runner
    pk_dir = Path(pk_dir)
    one = json.loads(Path(pk_dir, "step-1", "packet.json").read_text(encoding="utf-8"))
    content = [{"type": "text", "text": critic.packet_text(one)}]
    for p in one["pairs"]:
        content += [{"type": "text", "text": "Reference, %s view:" % p["view"]}, runner.image_part(p["reference"]),
                    {"type": "text", "text": "Render, %s view:" % p["view"]},
                    runner.image_part(str(pk_dir / "step-1" / p["render"]))]
    for r in ("renders/hero.png", "renders/sheet-views.png"):
        if (pk_dir / "step-1" / r).exists():
            content += [{"type": "text", "text": r + ":"}, runner.image_part(str(pk_dir / "step-1" / r))]
    messages = [{"role": "system", "content": "You are an independent critic. You did not make this construct."},
                {"role": "user", "content": content}]

    def ask(check):
        for attempt in range(3):
            text, _ = runner.chat(base_url, model, messages, key)
            doc, _ = diagnose.parse_text(text)
            items = check(doc) if isinstance(doc, dict) else [{"where": "$", "message": "no JSON object"}]
            messages.append({"role": "assistant", "content": text})
            if not items:
                return doc
            if log:
                log("round critic answer %d invalid: %s" % (attempt, items[0]["message"]))
            messages.append({"role": "user", "content": "Fix these and send the whole JSON again:\n" +
                             "\n".join("- %s: %s" % (i["where"], i["message"]) for i in items)})
        raise RoundsError("the round's critic never produced a valid answer")
    crit = ask(critic.validate_items)
    answer = {"format": ANSWER, "version": 1, "scene_sha256": one["scene_sha256"], "critique": crit}
    two = pk_dir / "step-2"
    if two.exists():
        pics = sorted(two.glob("*.png"))
        content = [{"type": "text", "text": "Part 2. The same views of two versions, A and B, in a random order. Which is "
                    "better overall and more recognisable? Answer {\"winner\": \"A\"|\"B\"|\"same\" (same only when neither is better: "
                    "the best so far stays), \"criteria\": {criterion: "
                    "\"A\"|\"B\"|\"same\"}, \"differences\": [{\"better\", \"criterion\", \"parts\", \"evidence\"}]}."}]
        for p in pics:
            content += [{"type": "text", "text": p.name + ":"}, runner.image_part(str(p))]
        messages.append({"role": "user", "content": content})
        answer["pairwise"] = ask(lambda d: [i for i in validate(dict(answer, pairwise=d, reconcile={"items": [], "new": []}))
                                            if i["where"].startswith("pairwise")])
    led = Path(pk_dir, "step-3", LEDGER).read_text(encoding="utf-8")
    ids = [i["id"] for i in json.loads(led)["items"]]
    messages.append({"role": "user", "content": "Part 3. The ledger of earlier defects:\n" + led + "\nFor each item: fixed, "
                     "open, regressed or inexpressible in the version of part 1, with one line of evidence; then the "
                     "ranks of your part-1 defects that are genuinely new, and which of them ask for the medium's "
                     "limits (hidden lines showing through: L1, tinted glass: L2, an opening in a still: L3). Answer "
                     "{\"items\": [{\"id\", \"status\", \"evidence\"}], \"new\": [ranks], \"limits\": {rank: "
                     "\"L1\"|\"L2\"|\"L3\"}}."})
    answer["reconcile"] = ask(lambda d: [i for i in validate(dict(answer, reconcile=d), first="pairwise" not in answer,
                                                            ids=ids) if i["where"].startswith("reconcile")])
    return answer


def scene_of(folder):
    """The run's working scene."""
    return Path(folder, state(folder)["scene"])


# ---------------------------------------------------------------------------- the masterpiece gate
#
# Two agents asked for "a measured world, in masterpiece mode" delivered whole worlds with no critic round, recorded
# as self-reviewed, with round reports they wrote themselves (December 2026). The mode is a recorded fact (a world's
# authoring.mode, a scene's authoring.tier, a run's state.json), and until every subject it requires has a run that
# `rounds record` judged and a stop rule closed, on the very version delivered, build, check, explain and world record
# say NOT FINISHED and exit GATE_EXIT. A round report counts only when `rounds record` wrote it: a rounds.md beside no
# run is named as what it is.

GATE_EXIT = 3   # the work is written and valid, but a masterpiece is not finished (1 stays an audit's failure)
ALL = "all"     # `world record --judged all`: every member gets its own rounds


def _doc(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _runs_in(dirs):
    """[(folder, state)]: the rounds runs (a state.json of format construct-rounds) in these folders, their rounds/
    and their run-*/ folders."""
    seen, out = set(), []
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for c in [d, d / "rounds"] + sorted(d.glob("run-*")):
            f = c / STATE
            key = c.resolve()
            if key in seen or not f.is_file():
                continue
            seen.add(key)
            st = _doc(f)
            if isinstance(st, dict) and st.get("format") == "construct-rounds":
                out.append((c, st))
    return out


def judged_rounds(folder, st):
    """The rounds a critic judged through `rounds record`: an answer recorded with its hash, its round.json still in
    the checkpoint and unchanged. A hand-written history has none."""
    out = []
    for h in st.get("history") or []:
        if not isinstance(h, dict) or not isinstance(h.get("answer_sha256"), str) or not isinstance(h.get("round"), int):
            continue
        f = _round_dir(folder, h["round"]) / "round.json"
        if f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == h["answer_sha256"]:
            out.append(h["round"])
    return out


def _best_hash(folder, st):
    best = st.get("best_round")
    sc = _doc(_round_dir(folder, best) / "scene.json") if isinstance(best, int) else None
    if not isinstance(sc, dict):
        return None
    try:
        return tiers.critic_hash(sc)
    except Exception:   # noqa: BLE001 (a checkpoint that no longer reads is no proof)
        return None


def run_verdict(folder, st, want=None):
    """(done, why): whether a run closes a masterpiece subject. Done when it stopped on a stop rule after at least one
    round `rounds record` judged, and its best checkpoint is the version delivered (`want`: its critic hash)."""
    judged = judged_rounds(folder, st)
    if st.get("status") != "stopped":
        return False, "its rounds are still running (round %s; %d judged): no stop rule has fired yet" % (
            st.get("round"), len(judged))
    if not judged or st.get("best_round") is None:
        return False, "the run stopped with no round judged by a critic through `rounds record`"
    if want is not None and _best_hash(folder, st) != want:
        return False, "the version delivered is not the run's best judged round (round %s): it changed after the " \
                      "run, or the run judged another version" % st.get("best_round")
    best = _doc(_round_dir(folder, st["best_round"]) / "scene.json")
    home = Path(folder, st["scene"]).resolve().parent if isinstance(st.get("scene"), str) else None
    gap = tiers.research_gap(best, home) if isinstance(best, dict) else None
    if gap:   # 1.4.6: a run that never researched does not finish its subject
        return False, "its best round (round %s) was made without research: %s" % (st["best_round"], gap)
    if str(st.get("stop", "")).startswith(REQUESTED):   # whoever asked: a stop by request never finishes it (owner, 2026-12-17)
        return False, "stopped by request, unfinished, after %d judged round%s (best: round %s): %s" % (
            len(judged), "" if len(judged) == 1 else "s", st["best_round"], st["stop"])
    how = "a stop rule"
    return True, "%s after %d judged round%s (best: round %s): %s" % (
        how, len(judged), "" if len(judged) == 1 else "s", st["best_round"], st.get("stop", "stopped"))


def _rel(path, base):
    try:
        return os.path.relpath(path, base)
    except ValueError:   # another drive (Windows)
        return str(path)


_SHIPPED = None
SHIPPED_TEXT = "a shipped example, unchanged (an edit makes it new work, which its own rounds must finish)"


def shipped_hashes():
    """The critic hashes of the examples that ship beside this engine (the repository's examples/, the Claude skill's
    and the Hermes plugin's). An unchanged copy of one is finished work, not a new masterpiece; any edit changes its
    hash and makes it new work, which its own rounds must finish. Computed once, on first need. The Hermes hub
    skill keeps its examples in assets/examples."""
    global _SHIPPED
    if _SHIPPED is None:
        here = Path(__file__).resolve().parent
        files = set(here.joinpath("examples").rglob("*.json")) if here.joinpath("examples").is_dir() else set()
        for ex in [d for anc in list(here.parents)[:2] for d in (anc / "examples", anc / "assets" / "examples")]:
            if ex.is_dir():
                files.update(ex.glob("*.json"))
                files.update(ex.glob("*/scene.json"))
        found = set()
        for f in sorted(files):
            doc = _doc(f)
            if isinstance(doc, dict) and not isinstance(doc.get("parts"), list):
                try:   # a shipped parameter document is checked as the scene it expands to (diagnose_params)
                    from . import params as params_mod
                    doc = params_mod.expand(doc) if params_mod.is_params(doc) else doc
                except Exception:   # noqa: BLE001 (not a parameter document that expands: not an example scene)
                    pass
            if isinstance(doc, dict) and isinstance(doc.get("parts"), list):
                h = _safe_hash(doc)
                if h:
                    found.add(h)
        _SHIPPED = found
    return _SHIPPED


def _run_scene(folder, st):
    try:
        return Path(folder, st.get("scene", "")).resolve()
    except (OSError, ValueError):
        return None


def _pointed_runs(scene, within):
    """The run a scene's history sidecar names (`rounds record` writes it there): followed only inside `within`
    (the world's or the construct's folder), and counted only when that run's own state names this scene."""
    saved = _doc(history_path(scene))
    rel = saved.get("run") if isinstance(saved, dict) else None
    if not isinstance(rel, str) or not rel:
        return []
    try:
        d = (Path(scene).parent / rel).resolve()
    except (OSError, ValueError):
        return []
    root = Path(within).resolve()
    if d != root and root not in d.parents:
        return []
    return [(f, st) for f, st in _runs_in([d]) if f.resolve() == d and _run_scene(f, st) == Path(scene).resolve()]


def _runs_for(scene, dirs, names=(), within=None, origin=None):
    """The runs that may judge `scene`: in `dirs` (beside it, its origin, the world's members/), in `within`/rounds/
    under one of `names` (a placement id, the construct's folder name), any run under `within`/rounds/ whose scene is
    this one or its origin, and the run its history sidecar names. `rounds start --dir` may keep a run anywhere."""
    runs = _runs_in(dirs)
    if within is not None:
        scenes = {Path(scene).resolve()} | ({Path(origin).resolve()} if origin else set())
        pool = Path(within) / "rounds"
        subs = [d for d in sorted(pool.iterdir()) if d.is_dir()] if pool.is_dir() else []
        named = {n for n in names if n}
        for f, st in _runs_in(subs):
            if f.resolve().relative_to(pool.resolve()).parts[0] in named or _run_scene(f, st) in scenes:
                runs.append((f, st))
        runs += _pointed_runs(scene, within)
        if origin:
            runs += _pointed_runs(origin, Path(origin).parent)
    else:
        runs += _pointed_runs(scene, Path(scene).parent)
    seen, out = set(), []
    for f, st in runs:
        if f.resolve() not in seen:
            seen.add(f.resolve())
            out.append((f, st))
    return out


def _subject(name, path, runs, want, mode, start_cmd, why, base, origin=None, refresh_cmd=None):
    """One subject's row: the run that closes it, or the nearest one and what it lacks. `origin`: where a world's
    placed copy came from (a run there judged the copy's source); `refresh_cmd` puts the source back in the copy."""
    row = {"subject": name, "path": _rel(path, base), "why": why, "finished": False}
    if want is None:
        row["missing"] = "%s does not load, so no run can be matched to it" % name
        row["next"] = "construct check %s" % path
        return row
    if want in shipped_hashes():
        row.update(finished=True, stop=SHIPPED_TEXT)
        return row
    nearest, best_rank = None, None
    scenes = {Path(path).resolve()} | ({Path(origin).resolve()} if origin else set())
    for folder, st in runs:
        done, text = run_verdict(folder, st, want)
        if done:
            row.update(finished=True, run=_rel(folder, base), stop=text)
            return row
        match_hash = _best_hash(folder, st) == want
        if match_hash or _run_scene(folder, st) in scenes:
            rank = (1 if match_hash else 0, judged_rounds(folder, st), float(st.get("last_step_at") or 0))
            if best_rank is None or rank > best_rank:
                best_rank = rank
                nearest = (folder, st, text)
    if nearest:
        folder, st, text = nearest
        row["run"] = _rel(folder, base)
        row["missing"] = "%s: %s" % (name, text)
        stale = (st.get("status") == "stopped" and judged_rounds(folder, st) and st.get("best_round") is not None
                 and _best_hash(folder, st) != want)
        if st.get("status") != "stopped":
            row["next"] = "construct rounds status --dir %s" % folder
        elif stale and origin and _run_scene(folder, st) == Path(origin).resolve() and refresh_cmd:
            row["missing"] = ("%s: the placed copy differs from round %s's best, the version its run (%s) judged: it "
                              "was edited after the run, or the run's source changed" % (
                                  name, st["best_round"], _rel(folder, base)))
            row["next"] = ("%s (puts round %s's best back in the copy), or judge the change: construct rounds start "
                           "%s --mode %s" % (refresh_cmd, st["best_round"], path, mode))
        elif stale:   # run_verdict's words: not the run's best judged round (round N)
            row["next"] = ("put round %s's best back (%s), or judge the change: construct rounds start %s --mode %s" % (
                st["best_round"], _round_dir(folder, st["best_round"]) / "scene.json", path, mode))
        else:
            row["next"] = "construct rounds start %s --mode %s (a new run: this one judged another version)" % (path, mode)
        return row
    row["missing"] = "%s has no rounds run judged by a critic (`rounds record`)" % name
    row["next"] = start_cmd
    return row


def _handwritten(dirs):
    """Round reports with no run beside them: written by hand, so not rounds."""
    out = []
    for d in dict.fromkeys(Path(x) for x in dirs):
        if not d.is_dir() or Path(d, STATE).is_file():
            continue
        for f in sorted(d.iterdir()):   # by the names on disk: a case-blind disk finds one file under three spellings
            if f.name.lower() == "rounds.md" and f.is_file() and str(f) not in out:
                out.append(str(f))
    return out


def scene_mode(doc, runs=()):
    """A construct's mode: its authoring.tier or a run's tier beside it, the stricter (a rounds mode wins)."""
    tier = ((doc or {}).get("authoring") or {}).get("tier") if isinstance(doc, dict) else None
    for _, st in runs:
        if st.get("tier") in tiers.ROUNDS:
            return st["tier"]
    return tier if tier in tiers.ROUNDS else (tiers.MODE_OF.get(tier) if tier else None)


def world_required(doc, base):
    """[(placement id, scene path, why)] the distinct member constructs a masterpiece world judges in their own rounds:
    the ones the user named (authoring.judged, or "all"), the ones that carry likeness (a vehicle, architecture not
    marked generic) and the ones whose own tier is a rounds mode. A construct placed many times counts once."""
    from . import compare as compare_mod, world as world_mod
    named = (doc.get("authoring") or {}).get("judged") or []
    every = named == ALL or named == [ALL]
    out, seen = [], set()
    for p in doc.get("placements") or []:
        rel = p.get("construct")
        if not isinstance(rel, str) or rel in seen:
            continue
        seen.add(rel)
        try:
            path = world_mod.default_resolver(rel, base)
        except Exception:   # noqa: BLE001 (the world's own check names a construct that is not there)
            continue
        sc = _doc(path) if Path(path).name != "world.json" else None
        key = Path(rel).parent.name or p.get("id")
        why = None
        if every:
            why = "every member (judged: all)"
        elif p.get("id") in named or key in named:
            why = "the user named it"
        elif isinstance(sc, dict) and compare_mod.needs_likeness(sc):
            why = "it carries likeness (%s)" % (sc.get("subject") or {}).get("category")
        elif isinstance(sc, dict) and ((sc.get("authoring") or {}).get("tier") in tiers.ROUNDS):
            why = "its own tier is %s" % sc["authoring"]["tier"]
        if why:
            out.append((p.get("id") or key, Path(path), why))
    return out


def gate(path, doc=None):
    """The masterpiece gate for a scene or a world at `path` (`doc`: its document as it is about to be written, else
    read from `path`): {"mode", "required", "finished", "subjects": [...], "missing": [...], "next": [...],
    "handwritten": [...]}; "required" False when the recorded mode is not a rounds mode."""
    path = Path(path).resolve()
    doc = _doc(path) if doc is None else doc
    base = path.parent
    res = {"path": str(path), "kind": "construct", "mode": None, "required": False, "finished": True, "subjects": [], "missing": [],
           "next": [], "handwritten": []}
    if not isinstance(doc, dict):
        return res
    world = doc.get("format") == "construct-world"
    if world:
        res["kind"] = "world"
        mode = (doc.get("authoring") or {}).get("mode")
        res["mode"] = mode
        if mode not in tiers.ROUNDS:
            return res
        res["required"] = True
        rows = [_subject("the world (its own critic, on its renders and saved views)", path,
                         _runs_in([base, base / "rounds"]), _safe_hash(doc), mode,
                         "construct rounds start %s --mode %s --dir %s --max-rounds 4" % (path, mode, base / "rounds"),
                         "a masterpiece world is judged whole", base)]
        planned = [base.parent / m if not Path(m).is_absolute() else Path(m)
                   for m in (doc.get("authoring") or {}).get("members") or [] if isinstance(m, str)]
        members_dir = [d for d in sorted((base / "members").glob("*")) if d.is_dir()] if (base / "members").is_dir() else []
        dirs = [base] + members_dir + planned
        for pid, scene, why in world_required(doc, base):
            dirs.append(scene.parent)
            near = [scene.parent]
            src = _doc(scene.parent / ".source.json")   # worldcli.SOURCE: where the copy came from
            if isinstance(src, dict) and isinstance(src.get("origin"), str):
                near.append(Path(src["origin"]).parent)
            mdoc = _doc(scene)
            origin = Path(src["origin"]) if len(near) > 1 else None
            runs = _runs_for(scene, near + members_dir + planned, (pid, scene.parent.name), base, origin)
            refresh = ("construct world refresh %s --id %s" % (base, pid)) if origin else None
            rows.append(_subject(pid, scene, runs, _safe_hash(mdoc), mode,
                                 "construct rounds start %s --mode %s" % (origin or scene, mode), why, base,
                                 origin=origin, refresh_cmd=refresh))
        res["handwritten"] = _handwritten(dirs)
    else:
        runs = _runs_for(path, [base])
        mode = scene_mode(doc, runs)
        res["mode"] = mode
        if mode not in tiers.ROUNDS:
            return res
        res["required"] = True
        rows = [_subject(doc.get("title") or path.name, path, runs, _safe_hash(doc), mode,
                         "construct rounds start %s --mode %s" % (path, mode), "its mode is %s" % mode, base)]
        res["handwritten"] = _handwritten([base])
    res["subjects"] = rows
    res["missing"] = [r["missing"] for r in rows if not r["finished"]]
    res["next"] = list(dict.fromkeys(r["next"] for r in rows if not r["finished"]))
    res["missing"] += ["%s is a round report written by hand (no run beside it): only `rounds record` writes rounds"
                       % f for f in res["handwritten"]]
    res["finished"] = not res["missing"]
    return res


def _safe_hash(doc):
    if not isinstance(doc, dict):
        return None
    try:
        return tiers.critic_hash(doc)
    except Exception:   # noqa: BLE001
        return None


def gate_summary(g):
    """What a tool result carries: the gate without its file paths' noise."""
    return {k: g[k] for k in ("mode", "finished", "missing", "next", "subjects")}


def gate_text(g):
    """The gate in plain words: '' when nothing is required or it is finished (then one line saying so)."""
    if not g.get("required"):
        return ""
    if g["finished"]:
        n = len(g["subjects"])
        shipped = sum(1 for r in g["subjects"] if r.get("stop") == SHIPPED_TEXT)
        if shipped == n:
            return "FINISHED (%s): %s" % (g["mode"], SHIPPED_TEXT)
        return "FINISHED (%s): %d subject%s judged in rounds and closed by a stop rule%s" % (
            g["mode"], n, "" if n == 1 else "s", ", %d of them shipped examples, unchanged" % shipped if shipped else "")
    lines = ["NOT FINISHED (%s mode): the rounds have not reached a stop rule for everything this %s requires." % (
        g["mode"], g.get("kind", "construct")),
        "Its outcome is \"unfinished\" until they do; a self-review never finishes a masterpiece."]
    lines += ["  missing: %s" % m for m in g["missing"]]
    lines += ["  next: %s" % c for c in g["next"]]
    return "\n".join(lines)
