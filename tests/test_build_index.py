"""Tests for scripts/build-index.py's format-4 checks.

Standard library only (plus PyYAML, which the build itself needs):

    python3 -m unittest discover -s tests

The JPEGs here are built marker by marker: the photo check walks markers
and never decodes pixels, so a stream with the right segments is enough.
One test also runs it over the real photo in art/.
"""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("build_index", os.path.join(ROOT, "scripts", "build-index.py"))
bi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bi)


def seg(marker, body):
    return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2, "big") + body


JFIF = seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
DQT = seg(0xDB, b"\x00" + bytes(range(1, 65)))
DHT = seg(0xC4, b"\x00" + b"\x01" + b"\x00" * 15 + b"\x00")


def sof(marker=0xC0, w=512, h=512, comps=3, precision=8):
    body = bytes([precision]) + h.to_bytes(2, "big") + w.to_bytes(2, "big") + bytes([comps])
    for c in range(comps):
        body += bytes([c + 1, 0x11, 0])
    return seg(marker, body)


SOS = seg(0xDA, b"\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00")
# Entropy-coded data with a stuffed 0xFF00 and a restart marker inside.
SCAN = b"\x12\x34\xff\x00\x56\xff\xd0\x78"


def jpeg(*segments, frame=None, tail=b""):
    frame = sof() if frame is None else frame
    return b"\xff\xd8" + JFIF + DQT + frame + DHT + b"".join(segments) + SOS + SCAN + b"\xff\xd9" + tail


class PhotoCheck(unittest.TestCase):
    def test_plain_baseline_passes(self):
        self.assertEqual(bi.check_photo(jpeg()), [])

    def test_without_jfif_passes(self):
        b = b"\xff\xd8" + DQT + sof() + DHT + SOS + SCAN + b"\xff\xd9"
        self.assertEqual(bi.check_photo(b), [])

    def test_real_art_passes(self):
        path = os.path.join(ROOT, "art", "sourcecmd", "gusto", "photo.jpg")
        if not os.path.exists(path):
            self.skipTest("no art photo in this checkout")
        with open(path, "rb") as f:
            self.assertEqual(bi.check_photo(f.read()), [])

    def assertRefused(self, b, words):
        problems = bi.check_photo(b)
        self.assertTrue(any(words in m for m in problems), "%r not in %r" % (words, problems))

    def test_progressive_refused(self):
        self.assertRefused(jpeg(frame=sof(0xC2)), "progressive")

    def test_extended_sequential_refused(self):
        self.assertRefused(jpeg(frame=sof(0xC1)), "isn't a baseline JPEG")

    def test_size_must_be_512(self):
        self.assertRefused(jpeg(frame=sof(w=512, h=511)), "is 512x511")
        self.assertRefused(jpeg(frame=sof(w=1024, h=1024)), "is 1024x1024")

    def test_too_big_refused(self):
        big = seg(0xDB, b"\x00" + b"\x01" * 64)
        b = jpeg(*([big] * 4000))
        self.assertGreater(len(b), 256 << 10)
        self.assertRefused(b, "at most 262144")

    def test_exif_refused(self):
        self.assertRefused(jpeg(seg(0xE1, b"Exif\x00\x00MM")), "EXIF or XMP")

    def test_xmp_refused(self):
        self.assertRefused(jpeg(seg(0xE1, b"http://ns.adobe.com/xap/1.0/\x00<x/>")), "EXIF or XMP")

    def test_icc_refused(self):
        self.assertRefused(jpeg(seg(0xE2, b"ICC_PROFILE\x00\x01\x01")), "ICC profile")

    def test_comment_refused(self):
        self.assertRefused(jpeg(seg(0xFE, b"made by hand")), "comment")

    def test_comment_after_scan_refused(self):
        b = jpeg()[:-2] + seg(0xFE, b"late") + b"\xff\xd9"
        self.assertRefused(b, "comment")

    def test_jfif_thumbnail_refused(self):
        thumb = seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x01\x01" + b"\x00\x00\x00")
        b = b"\xff\xd8" + thumb + DQT + sof() + DHT + SOS + SCAN + b"\xff\xd9"
        self.assertRefused(b, "thumbnail")

    def test_trailing_bytes_refused(self):
        self.assertRefused(jpeg(tail=b"hidden"), "after the end")

    def test_not_a_jpeg(self):
        self.assertRefused(b"\x89PNG\r\n\x1a\n", "isn't a JPEG")

    def test_truncated(self):
        self.assertRefused(jpeg()[:30], "well-formed")


