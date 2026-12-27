"""Modes, effort tiers and the research policy: how long an author may work, and when it looks
things up.

A user chooses one of four modes, or says nothing and the skill chooses (never timeboxed or unbounded):

- fast: one pass with self-review, no rounds loop: the standard tier (10 min) for most things,
  the showcase tier (30 min) for a richer subject. Quick, standard and showcase are its tiers.
- masterpiece: the rounds loop (`construct rounds`), judged pairwise against the best, stopping
  after 2 rounds in a row without a win, at every criterion 3, at a default cap of 12 rounds or
  at a 2-hour ceiling on active time.
- timeboxed: masterpiece in 2 hours in all: the same loop and stop rules, but the 2-hour ceiling
  counts the critic's time with the author's. Only on request, for a user who wants the result
  within the afternoon rather than the best the loop can reach.
- unbounded: the same loop with only the stop rules (2 rounds without a win, or every criterion
  3): no round cap and no time ceiling. Only on explicit request: the critic finds a win almost
  every round, so it can run for many rounds and hours at a high token cost; the per-round
  report lets the user stop it at any time.

Aim for genuinely good, and always stop within the mode's limits; whichever comes first ends
the run. Then the best version so far is delivered with a short "next" list, and the tier and
that list are recorded in the scene's `authoring` block so it can be regenerated at a higher
mode later. A host or user may override single limits; outside unbounded every limit stays
finite. Hosts add their own hard limits on top (a Hermes run budget, an agent timeout, a cost
ceiling).

    {"authoring": {"tier": "standard", "research": "done", "sources": ["maker-specs", "ref-front"],
                   "review_rounds": 2, "outcome": "good", "next": ["trace the headstock from a side photo"]}}
"""

TIERS = {
    # wall clock in seconds; rounds; research counts apply only when research applies
    "quick": {"wall_clock_s": 120, "review_rounds": 0, "check_rounds": 3, "searches": 0, "sources": 0, "images": 0},
    "standard": {"wall_clock_s": 600, "review_rounds": 2, "check_rounds": 6, "searches": 5, "sources": 3, "images": 3},
    "showcase": {"wall_clock_s": 1800, "review_rounds": 4, "check_rounds": 10, "searches": 10, "sources": 6, "images": 6},
    # the rounds loop: the critic's all-3, two rounds in a row that do not beat the best, the user, a
    # default cap of 12 rounds or a 2-hour ceiling on ACTIVE time (an interruption does not count)
    # ends it; check rounds per round
    "masterpiece": {"wall_clock_s": 7200, "review_rounds": 12, "check_rounds": 8, "searches": 20, "sources": 12,
                    "images": 12},
    # masterpiece in 2 hours in all: the ceiling counts the critic's time too (request only)
    "timeboxed": {"wall_clock_s": 7200, "review_rounds": 12, "check_rounds": 8, "searches": 20, "sources": 12,
                  "images": 12},
    # the same loop with only its stop rules: no round cap, no time ceiling (explicit request only)
    "unbounded": {"wall_clock_s": None, "review_rounds": None, "check_rounds": 8, "searches": 20, "sources": 12,
                  "images": 12},
}
ROUNDS = ("masterpiece", "timeboxed", "unbounded")  # the tiers that run the rounds loop
IN_ALL = ("timeboxed",)  # the rounds tiers whose time ceiling counts the critic's time with the author's
UNCAPPED = "unbounded"
# the four modes a user chooses from; the old tier names stay as aliases
MODES = ("fast", "masterpiece", "timeboxed", "unbounded")
MODE_OF = {"quick": "fast", "standard": "fast", "showcase": "fast", "fast": "fast", "masterpiece": "masterpiece",
           "timeboxed": "timeboxed", "unbounded": "unbounded"}
FAST_TIER = "standard"  # "fast" on its own: the standard tier (showcase for a richer subject)
CRITERIA = ("silhouette", "proportions", "identity", "depth", "composition", "assembly", "motion", "density", "honesty")
DEFAULT = "standard"
# shares of the wall clock: research ends by RESEARCH_SHARE, a complete valid draft is on disk by
# DRAFT_BY, and at WRAP_UP nothing new is added: the saved draft is made valid and delivered
RESEARCH_SHARE = 0.4
DRAFT_BY = 0.4
WRAP_UP = 0.8
USE = {"quick": "fast mode: bulk imports and simple archetypes (the parameter path)",
       "standard": "fast mode: one entry, a generic subject or a simple object",
       "showcase": "fast mode for a richer subject: more references, more review rounds",
       "masterpiece": "a named subject whose likeness matters: rounds judged pairwise against the best, until two "
                      "rounds without a win (past the floor: every major axis 3, no major defect open), every "
                      "criterion 3, 12 rounds or the 2-hour ceiling",
       "timeboxed": "only on request: masterpiece in 2 hours in all, the critic's time counted with the author's",
       "unbounded": "only on explicit request: the same rounds with only the stop rules (two rounds without a win, "
                    "or every criterion 3); no round cap, no time ceiling; many rounds and hours at a high token cost"}
