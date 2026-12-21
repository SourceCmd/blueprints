#!/usr/bin/env python3
"""Validate every blueprint and build the catalog's index.json.

The index is the one file a keep verifies (one Ed25519 signature over its
exact bytes) before it stores anything from this catalog. It names every
blueprint, its kind, format and version, a summary for browsing, and the
sha256 of each of its files (blueprint.yaml, and from format 4 its photo.jpg),
so the signature covers every version number and every byte: a rollback or a
tampered file is detectable.

This script is the catalog's lint and build in one. It applies:

  * the format (SCHEMA.md): kind and format first, then strict fields, so an
    unknown field (a declared risk, a rule, a path, an owner's note) fails
    the build by name;
  * the catalog's rules (README.md, "Curation"): the id's author namespace
    and the file's place in the tree; a persona's "Who you are, and aren't"
    guardrails and "inspired by" summary; a character's "Who you are"; no
    personal data (emails, phone numbers, IP addresses, home-folder paths,
    secrets);
  * a format-4 photo's shape: a baseline JPEG, exactly 512x512, at most
    256 KB, with no metadata (EXIF, XMP, ICC, comments or anything else in
    an APPn segment beyond a bare JFIF header). Whether it's original art
    is the reviewer's call (SCHEMA.md, "Format 4");
  * from format 5, no restated mechanics: a persona or instructions naming a
    `keepcmd` command one of the Keep's built-in modules teaches is refused
    (scripts/mechanics.json, SCHEMA.md "Format 5").

Keeps parse every file again with their own parser before storing it, and
the publish step runs that same parser over this build's output, so the two
can't silently disagree: a file that passes here and fails there stops the
publish.

Deterministic: sorted keys, no timestamp, LF endings, trailing newline.

Usage:
    scripts/build-index.py <catalog_version> [output_path]
    scripts/build-index.py --check            # lint only, no output
"""

import hashlib
import json
import os
import re
import sys

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is required: pip install pyyaml (or apt install python3-yaml)")

INDEX_SCHEMA = 1
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLUEPRINTS_DIR = os.path.join(REPO_ROOT, "blueprints")
FILE_NAME = "blueprint.yaml"
PHOTO_NAME = "photo.jpg"
MAX_BYTES = 64 << 10
PHOTO_MAX_BYTES = 256 << 10
PHOTO_SIDE = 512

FORMATS = {"agent": [1, 2, 3, 4, 5, 6]}

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}/[a-z0-9][a-z0-9-]{0,63}$")
SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
CATALOG_VERSION_RE = re.compile(r"^[0-9]{1,9}(\.[0-9]{1,9}){0,4}$")
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
HARNESS_RE = TAG_RE
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,79}$")
SLUG_RE = re.compile(r"^[a-z0-9_][a-z0-9_-]*/[a-z0-9_][a-z0-9_-]*$")
TOOL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
CATEGORY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
ACTION_RE = re.compile(r"^[a-z0-9_]{1,64}$")

# The agent kind, format 1: every field there is (SCHEMA.md). Anything else
# is refused.
TOP = {"kind", "format", "id", "version", "display_name", "summary", "tags",
       "author", "apps", "min_keep_version", "agent", "personal_hints",
       "runs_on", "skills", "asks", "needs"}
AGENT = {"name", "persona", "job", "instructions"}
# Format 3 (D-469): whether the agent hears every message, and whether it
# shows when it's working.
AGENT_3 = AGENT | {"hears", "shows_working"}
RUNS_ON = {"harnesses", "model", "prefer_models"}
SKILL = {"skill", "version"}
ASKS = {"tools", "network", "own_folder", "folders", "manage"}
# Management asks (added to format 1, 2026-10-09): rights over the owner's
# agents, by the keep's entity action. Never pre-ticked at review.
# space.survey (D-575, D-576; Keep Cmd 0.1.91): the chief of staff's read of
# the person's setup; ticked, the line names the agent made from it. The list
# mirrors ManageActions in the Keep's internal/blueprint.
MANAGE = {"action", "why"}
MANAGE_ACTIONS = ["agent.create", "agent.update", "agent.add_to_chat", "agent.sleep", "agent.wake", "agent.retire",
                  "space.survey"]