GUSTO_LIKE = """kind: agent
format: %(format)d
id: sourcecmd/sample
version: 1.0.0
display_name: Sample
summary: A sample blueprint for the tests.
author: Source Cmd
apps: [loop, hearth]
agent:
  name: Sample
  job: Sample
  instructions: Does a sample job.
%(extra)s"""

FORMAT_4 = """photo: photo.jpg
voice:
  wake_word: Hey Sample
  fallback_wake_word: Hey Jarvis
needs:
  displays:
    why: Shows cards while you work.
  voice:
    why: Built to be talked to hands-free.
"""


def problems(text):
    import yaml
    p = bi.Problems("t")
    bi.validate(yaml.safe_load(text), p)
    return p.items


class Format4(unittest.TestCase):
    def test_format_4_fields_pass(self):
        self.assertEqual(problems(GUSTO_LIKE % {"format": 4, "extra": FORMAT_4}), [])

    def test_format_4_fields_refused_in_format_3(self):
        got = problems(GUSTO_LIKE % {"format": 3, "extra": FORMAT_4})
        for want in ("unknown field 'photo'", "unknown field 'voice' in the file",
                     "unknown field 'displays' in needs", "unknown field 'voice' in needs"):
            self.assertTrue(any(want in m for m in got), "%r not in %r" % (want, got))

    def test_unknown_fields_refused(self):
        for extra in ("voice:\n  wake_word: Hey Sample\n  sensitivity: 0.5\n",
                      "needs:\n  displays:\n    why: Cards.\n    count: 2\n",
                      "needs:\n  speakers:\n    why: Talks.\n",
                      "avatar: photo.jpg\n"):
            got = problems(GUSTO_LIKE % {"format": 4, "extra": extra})
            self.assertTrue(any("unknown field" in m for m in got), "%r: %r" % (extra, got))

    def test_photo_name(self):
        got = problems(GUSTO_LIKE % {"format": 4, "extra": "photo: art/sample.jpg\n"})
        self.assertTrue(any("photo must be photo.jpg" in m for m in got), got)

    def test_wake_word_length(self):
        ok = "voice:\n  wake_word: %s\n" % ("x" * 40)
        self.assertEqual(problems(GUSTO_LIKE % {"format": 4, "extra": ok}), [])
        long = "voice:\n  wake_word: %s\n" % ("x" * 41)
        got = problems(GUSTO_LIKE % {"format": 4, "extra": long})
        self.assertTrue(any("at most 40 characters" in m for m in got), got)

    def test_fallback_wake_words(self):
        for w in ("Okay Nabu", "Hey Jarvis", "Hey Mycroft", "Alexa"):
            extra = "voice:\n  fallback_wake_word: %s\n" % w
            self.assertEqual(problems(GUSTO_LIKE % {"format": 4, "extra": extra}), [], w)
        for w in ("Hey Sample", "hey jarvis", "Hey Rhasspy", "OK Nabu"):
            extra = "voice:\n  fallback_wake_word: %s\n" % w
            got = problems(GUSTO_LIKE % {"format": 4, "extra": extra})
            self.assertTrue(any("built-in wake words" in m for m in got), (w, got))

    def test_needs_why_required_and_short(self):
        got = problems(GUSTO_LIKE % {"format": 4, "extra": "needs:\n  voice: {}\n"})
        self.assertTrue(any("needs.voice.why is required" in m for m in got), got)
        long = "needs:\n  displays:\n    why: %s\n" % ("y" * 301)
        got = problems(GUSTO_LIKE % {"format": 4, "extra": long})
        self.assertTrue(any("needs.displays.why is 301 bytes" in m for m in got), got)


MODULES = """modules:
  - module: sourcecmd/step_by_step
    version: 1.0.0
  - module: sourcecmd/lists
    version: 1.0.0
"""