# what each mode costs, for the announcement and the docs (from the evaluation runs)
COST = {"fast": "10 minutes (30 for a richer subject); cents with a DeepSeek-class model (tested: DeepSeek V4.1 Flash)",
        "masterpiece": "up to 12 rounds and 2 hours of active work, plus the critic's time; the most tokens of a "
                       "normal run, so use a frontier model (tested: GPT-6.1 Sol, Claude Opus 5.5)",
        "timeboxed": "up to 12 rounds and 2 hours in all, the critic's time included; fewer rounds than masterpiece "
                     "when the critic is slow, so use a frontier model (tested: GPT-6.1 Sol, Claude Opus 5.5)",
        "unbounded": "no cap: many rounds and hours, at a high token cost; stop it at any round"}
# overrides may raise a limit, never remove it
CEILING = {"wall_clock_s": 7200, "review_rounds": 12, "check_rounds": 30, "searches": 40, "sources": 20, "images": 20}
LIMIT_HELP = {"wall_clock_s": "wall clock, seconds", "review_rounds": "review/improve rounds",
              "check_rounds": "check rounds", "searches": "web searches", "sources": "sources read",
              "images": "reference images viewed"}

RESEARCH = ("auto", "on", "off")  # the request: decide by the policy, or the user's override
# what an author records: researched, not needed (a generic subject), unavailable (no way to fetch, even through the
# host), off (the user said so); skipped (looked up nothing though it could) is still read in older scenes but no
# longer a choice: a named real subject is always researched (prompts.RESEARCH)
RESEARCH_RECORD = ("done", "not_needed", "skipped", "unavailable", "off")
# what every construct must record, in every mode (owner, 2026-12-21: "research is the core of construct"): it looks at
# the real things a design rests on, even an original or generic one (an eight-wheeled car "in the language of" real
# cars started from nothing); `check` refuses anything else and a rounds run will not start without it
ROUNDS_RESEARCH = ("done", "unavailable", "off")


def research_gap(doc, folder=None):
    """Why a construct's research record does not pass `check` (or open or close a rounds run), or None. Worlds
    research per building and are judged by their own rules. `folder`, the scene's project folder: there an
    "unavailable" record must be backed by the fetch tool's own record of a refused fetch (dossier/fetch-refused.json):
    a commission that searched the web once and then claimed it could not fetch passed without it (2026-12-21)."""
    if not isinstance(doc, dict) or doc.get("format") == "construct-world":
        return None
    a = doc.get("authoring") if isinstance(doc.get("authoring"), dict) else {}
    r = a.get("research")
    if r == "unavailable" and folder is not None and not _fetch_refused(folder):
        return ("research is recorded as \"unavailable\", but no fetch was ever refused in this project "
                "(dossier/fetch-refused.json, which `construct fetch` writes itself when the host has no network): "
                "run `construct fetch <url> --into <project folder>` for the real things the design rests on. If it "
                "works, save what it finds, cite it and record \"done\"; if it is refused, \"unavailable\" stands")
    if r in ROUNDS_RESEARCH:
        return None
    said = "no research is recorded" if r is None else "research is recorded as %r" % r
    return ("%s: every construct researches first, in every mode, even an original or generic design (the real "
            "things each part rests on: sizes, photographs, drawings), saved with `fetch` and cited in the scene. Record "
            "authoring.research \"done\" with those sources in authoring.sources; \"off\" only when the user said "
            "so; \"unavailable\" only when this host cannot fetch at all" % said)


def research_uncited(doc):
    """Warning message when a construct records research \"done\" without any fact or part citing a non-user
    source, or None. Worlds research per building."""
    if not isinstance(doc, dict) or doc.get("format") == "construct-world":
        return None
    a = doc.get("authoring") if isinstance(doc.get("authoring"), dict) else {}
    if a.get("research") != "done":
        return None
    non_user = {s["id"] for s in (doc.get("sources") or [])
                if isinstance(s, dict) and isinstance(s.get("id"), str)
                and s.get("kind") not in ("user_request", "user_supplied")}
    if not non_user:
        return "research is recorded as \"done\", but no non-user source is listed"
    fact_src = {f["key"]: f.get("source") for f in (doc.get("facts") or [])
                if isinstance(f, dict) and isinstance(f.get("key"), str)}
    if any(src in non_user for src in fact_src.values()):
        return None
    for p in doc.get("parts") or []:
        if not isinstance(p, dict):
            continue
        if p.get("source") in non_user:
            return None
        for b in p.get("basis") or []:
            if isinstance(b, str) and fact_src.get(b) in non_user:
                return None
            if isinstance(b, dict):
                if b.get("source") in non_user or fact_src.get(b.get("fact")) in non_user:
                    return None
    return "research is recorded as \"done\", but no fact or part cites any non-user source"