TOOL = {"tool", "pattern", "why"}
NETWORK = {"open", "host", "category", "why"}
OWN_FOLDER = {"access", "why"}
FOLDER = {"access", "label", "why"}
NEEDS = {"plugins"}
PLUGIN = {"plugin", "actions", "why", "optional"}
# Format 2 (D-420) adds grant: the level the job asks for on a connection
# of the plugin, reads (the default) or everything.
PLUGIN_2 = PLUGIN | {"grant"}
GRANTS = ["reads", "everything"]
# Format 4 (D-473): a photo beside the file, the voice it suggests, and the
# household's screens and voice it wants, each with why.
TOP_4 = TOP | {"photo", "voice"}
VOICE = {"wake_word", "fallback_wake_word"}
NEEDS_4 = NEEDS | {"displays", "voice"}
NEED_WHY = {"why"}
# Format 5 (D-474 phase 5): the catalog modules the job uses, in place of
# skills, which it took over (none was ever published).
TOP_5 = (TOP_4 - {"skills"}) | {"modules"}
MODULE = {"module", "version"}
MODULES_MAX = 32
# A catalog module's id, as the Keep's (agentmodules.CatalogIDRE).
MODULE_ID_RE = re.compile(r"^[a-z0-9_][a-z0-9_-]{0,39}/[a-z0-9_][a-z0-9_-]{0,63}$")
# Fields a later format no longer reads: refused by name, saying what took
# their place, in a file of that format or later.
# Format 6 (D-506): the agent's bio, a short "who is this" for the people
# in its chats, at most BIO_MAX characters once cleaned as the Keep cleans it.
AGENT_6 = AGENT_3 | {"bio"}
BIO_MAX = 280
DROPPED = {5: [("skills", "catalog modules are listed under modules")]}

# The lint against restated mechanics (format 5): the `keepcmd` commands
# the Keep's built-in modules teach. The list is the Keep's
# (internal/agentmodules/mechanics.go in the Source Cmd repo), generated by
# `blueprintcheck -mechanics` into scripts/mechanics.json; regenerate it
# when the Keep's list changes. Each pattern is in the syntax Go's regexp
# and Python's re share, so both lints refuse the same text.
MECHANICS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mechanics.json")


def load_mechanics(path=MECHANICS_FILE):
    with open(path, encoding="utf-8") as f:
        items = json.load(f)["mechanics"]
    return [(re.compile(m["pattern"]), m["command"], m["module"]) for m in items]


MECHANICS = load_mechanics()
WAKE_WORD_MAX = 40
# Home Assistant's built-in wake words that work both in the openWakeWord
# add-on (Wyoming) and on-device with microWakeWord (Voice PE, S3-BOX): the
# fallback has to work on whatever speaker the household has. openWakeWord
# also ships "Hey Rhasspy", which microWakeWord doesn't, so it's left out.
FALLBACK_WAKE_WORDS = ["Okay Nabu", "Hey Jarvis", "Hey Mycroft", "Alexa"]

PERSONA_SECTION = "Who you are, and aren't"
CHARACTER_SECTION = "Who you are"
PERSONA_GUARDRAILS = [("ai persona", "that it's an AI persona"),
                      ("never claim", "that it never claims to be the person"),
                      ("invent quotes", "that it never invents quotes"),
                      ("endorse", "that it never implies the person's endorsement")]
CHARACTER_GUARDRAILS = [("ai character", "that it's an AI character"),
                        ("never claim", "that it never claims to be a real person")]
PERSONAL_DATA = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"), "an email address"),
    (re.compile(r"(^|[^\d.])\d{1,3}(\.\d{1,3}){3}($|[^\d.]|\.($|[^\d]))"), "an IP address"),
    (re.compile(r"\(?\b\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b"), "a phone number"),
    (re.compile(r"\+\d{1,3}[ .-]?\(?\d{1,4}\)?[ .-]?\d{3,4}[ .-]?\d{3,4}"), "a phone number"),
    (re.compile(r"(/home/|/Users/|~/|[A-Za-z]:\\)"), "a home-folder path"),
    (re.compile(r"(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|xox[bp]-|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY)"),
     "something like a secret"),
]


class Problems:
    def __init__(self, where):
        self.where = where
        self.items = []

    def add(self, msg):
        self.items.append(msg)


def check_keys(p, obj, allowed, where):
    if not isinstance(obj, dict):
        p.add("%s must be a mapping" % where)
        return {}
    for k in obj:
        if k not in allowed:
            p.add("unknown field %r in %s" % (k, where))
    return obj


def check_text(p, field, v, cap, required):
    if v is None or (isinstance(v, str) and v.strip() == ""):
        if required:
            p.add("%s is required" % field)
        return
    if not isinstance(v, str):
        p.add("%s must be text" % field)
        return
    if len(v.encode()) > cap:
        p.add("%s is %d bytes; at most %d" % (field, len(v.encode()), cap))
    if any((ord(c) < 0x20 and c not in "\n\t") or ord(c) == 0x7F for c in v):
        p.add("%s holds a control character" % field)


