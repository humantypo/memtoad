# Memtoad 3.0a: six implementation leanings (revision 3)

The 3.0a design (attached: memtoad-3.0-design.md, revision 4) is agreed. Building it raises questions the design does
not answer. For each, this states the gap, the leaning, and its cost. None of these is meant to reopen a settled
choice in the design history's "Alternatives rejected" table.

Revision 3. Round-1 review removed:

- the chroma repackaging;
- the numeric principle target;
- the live second pilot;
- `/tidy` as a second queue UI.

It also removed Hybrid and Private support. The owner then put local scope back, as a requirement for migrating
existing installs without loss (L2), and the no-loss guarantee is now its own leaning (L6).

## Owner decisions

- **Front-matter syntax changes from YAML to strict JSON** (L1). Approved by the owner.
- **Local scope by mode is built in 3.0a** (L2). Decided by the owner: existing Hybrid and Private installs must
  migrate without losing information.
- **`/tidy` is retired** (L4). Approved by the owner.

## L1. 3.0a needs code: a small stdlib checker, renderer, packer and migrator

**Gap.** The design requires a deterministic renderer (sorted, no clocks), a byte-for-byte lossless export check, a
render manifest with hash comparison, queue invariants (one open row per (subject, by); reopen on text-hash change),
and a `memtoad pack --at <commit>` CLI. Skills are prompts executed by Claude; none of this can be deterministic as
prose. Today the only code is `memstore` 0.3.1 (Python >=3.12, `chromadb>=1.5,<2`). Of the three known diaries, two
(Install A and B) use it and this repo's does not; the plugin is public, so a no-store path is still supported.

**Leaning.**
- A new `memtoad` Python package, **stdlib only, Python >=3.9** (macOS's `/usr/bin/python3` is 3.9, so a Mac needs
  nothing extra; tests run on the floor).
- **The code reads, validates and renders; it does not author.** Skills and the owner write records and queue rows.
  The package provides:
  - `memtoad check`: schema and required fields, one open row per key, reasons on dismissals, `supersedes` targets
    exist, and the scope rules (L2). It also finds dismissed rows whose named records' hashes changed and sets them
    back to `state: open`. That is the only write `check` makes.
  - `memtoad render`: the views and the status block, plus the manifest and the three choices.
  - `memtoad pack`.
  - `memtoad migrate`.
- **One record format: strict JSON** inside the `---` front-matter delimiters, and for `queue.json` and
  `reviews.json`. It is parsed with the stdlib `json` module, rejects duplicate keys, and is emitted with sorted keys
  and fixed indentation. The design's examples are converted; their fields are unchanged. Tests cover round trips and
  malformed input.
- **memstore is unchanged.** Nothing moves, there is no extra and no alias. For a store-backed install, migration
  takes the JSONL file from the existing `memstore export` as input, after `memstore check-pointers` passes.
  `memtoad migrate` detects a store and stops with a clear message if no export is given. The byte-for-byte check
  compares records against the export. Both the store-backed path and the no-store path are tested.

**Cost.**
- Every 3.0 install needs Python 3.9+.
- A store-backed migration needs the old memstore install one last time.
- JSON front matter is less pleasant to hand-edit than YAML.

## L2. Tracking modes: local scope by mode, built in 3.0a

**Gap.** Bootstrap offers Shared, Hybrid (`session_context.md` gitignored) and Private (`diary/` and `CLAUDE.md`
gitignored). The design says all records are tracked in 3.0a and defers local scope to 3.0b. **The owner has decided
that existing Hybrid and Private installs must be able to migrate to 3.0a without losing information.** That is the
"explicit need from the owner" trigger in design §5.2, so local scope moves into 3.0a. It is built to the
requirements §5.2 already records, and its acceptance test is written before it is built.

The history rejected "a second chroma store for local entries" as a large build for a handful of local facts. This
proposal is plain Markdown and JSON with a mode switch. Its purpose is to carry existing installs' tracking over
unchanged, not to store a handful of facts.

**Leaning: the smallest local scope that carries the existing modes over, and no more.** Scope comes from the mode
and the record's kind. No record has its own scope flag, so no record's scope can be "uncertain". Private facts in a
Shared install (per-record scope) stay a 3.0b feature, triggered by `needed-local`.