INSTRUCTIONS_WITH = """kind: agent
format: %(format)d
id: sourcecmd/sample
version: 1.0.0
display_name: Sample
summary: A sample blueprint for the tests.
author: Source Cmd
apps: [loop, hearth]
agent:
  name: Sample
  job: Sample
  persona: %(persona)s
  instructions: |
    ## What you do
    %(instructions)s
"""


def linted(text):
    """validate, then the catalog's lint, as the build runs them."""
    import yaml
    p = bi.Problems("t")
    doc = bi.validate(yaml.safe_load(text), p)
    if doc is not None and not p.items:
        bi.lint(doc, "blueprints/sourcecmd/sample/blueprint.yaml", p)
    return p.items


class Format5(unittest.TestCase):
    def assertHas(self, got, want):
        self.assertTrue(any(want in m for m in got), "%r not in %r" % (want, got))

    def test_modules_pass(self):
        self.assertEqual(problems(GUSTO_LIKE % {"format": 5, "extra": FORMAT_4 + MODULES}), [])

    def test_no_modules_pass(self):
        self.assertEqual(problems(GUSTO_LIKE % {"format": 5, "extra": ""}), [])

    def test_format_4_fields_still_read(self):
        self.assertEqual(problems(GUSTO_LIKE % {"format": 5, "extra": FORMAT_4}), [])

    def test_skills_refused_by_name(self):
        got = problems(GUSTO_LIKE % {"format": 5, "extra": "skills: []\n"})
        self.assertEqual(got, ["field \"skills\" isn't read from format 5: catalog modules are listed under modules"])

    def test_modules_refused_before_format_5(self):
        got = problems(GUSTO_LIKE % {"format": 4, "extra": MODULES})
        self.assertHas(got, "unknown field 'modules'")

    def test_skills_still_read_before_format_5(self):
        self.assertEqual(problems(GUSTO_LIKE % {"format": 4, "extra": "skills: []\n"}), [])

    def test_at_most_32(self):
        many = "modules:\n" + "".join("  - module: sourcecmd/m%d\n    version: 1.0.0\n" % i for i in range(33))
        self.assertHas(problems(GUSTO_LIKE % {"format": 5, "extra": many}), "at most 32 modules")
        ok = "modules:\n" + "".join("  - module: sourcecmd/m%d\n    version: 1.0.0\n" % i for i in range(32))
        self.assertEqual(problems(GUSTO_LIKE % {"format": 5, "extra": ok}), [])

    def test_no_duplicates(self):
        twice = MODULES + "  - module: sourcecmd/lists\n    version: 1.1.0\n"
        self.assertHas(problems(GUSTO_LIKE % {"format": 5, "extra": twice}), "module sourcecmd/lists is listed twice")

    def test_module_shape(self):
        for extra, want in (
            ("modules:\n  - module: lists\n    version: 1.0.0\n", "modules[0].module must be a catalog module"),
            ("modules:\n  - module: SourceCmd/lists\n    version: 1.0.0\n", "modules[0].module must be a catalog module"),
            ("modules:\n  - module: sourcecmd/lists\n    version: '1.0'\n", "modules[0].version must be semver"),
            ("modules:\n  - module: sourcecmd/lists\n", "modules[0].version must be semver"),
            ("modules:\n  - module: sourcecmd/lists\n    version: 1.0.0\n    why: Lists.\n", "unknown field 'why' in modules[0]"),
            ("modules: sourcecmd/lists\n", "modules must be a list"),
        ):
            self.assertHas(problems(GUSTO_LIKE % {"format": 5, "extra": extra}), want)
        ok = "modules:\n  - module: sourcecmd/step_by_step\n    version: 1.0.0\n"
        self.assertEqual(problems(GUSTO_LIKE % {"format": 5, "extra": ok}), [])


def with_bio(fmt, bio):
    """GUSTO_LIKE at fmt with agent.bio set (inside the agent block)."""
    text = GUSTO_LIKE % {"format": fmt, "extra": ""}
    return text.replace("  instructions: Does a sample job.\n", "  instructions: Does a sample job.\n  bio: %s\n" % bio)