def clean_bio(s):
    """The bio as the Keep keeps and shows it (blueprint.CleanBio): controls
    and direction-flipping characters dropped, whitespace runs one space."""
    out, space = [], False
    for c in s:
        o = ord(c)
        if c.isspace():
            space = True
            continue
        if o < 0x20 or 0x7F <= o <= 0x9F or 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069 or o in (0x200E, 0x200F, 0x061C):
            continue
        if space and out:
            out.append(" ")
        space = False
        out.append(c)
    return "".join(out)


def as_list(p, v, field):
    if v is None:
        return []
    if not isinstance(v, list):
        p.add("%s must be a list" % field)
        return []
    return v


def section(md, title):
    lines = md.split("\n")
    for i, line in enumerate(lines):
        lv, name = heading(line)
        if lv and name.lower() == title.lower():
            body = []
            for m in lines[i + 1:]:
                l2, _ = heading(m)
                if l2 and l2 <= lv:
                    break
                body.append(m)
            return "\n".join(body)
    return None


def heading(line):
    t = line.strip()
    n = len(t) - len(t.lstrip("#"))
    if n == 0 or n > 6 or n >= len(t) or t[n] != " ":
        return 0, ""
    return n, t[n:].strip()


def fold(s):
    return " ".join(s.lower().split())


