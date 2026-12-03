"""The memtoad 2.0 diary format, read-only, for migration (design §4.8).

Ported from memstore 0.3.1's `memstore.diary` (parse, make_slug, entry_date, split_region and the digest helpers),
because memtoad must not depend on memstore or chromadb. **Behaviour must match the original exactly:** migration keeps
2.0 slugs as ids and must split entries exactly where 2.0 did. `tests/test_v2_parity.py` checks that against memstore
whenever it can be imported (`PYTHONPATH=memstore/src`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

REGION_START = "<!-- memstore:digests:start -->"
REGION_END = "<!-- memstore:digests:end -->"
FILES = {"architectural_decisions": {2}, "lessons_learned": {2}}  # heading levels that start an entry
KIND_OF = {"architectural_decisions": "decision", "lessons_learned": "lesson"}
SESSION_CONTEXT = "session_context"

HEADING = re.compile(r"^(#{1,6}) +(.*\S)\s*$")
FENCE = re.compile(r"^\s*```")
_DATE_PAREN = re.compile(r"\s*\(([^()]*\d{4}[^()]*)\)\s*$")
_MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                       "September", "October", "November", "December"], 1)}
_MON = {m[:3]: i for m, i in _MONTHS.items()}
DIGEST_LINE = re.compile(r"^- .* → `mem:diary/[^`]+`$")

_MONTH = ("(?:January|February|March|April|May|June|July|August|September|October|November|December"
          "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)")
REASON_MAX = 120
LABEL = re.compile(rf";\s*(?:superseded by (?P<by>[a-z0-9][a-z0-9-]*)|retired (?P<when>{_MONTH} \d{{4}}): (?P<why>[^()]+?))\s*$")
_LABEL_HINT = re.compile(r"\([^()]*\d{4}[^()]*[;,]\s*(?:superseded by|retired)\b")  # inside a date parenthetical only


class V2Error(ValueError):
    """A 2.0 diary file that can't be read as 2.0 wrote it."""


class LabelError(ValueError):
    """A heading or digest lead that looks labelled but does not follow the label grammar."""


def label_of(text):
    """The label of a heading or digest lead, e.g. "superseded by x" or "retired Nov 2026: reason"; None when in force.
    Raises LabelError for something that looks like a label but is malformed (it would otherwise read as in force)."""
    t = text.replace("**", "").strip().rstrip(".")
    m = _DATE_PAREN.search(t)
    found = LABEL.search(m.group(1)) if m else None
    if found:
        if found["why"] is not None and len(found["why"]) > REASON_MAX:
            raise LabelError(f"label reason is over {REASON_MAX} characters: {t[:80]}")
        return f"superseded by {found['by']}" if found["by"] else f"retired {found['when']}: {found['why']}"
    if _LABEL_HINT.search(t):
        raise LabelError("looks labelled but does not match `(<date>; superseded by <slug>)` or "
                         f"`(<date>; retired <Mon YYYY>: <reason without parentheses>)`: {t[:100]}")
    return None


def parse_label(label):
    """("superseded", slug) or ("retired", "YYYY-MM", reason) from a label_of() result."""
    m = re.fullmatch(r"superseded by ([a-z0-9][a-z0-9-]*)", label)
    if m:
        return ("superseded", m.group(1))
    m = re.fullmatch(rf"retired ({_MONTH}) (\d{{4}}): (.+)", label)
    if not m:
        raise LabelError(f"not a label: {label!r}")
    month = m.group(1)
    number = _MONTHS.get(month) or _MON.get(month[:3])
    return ("retired", f"{m.group(2)}-{number:02d}", m.group(3))


def labelled_slugs(texts_by_stem):
    """{slug: label} for every labelled digest and full entry, from {stem: file text}, as 2.0's labels() reads them:
    a digest's lead, a full entry's heading. Raises LabelError on a malformed label."""
    out = {}
    for stem, text in texts_by_stem.items():
        _index, bullets = split_region(text)
        items = [(digest_slug(b), lead(b)) for b in bullets if digest_slug(b)]
        items += [(e.slug, e.heading) for e in parse(text, FILES[stem]).entries]
        for slug, text_ in items:
            label = label_of(text_)
            if label:
                out[slug] = label
    return out


@dataclass
class Entry:
    heading: str
    level: int
    start: int  # first line (index into the file's lines)
    end: int    # one past the last line
    text: str   # exact text of the entry, without trailing blank lines or its closing `---`
    slug: str = ""
    date: str = ""

    @property
    def title(self):
        return clean_heading(self.heading)


@dataclass
class ParsedFile:
    lines: list
    entries: list
    dividers: list = field(default_factory=list)
    region: tuple = None  # (start, end) line indexes of the digest region markers, inclusive


def clean_heading(heading):
    return _DATE_PAREN.sub("", heading.replace("**", "")).strip()


