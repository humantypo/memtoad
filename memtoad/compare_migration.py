"""Compare a 2.0 diary with its migrated records, independently of the migrator (design §4.8, step 4).

    python3 compare_migration.py <2.0 diary> <migrated tree> [memstore export.jsonl]

It shares no code with memtoad on purpose: it reads both sides its own way, so a bug in the migrator can't vouch for
itself. It prints counts, and the ids that differ only with --ids, because ids can be private.
"""

import collections
import json
import os
import re
import sys

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
KINDS = {"architectural_decisions": "decisions", "lessons_learned": "lessons"}


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def date_of(text):
    """The date that opens the last dated parenthetical: '(Nov 18, 2026)', '(June 2026; …)', '(Oct 15, 2026 (…))'."""
    found = re.findall(r"\(([A-Za-z]{3})[a-z]*\.? +(?:(\d{1,2})(?:[-–]\d{1,2})?, *)?(\d{4})", text)
    found = [f for f in found if f[0].lower() in MONTHS]
    if not found:
        return None
    month, day, year = found[-1]
    return "%s-%02d" % (year, MONTHS[month.lower()]) + ("-%02d" % int(day) if day else "")


def first_parenthetical(text):
    """The parenthetical that opens `text`, allowing one level inside: '(Oct 15, 2026 (…))'."""
    m = re.match(r"\((?:[^()]|\([^()]*\))*\)", text)
    return m.group(0) if m else text


def out_of_force(text):
    parens = re.findall(r"\(([^()]*)\)", text.rstrip(". "))
    return bool(parens and re.search(r";\s*(superseded by [a-z0-9-]+|retired \w+ \d{4}: .+)$", parens[-1]))


def old_entries(diary, export):
    """{(stem, id): what 2.0 says about it}"""
    docs = {}
    if export:
        for line in read(export).split("\n"):
            row = json.loads(line) if line.strip() else {}
            if row.get("metadata", {}).get("kind") == "diary-entry":
                docs[row["id"]] = (row["document"], row["metadata"].get("date") or None)
    found = {}
    for stem in KINDS:
        lines = read(os.path.join(diary, stem + ".md")).split("\n")
        marks = [i for i, l in enumerate(lines) if l.startswith("<!-- memstore:digests:")]
        region = lines[marks[0]:marks[1]] if len(marks) == 2 else []
        rest = lines[:marks[0]] + [""] * len(region) + lines[marks[1]:] if region else lines
        index = [l[2:] for l in region if l.startswith("- ") and "`mem:diary/" not in l]
        for line in region:
            m = re.match(r"- (\*\*(.+?)\*\*.*) → `mem:diary/%s#([^`]+)`$" % stem, line)
            if not m:
                continue
            digest, lead, slug = m.groups()
            mine = [l for l in index if l.startswith(lead.rstrip("."))]
            text, date = docs.pop("diary/%s#%s" % (stem, slug), (None, None))
            found[stem, slug] = {"text": text, "digest": digest, "date": date or date_of(lead.rstrip(".")),
                                 "index": mine[0] if len(mine) == 1 else "ambiguous:%d" % len(mine), "dead": out_of_force(lead)}
        fence, start, blocks = False, None, []
        for i, line in enumerate(rest + ["# end"]):
            fence ^= line.lstrip().startswith("```")
            if not fence and re.match(r"##? ", line):
                if start is not None:
                    blocks.append(rest[start:i])
                start = i if line.startswith("## ") else None
        for block in blocks:
            text = re.sub(r"\n\s*---\s*$", "", "\n".join(block).rstrip()).rstrip()
            head = block[0][3:].strip()
            own = re.match(r"([A-Za-z0-9][A-Za-z0-9-]{7,}) \(", head)  # without a store, the author's leading slug is the id
            slug = own.group(1).lower() if own and not export else re.sub(r"\s*\([^()]*\d{4}[^()]*\)$", "", head)
            # With the leading slug, the date is the parenthetical right after it, not a later note's: '(July 2026) —
            # SUPERSEDED (August 6, 2026)' is July.
            date = date_of(first_parenthetical(head[own.end() - 1:])) if own and not export else date_of(head)
            docs.pop("diary/%s#%s" % (stem, slug), None)
            found[stem, slug] = {"text": text, "digest": None, "date": date, "index": None, "dead": out_of_force(head)}
    return found, docs


def new_records(tree):
    records, supers = {}, set()
    for dirpath, _dirs, names in os.walk(tree):
        for name in names:
            parts = os.path.relpath(os.path.join(dirpath, name), tree).split(os.sep)
            if parts[0] not in ("records", "local") or not name.endswith(".md") or (len(parts) == 2 and name != "state.md"):
                continue  # views and logs
            head, body = read(os.path.join(dirpath, name))[4:].split("\n---\n", 1)
            meta = json.loads(head)
            records[parts[1], meta["id"]] = (meta, body)
            supers |= set(meta.get("supersedes") or ())
    return records, supers


def compare(diary, tree, export=None):
    old, unclaimed = old_entries(diary, export)
    records, supers = new_records(tree)
    bad = collections.defaultdict(list)
    for (stem, slug), e in old.items():
        meta, body = records.get((KINDS[stem], slug), (None, None))
        if meta is None:
            bad["missing record"].append(slug)
            continue
        dead = bool(meta.get("retired")) or slug in supers
        for what, want, got in (("text", e["text"], body), ("digest", e["digest"], meta.get("digest")),
                                ("index", e["index"], meta.get("index")), ("date", e["date"], meta.get("date")),
                                ("in or out of force", e["dead"], dead)):
            if want != got:
                bad[what].append(slug)
    bad["record with no 2.0 entry"] = [i for (d, i) in records if d in KINDS.values() and (
        [s for s, k in KINDS.items() if k == d][0], i) not in old]
    bad["archived text nothing points to"] = list(unclaimed)
    session = os.path.join(diary, "session_context.md")
    lines = [l for l in read(session).split("\n") if l.strip()] if os.path.isfile(session) else []
    kept = collections.Counter(l for (d, i), (_m, b) in records.items() if i in ("state", "session_context") for l in b.split("\n"))
    bad["session line not kept"] = [l for l, n in collections.Counter(lines).items()
                                    if kept[l] < n and not l.startswith("*Last updated:")]
    for stem in KINDS:  # text outside entries: everything but titles, separators and the region
        raw = read(os.path.join(diary, stem + ".md")).split("\n")
        everything = collections.Counter(l for (d, i), (m, b) in records.items() if d == KINDS[stem] or (d, i) == ("carried", stem) for l in b.split("\n"))
        marks = [i for i, l in enumerate(raw) if l.startswith("<!-- memstore:digests:")]
        outside = raw[:marks[0]] + raw[marks[1] + 1:] if len(marks) == 2 else raw
        need = collections.Counter(l for l in outside if l.strip() and l.strip() != "---" and not re.match(r"# (Architectural Decisions|Lessons Learned)$", l))
        bad["line outside entries not kept"] += [l for l, n in need.items() if everything[l] < n]
    return len(old), {k: v for k, v in bad.items() if v}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--ids"]
    n, bad = compare(*args)
    print("%d entries compared; %s" % (n, "no differences" if not bad else "DIFFERENCES"))
    for what, ids in sorted(bad.items()):
        print("  %s: %d" % (what, len(ids)) + (" " + ", ".join(sorted(ids)[:20]) if "--ids" in sys.argv and "line" not in what else ""))
    sys.exit(1 if bad else 0)