# Critics differ in leniency by model family: on the same Parthenon bundles, Gemini 4 Hydrogen critics gave a round
# eight 3s and a 2 where Claude Opus gave all 2s and a 1, with the same winner both times. A run that asks for it
# (`rounds start --confirm-family`) has an all-3 verdict confirmed by a critic of another family before it stops; by
# default any critic's winning all-3 stops the run, its model recorded and named.
FAMILIES = (("anthropic", ("claude", "opus", "sonnet", "haiku", "fable", "mythos")),
            ("openai", ("gpt", "o1-", "o3-", "o4-", "codex", "chatgpt")),
            ("google", ("gemini", "gemma")), ("deepseek", ("deepseek",)), ("xai", ("grok",)), ("meta", ("llama",)),
            ("alibaba", ("qwen",)), ("mistral", ("mistral", "mixtral", "codestral")), ("moonshot", ("kimi",)),
            ("nvidia", ("nemotron",)), ("zhipu", ("glm",)))


# Critics small or free enough to warn about (the guitars: a free model judged 12 rounds with flat scores, and a
# strong critic found real defects at once). A warning only: the round and `check` say so, the stop is not held back.
# Matched case-insensitively against the words of a model id ("gemini-2.5-flash", "gpt-4o-mini", "vendor/model:free"),
# never inside a word ("gemini" is not "mini"). A host sets its own list with CONSTRUCT_WEAK_CRITICS
# (comma-separated words); this is the one place it is kept.
WEAK_CRITICS = ("free", "flash", "mini", "nano", "lite", "haiku", "small")
WEAK_CRITICS_ENV = "CONSTRUCT_WEAK_CRITICS"


def weak_critic_words():
    """The words that mark a weak critic: CONSTRUCT_WEAK_CRITICS when set, else WEAK_CRITICS."""
    import os
    env = os.environ.get(WEAK_CRITICS_ENV)
    if env is not None and env.strip():
        return tuple(w.strip().lower() for w in env.split(",") if w.strip())
    return WEAK_CRITICS


def critic_strength(model):
    """"strong", "weak" (a word of its id is on the weak list) or "unknown" (no model recorded)."""
    import re
    if not isinstance(model, str) or not model.strip():
        return "unknown"
    words = set(re.split(r"[^a-z0-9]+", model.lower()))
    return "weak" if words & set(weak_critic_words()) else "strong"


def model_family(model):
    """The family a model id belongs to (anthropic, openai, google, ...), its first word when unknown, or None."""
    import re
    if not isinstance(model, str) or not model.strip():
        return None
    m = model.strip().lower().split("/")[-1]
    if re.match(r"o[134](?:$|[-_.:\s])", m):   # OpenAI's reasoning models, bare ("o3") or dated ("o3-2025-04-16")
        return "openai"
    for fam, marks in FAMILIES:
        if any(m.startswith(k) or ("-" + k) in m or (k + "-") in m for k in marks):
            return fam
    return re.split(r"[-_.:\s]", m)[0] or None


def confirms(critic_model, families, builder_model=None):
    """Whether this critic can confirm an all-3 verdict awaited in a run that asked for it (`--confirm-family`): its
    family is known and is neither one that gave the awaited all-3 nor the builder's."""
    fam = model_family(critic_model)
    return bool(fam) and fam not in families and fam != model_family(builder_model)


# How a world of a real place (and each construct made for it) is made: "standard" (a world), the pictures setting the
# look, every building researched by name, sizes found by that research graded by their source and only the rest
# inferred; or "measured" (a measured world), the same plus open footprints, heights and city data, a short dossier
# per building and a held-out check where one exists. Chosen once in the plan and kept in the world's record, so
# later changes keep it. Records written before 1.4 named them "picture" and "researched": read as the same.
APPROACH_MODES = ("standard", "measured")
APPROACH_OLD = {"picture": "standard", "researched": "measured"}


def approach_mode(block):
    """The mode of an `authoring.approach` block, old names read as the new ones; None when there is none."""
    mode = block.get("mode") if isinstance(block, dict) else None
    return APPROACH_OLD.get(mode, mode)
