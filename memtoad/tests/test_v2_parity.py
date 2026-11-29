"""memtoad's port of the 2.0 parser must split entries, slugs and dates exactly as memstore does.

Runs only where memstore can be imported, e.g. `PYTHONPATH=memstore/src python3 -m unittest ...`. memstore.diary
imports chromadb lazily, so no chromadb is needed.
"""

import glob
import os
import unittest

import memtoad_testkit  # noqa: F401  (puts src on sys.path)
from memtoad import v2

try:
    from memstore import diary as original
except Exception:  # ImportError, or memstore needing a newer Python than this one
    original = None

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))


def sample_files():
    paths = glob.glob(os.path.join(HERE, "fixtures", "*", "diary", "*.md"))
    paths += glob.glob(os.path.join(REPO, "diary", "*.md"))  # this repo's own 2.0 diary
    return sorted(p for p in paths if os.path.basename(p)[:-3] in v2.FILES)


@unittest.skipIf(original is None, "memstore is not importable (set PYTHONPATH=memstore/src)")
class Parity(unittest.TestCase):
    def test_parse(self):
        files = sample_files()
        self.assertGreater(len(files), 2)
        for path in files:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            levels = v2.FILES[os.path.basename(path)[:-3]]
            with self.subTest(path=os.path.relpath(path, REPO)):
                ours, theirs = v2.parse(text, levels), original.parse(text, levels)
                self.assertEqual(ours.region, theirs.region)
                self.assertEqual(ours.dividers, theirs.dividers)
                self.assertEqual([(e.heading, e.level, e.start, e.end, e.text, e.slug, e.date) for e in ours.entries],
                                 [(e.heading, e.level, e.start, e.end, e.text, e.slug, e.date) for e in theirs.entries])
                self.assertEqual(v2.split_region(text), original.split_region(text))
                _index, bullets = v2.split_region(text)
                for b in bullets:
                    self.assertEqual(v2.lead(b), original._lead(b))
                    self.assertEqual(v2.lead_date(v2.lead(b)), original._lead_date(original._lead(b)))
                    self.assertEqual(v2.digest_slug(b), original._digest_slug(b))

    def test_make_slug(self):
        for heading in ("retries-use-backoff (June 2026)", "Retries Use Backoff: why (June 2026)",
                        "**Bold** title with `code` (Nov 2026)", "!!! (June 2026)", "x" * 80,
                        "a-very-long-kebab-prefix-here: and a title", "Lesson 12: something (May 2026)"):
            self.assertEqual(v2.make_slug(heading), original.make_slug(heading), heading)
            self.assertEqual(v2.entry_date(heading, ""), original.entry_date(heading, ""), heading)


if __name__ == "__main__":
    unittest.main()