class Format6(unittest.TestCase):
    def test_bio_passes(self):
        self.assertEqual(problems(with_bio(6, "A sample agent for the tests.")), [])

    def test_no_bio_passes(self):
        self.assertEqual(problems(GUSTO_LIKE % {"format": 6, "extra": FORMAT_4 + MODULES}), [])

    def test_bio_refused_before_format_6(self):
        got = problems(with_bio(5, "A sample agent."))
        self.assertTrue(any("unknown field 'bio'" in m for m in got), got)

    def test_280_characters_pass(self):
        self.assertEqual(problems(with_bio(6, "é" * 280)), [])

    def test_281_characters_refused(self):
        self.assertEqual(problems(with_bio(6, "a" * 281)), ["agent.bio is 281 characters; at most 280"])

    def test_counted_as_the_keep_cleans_it(self):
        # 560 bytes as written, 279 characters once whitespace runs are one space.
        self.assertEqual(problems(with_bio(6, '"%s"' % ("a   " * 140))), [])

    def test_clean_bio(self):
        self.assertEqual(bi.clean_bio("  Hi\n\n  there\u202e!\u200f "), "Hi there!")

    def test_published_bios_fit(self):
        import yaml, glob
        for path in glob.glob(os.path.join(ROOT, "blueprints", "*", "*", "blueprint.yaml")):
            with open(path) as f:
                doc = yaml.safe_load(f)
            bio = doc["agent"].get("bio")
            self.assertTrue(bio, path)
            self.assertLessEqual(len(bi.clean_bio(bio)), bi.BIO_MAX, path)


class Mechanics(unittest.TestCase):
    """The lint against restated mechanics, from format 5."""

    RESTATED = [
        ("Run `keepcmd display publish --target <id> --type markdown --file card.md`.", "output.screens"),
        ("Clear it with keepcmd display clear --target <id>.", "output.screens"),
        ("keepcmd  display\n    scroll down", "output.screens"),
        ("Check with `keepcmd display query`.", "output.screens"),
        ("Run keepcmd display list first.", "output.screens"),
        ('Hand over with `keepcmd voice handoff --to "DJ"`.', "channel.voice"),
        ("Run keepcmd presence assert --human <id>.", "channel.voice.shared"),
        ("Call `keepcmd resource invoke cal list_events '{}'`.", "resource.connections"),
        ("Ask with keepcmd acquire --kind resource.", "core.permissions"),
        ("Read `keepcmd survey --agents` first.", "role.chief_of_staff"),
        ("Post it with keepcmd plan propose --file plan.json.", "role.chief_of_staff"),
        ("Check keepcmd plan status, or keepcmd plan withdraw it.", "role.chief_of_staff"),
    ]
    FINE = [
        "Put the recipe card on the kitchen screen.",
        "Hand the call to the DJ when it's music.",
        "Run `keepcmd hh agent list` first.",
        "The keepcmd display is in the kitchen.",
        "Use keepcmd chat reply as the turn says.",
        "Read the survey before you suggest anything.",
        "Propose a plan once the person agrees.",
    ]

    def doc(self, fmt, instructions, persona="Calm."):
        return INSTRUCTIONS_WITH % {"format": fmt, "instructions": instructions.replace("\n", "\n    "),
                                    "persona": json.dumps(persona)}

    def test_list_is_the_keeps(self):
        with open(os.path.join(ROOT, "scripts", "mechanics.json")) as f:
            items = json.load(f)["mechanics"]
        self.assertEqual(sorted(m["module"] for m in items),
                         ["channel.voice", "channel.voice.shared", "core.permissions",
                          "output.screens", "resource.connections", "role.chief_of_staff",
                          "role.chief_of_staff"])
        for m in items:
            self.assertEqual(sorted(m), ["command", "module", "pattern"])
        self.assertEqual(len(bi.MECHANICS), len(items))

    def test_restated_refused_from_format_5(self):
        for text, module in self.RESTATED:
            got = linted(self.doc(5, text))
            self.assertTrue(any(m.startswith("agent.instructions names keepcmd") and module + " module" in m
                                for m in got), (text, got))

    def test_restated_in_persona_refused(self):
        got = linted(self.doc(5, "Cooks.", persona="Always runs keepcmd acquire first."))
        self.assertTrue(any(m.startswith("agent.persona names keepcmd acquire") for m in got), got)

    def test_words_pass(self):
        for text in self.FINE:
            self.assertEqual(linted(self.doc(5, text)), [], text)

    def test_older_formats_not_checked(self):
        for text, _ in self.RESTATED:
            self.assertEqual(linted(self.doc(4, text)), [], text)

    def test_published_blueprints_restate_nothing(self):
        import yaml
        for rel, path, _ in bi.discover():
            with open(path) as f:
                doc = yaml.safe_load(f)
            agent = doc.get("agent") or {}
            for field in ("persona", "instructions"):
                for rx, command, _ in bi.MECHANICS:
                    self.assertIsNone(rx.search(agent.get(field) or ""), "%s %s names %s" % (rel, field, command))