APPROACH_KEYS = {"mode", "place", "date", "fast", "data", "note", "faces"}
# a world member's modelled faces, each with the source that shows it or "inferred" (not photographed): the coverage gate
FACES = ("front", "rear", "left", "right", "roof", "court")
FACE_INFERRED = "inferred"


def check_approach(a, err, where, source_ids=None):
    """An `authoring.approach` block: {mode, place?, date?, fast?, data?, note?, faces?}. err(path, message);
    `source_ids`, when given, are the scene's sources a face may cite."""
    if not isinstance(a, dict) or set(a) - APPROACH_KEYS or "mode" not in a:
        err(where, "expected {mode: \"standard\" or \"measured\", place?, date?, fast?, data?, note?, faces?}")
        return
    if "faces" in a:
        f = a["faces"]
        if not isinstance(f, dict) or not f or set(f) - set(FACES):
            err(where + ".faces", "expected {face: source id(s) or \"inferred\"} for the modelled faces, each one of %s"
                % ", ".join(FACES))
        else:
            for face, v in f.items():
                ids = [v] if isinstance(v, str) else v
                if not (isinstance(ids, list) and ids and all(isinstance(x, str) and x for x in ids)) or \
                        (FACE_INFERRED in ids and len(ids) > 1):
                    err("%s.faces.%s" % (where, face), "expected the id of the source that shows it, a list of them, or "
                                                       "\"inferred\" (not photographed)")
                elif source_ids is not None:
                    for x in ids:
                        if x != FACE_INFERRED and x not in source_ids:
                            err("%s.faces.%s" % (where, face), "unknown source %r: cite a source of the scene that "
                                                               "shows this face, or say \"inferred\"" % (x,))
    if approach_mode(a) not in APPROACH_MODES:
        err(where + ".mode", "expected \"standard\" (a world: every building researched, found sizes graded by their "
                             "source) or \"measured\" (a measured world: open survey data and a dossier per building as well)")
    for k, n in (("place", 160), ("date", 60), ("note", 400)):
        if k in a and not (isinstance(a[k], str) and 0 < len(a[k]) <= n):
            err(where + "." + k, "expected text of at most %d characters" % n)
    if "fast" in a and not isinstance(a["fast"], bool):
        err(where + ".fast", "expected true or false")
    if "data" in a and a["data"] not in ("found", "none"):
        err(where + ".data", "expected \"found\" or \"none\" (measured, but no usable open data: say so)")
# outstanding and good are an independent critic's verdicts; self-reviewed is the author's own
# unfinished: a masterpiece (timeboxed, unbounded) whose rounds have not reached a stop rule; the build writes it
OUTCOMES = ("outstanding", "good", "self-reviewed", "limit", "unreviewed", "unfinished")
VERDICTS = ("outstanding", "good", "improve")
MAX_IDENTITY = 16
MAX_NEXT = 8

# words a host can find in a request: "research: on", "tier: showcase"
_REQUEST_KEYS = {"research": RESEARCH, "tier": tuple(TIERS) + ("fast",), "mode": tuple(MODE_OF)}


class TierError(ValueError):
    pass


def mode(name):
    """The mode a mode or tier name means: quick, standard and showcase are fast."""
    m = MODE_OF.get(str(name or "").lower())
    if m is None:
        raise TierError("the mode is one of %s (or a tier: %s)" % (", ".join(MODES), ", ".join(TIERS)))
    return m


def tier_of(name):
    """The tier whose limits a mode or tier name means: "fast" is the standard tier."""
    name = str(name or "").lower()
    if name == "fast":
        return FAST_TIER
    mode(name)
    return name


def limits(tier=DEFAULT, **overrides):
    """The tier's limits with any overrides applied (a mode name works too: fast is the standard
    tier); every limit finite and within CEILING, except in the rounds tiers: masterpiece's can be
    raised beyond it, and unbounded has no wall clock and no review round cap unless set."""
    tier = tier_of(tier) if tier in MODE_OF else tier
    if tier not in TIERS:
        raise TierError("tier is one of %s, or a mode: %s" % (", ".join(TIERS), ", ".join(MODES)))
    out = dict(TIERS[tier])
    for k, v in overrides.items():
        if v is None:
            continue
        if k not in out:
            raise TierError("unknown limit %r (one of %s)" % (k, ", ".join(out)))
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            raise TierError("%s must be a number" % k)
        lo = 1 if k in ("wall_clock_s", "check_rounds") else 0
        top = float("inf") if tier in ROUNDS else CEILING[k]
        if not lo <= v <= top or v == float("inf"):
            raise TierError("%s must be within %d..%d: limits can be raised, never removed" % (k, lo, CEILING[k]))
        out[k] = int(v) if k != "wall_clock_s" else float(v)
    out["tier"] = tier
    out["mode"] = MODE_OF[tier]
    return out