def validate(doc, p):
    """The format: SCHEMA.md, agent formats 1 to 6."""
    if not isinstance(doc, dict):
        p.add("not a YAML mapping")
        return None
    kind = doc.get("kind")
    if not kind:
        if "blueprint_schema" in doc or "items" in doc:
            p.add("made for Hearth's old blueprint format, which keeps don't read")
        else:
            p.add("no kind")
        return None
    if kind not in FORMATS:
        p.add("kind %r isn't one keeps read" % kind)
        return None
    fmt = doc.get("format")
    if not isinstance(fmt, int) or isinstance(fmt, bool) or fmt not in FORMATS[kind]:
        p.add("format %r isn't one keeps read for kind %s (%s)" % (fmt, kind, FORMATS[kind]))
        return None

    for dropped_in, fields in DROPPED.items():
        for field, instead in fields:
            if fmt >= dropped_in and field in doc:
                p.add("field \"%s\" isn't read from format %d: %s" % (field, dropped_in, instead))
    if fmt >= 5:
        # A dropped field was refused by name above, not again as unknown.
        allowed = TOP_5 | {f for fs in DROPPED.values() for f, _ in fs}
    else:
        allowed = TOP_4 if fmt >= 4 else TOP
    check_keys(p, doc, allowed, "the file")
    if not isinstance(doc.get("id"), str) or not ID_RE.match(doc["id"]):
        p.add("id must be <author namespace>/<slug>, lowercase (e.g. sourcecmd/researcher)")
    if not isinstance(doc.get("version"), str) or not SEMVER_RE.match(doc["version"]):
        p.add("version must be semver (1.0.0), quoted if YAML would read it as a number")
    check_text(p, "display_name", doc.get("display_name"), 60, True)
    check_text(p, "summary", doc.get("summary"), 300, True)
    check_text(p, "author", doc.get("author"), 60, True)
    tags = as_list(p, doc.get("tags"), "tags")
    if len(tags) > 12:
        p.add("at most 12 tags")
    for i, t in enumerate(tags):
        if not isinstance(t, str) or not TAG_RE.match(t):
            p.add("tags[%d] must be lowercase letters, digits and dashes" % i)
    if len(set(map(str, tags))) != len(tags):
        p.add("a tag is listed twice")
    apps = as_list(p, doc.get("apps"), "apps")
    if not apps:
        p.add("apps must name at least one of loop, hearth")
    for i, a in enumerate(apps):
        if a not in ("loop", "hearth"):
            p.add("apps[%d] must be loop or hearth" % i)
    if len(set(map(str, apps))) != len(apps):
        p.add("an app is listed twice")
    mkv = doc.get("min_keep_version")
    if mkv is not None and (not isinstance(mkv, str) or not SEMVER_RE.match(mkv)):
        p.add("min_keep_version must be semver (0.9.0)")

    agent = check_keys(p, doc.get("agent"), AGENT_6 if fmt >= 6 else AGENT_3 if fmt >= 3 else AGENT, "agent")
    if "hears" in agent and agent["hears"] not in ("mentions", "everything"):
        p.add("agent.hears is mentions or everything")
    if "shows_working" in agent and not isinstance(agent["shows_working"], bool):
        p.add("agent.shows_working is true or false")
    check_text(p, "agent.name", agent.get("name"), 60, True)
    check_text(p, "agent.persona", agent.get("persona"), 4 << 10, False)
    check_text(p, "agent.job", agent.get("job"), 120, True)
    check_text(p, "agent.bio", agent.get("bio"), 4 * BIO_MAX, False)
    if isinstance(agent.get("bio"), str) and len(clean_bio(agent["bio"])) > BIO_MAX:
        p.add("agent.bio is %d characters; at most %d" % (len(clean_bio(agent["bio"])), BIO_MAX))
    check_text(p, "agent.instructions", agent.get("instructions"), 32 << 10, True)

    hints = as_list(p, doc.get("personal_hints"), "personal_hints")
    if len(hints) > 10:
        p.add("at most 10 personal_hints")
    for i, h in enumerate(hints):
        check_text(p, "personal_hints[%d]" % i, h, 200, True)

    runs_on = check_keys(p, doc.get("runs_on") or {}, RUNS_ON, "runs_on")
    hs = as_list(p, runs_on.get("harnesses"), "runs_on.harnesses")
    for i, h in enumerate(hs):
        if not isinstance(h, str) or not HARNESS_RE.match(h):
            p.add("runs_on.harnesses[%d] must be a harness name (claude-code, codex)" % i)
    if runs_on.get("model") not in (None, "", "economical", "capable"):
        p.add("runs_on.model must be economical or capable")
    pm = runs_on.get("prefer_models") or {}
    if not isinstance(pm, dict):
        p.add("runs_on.prefer_models must be a mapping")
        pm = {}
    for h, models in pm.items():
        if not isinstance(h, str) or not HARNESS_RE.match(h):
            p.add("runs_on.prefer_models has a key that isn't a harness name")
        models = as_list(p, models, "runs_on.prefer_models.%s" % h)
        if not models:
            p.add("runs_on.prefer_models.%s must list at least one model" % h)
        for m in models:
            if not isinstance(m, str) or not MODEL_RE.match(m):
                p.add("runs_on.prefer_models.%s has a model that isn't a model name" % h)

    for i, s in enumerate(as_list(p, doc.get("skills"), "skills")):
        s = check_keys(p, s, SKILL, "skills[%d]" % i)
        if not isinstance(s.get("skill"), str) or not SLUG_RE.match(s["skill"]):
            p.add("skills[%d].skill must be a catalog slug (namespace/name)" % i)
        if not isinstance(s.get("version"), str) or not SEMVER_RE.match(s["version"]):
            p.add("skills[%d].version must be semver" % i)

    mods = as_list(p, doc.get("modules"), "modules")
    if len(mods) > MODULES_MAX:
        p.add("at most %d modules" % MODULES_MAX)
    seen_modules = set()
    for i, m in enumerate(mods):
        m = check_keys(p, m, MODULE, "modules[%d]" % i)
        mid = m.get("module")
        if not isinstance(mid, str) or not MODULE_ID_RE.match(mid):
            p.add("modules[%d].module must be a catalog module (namespace/name)" % i)
        elif mid in seen_modules:
            p.add("module %s is listed twice" % mid)
        else:
            seen_modules.add(mid)
        if not isinstance(m.get("version"), str) or not SEMVER_RE.match(m["version"]):
            p.add("modules[%d].version must be semver" % i)

    asks = check_keys(p, doc.get("asks") or {}, ASKS, "asks")
    for i, t in enumerate(as_list(p, asks.get("tools"), "asks.tools")):
        t = check_keys(p, t, TOOL, "asks.tools[%d]" % i)
        if not isinstance(t.get("tool"), str) or not TOOL_RE.match(t["tool"]):
            p.add("asks.tools[%d].tool must be a tool name (WebSearch, Bash)" % i)
        check_text(p, "asks.tools[%d].pattern" % i, t.get("pattern"), 80, False)
        check_text(p, "asks.tools[%d].why" % i, t.get("why"), 300, True)
    for i, n in enumerate(as_list(p, asks.get("network"), "asks.network")):
        n = check_keys(p, n, NETWORK, "asks.network[%d]" % i)
        named = [k for k in ("open", "host", "category") if n.get(k)]
        if len(named) != 1:
            p.add("asks.network[%d] must name exactly one of open, host, category" % i)
        if n.get("open") and n["open"] != "web":
            p.add("asks.network[%d].open must be web" % i)
        if n.get("host") and not (isinstance(n["host"], str) and HOST_RE.match(n["host"])):
            p.add("asks.network[%d].host must be a lowercase host name" % i)
        if n.get("category") and not (isinstance(n["category"], str) and CATEGORY_RE.match(n["category"])):
            p.add("asks.network[%d].category must be a category name" % i)
        check_text(p, "asks.network[%d].why" % i, n.get("why"), 300, True)
    if asks.get("own_folder") is not None:
        f = check_keys(p, asks["own_folder"], OWN_FOLDER, "asks.own_folder")
        if f.get("access") not in ("read", "read-write"):
            p.add("asks.own_folder.access must be read or read-write")
        check_text(p, "asks.own_folder.why", f.get("why"), 300, True)
    for i, f in enumerate(as_list(p, asks.get("folders"), "asks.folders")):
        f = check_keys(p, f, FOLDER, "asks.folders[%d]" % i)
        if f.get("access") not in ("read", "read-write"):
            p.add("asks.folders[%d].access must be read or read-write" % i)
        check_text(p, "asks.folders[%d].label" % i, f.get("label"), 80, True)
        if isinstance(f.get("label"), str) and re.search(r"[/\\~]", f["label"]):
            p.add("asks.folders[%d].label must be a label, never a path" % i)
        check_text(p, "asks.folders[%d].why" % i, f.get("why"), 300, True)

    seen_manage = set()
    for i, m in enumerate(as_list(p, asks.get("manage"), "asks.manage")):
        m = check_keys(p, m, MANAGE, "asks.manage[%d]" % i)
        if m.get("action") not in MANAGE_ACTIONS:
            p.add("asks.manage[%d].action must be one of %s" % (i, ", ".join(MANAGE_ACTIONS)))
        elif m["action"] in seen_manage:
            p.add("asks.manage action %s is listed twice" % m["action"])
        else:
            seen_manage.add(m["action"])
        check_text(p, "asks.manage[%d].why" % i, m.get("why"), 300, True)

    if "photo" in doc and doc["photo"] != PHOTO_NAME:
        p.add("photo must be %s (the file beside %s)" % (PHOTO_NAME, FILE_NAME))
    if "voice" in doc:
        voice = check_keys(p, doc["voice"], VOICE, "voice")
        ww = voice.get("wake_word")
        if ww is not None:
            if not isinstance(ww, str) or not ww.strip():
                p.add("voice.wake_word must be text")
            elif len(ww) > WAKE_WORD_MAX or "\n" in ww or "\t" in ww:
                p.add("voice.wake_word is one line of at most %d characters" % WAKE_WORD_MAX)
            else:
                check_text(p, "voice.wake_word", ww, 4 * WAKE_WORD_MAX, True)
        fb = voice.get("fallback_wake_word")
        if fb is not None and fb not in FALLBACK_WAKE_WORDS:
            p.add("voice.fallback_wake_word must be one of Home Assistant's built-in wake words: %s"
                  % ", ".join(FALLBACK_WAKE_WORDS))

    needs = check_keys(p, doc.get("needs") or {}, NEEDS_4 if fmt >= 4 else NEEDS, "needs")
    for k in ("displays", "voice"):
        if k in needs:
            n = check_keys(p, needs[k], NEED_WHY, "needs.%s" % k)
            check_text(p, "needs.%s.why" % k, n.get("why"), 300, True)
    for i, pl in enumerate(as_list(p, needs.get("plugins"), "needs.plugins")):
        pl = check_keys(p, pl, PLUGIN_2 if fmt >= 2 else PLUGIN, "needs.plugins[%d]" % i)
        if not isinstance(pl.get("plugin"), str) or not SLUG_RE.match(pl["plugin"]):
            p.add("needs.plugins[%d].plugin must be a catalog slug (namespace/name)" % i)
        for a in as_list(p, pl.get("actions"), "needs.plugins[%d].actions" % i):
            if not isinstance(a, str) or not ACTION_RE.match(a):
                p.add("needs.plugins[%d].actions must be action names" % i)
                break
        if pl.get("optional") is not None and not isinstance(pl["optional"], bool):
            p.add("needs.plugins[%d].optional must be true or false" % i)
        check_text(p, "needs.plugins[%d].why" % i, pl.get("why"), 300, True)
        if pl.get("grant") is not None and pl["grant"] not in GRANTS:
            p.add("needs.plugins[%d].grant must be reads or everything" % i)
    return doc


