"""Regenerate the store-backed fixture: a compacted 2.0 diary and the JSONL a `memstore export` would write.

Run from the repo root: python3 memtoad/tests/fixtures/make_store_fixture.py
The archived texts are written with json.dumps so their escaping is exactly what memstore's export produces.
"""

import json
import os

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")

ENTRIES = {
    "architectural_decisions": [
        ("queue-is-tracked", "Queue is tracked (Nov 18, 2026)", "2026-11-18",
         "## queue-is-tracked (November 18, 2026)\n\nThe override queue is a tracked file.\n\n### Why\n\n"
         "Advice in prose was never acted on.",
         "**Queue is tracked (Nov 18, 2026).** The override queue is tracked; advice in prose was never acted on."),
        ("queue-is-advice", "Queue is advice (Jun 2026; superseded by queue-is-tracked)", "2026-06",
         "## queue-is-advice (June 2026; superseded by queue-is-tracked)\n\nPossible overrides were written as advice.",
         "**Queue is advice (Jun 2026; superseded by queue-is-tracked).** Overrides were written as advice."),
    ],
    "lessons_learned": [
        ("status-words-go-stale", "Status words go stale (Nov 2, 2026)", "2026-11-02",
         "## status-words-go-stale (November 2, 2026)\n\n**Rule**: Never store a positive status.\n\n"
         "**Why**: two entries marked active described code that was gone. Unicode: naïve café.",
         "**Status words go stale (Nov 2, 2026).** Never store a positive status; it goes stale."),
    ],
}

PREAMBLE = {
    "architectural_decisions": "# Architectural Decisions\n\nA compacted fixture diary.\n\nLast full review: 2026-11-28\n\n---\n",
    "lessons_learned": "# Lessons Learned\n\nA compacted fixture diary.\n\n---\n",
}


def region(stem, entries):
    live = [e for e in entries if "superseded by" not in e[1]]
    gone = [e for e in entries if "superseded by" in e[1]]
    lines = ["<!-- memstore:digests:start -->", "", "**Index** (newest first; the digests below follow the same order)", ""]
    # One Index line carries a status word, as Install A's did.
    lines += [f"- {e[1]}" + (", active" if e[0] == "queue-is-tracked" else "") for e in live]
    if gone:
        lines += ["", "**No longer in force** (superseded or retired; kept for their reasons and for what did not work)", ""]
        lines += [f"- {e[1]}" for e in gone]
    lines += ["", "**Digests**", ""]
    lines += [f"- {e[4]} → `mem:diary/{stem}#{e[0]}`" for e in live + gone]
    return "\n".join(lines + ["", "<!-- memstore:digests:end -->", ""])


def main():
    os.makedirs(os.path.join(HERE, "diary", "memstore"), exist_ok=True)
    rows = []
    for stem, entries in ENTRIES.items():
        with open(os.path.join(HERE, "diary", stem + ".md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(PREAMBLE[stem] + "\n" + region(stem, entries))
        for slug, _lead, date, text, _digest in entries:
            meta = {"component": "diary", "file": f"{stem}.md", "slug": slug, "pointer": f"mem:diary/{stem}#{slug}",
                    "date": date, "kind": "diary-entry", "heading": slug}
            rows.append({"id": f"diary/{stem}#{slug}", "document": text, "metadata": meta})
            rows.append({"id": f"diary/{stem}#{slug}.0", "document": "[label]\n" + text,
                         "metadata": dict(meta, kind="diary-chunk", part=0)})
    rows.append({"id": "project_rows/run-1", "document": "a project-specific source", "metadata": {"kind": "run"}})
    with open(os.path.join(HERE, "export.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for row in sorted(rows, key=lambda r: r["id"]):
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    with open(os.path.join(HERE, "diary", "session_context.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Session Context — Store fixture\n\n## Currently Working On\n\nA divergent layout, "
                 "like Install A's.\n\n## Reference\n\n- Possible supersession labels: none yet.\n")
    with open(os.path.join(HERE, "diary", "memstore", "README"), "w", encoding="utf-8") as fh:
        fh.write("Stands in for the chroma store directory; migration reads the export instead.\n")


if __name__ == "__main__":
    main()
