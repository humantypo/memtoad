---
{
  "date": "2026-11",
  "id": "port-checklists-miss-data-conventions",
  "kind": "lesson",
  "level": "principle"
}
---
## port-checklists-miss-data-conventions (November 2026)

**Rule**: When porting code out of a host project, look for the host's *data formats* as well as its named specifics (paths, env names, sources). The memstore port checklist removed every name from the originating project, but the diary parser still encoded that project's diary habits: `###` lessons as peer entries, `**Month YYYY Lessons**` dividers, `Lesson N:` title prefixes. Memtoad has never used any of them, and the `###`-peer rule actively split memtoad lessons that have sub-headings.

**Why**: Format tolerances look generic ("it just accepts more"), so a name-based sweep passes them. A tolerance that changes how a valid input of the target format is parsed is a bug, not leniency. Check each parser rule against the target project's own templates (here, the README and bootstrap templates).