# JPEG markers (ITU T.81, Annex B).
SOI, EOI, SOS, SOF0, APP0, COM = 0xD8, 0xD9, 0xDA, 0xC0, 0xE0, 0xFE
# Segments a plain baseline image is made of, besides SOF0, SOS and a bare
# JFIF APP0: quantization and Huffman tables, the restart interval.
PLAIN_SEGMENTS = {0xDB: "DQT", 0xC4: "DHT", 0xDD: "DRI"}


def check_photo(b):
    """A blueprint's photo: a baseline JPEG, exactly 512x512, at most 256 KB,
    with no metadata. Walks the JPEG's markers (no image library needed) and
    returns what's wrong, or [] when it's fine. The keep decodes it again
    before it uses it (validAvatarJPEG)."""
    out = []
    if len(b) > PHOTO_MAX_BYTES:
        out.append("%d bytes; at most %d (256 KB)" % (len(b), PHOTO_MAX_BYTES))
    if b[:2] != b"\xff\xd8":
        return out + ["isn't a JPEG"]
    i, n, sof, scans = 2, len(b), None, 0
    while True:
        if i >= n or b[i] != 0xFF:
            return out + ["isn't a well-formed JPEG (no marker at byte %d)" % i]
        while i < n and b[i] == 0xFF:  # fill bytes
            i += 1
        if i >= n:
            return out + ["isn't a well-formed JPEG (ends in a marker)"]
        m = b[i]
        i += 1
        if m == EOI:
            if i != n:
                out.append("holds %d bytes after the end of the image" % (n - i))
            break
        if m == SOI or 0xD0 <= m <= 0xD7 or m == 0x01:
            return out + ["isn't a well-formed JPEG (stray marker 0x%02X)" % m]
        if i + 2 > n:
            return out + ["isn't a well-formed JPEG (cut short)"]
        length = int.from_bytes(b[i:i + 2], "big")
        if length < 2 or i + length > n:
            return out + ["isn't a well-formed JPEG (a segment runs past the end)"]
        seg = b[i + 2:i + length]
        i += length
        if m == SOF0:
            if sof is not None:
                out.append("has more than one frame")
            if len(seg) < 6:
                return out + ["isn't a well-formed JPEG (short frame header)"]
            sof = (seg[0], int.from_bytes(seg[1:3], "big"), int.from_bytes(seg[3:5], "big"), seg[5])
        elif 0xC1 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
            out.append("isn't a baseline JPEG (SOF%d: %s)" % (m - 0xC0, "progressive" if m in (0xC2, 0xC6, 0xCA, 0xCE) else "not baseline"))
            return out
        elif m == APP0:
            if seg[:5] != b"JFIF\x00" or len(seg) < 14:
                out.append("holds metadata (an APP0 segment that isn't a bare JFIF header)")
            elif seg[12] or seg[13] or len(seg) != 14:
                out.append("holds metadata (a JFIF thumbnail)")
        elif 0xE1 <= m <= 0xEF:
            what = {0xE1: "EXIF or XMP", 0xE2: "an ICC profile", 0xED: "IPTC", 0xEE: "an Adobe segment"}.get(m, "APP%d" % (m - 0xE0))
            out.append("holds metadata (%s)" % what)
        elif m == COM:
            out.append("holds metadata (a comment)")
        elif m == SOS:
            if sof is None:
                return out + ["isn't a well-formed JPEG (a scan before the frame)"]
            scans += 1
            # Entropy-coded data runs to the next marker that isn't a stuffed
            # 0xFF00 or a restart.
            while i < n:
                if b[i] == 0xFF and i + 1 < n and b[i + 1] != 0x00 and not 0xD0 <= b[i + 1] <= 0xD7 and b[i + 1] != 0xFF:
                    break
                i += 1
        elif m not in PLAIN_SEGMENTS:
            out.append("holds a segment a plain photo doesn't need (0x%02X)" % m)
    if sof is None or scans == 0:
        return out + ["isn't a baseline JPEG (no baseline frame or no scan)"]
    precision, height, width, comps = sof
    if precision != 8:
        out.append("has %d-bit samples; a baseline JPEG has 8" % precision)
    if comps not in (1, 3):
        out.append("has %d colour components; 1 (grey) or 3 (colour)" % comps)
    if (width, height) != (PHOTO_SIDE, PHOTO_SIDE):
        out.append("is %dx%d; exactly %dx%d" % (width, height, PHOTO_SIDE, PHOTO_SIDE))
    return out