- **Two roots with the same schema:** `diary/records/` (tracked) and `diary/local/` (gitignored by bootstrap and
  migration).
- **What goes where, by mode:**
  - **Shared:** everything in `records/`, as designed.
  - **Hybrid:** in `local/`: `state.md`, `misses.md`, and the rendered `session_context.md`. These are the 2.0 Hybrid
    file plus the one new file built from session events. In `records/`: decisions, lessons, goals, `queue.json`,
    `reviews.json`, and the manifest for tracked outputs.
  - **Private:** everything in `local/`, with a local manifest. `CLAUDE.md` stays ignored, as in 2.0.
- **Rules:**
  - **Tracked outputs read only tracked records.** That covers the tracked views, the `CLAUDE.md` and `AGENTS.md`
    status block, the tracked manifest, and `pack --at`. In Hybrid, the status block holds purpose and objectives
    only, with no current-state paragraph.
  - **No relation from a tracked record or row to a local record.** In Hybrid this holds by construction: no local
    kind (state, misses) can be a `subject`, `by`, `suspect` or `supersedes` target. `memtoad check` enforces it in
    every mode.
  - **Tracked queue evidence quotes record text only,** never session or conversation text. `check` verifies that
    each `evidence` string occurs verbatim in a record the row names. That closes the leak path through queue rows;
    miss lines are already local.
  - **A test proves the separation:** with sentinel strings planted in every local file, no tracked render, the
    manifest or `pack --at` contains any of them.
- **Packs:**
  - `pack --at <commit>` holds tracked content only. In Hybrid it says "Current State is local in this mode".
  - `pack --worktree` includes local content and is labelled as such. It is written outside the repo (stdout or a
    named path), never into a tracked location.
  - In Private, only `--worktree` exists.
  - The pilot (Install B) is Shared, so the exit-criteria reviews (§5.1, 4 and 5) use complete pinned packs.
- **Hooks:**
  - **Private:** the commit hook exempts a project whose `diary/` is gitignored.
  - **Hybrid:** the hook passes when only local diary files changed and tracked records didn't.

  It stays a weak guard (L4).

**Cost.**
- Two roots and a mode switch in the renderer and pack.
- One extra `check` rule (evidence is verbatim).
- The sentinel test.
- Local scope gets no real-use pilot, because the pilot is Shared. It is proven by the migration checks in L6 and
  this repo's shadow render.

## L3. Levels at migration: reproduce today, then decide altitude separately

**Gap.** The renderer shows in-force principles in full and every other entry as one Index line. Install A has about
85 decisions and 185 lessons. The design doesn't say how levels are set at migration.

**Leaning.**
- **Migration assigns levels mechanically, so the render reproduces today's startup content.** An entry shown in full
  today (not compacted) becomes `principle`. A compacted entry, digest only today, becomes `detail`. The shadow
  render then compares like with like, so a difference means a migration error, not an altitude choice. Nothing shown
  in full today is hidden.
- **A separate level sitting comes after the shadow render passes.**
  - Claude proposes promotions and demotions, and also lists plausible candidates it would leave unchanged, each with
    a one-line reason.
  - The owner decides each one, can add any, and closes the sitting by confirming that every rule needed at startup is
    shown in full.
  - The decisions and reasons, including deliberate non-promotions, go in that session's state entry and so stay in
    git history (local history in Hybrid and Private).
- No numeric target and no budget.
- After migration, session-historian asks the level for each new record. The owner can change any level at any time.

**Cost.** One owner sitting per install. A no-store install starts with every entry as a principle, so its views are
as long as 2.0's until that sitting.

## L4. Every skill that 3.0a touches

**Leaning.**
- **startup:** open queue rows first, each with its actions ("draft the restatement now" for restate), then
  objectives with any proposals, then the views. **This is the one place rows are worked.**
- **session-historian:**
  - the capture procedures (replace, narrow, retire, unsure), with queue rows;
  - objective proposals;
  - the state record;
  - `memtoad render` at the end of the run;
  - the miss-log self-report.

  An override the owner points out mid-session is recorded here as a row (`found_by: owner`).