def from_request(text):
    """`research: on|off|auto`, `mode: fast|masterpiece|unbounded` and `tier: quick|standard|showcase|
    masterpiece|unbounded` written in a request; a mode is also given as its tier."""
    import re
    found = {}
    for key, options in _REQUEST_KEYS.items():
        m = re.search(r"\b%s\s*[:=]\s*(%s)\b" % (key, "|".join(options)), text or "", re.I)
        if m:
            found[key] = m.group(1).lower()
    if "mode" in found and "tier" not in found:
        found["tier"] = tier_of(found["mode"])
    elif found.get("tier") == "fast":
        found["tier"] = FAST_TIER
    return found


def choose(request="", named=False, category=None):
    """The mode the skill picks when the user names none, with why and what it costs. The author
    judges the subject (the request alone cannot say whether "Countach" is a car): `named` is a
    specific real subject named by brand and model or proper name, `category` its scene category.
    Masterpiece for a named vehicle or building, whose likeness matters; fast for the rest (generic
    subjects, simple objects, named objects a single pass draws well). Never timeboxed or unbounded:
    those are only ever the user's word. A mode or tier written in the request wins."""
    asked = from_request(request)
    if "tier" in asked:
        m = MODE_OF[asked["tier"]]
        return {"mode": m, "tier": asked["tier"], "why": "the request says so", "cost": COST[m], "chosen": False}
    if named and category in ("vehicle", "architecture"):
        return {"mode": "masterpiece", "tier": "masterpiece", "chosen": True, "cost": COST["masterpiece"],
                "why": "a specific named %s: its likeness matters" % ("vehicle" if category == "vehicle" else "building")}
    return {"mode": "fast", "tier": FAST_TIER, "chosen": True, "cost": COST["fast"],
            "why": "a named object a single pass draws well" if named else "a generic subject"}


# the models the evaluation runs recommend for hard subjects in the rounds modes
FRONTIER = ("sol", "opus")


def model_note(model, mode_name):
    """A recommendation when a smaller or cheaper model runs a rounds mode, or None."""
    if mode_name not in ROUNDS or not model or any(f in str(model).lower() for f in FRONTIER):
        return None
    return ("%s on a hard named subject: the evaluation runs recommend GPT-6.1 Sol or Claude Opus 5.5 for %s; smaller or "
            "cheaper models made scale errors or failed to save a scene. Fast mode suits them." % (model, mode_name))


def clock_rule(lim=None):
    """The time shares as one sentence (prompts and docs carry it)."""
    t = "Research takes at most %d%% of the time and ends in a first draft: a complete scene that passes " \
        "`check`, saved to disk by %d%% of the time (draft early; never hold the only copy in context). Then " \
        "improve it in place, re-checking and saving after every round, so a valid scene is always on disk. " \
        "At %d%% stop adding: make the saved scene valid and deliver it." % (
            RESEARCH_SHARE * 100, DRAFT_BY * 100, WRAP_UP * 100)
    if lim and (lim["wall_clock_s"] is None or lim.get("tier") in ROUNDS):
        return ("Rounds, not a schedule: save a complete scene that passes `check` after the first round and a "
                "checkpoint every round after that (`construct rounds`), so the best version is always on disk; %s." % (
                    "there is no time ceiling and no round cap: report every round, so the user can stop it"
                    if lim["wall_clock_s"] is None else "the %d-minute limit is a ceiling on %s" % (
                        lim["wall_clock_s"] // 60, "working time, the critic's included" if lim.get("tier") in IN_ALL
                        else "active time")))
    if lim:
        w = lim["wall_clock_s"]
        t += " (This run: research by %d s, a saved draft by %d s, wrap up at %d s.)" % (
            w * RESEARCH_SHARE, w * DRAFT_BY, w * WRAP_UP)
    return t


def table():
    """The tiers as a Markdown table (prompts and docs are generated from it)."""
    rows = ["| mode | tier | use | wall clock | review/improve rounds | check rounds | research, when it applies |",
            "|---|---|---|---|---|---|---|"]
    for name, t in TIERS.items():
        research = ("none beyond the source data" if not t["searches"] else
                    "≤%d searches, ≤%d sources read, ≤%d reference images" % (t["searches"], t["sources"], t["images"]))
        rows.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            MODE_OF[name], name, USE[name], "none" if t["wall_clock_s"] is None else "%d min%s" % (
                t["wall_clock_s"] // 60, " in all" if name in IN_ALL else " active" if name in ROUNDS else ""),
            "until the stop rules" if t["review_rounds"] is None else
            "0 (audit only)" if not t["review_rounds"] else "%d%s" % (t["review_rounds"], " (default cap)"
                                                                      if name in ROUNDS else ""),
            "%d per round" % t["check_rounds"] if name in ROUNDS else t["check_rounds"], research))
    return "\n".join(rows)