def texts(doc):
    agent = doc.get("agent") or {}
    out = [("display_name", doc.get("display_name")), ("summary", doc.get("summary")),
           ("author", doc.get("author")), ("agent.name", agent.get("name")),
           ("agent.persona", agent.get("persona")), ("agent.job", agent.get("job")),
           ("agent.instructions", agent.get("instructions"))]
    out += [("personal_hints[%d]" % i, h) for i, h in enumerate(doc.get("personal_hints") or [])]
    asks = doc.get("asks") or {}
    for i, t in enumerate(asks.get("tools") or []):
        out += [("asks.tools[%d].pattern" % i, t.get("pattern")), ("asks.tools[%d].why" % i, t.get("why"))]
    for i, n in enumerate(asks.get("network") or []):
        out.append(("asks.network[%d].why" % i, n.get("why")))
    if asks.get("own_folder"):
        out.append(("asks.own_folder.why", asks["own_folder"].get("why")))
    for i, f in enumerate(asks.get("folders") or []):
        out += [("asks.folders[%d].label" % i, f.get("label")), ("asks.folders[%d].why" % i, f.get("why"))]
    for i, m in enumerate(asks.get("manage") or []):
        out.append(("asks.manage[%d].why" % i, m.get("why")))
    needs = doc.get("needs") or {}
    for i, pl in enumerate(needs.get("plugins") or []):
        out.append(("needs.plugins[%d].why" % i, pl.get("why")))
    for k in ("displays", "voice"):
        if isinstance(needs.get(k), dict):
            out.append(("needs.%s.why" % k, needs[k].get("why")))
    voice = doc.get("voice") or {}
    out += [("voice.wake_word", voice.get("wake_word")), ("voice.fallback_wake_word", voice.get("fallback_wake_word"))]
    return [(k, v) for k, v in out if isinstance(v, str)]