- **committer:** runs `memtoad check` and `memtoad render`, then stages `diary/`. **It never runs capture.** If
  session-historian hasn't run this session, it says so and asks, as 2.0's committer already does.
- **bootstrap:** the records layout and the three modes, mapped as in L2. It also writes the precedence statement and
  the single consented auto-memory entry (design §4.7).
- **`/tidy` is retired in 3.0.** Its job is now capture plus the startup queue. The command is removed, and `list`
  drops it.
- **grill-me, context-capture:** they read the rendered views as before. Only path wording changes.
- **skill-inventory:** unchanged.
- **The commit hook** gets only the mode exemptions in L2, and is documented explicitly as a weak legacy guard. It
  proves something tracked under `diary/` is staged, not that views are fresh or capture ran. A freshness check stays
  the deferred 3.0b watermark.

**Cost.**
- A stale view can still be committed if committer is skipped. The manifest catches it at the next render.
- Owners used to `/tidy` lose a command name.

## L5. Release path

**Leaning.**
- 3.0a lives on `release/3.0` and is installed only on the pilot (Install B) by pointing that install at the branch.
  Nothing merges to `main` or reaches the marketplace until all exit criteria pass. 2.0.x users are unaffected.
- **Install A's shadow render and owner review are scheduled explicitly,** as the "most divergent install" that
  design §4.8 and §5.1 require. It alone carries its own memstore copy, an extra index source, status words on Index
  lines and local wrappers.
- **This repo's diary is not migrated live.** It is Hybrid, no-store, so it is the real case for those two paths:
  - its shadow render (L6), written to a scratch copy, is reviewed by the owner;
  - a copy is kept as a test fixture.

  Plugin development stays on its 2.0.1 diary until 3.0 exits.
- **Exit criterion added:** the L6 checks pass on Install A, Install B, this repo, and a Private fixture.

**Cost.** Hybrid, Private and no-store are proven by migration checks and a shadow render, not by weeks of use.

## L6. Migration loses nothing: a coverage check, not just a pointer check

**Gap.** The owner's one hard requirement is that an existing install loses no key information when it migrates. The
design's check (§4.8) has two parts:

- every `mem:` pointer resolves to a record whose text matches the store byte for byte;
- the set of entries out of force is the same before and after.

It doesn't cover content outside entries. That includes `session_context.md` sections the converter doesn't recognise
(Open Items, compaction-flag notes, local additions), unusual headings, text between entries, and the extra sources
some installs carry (Install A).

**Leaning.**
- **`memtoad migrate` writes nothing into place by default.** It produces the migrated tree and a report in a scratch
  directory. `--apply` writes it, and only when every check passes.
- **The coverage check.** Every non-blank line of every 2.0 diary file must be accounted for in the report, as one of
  three things:
  - (a) carried verbatim into a named record;
  - (b) converted, either a 2.0 heading label into front matter or a compaction flag into a queue row, with the
    mapping listed;
  - (c) **unmapped**.

  Unmapped text is never dropped. It goes verbatim into `state.md` under "Carried over from 2.0, not yet sorted" (in
  `local/` or `records/` by mode), and the shadow render shows it.
- **Each entry maps to exactly one record.** Ids keep the 2.0 slugs, so every `(→ slug)` reference and `mem:` pointer
  still resolves. A duplicate slug stops the migration and is reported.
- **Scope matches the old tracking.** A 2.0 file that was tracked produces only tracked records, and an ignored one
  only local records. The check compares the old `.gitignore` coverage with the new placement.
- **What migration doesn't touch is reported too:** auto-memory and hand-written `CLAUDE.md` text are left unchanged,
  and the report lists them, so "not migrated" is visible rather than silent.
- **The originals are kept** next to the new tree until the owner retires them (design §4.8, step 4).
- **The tool ships with fixtures** for each path: Shared with a store, Hybrid without a store, Private, and an
  install with an extra index source. Each fixture has a planted "odd" line that must come out unmapped and carried.

**Cost.**
- A line-accounting pass and its report.
- The unmapped section can be large on a heavily customised install. Sorting it is owner work, but nothing is lost
  while it waits.