def check(c, a, source_ids, scene_sources, where="scene.authoring"):
    """Validate an `authoring` block with a scene `_Check`."""
    if not c.keys(a, {"tier", "research", "sources", "review_rounds", "outcome", "next", "identity", "critic", "compare",
                      "rounds", "provenance_note", "approach"}, {"tier", "research"}, where):
        return
    if "approach" in a:
        check_approach(a["approach"], c.err, where + ".approach", source_ids)
    if "provenance_note" in a:   # what the provenance view should say about how this construct records its evidence
        c.text(a["provenance_note"], where + ".provenance_note", 400)
    if "rounds" in a:  # the round timeline (`construct rounds` writes it)
        r = a["rounds"]
        if not isinstance(r, list) or len(r) > 40:
            c.err(where + ".rounds", "expected a list of at most 40 rounds")
        else:
            for i, e in enumerate(r):
                w = "%s.rounds[%d]" % (where, i)
                if c.keys(e, {"round", "result", "minutes", "changes", "summary"}, {"round", "result"}, w):
                    c.num(e.get("round"), w + ".round", 0, 1000, True)
                    c.choice(e.get("result"), ("baseline", "kept", "reverted"), w + ".result")
                    if "minutes" in e:
                        c.num(e["minutes"], w + ".minutes", 0, 100000)
                    if "summary" in e:
                        c.text(e["summary"], w + ".summary", 200)
                    if "changes" in e and not (isinstance(e["changes"], list) and all(isinstance(x, str) for x in e["changes"])):
                        c.err(w + ".changes", "expected ledger ids")
    c.choice(a.get("tier"), tuple(TIERS), where + ".tier")
    c.choice(a.get("research"), RESEARCH_RECORD, where + ".research")
    used = a.get("sources", [])
    if not isinstance(used, list) or len(used) > CEILING["sources"] + CEILING["images"]:
        c.err(where + ".sources", "expected a list of source ids", "type", '["maker-specs", "ref-front"]')
        used = []
    kinds = {s.get("id"): s.get("kind") for s in scene_sources if isinstance(s, dict) and isinstance(s.get("id"), str)}
    for i, sid in enumerate(used):
        if sid not in source_ids:
            c.err("%s.sources[%d]" % (where, i), "unknown source %r" % (sid,), "reference",
                  "List the ids of the scene's sources that research found.")
    looked_up = [s for s in used if isinstance(s, str) and kinds.get(s) not in (None, "user_request")]
    if a.get("research") == "done" and not looked_up:
        c.err(where + ".research", "research is \"done\" but no researched source is listed", "research",
              'List the sources you read or viewed in "sources" (each also in the scene\'s sources), or record '
              '"skipped" when you worked from what you already knew.')
    if "review_rounds" in a:
        c.num(a["review_rounds"], where + ".review_rounds", 0, 1000, True)
    ident = a.get("identity", [])
    if not isinstance(ident, list) or len(ident) > MAX_IDENTITY:
        c.err(where + ".identity", "expected a list of at most %d identity features" % MAX_IDENTITY, "type",
              '[{"feature": "periscope roof channel", "parts": ["roof-channel"], "source": "ref-top"}]')
        ident = []
    for i, item in enumerate(ident):
        w = "%s.identity[%d]" % (where, i)
        if c.keys(item, {"feature", "parts", "source", "note"}, {"feature", "parts"}, w):
            c.text(item.get("feature"), w + ".feature", 200)
            if not isinstance(item.get("parts"), list) or not all(isinstance(x, str) for x in item["parts"]):
                c.err(w + ".parts", "expected the ids of the parts that build this feature", "type", '["roof-channel"]')
            if "source" in item and item["source"] not in source_ids:
                c.err(w + ".source", "unknown source %r" % (item["source"],), "reference")
    comps = a.get("compare", [])
    if not isinstance(comps, list) or len(comps) > 8:
        c.err(where + ".compare", "expected at most 8 comparison records (construct compare --record writes them)", "type")
        comps = []
    for i, cp in enumerate(comps):
        w = "%s.compare[%d]" % (where, i)
        if c.keys(cp, {"view", "reference", "iou", "edge", "pass", "scene_sha256"},
                  {"view", "reference", "iou", "edge", "pass", "scene_sha256"}, w):
            c.text(cp.get("view"), w + ".view", 64)
            if cp.get("reference") not in source_ids:
                c.err(w + ".reference", "unknown source %r" % (cp.get("reference"),), "reference")
            c.num(cp.get("iou"), w + ".iou", 0, 1)
            c.num(cp.get("edge"), w + ".edge", 0, 10)
            if not isinstance(cp.get("pass"), bool):
                c.err(w + ".pass", "expected true or false")
    if "critic" in a:
        cr, w = a["critic"], where + ".critic"
        if c.keys(cr, {"scene_sha256", "verdict", "scores", "round", "model", "defects"}, {"scene_sha256", "verdict", "scores"}, w):
            if not (isinstance(cr.get("scene_sha256"), str) and len(cr["scene_sha256"]) == 64):
                c.err(w + ".scene_sha256", "expected the 64-hex hash of the scene the critic judged", "type")
            c.choice(cr.get("verdict"), VERDICTS, w + ".verdict")
            sc = cr.get("scores")
            if c.keys(sc, set(CRITERIA), set(CRITERIA), w + ".scores") and all(k in sc for k in CRITERIA):
                for k in CRITERIA:
                    c.num(sc[k], "%s.scores.%s" % (w, k), 0, 3, True)
            if "round" in cr:
                c.num(cr["round"], w + ".round", 0, 1000, True)
            if "model" in cr:
                c.text(cr["model"], w + ".model", 120)
            if "defects" in cr:
                c.num(cr["defects"], w + ".defects", 0, 1000, True)
    if "outcome" in a:
        c.choice(a["outcome"], OUTCOMES, where + ".outcome")
    nxt = a.get("next", [])
    if not isinstance(nxt, list) or len(nxt) > MAX_NEXT:
        c.err(where + ".next", "expected at most %d short improvement notes" % MAX_NEXT, "type",
              '["trace the headstock from a side photo"]')
    else:
        for i, n in enumerate(nxt):
            c.text(n, "%s.next[%d]" % (where, i), 300)