class ManageAsks(unittest.TestCase):
    """asks.manage: the Keep's actions over agents, and the survey (D-576)."""

    def doc(self, actions):
        lines = "".join("    - action: %s\n      why: Needs it.\n" % a for a in actions)
        return INSTRUCTIONS_WITH % {"format": 6, "instructions": "Works.", "persona": '"Calm."'} + \
            "asks:\n  manage:\n" + lines

    def test_survey_accepted(self):
        self.assertEqual(linted(self.doc(["agent.create", "space.survey"])), [])

    def test_unknown_refused(self):
        got = linted(self.doc(["space.rules"]))
        self.assertTrue(any("asks.manage[0].action must be one of" in m for m in got), got)

    def test_twice_refused(self):
        got = linted(self.doc(["space.survey", "space.survey"]))
        self.assertTrue(any("listed twice" in m for m in got), got)


class Build(unittest.TestCase):
    """The whole build over a scratch copy of the repo with one format-4
    blueprint and its photo: the index lists the photo's hash and the
    release's tarball carries it."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "blueprints", "sourcecmd", "sample"))
        shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(self.repo, "scripts"))
        self.dir = os.path.join(self.repo, "blueprints", "sourcecmd", "sample")
        with open(os.path.join(self.dir, "blueprint.yaml"), "w") as f:
            f.write(GUSTO_LIKE % {"format": 4, "extra": FORMAT_4})
        self.photo = jpeg()
        with open(os.path.join(self.dir, "photo.jpg"), "wb") as f:
            f.write(self.photo)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_build(self, *args):
        return subprocess.run([sys.executable, "-I", os.path.join(self.repo, "scripts", "build-index.py")] + list(args),
                              capture_output=True, text=True)

    def test_release_carries_photo(self):
        env = dict(os.environ, DIST=os.path.join(self.tmp, "dist"))
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "release.sh"), "2026.12.08"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.tmp, "dist", "index.json")) as f:
            idx = json.load(f)
        files = idx["blueprints"]["sourcecmd/sample"]["files"]
        with open(os.path.join(self.dir, "blueprint.yaml"), "rb") as f:
            yaml_sha = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(files, {"blueprint.yaml": yaml_sha, "photo.jpg": hashlib.sha256(self.photo).hexdigest()})
        with tarfile.open(os.path.join(self.tmp, "dist", "catalog.tar.gz")) as t:
            names = sorted(m.name for m in t.getmembers() if m.isfile())
            self.assertEqual(names, ["blueprints/sourcecmd/sample/blueprint.yaml",
                                     "blueprints/sourcecmd/sample/photo.jpg"])
            self.assertEqual(t.extractfile("blueprints/sourcecmd/sample/photo.jpg").read(), self.photo)

    def test_photo_file_without_field_refused(self):
        with open(os.path.join(self.dir, "blueprint.yaml"), "w") as f:
            f.write(GUSTO_LIKE % {"format": 4, "extra": ""})
        r = self.run_build("--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("doesn't name it", r.stdout)

    def test_field_without_photo_file_refused(self):
        os.remove(os.path.join(self.dir, "photo.jpg"))
        r = self.run_build("--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("there's no photo.jpg", r.stdout)

    def test_bad_photo_refused(self):
        with open(os.path.join(self.dir, "photo.jpg"), "wb") as f:
            f.write(jpeg(seg(0xE1, b"Exif\x00\x00MM")))
        r = self.run_build("--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("photo.jpg: holds metadata (EXIF or XMP)", r.stdout)

    def test_other_files_refused(self):
        with open(os.path.join(self.dir, "notes.txt"), "w") as f:
            f.write("x")
        r = self.run_build("--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("notes.txt", r.stderr)


if __name__ == "__main__":
    unittest.main()
