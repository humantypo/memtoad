# Memtoad 3.0a: six implementation leanings (revision 10)

**Status: folded into [memtoad-3.0-design.md](memtoad-3.0-design.md) as its revision 5, on 2026-11-28.** The design
now governs. This file is kept as the reviewed source of those changes and as their reasoning (the gaps and costs).

The 3.0a design (revision 4) was agreed. Building it raised questions the design did not answer. For each, this states
the gap, the leaning, and its cost. None of these is meant to reopen a settled choice in the design history's
"Alternatives rejected" table.

Review history of this file. Round-1 review removed:

- the chroma repackaging;
- the numeric principle target;
- the live second pilot;
- `/tidy` as a second queue UI.

It also removed Hybrid and Private support. The owner then put local scope back, as a requirement for migrating
existing installs without loss (L2), and the no-loss guarantee is now its own leaning (L6).

## How this changes the design

This was the change proposal; the changes below are now applied in design revision 5. Every section of the design that
L1–L6 touch is listed:

- **§3 (promises), restated by mode:**
  - "Every known override is represented by exactly one open row, shown first at every startup until applied or
    dismissed." The row lives in the queue of the scope where the override was first found, and which queues exist
    depends on the mode (L2). Later evidence with the same key doesn't make a separate override.
  - "One portable source" holds fully in Shared. In Hybrid it covers the tracked records only. In Private it is
    local only, and there is no pinned pack.
  - Non-promise: in Hybrid, tracked record text is protected only by a writing rule (L2).
- **§4.1:**
  - the YAML example becomes strict JSON front matter;
  - add the `index` and `digest` fields (L6) and the `carried` kind;
  - "All records are tracked in 3.0a" becomes the two-root layout and placement table from L2.
- **§4.2:**
  - `queue.yaml` becomes `queue.json`;
  - there is one queue per scope, present only in the modes that need it (L2 table);
  - the row key is **global across every queue the mode has**: one open row per override, whichever queue holds it
    (L2);
  - the evidence rule follows L2;
  - compaction flags become rows in the queue of their source file's scope, Hybrid included. The one exception is a
    Hybrid flag whose key already has an open tracked row: it gets no row and is mapped to the existing one in the
    migration report (L6).
- **§4.3:** an override the owner points out becomes a capture row (`found_by: owner`). There is no level question per
  record (L3).
- **§4.4:**
  - tracked outputs read only tracked records;
  - in Hybrid the status block has no current-state paragraph;
  - there is one manifest per root.
- **§4.5:** "its history is git" holds in Shared only. In Hybrid and Private, `state.md` is local and keeps no history.
- **§4.6:**
  - `reviews.yaml` becomes `reviews.json`;
  - `pack --at` includes the tracked queue only. `pack --worktree` includes every queue the mode has, and is written
    outside the repo;
  - in Private, only `--worktree` exists, and it is always a full pack: `--since` is rejected, because there is no
    commit baseline.
- **§4.8:**
  - the scratch-first `migrate`;
  - the per-record shadow comparison (L3);
  - the L6 coverage check;
  - the mechanical level rule;
  - the compaction-flag rule (see §4.2 above).
- **§4.9:** `misses.md` is local in Hybrid and Private.
- **§5.1:** add the exit criterion from L5.
- **§5.2:** the local-scope row is marked "by mode, in 3.0a; per-record scope still 3.0b".
- **§6, the README and the hook docs:**
  - `/tidy` is retired;
  - the committer stamp and the hook rule (L4).
- **History doc:** a revision-5 row in §1, and the owner's decisions below.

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
- **One record format: strict JSON** (design revision 5, see above) inside the `---` front-matter delimiters, and for `queue.json` and
  `reviews.json`. It is parsed with the stdlib `json` module, rejects duplicate keys, and is emitted with sorted keys
  and fixed indentation. The design's examples are converted in revision 5; their fields are unchanged. Tests cover round trips and
  malformed input. Bootstrap and migration also gitignore `diary/.committer-stamp` (L4).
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
  - **Hybrid:** `local/` holds:
    - `state.md`, the source of what 2.0 kept in the ignored `session_context.md`;
    - its rendered view `session_context.md`;
    - `misses.md`, which is new and built from session events;
    - `queue.json`, for rows derived from ignored sources;
    - `.render-manifest.json`, for the local view;
    - `carried/`, for unmapped text from ignored 2.0 files (L6).

    In `records/`: decisions, lessons, goals, tracked carried-over text (L6), `queue.json`, `reviews.json`, and the
    manifest for tracked outputs.
  - **Private:** everything in `local/`, with a local manifest. `CLAUDE.md` stays ignored, as in 2.0.
  - **Which queues each mode has:**

    | Mode | Queues read and written | Created by bootstrap or migration |
    |---|---|---|
    | Shared | `records/queue.json` | that one only |
    | Hybrid | `records/queue.json` and `local/queue.json` | both |
    | Private | `local/queue.json` | that one only |

    No empty second queue is created.
  - **One row per override, across queues.** The key (subject, by), or `by` alone for an unresolved capture, is unique
    across every queue the mode has. Producers and `check` look in each of them: one queue in Shared and Private, two in
    Hybrid. In Hybrid, an override already open in one queue gets no second row in the other, so it is shown once, and applying or dismissing it closes it everywhere. The row
    stays where it was first written: moving it could carry local evidence into a tracked file.
  - **`migrate` processes tracked sources before ignored ones,** so when an override is found in both, its row is
    always the tracked one and `pack --at` shows it. This makes placement deterministic.