def audit(scene, add, warnings):
    """Audit warnings about an `authoring` block (validation already passed)."""
    a = scene.get("authoring")
    if not a:
        return
    kinds = {s["id"]: s["kind"] for s in scene.get("sources", [])}
    looked_up = [s for s in a.get("sources", []) if kinds.get(s) not in ("user_request", "user_supplied")]
    tier = TIERS[a["tier"]]
    parts = {p["id"] for p in scene.get("parts", [])}
    for item in a.get("identity", []):
        missing = [x for x in item["parts"] if x not in parts]
        if not item["parts"] or missing:
            add(warnings, "identity-unbuilt", None, "identity feature %r has %s: build it, or say in next why it is "
                "missing" % (item["feature"], "no part" if not item["parts"] else "unknown parts " + ", ".join(missing)))
    if a["tier"] in ("showcase",) + ROUNDS and not a.get("identity"):
        add(warnings, "no-checklist", None, "no identity checklist: write the features that make the subject itself "
            "(from research) in authoring.identity, each with the parts that build it")
    critic = a.get("critic")
    if critic:
        if critic["scene_sha256"] != critic_hash(scene):
            add(warnings, "critic-stale", None, "the critic judged another version of this scene: run the critic again")
        strength = critic_strength(critic.get("model"))
        if strength == "weak":
            add(warnings, "critic-weak", None, "the recorded critic (%s) is a small or free model: its verdict counts, "
                "but have a model not on the weak list judge too" % critic["model"])
        elif strength == "unknown":
            add(warnings, "critic-unknown", None, "no model is recorded for the critic: record the model that judged "
                "(its verdict counts, unnamed)")
        best = min(critic["scores"].values())
        if critic["verdict"] == "outstanding" and best < 3 or critic["verdict"] == "good" and best < 2:
            add(warnings, "critic-claim", None, "the critic's verdict %r does not match its scores (lowest %d)" % (
                critic["verdict"], best))
    from . import compare as compare_mod
    current = critic_hash(scene)
    for cp in a.get("compare", []):
        if cp["scene_sha256"] != current:
            add(warnings, "compare-stale", None, "the %s comparison was made on another version: compare again" % cp["view"])
    passing = [cp for cp in a.get("compare", []) if cp["pass"] and cp["scene_sha256"] == current]
    if compare_mod.needs_likeness(scene) and a.get("outcome") == "outstanding" and not passing:
        add(warnings, "likeness", None, "an outstanding %s needs a passing silhouette comparison with a traced "
            "reference (construct compare --record)" % ("vehicle" if scene["subject"]["category"] == "vehicle"
                                                        else "landmark"))
    outcome = a.get("outcome")
    if outcome in ("outstanding", "good") and (not critic or critic["verdict"] != outcome):
        add(warnings, "self-graded", None, "outcome %r is an independent critic's verdict, and there is no matching "
            "critic record: run construct critique, or record \"self-reviewed\"" % outcome)
    if a["research"] == "done" and len(looked_up) > tier["sources"] + tier["images"]:
        add(warnings, "tier-budget", None, "%d researched sources is beyond the %s tier (%d sources, %d images): "
            "keep the few that carry the identity, or record a higher tier" % (
                len(looked_up), a["tier"], tier["sources"], tier["images"]))
    if a["research"] != "done" and looked_up:
        add(warnings, "research", None, "sources %s are listed but research is %r: record \"done\" when you looked "
            "things up" % (", ".join(looked_up), a["research"]))
    rounds = a.get("review_rounds")
    if isinstance(rounds, int) and tier["review_rounds"] is not None and rounds > tier["review_rounds"]:
        add(warnings, "tier-rounds", None, "%d review rounds is beyond the %s tier's %d: stop at the cap and deliver "
            "the saved scene with its next notes (or record a higher tier the user asked for)" % (
                rounds, a["tier"], tier["review_rounds"]))
    if a.get("outcome") == "limit" and not a.get("next"):
        add(warnings, "authoring", None, "stopped at a limit with no \"next\" notes: say what the next improvement would be")