def lint(doc, rel_path, p):
    """The catalog's rules (README.md, "Curation")."""
    want = "blueprints/%s/%s" % (doc.get("id"), FILE_NAME)
    if rel_path != want:
        p.add("id %s must live at %s" % (doc.get("id"), want))
    tags = doc.get("tags") or []
    instructions = (doc.get("agent") or {}).get("instructions") or ""
    persona, character = "persona" in tags, "character" in tags
    if persona and character:
        p.add("tagged both persona and character: a persona channels a real, public person; a character channels no one")
    elif persona:
        sec = section(instructions, PERSONA_SECTION)
        if sec is None:
            p.add("a persona blueprint needs a %r section in its instructions" % PERSONA_SECTION)
        else:
            for phrase, what in PERSONA_GUARDRAILS:
                if phrase not in fold(sec):
                    p.add("its %r section must say %s (%r)" % (PERSONA_SECTION, what, phrase))
        if "inspired by" not in (doc.get("summary") or "").lower():
            p.add('a persona\'s summary says "inspired by", so a listing never reads as the person\'s own')
    elif character:
        sec = section(instructions, CHARACTER_SECTION)
        if sec is None:
            p.add("a character blueprint needs a %r section in its instructions" % CHARACTER_SECTION)
        else:
            for phrase, what in CHARACTER_GUARDRAILS:
                if phrase not in fold(sec):
                    p.add("its %r section must say %s (%r)" % (CHARACTER_SECTION, what, phrase))
    if doc.get("format", 0) >= 5:
        agent = doc.get("agent") or {}
        for field in ("persona", "instructions"):
            value = agent.get(field)
            if not isinstance(value, str):
                continue
            for rx, command, module in MECHANICS:
                if rx.search(value):
                    p.add("agent.%s names %s, which the Keep's %s module teaches; say what the job does with it, not how"
                          % (field, command, module))
    for field, value in texts(doc):
        for rx, what in PERSONAL_DATA:
            if rx.search(value):
                p.add("%s holds what looks like %s; blueprints carry no personal data" % (field, what))


def ask_report(doc):
    out = []
    asks = doc.get("asks") or {}
    for t in asks.get("tools") or []:
        out.append("tool %s(%s)" % (t["tool"], t["pattern"]) if t.get("pattern") else "tool " + t["tool"])
    for n in asks.get("network") or []:
        out.append("the open web" if n.get("open") else ("host " + n["host"] if n.get("host") else "category " + n["category"]))
    if asks.get("own_folder"):
        out.append("its own folder, " + asks["own_folder"]["access"])
    for f in asks.get("folders") or []:
        out.append("a folder the owner picks (%s), %s" % (f["label"], f["access"]))
    for m in asks.get("manage") or []:
        out.append("manage: " + m["action"])
    for m in doc.get("modules") or []:
        out.append("module %s %s" % (m["module"], m["version"]))
    needs = doc.get("needs") or {}
    for pl in needs.get("plugins") or []:
        out.append("plugin " + pl["plugin"] + (", optional" if pl.get("optional") else ""))
    if needs.get("displays"):
        out.append("a household screen")
    if needs.get("voice"):
        out.append("voice")
    return out