- **Rules:**
  - **Tracked outputs read only tracked records.** That covers the tracked views, the `CLAUDE.md` and `AGENTS.md`
    status block, the tracked manifest, and `pack --at`. In Hybrid, the status block holds purpose and objectives
    only, with no current-state paragraph.
  - **No relation from a tracked record or row to a local record.** In Hybrid this holds by construction: no local
    kind (state, misses, carried) can be a `subject`, `by`, `suspect` or `supersedes` target. `memtoad check` enforces it in
    every mode.
  - **Queue evidence quotes text from the row's own scope,** never session or conversation text. `check` verifies
    that each `evidence` string occurs verbatim in a record of the same scope as the queue holding the row.
  - **The one exception is migration rows.** A row from migration (`found_by: migration` or `compaction`) quotes the
    2.0 text that produced it. It records where that text came from, `source: {file, line}`, and the file must have the
    same scope as the queue. `migrate` verifies the quote against the original at migration time. After that,
    `check` accepts it on its provenance, because the originals may be retired.
  - A tracked row can therefore never quote local text. A local row may name tracked records, because relations from
    local to tracked are allowed. That closes the leak path through queue
    rows, migration included: in Hybrid, compaction flags written in the ignored `session_context.md` become rows in
    the local queue, never the tracked one (L6). Miss lines are already local.
  - **Tracked record text is shared knowledge, as in 2.0 Hybrid:** decisions and lessons were already tracked
    there. Goals are new, and tracked in Hybrid. They are owner-written (design §4.5), so the same writing rule
    covers them, and they **do** widen the tracked surface slightly. session-historian gets a writing rule: in Hybrid, a tracked record states the rule and its reason, not
    session work state. **This is a writing rule, not a guarantee.** Nothing can stop a fact from a private session
    being paraphrased into a tracked decision; 2.0 Hybrid has the same exposure, and 3.0a doesn't widen it. A fact that
    needed to stay private but had no home is logged as `needed-local`, the trigger for per-record scope in 3.0b.
  - **A test proves the separation:** with sentinel strings planted in every local file, no tracked render, the
    manifest or `pack --at` contains any of them.
- **Packs:**
  - `pack --at <commit>` holds tracked content only. In Hybrid it says "Current State is local in this mode".
  - `pack --worktree` includes local content and is labelled as such. It is written outside the repo (stdout or a
    named path), never into a tracked location.
  - In Private, only `--worktree` exists.
  - The pilot (Install B) is Shared, so the exit-criteria reviews (§5.1, 4 and 5) use complete pinned packs.
- **Hook:** see L4. One rule works in all three modes, because a git hook can't see changes to ignored files.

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
- **Migration assigns levels mechanically, as a starting default:** every entry that stock 2.0 startup reads in full
  stays shown in full. The predicate is whether the
  entry is compacted in the diary file. An uncompacted entry, which stock 2.0 startup reads in full, becomes
  `principle`. A compacted entry, which stock startup sees as a digest, becomes `detail`.
- **The shadow check compares record by record, not view against view.** A 3.0 view can't equal 2.0 startup
  byte for byte: compacted entries show as Index lines rather than digests, and carried-over text appears in it. So
  the check is a per-slug comparison, run independently of levels and layout. For each 2.0 entry it checks five
  things against its record:
  - the full text, from the file or the store export;
  - the Index line;
  - the digest;
  - the date;
  - whether it is in or out of force.

  Any difference is a migration error, by construction. Carried-over text is checked separately, by the L6 coverage
  check. **The rendered views are then reviewed by the owner by eye** for layout and altitude, which is not a
  correctness check.
- **Local wrappers are outside both checks.** A wrapper that changes what startup loads (Install A's Index-only
  startup) is listed in the migration report as a deviation, and what it implies about altitude is decided in the
  level sitting.
- **A separate level sitting comes after the shadow render passes.**
  - Claude proposes promotions and demotions, and also lists plausible candidates it would leave unchanged, each with
    a one-line reason.
  - The owner decides each one, can add any, and closes the sitting by confirming that every rule needed at startup is
    shown in full.
  - **Each level change is recorded in its record's front matter.** In Shared and Hybrid, decisions and lessons are
    tracked, so the change is in git. The reasons, including deliberate non-promotions, go in the commit message for
    that sitting. **In Private, nothing is in git:** only the current levels persist and the reasons aren't kept. That
    is stated as a cost of Private mode.
- No numeric target and no budget.
- **After migration there is no level question per record.** A new record is written as `detail` unless the owner,
  writing or approving it, says it is a principle. The owner can change any level at any time.