def critic_hash(doc):
    """The hash a critic records: the scene (a parameter document is expanded first) without its
    authoring block, which the critic's own record changes."""
    from . import params
    from . import scene as scene_mod
    d = {k: v for k, v in doc.items() if k != "authoring"}
    if params.is_params(d):
        d = params.expand(d)
    return scene_mod.canonical_sha256(d)


def authoring_schema():
    """JSON Schema of the authoring block (the parameter schema and geometry schema carry it)."""
    return {
        "type": "object", "additionalProperties": False, "required": ["tier", "research"],
        "description": "How the construct was authored: the effort tier, whether research was done and from which "
                       "sources, the identity checklist, the independent critic's record and what would improve it next.",
        "properties": {
            "tier": {"enum": list(TIERS)}, "research": {"enum": list(RESEARCH_RECORD)},
            "sources": {"type": "array", "items": {"type": "string"}},
            "review_rounds": {"type": "integer", "minimum": 0, "maximum": 1000},
            "outcome": {"enum": list(OUTCOMES)},
            "next": {"type": "array", "maxItems": MAX_NEXT, "items": {"type": "string", "maxLength": 300}},
            "provenance_note": {"type": "string", "maxLength": 400,
                                "description": "shown in the provenance view: how this construct records its evidence"},
            "identity": {"type": "array", "maxItems": MAX_IDENTITY, "items": {
                "type": "object", "additionalProperties": False, "required": ["feature", "parts"],
                "properties": {"feature": {"type": "string", "maxLength": 200},
                               "parts": {"type": "array", "items": {"type": "string"}},
                               "source": {"type": "string"}, "note": {"type": "string"}}}},
            "rounds": {"type": "array", "maxItems": 40, "items": {
                "type": "object", "additionalProperties": False, "required": ["round", "result"],
                "properties": {"round": {"type": "integer", "minimum": 0}, "result": {"enum": ["baseline", "kept", "reverted"]},
                               "minutes": {"type": "number", "minimum": 0},
                               "changes": {"type": "array", "items": {"type": "string"}},
                               "summary": {"type": "string", "maxLength": 200}}}},
            "compare": {"type": "array", "maxItems": 8, "items": {
                "type": "object", "additionalProperties": False,
                "required": ["view", "reference", "iou", "edge", "pass", "scene_sha256"],
                "properties": {"view": {"type": "string"}, "reference": {"type": "string"},
                               "iou": {"type": "number", "minimum": 0, "maximum": 1},
                               "edge": {"type": "number", "minimum": 0}, "pass": {"type": "boolean"},
                               "scene_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}}},
            "critic": {"type": "object", "additionalProperties": False, "required": ["scene_sha256", "verdict", "scores"],
                       "properties": {"scene_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                                      "verdict": {"enum": list(VERDICTS)},
                                      "scores": {"type": "object", "additionalProperties": False,
                                                 "required": list(CRITERIA),
                                                 "properties": {k: {"type": "integer", "minimum": 0, "maximum": 3}
                                                                for k in CRITERIA}},
                                      "round": {"type": "integer", "minimum": 0},
                                      "model": {"type": "string", "maxLength": 120},
                                      "defects": {"type": "integer", "minimum": 0}}},
        },
    }


def _fetch_refused(folder):
    """Whether `construct fetch` recorded a refused fetch in this project's dossier (fetch.refused)."""
    import json as _json
    from pathlib import Path as _Path
    try:
        entries = _json.loads((_Path(folder) / "dossier" / "fetch-refused.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(entries, list) and any(isinstance(e, dict) and e.get("at") for e in entries)
