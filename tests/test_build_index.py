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
