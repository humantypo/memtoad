import unittest

import memtoad_testkit  # noqa: F401  (puts src on sys.path)
from memtoad import fmt

CANONICAL = (
    '---\n{\n  "date": "2026-11",\n  "id": "x",\n  "index": "Ünïcode stays as is",\n  "kind": "decision",\n'
    '  "level": "detail"\n}\n---\nBody line one.\n\nBody line two, no final newline'
)


class RecordFormat(unittest.TestCase):
    def test_canonical_round_trip_is_byte_exact(self):
        meta, body = fmt.parse_record(CANONICAL.encode("utf-8"))
        self.assertEqual(fmt.emit_record(meta, body), CANONICAL)

    def test_body_is_kept_byte_for_byte(self):
        body = "  leading spaces\r\nCRLF in the body is kept\n---\nand a later '---' line is body text\n\n\n"
        data = ('---\n{"id": "x"}\n---\n' + body).encode("utf-8")
        meta, parsed = fmt.parse_record(data)
        self.assertEqual(meta, {"id": "x"})
        self.assertEqual(parsed, body)

    def test_empty_body(self):
        self.assertEqual(fmt.parse_record(b'---\n{"id": "x"}\n---\n')[1], "")
        self.assertEqual(fmt.parse_record(b'---\n{"id": "x"}\n---')[1], "")

    def test_rejects(self):
        cases = {
            "bom": "\ufeff---\n{}\n---\n".encode("utf-8"),
            "first line": b'--- \n{"id": "x"}\n---\n',
            "no closing": b'---\n{"id": "x"}\n',
            "crlf front matter": b'---\r\n{"id": "x"}\r\n---\r\n',
            "crlf inside": b'---\n{"id":\r\n "x"}\n---\n',
            "duplicate key": b'---\n{"id": "x", "id": "y"}\n---\n',
            "nan": b'---\n{"id": NaN}\n---\n',
            "infinity": b'---\n{"id": -Infinity}\n---\n',
            "not an object": b'---\n["x"]\n---\n',
            "yaml": b'---\nid: x\n---\n',
            "not utf-8": b'---\n{"id": "\xff"}\n---\n',
        }
        for name, data in cases.items():
            with self.subTest(name):
                with self.assertRaises(fmt.FormatError):
                    fmt.parse_record(data)

    def test_dumps_is_canonical(self):
        self.assertEqual(fmt.dumps({"b": 1, "a": ["é"]}), '{\n  "a": [\n    "é"\n  ],\n  "b": 1\n}')
        with self.assertRaises(ValueError):
            fmt.dumps({"x": float("nan")})

    def test_text_hash_covers_the_body_only(self):
        a = fmt.parse_record(b'---\n{"id": "x", "level": "detail"}\n---\nSame text.\n')
        b = fmt.parse_record(b'---\n{"id": "x", "level": "principle"}\n---\nSame text.\n')
        c = fmt.parse_record(b'---\n{"id": "x", "level": "detail"}\n---\nSame text!\n')
        self.assertEqual(fmt.text_hash(a[1]), fmt.text_hash(b[1]))
        self.assertNotEqual(fmt.text_hash(a[1]), fmt.text_hash(c[1]))
        self.assertRegex(fmt.text_hash(a[1]), r"^sha256:[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