def make_slug(heading):
    """The author's own kebab slug when the heading is one, else the title cut at a word boundary at 60 characters."""
    title = clean_heading(heading)
    pre = title.split(":")[0].strip()
    if re.fullmatch(r"[a-z0-9][a-z0-9-]{7,}", title):
        return title
    if re.fullmatch(r"[a-z0-9-]{20,}", pre):
        return pre
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower().replace("`", "")).strip("-")
    return slug[:60].rsplit("-", 1)[0] if len(slug) > 60 else slug


def entry_date(heading, text):
    m = _DATE_PAREN.search(heading.replace("**", ""))
    if m:
        d = (re.match(r"([A-Z][a-z]+)(?: (\d{1,2}))?(?:[-–]\d{1,2})?, (\d{4})", m.group(1))
             or re.match(r"([A-Z][a-z]+)() (\d{4})", m.group(1)))
        if d and d.group(1) in _MONTHS:
            month, day, year = _MONTHS[d.group(1)], d.group(2), d.group(3)
            return f"{year}-{month:02d}-{int(day):02d}" if day else f"{year}-{month:02d}"
    m = re.search(r"\*\*(\d{4}-\d{2}-\d{2})\.?\*\*", text[:400])
    return m.group(1) if m else ""


def parse(text, levels):
    lines = text.split("\n")
    region = None
    if REGION_START in lines:
        a = lines.index(REGION_START)
        if REGION_END not in lines[a:]:
            raise V2Error("The digest region has a start marker but no end marker.")
        region = (a, lines.index(REGION_END, a))
    headings, in_fence = [], False
    for i, line in enumerate(lines):
        if region and region[0] <= i <= region[1]:
            continue
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        m = None if in_fence else HEADING.match(line)
        if m:
            headings.append((i, len(m.group(1)), m.group(2)))
    entries, dividers = [], []
    current = [None]

    def close(at):
        entry = current[0]
        if entry is not None:
            entry.end = at
            body = lines[entry.start:at]
            while body and not body[-1].strip():
                body.pop()
            if body and body[-1].strip() == "---":
                body.pop()
                while body and not body[-1].strip():
                    body.pop()
            entry.text = "\n".join(body)
            entry.slug = make_slug(entry.heading)
            entry.date = entry_date(entry.heading, entry.text)
            entries.append(entry)
            current[0] = None

    for i, level, heading in headings:
        if level == 1:
            close(i)
            dividers.append((i, heading))
        elif current[0] is not None and level > current[0].level:
            continue  # a sub-section of the open entry
        else:
            close(i)
            if level in levels:
                current[0] = Entry(heading, level, i, len(lines), "")
    close(len(lines))
    return ParsedFile(lines, entries, dividers, region)


def lead(bullet):
    """The bold opening of a digest bullet: its title, date and status."""
    m = re.match(r"^- \*\*(.+?)\*\*", bullet)
    return m.group(1) if m else bullet[2:80]


def lead_date(lead_text):
    """(year, month, day) of a digest lead's own date; day 0 for month precision; (0, 0, 0) when unreadable."""
    lead_text = re.split(r";\s*(?:superseded by|retired)\b", lead_text)[0]
    m = (re.search(r"\b([A-Z][a-z]{2})[a-z]* (\d{1,2})(?:[–-]\d{1,2})?, (\d{4})", lead_text)
         or re.search(r"\b([A-Z][a-z]{2})[a-z]* ()(\d{4})", lead_text))
    if not m or m.group(1) not in _MON:
        return (0, 0, 0)
    return (int(m.group(3)), _MON[m.group(1)], int(m.group(2) or 0))


def digest_slug(bullet):
    m = re.search(r"#([^`]+)`$", bullet)
    return m.group(1) if m else None


def split_region(text):
    """(index lines, digest bullets) of a diary file's region, or ([], []) when it has none."""
    lines = text.split("\n")
    if REGION_START not in lines or REGION_END not in lines[lines.index(REGION_START):]:
        return [], []
    a = lines.index(REGION_START)
    b = lines.index(REGION_END, a)
    inside = lines[a + 1:b]
    digests_at = next((i for i, l in enumerate(inside) if l.startswith("**Digests**")), len(inside))
    index_at = next((i for i, l in enumerate(inside) if l.startswith("**Index**")), 0)
    index = [l for l in inside[index_at:digests_at] if l.startswith("- ")]
    return index, [l for l in inside if DIGEST_LINE.match(l)]


def month_day_year(text):
    """'November 29, 2026' or 'June 2026' as an ISO date or year-month; '' when unreadable."""
    d = (re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", text.strip())
         or re.fullmatch(r"([A-Z][a-z]+)() (\d{4})", text.strip()))
    if d and d.group(1) in _MONTHS:
        month, day, year = _MONTHS[d.group(1)], d.group(2), d.group(3)
        return f"{year}-{month:02d}-{int(day):02d}" if day else f"{year}-{month:02d}"
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", text.strip()):
        return text.strip()
    return ""