def discover():
    if not os.path.isdir(BLUEPRINTS_DIR):
        sys.exit("no blueprints/ directory at %s" % BLUEPRINTS_DIR)
    for ns in sorted(os.listdir(BLUEPRINTS_DIR)):
        ns_dir = os.path.join(BLUEPRINTS_DIR, ns)
        if not os.path.isdir(ns_dir):
            continue
        for slug in sorted(os.listdir(ns_dir)):
            d = os.path.join(ns_dir, slug)
            if not os.path.isdir(d):
                continue
            extra = sorted(set(os.listdir(d)) - {FILE_NAME, PHOTO_NAME})
            if extra:
                sys.exit("blueprints/%s/%s holds files other than %s and %s: %s"
                         % (ns, slug, FILE_NAME, PHOTO_NAME, ", ".join(extra)))
            photo = os.path.join(d, PHOTO_NAME)
            yield ("blueprints/%s/%s/%s" % (ns, slug, FILE_NAME), os.path.join(d, FILE_NAME),
                   photo if os.path.exists(photo) else None)


def main():
    args = sys.argv[1:]
    check_only = args[:1] == ["--check"]
    if not check_only and not args:
        sys.exit(__doc__)
    catalog_version = None if check_only else args[0]
    if catalog_version is not None and not CATALOG_VERSION_RE.match(catalog_version):
        sys.exit("catalog_version must be dotted numbers, e.g. 2026.10.08 or 2026.10.08.1")
    out_path = None if check_only else (args[1] if len(args) > 1 else os.path.join(REPO_ROOT, "index.json"))

    entries, failed = {}, 0
    for rel, path, photo_path in discover():
        p = Problems(rel)
        with open(path, "rb") as f:
            data = f.read()
        doc = None
        if len(data) > MAX_BYTES:
            p.add("%d bytes; at most %d" % (len(data), MAX_BYTES))
        else:
            try:
                docs = list(yaml.safe_load_all(data))
                if len(docs) != 1:
                    p.add("holds %d YAML documents; one only" % len(docs))
                else:
                    doc = validate(docs[0], p)
            except yaml.YAMLError as e:
                p.add("isn't valid YAML: %s" % str(e).splitlines()[0])
        if doc is not None and not p.items:
            lint(doc, rel, p)
        photo = None
        if doc is not None and not p.items:
            if "photo" in doc and photo_path is None:
                p.add("photo names %s, but there's no %s beside %s" % (PHOTO_NAME, PHOTO_NAME, FILE_NAME))
            elif "photo" not in doc and photo_path is not None:
                p.add("%s sits beside %s, which doesn't name it (photo: %s, format 4)" % (PHOTO_NAME, FILE_NAME, PHOTO_NAME))
            elif photo_path is not None:
                with open(photo_path, "rb") as f:
                    photo = f.read()
                for m in check_photo(photo):
                    p.add("%s: %s" % (PHOTO_NAME, m))
        if p.items:
            failed += 1
            print("FAIL %s" % rel)
            for m in p.items:
                print("     " + m)
            continue
        print("ok   %s %s: %s" % (doc["id"], doc["version"], "; ".join(ask_report(doc)) or "asks for nothing"))
        if doc["id"] in entries:
            sys.exit("id %s appears twice" % doc["id"])
        entries[doc["id"]] = {
            "kind": doc["kind"],
            "format": doc["format"],
            "version": doc["version"],
            "display_name": doc["display_name"],
            "summary": doc["summary"],
            "tags": doc.get("tags") or [],
            "apps": doc["apps"],
            "files": {FILE_NAME: hashlib.sha256(data).hexdigest()},
        }
        if photo is not None:
            entries[doc["id"]]["files"][PHOTO_NAME] = hashlib.sha256(photo).hexdigest()
        if doc.get("min_keep_version"):
            entries[doc["id"]]["min_keep_version"] = doc["min_keep_version"]

    if failed:
        sys.exit("%d blueprint(s) failed" % failed)
    if not entries:
        sys.exit("no blueprints found under %s" % BLUEPRINTS_DIR)
    if check_only:
        print("%d blueprints pass" % len(entries))
        return

    index = {"schema": INDEX_SCHEMA, "catalog_version": catalog_version, "blueprints": entries}
    body = json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    with open(out_path, "w", newline="\n", encoding="utf-8") as f:
        f.write(body)
    print("wrote %s (%d blueprints, catalog_version=%s)" % (out_path, len(entries), catalog_version))


if __name__ == "__main__":
    main()
