---
{
  "date": "2026-11-17",
  "id": "optional-memstore-archive",
  "kind": "decision",
  "level": "principle"
}
---
## optional-memstore-archive (November 17, 2026)

Memtoad ships an optional Python package, `memstore/`, ported from the project it was built in, for diaries too big to read whole. It turns `architectural_decisions.md` and `lessons_learned.md` into a newest-first Index plus one-paragraph digests, with the exact full text of every entry in a chroma database tracked in git at `diary/memstore/`. It is opt-in through `/bootstrap` step 0d. A project is "on" only when its `CLAUDE.md` carries a `<!-- memtoad:store -->` block naming the project's memstore command. Every skill checks that block: without it nothing changes; with it and the package missing, the skill says so and stops. The package is installed into the project's own Python environment from this repository's `memstore/` subdirectory with `pip install git+...#subdirectory=memstore`, not from the plugin cache. The parser reads memtoad's own format only: in both files an entry is a `##` heading and any deeper heading is a sub-section of it; the originating project's `###`-lesson peers, month dividers and `Lesson N:` titles were deliberately not carried over.

**Why**: in the originating project the two big files reached 560 KB and could no longer be read each session, which broke the premise of (→ three-files-no-archiving) without any rule being violated. The store keeps that decision's intent, nothing read-dead, because each entry's digest stays in the file every session reads and points at the exact text (→ archive-files-are-never-read is about files nobody opens; a digest is opened every time). An explicit sentinel, not the digest-region marker, decides "on": a freshly bootstrapped project has no digests yet but must already follow the store flow. The package cannot be installed from the plugin cache, because that path changes with every plugin version. Naming the command in `CLAUDE.md` means no skill assumes a Python environment.