**Cost.** One owner sitting per install. A no-store install starts with every entry as a principle, so its views are
as long as 2.0's until that sitting.

## L4. Every skill that 3.0a touches

**Leaning.**
- **startup:** open rows first, from every queue the mode has (L2 table), each with its actions ("draft the restatement now" for restate), then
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
- **The commit hook: one rule for every mode.** A git hook can't see changes to ignored files, and today's hook denies
  every code commit in Private mode, because nothing under an ignored `diary/` can be staged. That is a 2.0 bug, and
  the same thing happens in Hybrid when only the ignored file changed.
  - **The rule:** committer, after check, render and staging, writes `git write-tree` (the hash of the staged index) to
    the gitignored `diary/.committer-stamp`. The hook passes **only** when the stamp equals the current
    `git write-tree`, or the commit is doc-only (the same skip-list as today). Otherwise it denies. Having a tracked
    diary file staged is no longer enough, so a stale diary change can't satisfy the hook, and any change to the index
    after committer invalidates the stamp.
  - **What it proves:** committer ran on exactly this staged tree, and nothing more. It doesn't prove that capture ran
    or that the views are fresh. It is documented as a weak guard, and freshness stays the deferred 3.0b watermark.
  - **Tests:** each mode × {code-only commit after committer, code-only commit without it, doc-only commit, index
    changed after committer}.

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
  - (b) converted, with the mapping listed:
    - a 2.0 heading label becomes front matter;
    - an Index or digest line becomes a record field;
    - a compaction flag becomes a queue row, with the line as its evidence.

    Each line falls in exactly one category, and is counted once;
  - (c) **unmapped**.

  Unmapped text is never dropped.
  - **It keeps its source file's scope.** It goes verbatim into a `carried` record, one per source file:
    `records/carried/<file>.md` when the 2.0 file was tracked, `local/carried/<file>.md` when it was ignored. In
    Hybrid, then, leftovers from the tracked decisions and lessons files stay tracked and reach pinned packs, and
    leftovers from the ignored `session_context.md` stay local.
  - **Its place in views:** a `carried` record can't be a relation target. It is shown under "Carried over from 2.0, not
    yet sorted" only in outputs of its own scope: a tracked one in tracked views and `pack --at`, a local one in local
    views and `pack --worktree`. It stays there until the owner sorts it into records or retires it.
- **2.0 Index and digest text are carried verbatim** into each record's `index` and `digest` fields (category b), so
  no one-line summary is lost to the Index-line format.
- **Compaction flags become open rows in the queue of their source file's scope:** the tracked queue in Shared, the
  local queue in Hybrid. The flag line is the row's evidence, with `source` provenance (L2). It counts as category (b)
  and is not copied into a `carried` record.
- **Collision (Hybrid only):** a flag whose key already has an open row in the tracked queue, for example from a prose
  override that migration found in a tracked file, gets no second row. Its line counts as (b), mapped to that
  existing row, and the migration report lists the mapping. It is not copied anywhere, so no local text enters the
  tracked row and no line is counted twice. Its verbatim text stays in the retained 2.0 originals, which the owner
  retires only after reviewing the report. Either way the override is in a queue row (its own, or the existing one it collides with), shown first at startup
  with its
  actions. It is never left as advice, the failure that motivated 3.0.
- **Each entry maps to exactly one record.** Ids keep the 2.0 slugs, so every `(→ slug)` reference and `mem:` pointer
  still resolves. A duplicate slug stops the migration and is reported.
- **Scope matches the old tracking.** A 2.0 file that was tracked produces only tracked records and rows, and an ignored
  one only local records. No migration output derived from an ignored file is tracked. The check compares the old `.gitignore` coverage with the new placement.
- **What migration doesn't touch is reported too:** auto-memory and hand-written `CLAUDE.md` text are left unchanged,
  and the report lists them, so "not migrated" is visible rather than silent.
- **The originals are kept** next to the new tree until the owner retires them (design §4.8, step 4).
- **The tool ships with fixtures** for each path: Shared with a store, Hybrid without a store, Private, and an
  install with an extra index source. Each fixture has a planted "odd" line that must come out unmapped and carried.

**Cost.**
- A line-accounting pass and its report.
- The unmapped section can be large on a heavily customised install. Sorting it is owner work, but nothing is lost
  while it waits.

## Review status

- **Run 1** (`docs/mom/20261128-101501-leanings/`): 22 of 24 findings agreed in three confirm rounds.
- **Run 2** (`docs/mom/20261128-134859-memtoad-3-0-leanings/`): a focused review of the fixes from run 1.
  - **16 of 16 findings agreed** in three confirm rounds. GPT: converged. Grok: not converged, because of three new
    issues in its last round.
  - **Those three are fixed in revision 10 and have not been reviewed:**
    1. `migrate` processes tracked sources before ignored ones, so a colliding row is always the tracked one.
    2. §3 says each override has exactly one open row, in the scope where it was first found.
    3. "Either way the flag is a queue row" is reworded to "the override is in a queue row".
  - Review them with the design's revision 5, or at exit criterion 4.
