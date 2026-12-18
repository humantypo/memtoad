# Memtoad 3.0 — design

Status: **revision 7.** Revision 6 was built and released as 3.0.0 on 2026-12-02; the owner counted the cut-over on
Install B as the pilot (§5.1). Revision 7 is in 3.3.0.

This design came out of real use of memtoad 2.0.1 in two long-running projects, written about here only as installs.
**Install A** is the first and largest. **Install B** was forked from it, with enhanced memory turned on. It was
reviewed in three rounds of cross-model review by reviewers from two other labs (xAI's Grok and OpenAI's GPT). The
author is Claude, and each round changed the design.

Revision 5 adds what building it needed and the design didn't say: the code, local scope by tracking mode, and a
migration that provably loses nothing. Those changes were worked out as six implementation leanings in
[memtoad-3.0-leanings.md](memtoad-3.0-leanings.md) and reviewed in two more cross-model runs. The runs are kept in
`docs/mom/`.

Revision 6 cuts it back, after a complexity review at the halfway point
([memtoad-3.0-complexity-review.md](memtoad-3.0-complexity-review.md)). **A mechanism needs a failure that happened or a
requirement of the owner's.**

Revision 7 (3.3.0, 2026-12-18) follows the first inspection of real use (§4.9, §5.1). Sessions rarely start with
`/startup`, so a hook now names the open rows whenever a session starts, resumes or is compacted (§4.12). The miss log
recorded almost nothing, so an inspection of real use, run on the owner's request, replaced it (§4.9).

**How the design got here, what was rejected and why, and the lessons from the reviews are in
[memtoad-3.0-design-history.md](memtoad-3.0-design-history.md). Read it before changing this design.** It explains
several choices that would otherwise look arbitrary, and it records alternatives that were tried on paper and
dropped.

3.0 is built in **two stages**.

**3.0a** is the smallest thing that attacks the failure:

- Markdown records as the source of truth, with strict JSON front matter;
- a small standard-library tool (§4.10);
- the capture question;
- a **tracked override queue**, named at every session start, shown first at startup and in the review pack;
- the review pack;
- a "diary wins" instruction;
- an inspection of real use, which replaced the miss log in revision 7 (§4.9);
- local scope by tracking mode, so existing Shared, Hybrid and Private installs migrate unchanged (§4.11);
- a migration with a line-by-line coverage check (§4.8).

**3.0b** features are built one at a time, each only when an inspection of real use shows the failure it addresses, and
each with an acceptance test written before it is built (§5).

---

## 1. Problem

Memtoad is meant to keep high-level project memory (goals, architecture, missteps to avoid) usable across sessions.
In practice, the failure is **consistency and follow-through**, not missing records: memory that a newer decision or
lesson has overridden comes back as if it still holds, because nobody applied the change.

It comes from three places:

| Source | Why it drifts |
|---|---|
| Diary decisions and lessons with no label | Overrides are labelled only when the session that made the change says so, or during `/tidy`. In Install B, compaction flagged 4 probable supersessions and wrote them into session_context as advice ("not applied, use `/tidy` or `set-label`"). `/tidy` was never run, so none was labelled. Most real overrides are partial: a rule narrowed or partly lifted, not replaced. |
| Claude Code auto-memory (`~/.claude/projects/<proj>/memory/`) | Memtoad doesn't know it exists, and Claude Code loads its `MEMORY.md` into every session. In both installs it held dozens of entries, many of them project rules rather than personal preferences. |
| `CLAUDE.md` files | They carry status and rules of their own that nothing checks against the diary. |

One more requirement: project memory must not be tied to one model. Reviewers from other labs, consulted when
decisions are made, must be able to read and use it directly.

## 2. What the evidence shows

- **No home for goals.** No skill, command or README section mentions goals, purpose or a roadmap. In Install B, the
  ordered "agreed next work" lived in session_context's Open Items and went stale: a finished migration still read as
  future work after Current State said it was done.
- **Retrieval evidence is weak.** A text grep of about 165 past sessions across both installs finds `memstore search`
  in at most 4 and `memstore get` in at most 52. Both are upper bounds, and the grep shows neither that retrieval ran
  nor whether it was needed. Loading high-level memory at startup is a **design choice**, not a conclusion from this
  grep: it is where 2.0 already puts it, and the one place every agent tool reads.
- **Altitude is flat.** A mature install has about 85 decisions and 185 lessons, with durable principles and narrow
  one-off fixes side by side.
- **The full text lives in a binary file.** With enhanced memory, compacted entries' full text exists only in
  `diary/memstore/chroma.sqlite3`. A reviewer from another lab can't read it, and git can't merge it.

### 2.1 Install A (read-only survey)
Install A's store is about 33 MB. The survey counted entries by pointer and didn't check its examples against code.

- **Status words go stale.** Install A had added a status word to each Index line (", active"). Two "active" entries
  admit in their own digest that the code they describe is gone. 2.0's "no `active` label" rule predicts exactly
  this.
- **Partial overrides get written as prose:** "partly lifted since", "half superseded", "its scope has since widened".
  About ten strong overrides have no label at all.
- **Auto-memory contradicts the diary.** About 25 of its 35 auto-memory files are project rules, and at least 5
  contradict the diary. It invents its own status labels ("DONE", "REVERSED").
- **No goals recorded anywhere,** and a dated deferral ("review in September, do not start early") was still open in
  November.
- **The costliest failure was an approved decision left running beside the old code path.** The owner had approved a
  new design, and the old path stayed live alongside it.
- **Local wrappers patch memtoad:**
  - an Index-only startup;
  - extra store steps in session-historian;
  - a local committer;
  - `CLAUDE.md` lines that override memtoad's instructions.

## 3. What 3.0a promises, and what it doesn't

**Promised:**

- **No known override can disappear.** Every known override is settled in the records, dismissed with the owner's
  reason, or an **open row** in the queue. It may be known from the owner's list at migration, from capture, from a
  review, or from the owner. An open row is named whenever a session starts, resumes or is compacted, and shown first
  at every startup, until it is settled or dismissed. A review pack shows the tracked queue's open rows, so in Hybrid it doesn't hold the local ones, and Private
  has no pack. No row is ever deleted.
- **Nothing is lost in migration.** Every non-blank line of the 2.0 files is accounted for in the migrated records,
  checked twice before anything is deleted, and the originals stay in git and in a backup outside the project (§4.8).
- **One portable source.** The records are plain Markdown in the repo, and the views and the review pack are made from
  them, so Claude and a reviewer from another lab read the same memory. In Hybrid that covers the tracked records. In
  Private everything is local.

**Not promised:**

- An override that nobody has noticed is still missed. Capture and the owner find overrides; 3.0a makes sure a found
  one is never lost.
- Auto-memory and hand-written `CLAUDE.md` text still load by themselves and can contradict the records within a
  session. 3.0a states precedence ("the diary wins", §4.7) and **tests it in real use**: an inspection (§4.9) counts
  every time Claude acts on them against the diary. If that happens, the auto-memory audit in 3.0b is triggered.
- **A dismissal stays dismissed.** Nothing reopens it by itself. Capture asks about records a session changed, and anyone
  can raise the override again as a new row. An edit made outside a session, and not noticed, isn't asked about.
- **That a list shown every time leads to settlement is the pilot's hypothesis,** not a result (§5.1).
- **In Hybrid, tracked record text is protected only by a writing rule** (§4.11). Nothing stops a fact from a private
  session being paraphrased into a tracked decision. 2.0 Hybrid has the same exposure.

## 4. Stage 3.0a

### 4.1 Records
Each entry is a Markdown file with front matter, in `decisions/`, `lessons/`, `goals/`, `carried/`, and `state.md`.
They sit under `diary/records/` (tracked) or `diary/local/` (gitignored), depending on the mode and the record's kind
(§4.11). The front matter is **strict JSON** between the `---` delimiters (§4.10):

```
---
{
  "id": "retry-policy-is-exponential-backoff",
  "kind": "decision",
  "date": "2026-10-11",
  "level": "principle",
  "supersedes": [],
  "retired": null,
  "revisit": null,
  "index": "Retries use exponential backoff",
  "digest": null
}
---
Full text: the rule, the reason, the exact names, the prohibitions.
```

| Field | Meaning |
|---|---|
| `id` | Stable, never reused, unique across every kind and both roots, as in 2.0. Migrated records keep their 2.0 slug. The file is named `<id>.md`; `state.md` has the id `state`. |
| `kind` | `decision`, `lesson`, `purpose`, `objective`, `non-goal`, `state` or `carried`. |
| `date` | `YYYY-MM` or `YYYY-MM-DD`. Month precision keeps 2.0 dates such as "June 2026" exact. `null` only on a decision or lesson that 2.0 had undated: migration never invents a date. |
| `level` | `principle` or `detail`. |
| `supersedes` | Ids this entry replaces, in whole. |
| `retired` | `null`, or `{"date": "2026-11", "reason": "..."}`. |
| `revisit` | `null`, or a date. On a decision it marks a deferral; on a non-goal, when to look again (§4.5). |
| `status` | Objectives only: `planned`, `in progress`, `done` or `dropped`. |
| `proposed_status` | Objectives only: `{"to": "done", "date": "2026-11-27"}`. |
| `index` | The entry's one-line Index text. Migration carries the 2.0 Index line here verbatim. |
| `digest` | The 2.0 digest of a compacted entry, carried verbatim; otherwise `null`. |
| `source` | Carried records only: the 2.0 file the text came from. |

**Fields by kind.** `id`, `kind` and `date` are required for every kind. A field missing from the file takes its
default (`null`, or `[]` for `supersedes`). A field that isn't allowed for the kind is an error.

| Kind | Required | Allowed |
|---|---|---|
| `decision` | `level` | `supersedes`, `retired`, `revisit`, `index`, `digest` |
| `lesson` | `level` | `supersedes`, `retired`, `index`, `digest` |
| `purpose` | — | `supersedes`, `retired`, `index` |
| `objective` | `status` | `proposed_status`, `supersedes`, `retired`, `index` |
| `non-goal` | — | `supersedes`, `retired`, `revisit`, `index` |
| `state` | — | — |
| `carried` | `source` | `retired` |

**The file format.** The front matter is valid because a JSON string can't hold a raw newline:

- Line 1 is exactly `---`, and the front matter ends at the first line after it that is exactly `---`.
- Everything after that line is the body, kept byte for byte, with no whitespace or final-newline normalisation.
- Files are UTF-8 with `\n` line endings. A byte-order mark or a `\r` in the front matter is an error.
- Duplicate keys, `NaN` and `Infinity` are rejected.
- Files are written with sorted keys, two-space indentation and non-ASCII kept as is. A hand edit may format otherwise.
- Files are written atomically (a temporary file, then a rename), so a crash can never truncate a queue.

A `misses.md` left by an earlier version is a plain log, not a record, and nothing writes it now (§4.9).

**Nothing under a root is skipped silently.** A root holds `state.md`, the four record directories with `<id>.md`
files directly inside them, and the known files `queue.json`, `.render-manifest.json`, `misses.md`
and `session_context.md`. `check` warns on anything else, so a misnamed file or directory can't drop out of the
records unnoticed.

- **Whether an entry applies has no positive status.** An entry is in force unless another record supersedes it or it
  is retired, as in 2.0. The inverse ("superseded by") is computed, not stored. An objective's `status` records
  progress, not whether the entry applies.
- **Partial overrides: restate and supersede.** When a decision is narrowed or partly lifted, a new record states the
  **complete** current rule, including what still holds from the old one, and supersedes the old record. There is no
  `amends` relation, so a reader never sees an old rule plus patches and nothing has to be composed. This is ordinary
  ADR practice.
- **`carried` records** hold 2.0 text that migration couldn't map (§4.8). There is one per source file, and it can't
  be the target of a relation.
- **Scope comes from the mode and the kind,** never from a per-record flag (§4.11). Per-record local scope is a 3.0b
  feature (§5).
- **chroma is optional and gitignored.** It is rebuilt from the records for the owner's own manual search. Nothing in
  3.0a depends on it.

### 4.2 The override queue
Each scope has its own `queue.json`, present only in the modes that need one (§4.11). It holds one row per finding:

```
{
  "id": "q-0007",
  "subject": "cache-ttl-is-five-minutes",
  "by": "cache-ttl-per-endpoint",
  "suspects": [],
  "found_by": "compaction",
  "evidence": "quoted text that shows the override",
  "source": "diary/session_context.md",
  "opened_at": "<commit sha>",
  "state": "open",
  "outcome": null,
  "reason": null
}
```

| Field | Meaning |
|---|---|
| `id` | Assigned in order, never reused, unique across every queue the mode has. |
| `subject` | The record that may no longer hold as written. `null` only for an unresolved capture. |
| `by` | The record that overrides it; `null` when there is none yet. |
| `suspects` | Only when `subject` is `null`: candidate ids for the subject. |
| `found_by` | `compaction`, `capture`, `migration`, `conflict`, `review` or `owner`. |
| `evidence` | Required: what shows the override. |
| `source` | Migration rows (`compaction`, `migration`) only: the 2.0 file the evidence was quoted from. |
| `opened_at` | HEAD when the row was written: "known since after this commit". |
| `state` | `open`, `applied` or `dismissed`. |
| `outcome` | When applied: `superseded`, `retired` or `restated`. |
| `reason` | Required to dismiss. |

- **Every finding is its own row,** in the queue of its own scope, with its own evidence. Two findings about one override
  are two rows, grouped by subject at startup: shown twice is a nuisance, suppressed is a loss. Settling or dismissing
  one leaves the others. An exact repeat of an open row isn't added.
- **Evidence** quotes a record of the queue's own scope. `queue add` refuses a quote no record holds; if the record is
  edited later, `check` warns, because an error would stop the actions that settle the row. Two kinds are excepted: a migration row quotes its 2.0 `source`, and an `owner` row holds the owner's own
  words. **A tracked row never quotes text that only local records hold,** whoever found it.
- **Rows are never deleted.** Settled rows stay. A dismissed row stays dismissed.
- **Settling a row has three outcomes:** **retire** the subject, **supersede** it with an existing record, or **restate**
  it: Claude drafts a new record with the complete current rule, the owner approves it, and it supersedes the subject. A
  successor is always named, and must be in force; when it isn't the record the row was found with, the row's `reason` names that one.
- **An unresolved capture** (`subject: null`, `by` set, `suspects` listing candidates) offers **naming the subject**
  first, then dismissing.
- **Where it is shown:** open rows come first at startup, each with its actions. **Startup is the one place rows are
  worked.** They also appear in review packs (§4.6).

### 4.3 Capture
session-historian asks, for every new record and every record the session changed (its text, `supersedes` or `retired`):
"does this replace, retire or narrow an existing entry?" A capture row needs a particular line that may no longer be true.

- **replace:** the new record supersedes the old one.
- **narrow:** the new record restates the **complete** current rule, including what still holds, and supersedes the old
  one.
- **retire:** the old record gets `retired: {date, reason}`.
- **unsure:** an open row, at once (`memtoad queue add`). If it can't tell which entry is affected, `subject` is null and `suspects` lists the
  candidates.

A change settled on the spot is in the records and in git, and gets no row. An override the owner points out and doesn't
settle at once is a row with `found_by: owner`.

It also asks: "did this session change any objective's status?" A yes is written as `proposed_status`, or as `status`
when the owner said so in so many words. There is no level
question: a record that replaces another takes its level, and any other new record is `detail` unless the owner says it
is a principle. In Hybrid, a tracked record states the rule
and its reason, not session work state (§4.11). It renders the views at the end (§4.4).

### 4.4 Renderer
Three views are rendered from the records, deterministically (sorted, no clocks), each starting "Generated from
`diary/records/`; edit the records.", naming the root it reads:

- **`diary/architectural_decisions.md` and `diary/lessons_learned.md`:** in-force principles with their text; a one-line
  Index, with record links, for every other in-force entry; "No longer in force", as title plus successor or reason;
  and that 2.0 file's carried text until its record is retired.
- **The session view,** `diary/session_context.md` (`diary/local/session_context.md` in Hybrid and Private): purpose,
  objectives with status and proposals, non-goals, goals no longer in force, the state record, and its carried text. A
  fresh Hybrid clone has no `local/` yet, so none is written there.
- **Titles** come from `index`, else the body's first heading without 2.0's date or label, else the id. **Order:** newest
  first, undated last, then by id.

**Tracked outputs read only tracked records** (§4.11).

**When a view may be written.** A manifest per root, `.render-manifest.json`, holds the hash of each view as last
rendered. The render is all or nothing:

- A file that equals the fresh render is accepted. A file whose hash is in the manifest is overwritten. Line endings
  don't count.
- **A file with no manifest entry is never overwritten,** not even with `--take`, so a 2.0 file in the view's place
  stops the render instead of being lost. A symbolic link is refused too.
- Anything else is an edit. Nothing is written; the difference is shown; and the owner takes the fresh render
  (`--take <path>`, the edit is lost) or aborts. To keep an edit, put it in the record.

**It refuses** while `check` has errors, and when git would commit any local file it is about to write, because `check`
sees only files that exist. `--no-git` is for scratch trees, and is refused in a directory git doesn't ignore.

### 4.5 Current state and objectives
`state.md` holds the Arc, Current State and Most Recent Sessions; session-historian writes it each run. **In Shared,
its history is git. In Hybrid and Private, `state.md` is local and keeps no history.** **Current State contains no
objective progress claims:** progress lives only in the generated objectives (§4.4). Current State is still free
prose, so this is a **writing rule** in session-historian's instructions, not a schema guarantee. It removes the place
where Install B's split arose (Open Items as a second, hand-kept progress list), but a breach is still possible. A
breach is what an inspection of real use looks for (§4.9).

Open status proposals are listed at startup until the owner confirms (set `status`) or rejects them; either way the
record is edited and `proposed_status` cleared. Goals are written or approved by the owner one by one, never inferred. Only
deferrals and non-goals carry a `revisit` date, which flags the entry at startup and never retires it.

### 4.6 The review pack
`memtoad pack --at <commit> --out <file>` writes one self-contained Markdown file for a reviewer, from the tracked records at that
commit: the open rows with their evidence and provenance; the dismissed rows whose records are still in force, with their
reasons; the goals and state; and the **full text of every in-force record**, with carried 2.0 text. It refuses a commit whose
records have errors, and never overwrites a file. It says what it leaves out: auto-memory,
`CLAUDE.md`, and in Hybrid the local state. `git diff` on the records gives any baseline. Private has no pack.

### 4.7 External sources: precedence stated, then tested
- **At bootstrap,** the `CLAUDE.md` Project Memory section and one ordinary auto-memory entry, written by Claude as
  Claude Code expects, both say: "Project rules and status live in `diary/`; where other memory disagrees, the diary
  wins." `CLAUDE.md`, and `AGENTS.md` if the project has one, point at the views.
- **Memtoad never rewrites or deletes** existing auto-memory files. The one exception is that single new entry at
  bootstrap: with the owner's consent, Claude creates it through Claude Code's ordinary memory mechanism, as any
  memory is created. Memtoad itself writes no auto-memory file.
- **Detection and import** of conflicting auto-memory entries are 3.0b, triggered by what an inspection finds (§5).

### 4.8 Migration
`memtoad migrate` **writes nothing into place.** It builds the migrated tree and a report in a scratch directory, and
checks it. Writing a verified tree into the diary is **`memtoad upgrade`** (build step 12, below). It is one step because
it must also remove the originals, stop the 2.0 skills, and do the first render together: until then, the 2.0 skills
would keep writing into files the records no longer read.

1. **Export first, losslessly.** The full text of every entry goes into records, including compacted entries whose
   full text exists only in the old store.
   - For a store-backed install, migration takes the JSONL file from the existing `memstore export` as input, after
     `memstore check-pointers` passes. `migrate` detects a store and stops with a clear message if no export is
     given.
   - The check verifies that every `mem:` pointer resolves to a record whose text matches the export byte for byte.
   - Each 2.0 entry maps to exactly one record, and ids keep the 2.0 slugs, so every `(→ slug)` reference and `mem:`
     pointer still resolves. A duplicate slug stops the migration and is reported.
   - The 2.0 Index line and digest text are carried verbatim into `index` and `digest`.
2. **Convert.**
   - **2.0 heading labels become front matter:** `supersedes` on the successor, or `retired`. The check verifies that the
     set of entries out of force is the same before and after.
   - **The overrides the owner lists become open rows** (the seeds file, below): compaction flags, and prose partial
     overrides such as "partly lifted since". Flag lines are also carried like any other text.
   - **Index lines are kept verbatim,** status words included.
   - **Auto-memory is not migrated in 3.0a:** its entries aren't diary records.
   - **Levels are a starting default:** an entry stock 2.0 startup reads in full becomes `principle`, a compacted one
     `detail`.
3. **The coverage check.** Every non-blank line of every 2.0 diary file is accounted for in the report, in exactly one
   of three categories:
   - **(a) carried verbatim** into a named record;
   - **(b) converted,** with the mapping listed: an Index or digest line into a record field, the `Last updated` line
     into a date, or pure structure;
   - **(c) unmapped.**

   **Unmapped text is never dropped.** It goes verbatim into a `carried` record, one per source file, with that file's
   scope: `records/carried/<file>.md` for a tracked 2.0 file, `local/carried/<file>.md` for an ignored one. The views
   of the same scope show it until the owner sorts it into records or retires it. Two more rules:
   - **Scope matches the old tracking.** A 2.0 file that was tracked produces only tracked records and rows, and an
     ignored one only local output. The check compares the old `.gitignore` coverage with the new placement.
   - **What migration doesn't touch is reported too:** auto-memory and hand-written `CLAUDE.md` text are left
     unchanged and listed, so "not migrated" is visible rather than silent.
4. **Shadow comparison.** Before anything is written into place, a one-shot script
   (`memtoad/compare_migration.py`), independent of the migrator's code and not part of the package, compares each 2.0 entry of all three installs with its record: full text, Index line,
   digest, date, in or out of force. The owner then reads the rendered views. Local wrappers (Install A's Index-only
   startup) are outside both, and listed.
5. **The level sitting.** It comes after the shadow comparison passes, once per install:
   - Claude proposes promotions and demotions, and lists plausible candidates it would leave unchanged, each with a
     one-line reason. **No numeric target and no budget.**
   - The owner decides each one, can add any, and closes the sitting by confirming that every rule needed at startup
     is shown in full.
   - Level changes go in each record's front matter. In Shared and Hybrid the reasons, including deliberate
     non-promotions, go in that sitting's commit message. In Private nothing is in git, so only the current levels
     persist.
6. **Rollback.** Before anything changes, every file the upgrade will change or delete is copied to a backup outside
   the project, with the migration report. A file git tracks must be committed first, so git also keeps it. A file git
   ignores, such as Hybrid's `session_context.md`, has only the backup, and the plan says so. No originals stay in
   the project: the goal is a clean 3.0 install.

The tool ships with fixtures for each path: Shared with a store, Hybrid without a store, Private, and an install with
an extra index source. Each fixture has a planted "odd" line that must come out unmapped and carried.

**The upgrade** (settled in build step 12): `memtoad upgrade [--yes] [--export FILE] [--seeds FILE] [--drop-store]`,
run by the `/upgrade` skill. It turns a 1.x or 2.0 install into a clean 3.0 one.

- **First it says what it will do, and changes nothing.** It migrates into a scratch directory, verifies the tree, runs
  the independent comparison (step 4 above), and lists what it will create, delete and edit, what it leaves for the
  owner, and what stops it. `--yes` does it.
- **What the earlier versions left** is read from this repository's history:
  - 1.x installer: its `.gitignore` block, `MEMTOAD_INIT.md`, project copies of four skills and their commands, and a
    `CLAUDE.md` section;
  - the 1.x hook: `historian_state.json` under `~/.claude/projects/`;
  - 2.0: the diary files, the store, the `.gitattributes` line, and the `CLAUDE.md` section and store paragraph.

  A skill copy is deleted only if it is byte for byte one that shipped. A `CLAUDE.md` section is replaced only if it
  is one memtoad wrote. Anything edited is left and listed for the owner.
- **It stops instead of guessing:** uncommitted changes to a file it would replace; a store without an export; store
  rows that aren't diary entries, unless the owner passes `--drop-store`; a migration error or a difference the
  comparison finds; no git; or 3.0 records next to 2.0 files, which is an interrupted upgrade.
- **The order:**
  1. In Hybrid, ignore `diary/local/` and check it with git.
  2. Copy the verified tree in, and verify it again in place.
  3. Delete the 2.0 files and the earlier versions' files.
  4. Finish `.gitignore`, `CLAUDE.md` and `.gitattributes`.
  5. Render, then run `check`, which must give the same mode.

  Any failure puts every byte back. The store and the hook's file go last, once the rest has passed.
- **Rerun** reads the project again and keeps no state: "nothing to do", with anything still left for the owner.
- Seeds, undated entries and levels are as for `migrate`. Setting dates, and the level sitting, are the owner's, after.

**How the 2.0 files are read** (settled in build step 2):

- **The command:** `memtoad migrate --diary DIR --out DIR --date YYYY-MM-DD [--export FILE] [--seeds FILE]`. `--out` is
  empty or new, and outside the diary. There is no `--apply`: writing into place is the cut-over.
- **Tracking comes from git,** which migration requires. Only 2.0's three modes are accepted: all tracked, only
  `session_context.md` ignored, or all ignored. Verification reads git again.
- **Entries are split exactly as 2.0 split them.** The parser is a port of memstore's, and a parity test holds it to
  the original. An entry runs to the next heading, so a line after an entry's closing `---` belongs to that entry.
- **A compacted entry's full text comes from the export,** matched by its pointer. The pointer must be exactly
  `mem:diary/<file>#<id>`, so the digest can be stored without it and the line rebuilt. Each export row that is a
  diary entry must be claimed by exactly one record: a row nothing points to stops the migration. Other rows, such as
  search chunks and project-specific sources, are counted in the report and not migrated.
- **Index lines map to digests by position,** as 2.0 wrote them, and each must start with its digest's lead. On any
  mismatch the Index lines are carried over unsorted, with a warning.
- **Only 2.0's own region header lines are structure.** A customised header is carried.
- **2.0 labels** are read with 2.0's own rule: a digest's lead, or a full entry's heading. A malformed label, or one that
  names no entry, stops the migration. The body keeps its heading.
- **Seeds:** a JSON list of `{file, quote, found_by, subject, by}` that the owner verified. The quote must occur
  exactly once in that 2.0 file, so one that no longer fits is refused; it becomes the row's evidence, in the queue of the file's scope. Finding them is
  the reading work of the migration session: the tool has no phrase search.
- **An entry with no slug stops the migration,** naming the line, and so does a slug used in both files.
- **An undated entry keeps `date: null`** and is listed as a warning. Dates are never invented. 2.0 allowed undated
  entries and sorted them last; the pilot install has 68 undated lessons.
- **The session context:** the sections Arc, Current State and Most Recent Sessions become the state record.
  Everything else is carried, including Open Items. The `Last updated` line gives the state's date, and `--date` is
  the fallback.
- **The report** (`migration-report.md` and `.json`, at the top of `--out`) gives line numbers, categories and targets,
  never text.
- **Verification is independent of the line ledger.** It re-reads the 2.0 files, the export and the written tree,
  checks each line at its exact place in its record or field, checks each record's scope against its file's, and runs
  `memtoad check` on the result.

### 4.9 Inspection of real use
What 3.0b builds is decided by a **read-only inspection** of projects that use memtoad. It replaced the miss log in
revision 7. The miss log (`misses.md`, one tagged line per incident, written when a session noticed one and the owner
agreed) depended on both, and in the first inspection it held three of about sixteen qualifying events in two
projects; the pilot install's nine had none. An inspection reads what happened instead of what a session thought to report.

- **When:** on the owner's request, and always before a 3.0b feature is built or exit criteria 4 to 6 are judged.
  Never on a schedule.
- **What it reads,** per project, since a stated date: the git history of the records and queues, the queue files,
  Claude Code's session transcripts for the project (parsed, never read whole), and the project's auto-memory.
- **What it counts:**
  - for each queue row, when it was opened and settled, how many sessions saw it open, how it was settled, and whether
    at a session start or mid-session;
  - overrides settled on the spot in the records, given a row, or written only in prose with no `supersedes`, `retired`
    or row;
  - for each session, whether startup, session-historian and committer ran, and commits that bypassed committer;
  - stale or conflicting memory that surfaced, each event classified by one source tag below;
  - auto-memory files that hold project rules or contradict a record.
- **Privacy:** it writes nothing in the inspected project. Its scripts and output stay in a scratch directory, the report
  gives counts and one-line paraphrases rather than transcript text, and what reaches this repository names no project
  or application (installs are named as in §1).

| Source | What it means |
|---|---|
| `unnoticed-override` | A record overridden, with no queue row |
| `queue-ignored` | The override was known, as an open row or settled in the records, but was acted against |
| `historian-not-run` | State was stale because no capture happened |
| `view-edit` | An edit to a generated view was lost or caused confusion |
| `auto-memory` | Claude acted on auto-memory against the diary |
| `claude-md` | Claude acted on hand-written `CLAUDE.md` text against the diary |
| `needed-local` | A fact that should have been private had no home |
| `detail-missed` | Needed detail wasn't loaded |

The tags are what §5.2's triggers count, across inspections. A `misses.md` written by an earlier version stays where it
is: `check` still knows the file, in the scope it had, and nothing writes it.

### 4.10 The code
3.0a needs deterministic code: the renderer, the manifest, the lossless and coverage checks, the queue invariants
and the pack. A prompt can't do that deterministically.

- **A new `memtoad` Python package,** standard library only, Python 3.9 or later. macOS's `/usr/bin/python3` is 3.9,
  so a Mac needs nothing extra. Tests run on the floor version.
- **The code reads, validates and renders; it does not author.** Skills and the owner write records and decide about
  rows. **The tool carries a decision out,** because settling a row changes a record and a queue file that must agree.
  It never writes a rule's text, and every reason comes from the caller. The commands:
  - `memtoad check`: the schema, ids, `supersedes` targets, reasons, the evidence rule, and the scope rules (§4.11). It
    writes nothing.
  - `memtoad render` (§4.4), `memtoad pack` (§4.6), `memtoad migrate` and `memtoad upgrade` (§4.8).
  - `memtoad queue add`: one open row. In Hybrid the queue follows the evidence: tracked when a tracked record holds it,
    else local, so spoken words don't land in a tracked file.
  - `memtoad queue list` (read-only), and `queue supersede`, `restate`, `retire`, `name` and `dismiss`, each for one open
    row. Each, and `add`, needs a diary that passes `check`, writes the record before the queue, runs `check` again, and puts every
    byte back on an error. After a crash in between the row is still open, and rerunning finishes it.
- **One format: strict JSON** for front matter and `queue.json`. It is parsed with the standard `json`
  module, duplicate keys are rejected, and it is written with sorted keys and fixed indentation. Tests cover round
  trips and malformed input.
- **Nothing is installed.** The plugin ships the source, and a skill runs it as `python3 -I <plugin>/memtoad/run.py`.
  `-I` keeps a project's own `json.py` or `memtoad/` from taking its place.
- **memstore is unchanged** (2.0.1). It is needed one last time, to produce the migration export for a store-backed
  install, and stays available for the owner's own search.

### 4.11 Tracking modes and local scope
**Frozen as built in step 4:** no mode-specific feature is added. Private is proven by fixtures only.

Existing installs use one of bootstrap's three tracking modes: Shared, Hybrid (`session_context.md` gitignored) or
Private (`diary/` and `CLAUDE.md` gitignored). They must migrate without losing information, so 3.0a carries those
modes over with **the smallest local scope that does it**. This is the owner's explicit need under §5.2, and it is
built to the requirements §5.2 records for local scope.

- **Two roots with the same schema:** `diary/records/` (tracked) and `diary/local/` (gitignored by bootstrap and
  migration).
- **The mode is derived from git's ignore rules, not stored.** The directories alone can't give it: a fresh clone of a
  Hybrid project has no `local/`, because `local/` is never committed. It would look Shared, and the next `state.md`
  would go into tracked `records/`. The rules answer even when neither directory exists:

  | `records/` ignored | `local/` ignored | Mode |
  |---|---|---|
  | no | no | Shared; a `local/` directory is then an error |
  | no | yes | Hybrid |
  | yes | yes | Private |
  | yes | no | an error |

  Outside a git repository the directories decide, and `check` says scope wasn't verified. A Hybrid or Private rule
  that a clone won't have (in `.git/info/exclude`, a global file, or a `.gitignore` that isn't staged) is a warning. That is the
  only guard: if the rule is never committed, a clone reads as Shared, with nothing to show it.
  **One exception, the hidden project:** a Private project whose diary is ignored through `.git/info/exclude` keeps
  memtoad out of git on purpose, since even a `.gitignore` line would say it is there. That is the owner's choice, so
  it isn't a warning; `check`'s note says memtoad is hidden and that a clone doesn't have the rules. In a hidden
  project a rule in `.git/info/exclude` answers an assistant-file question, and upgrade and the committer write the
  assistant rules and answers there, never in `.gitignore`.
- **The leak invariant is that git tracks nothing local.** The local set is `diary/local/` in Hybrid and the whole
  diary directory in Private, where the views are local too. An ignore rule alone doesn't ensure
  it: one `git add -f` defeats the rule for that file. `check` therefore requires:
  - no file of the local set in the index. One that is only in the last commit is a warning, so the commit that
    removes it isn't blocked;
  - every file of the local set ignored;
  - no untracked file under `records/` ignored, because it would never be committed.
- **What a commit could pick up beside the diary** (added after the freeze, at the owner's request: notes left in
  `diary/` and assistant conversations had to be kept out by hand). Only the `check` command looks, so render, the
  queue and upgrade aren't held up:
  - in Shared and Hybrid, a file in `diary/` outside `records/`, `local/` and the mode's views is an error while git
    would track it, and a warning once git does. `check` prints the `git add -A` line naming `records/` and the views,
    and the committer stages that, never all of `diary/`; the hook looks at the same paths;
  - every assistant file the project holds needs an answer in the repository's `.gitignore`, given once: the entry,
    or `!entry` to keep it in git. A rule in `.git/info/exclude` or a global file protects one machine and doesn't
    count. Until a rule answers it, `check` prints an `ask:` line, and the committer, bootstrap and upgrade ask the
    owner, so the answer is durable and travels with clones; nothing is asked again. The files that may hold a
    conversation, this machine's settings or what a browser tool saw (`ASSISTANT_LOCAL` in `scope.py`) are asked about
    in every mode, as possible privacy leaks. In Hybrid and Private bootstrap ignores them, upgrade adds the rules a
    project lacks (from the file's text, leaving out an entry git tracks or one kept with `!entry`, which the question
    covers), and one git tracks without a `!` rule is an error (only in the last commit: a warning). Assistant
    directories a team may share (`ASSISTANT_CHOICE`) are asked about in Hybrid and Private only: a Shared project may
    track them on purpose. Root instruction files aren't asked about: they carry direction, and in Hybrid `CLAUDE.md`
    holds the Project Memory section.
- **A question git can't answer is an error,** never "tracked". This holds for `check` and `migrate`.
- **A scratch tree is checked without git** (`check --no-git`), because the surrounding repository's rules say nothing
  about it. The output always says whether scope was verified.
- **Scope comes from the mode and the record's kind.** No record has its own scope flag, so no record's scope can be
  uncertain or silently local.

| | `records/` (tracked) | `local/` (gitignored) |
|---|---|---|
| **Shared** | everything | nothing |
| **Hybrid** | decisions, lessons, goals, tracked `carried/`, `queue.json`, the tracked manifest | `state.md`, `session_context.md`, an earlier version's `misses.md`, `queue.json` for rows from ignored sources, the local manifest, local `carried/` |
| **Private** | nothing | everything; `CLAUDE.md` stays ignored, as in 2.0 |

- **Which queues each mode has:** Shared has `records/queue.json` only, Hybrid has both, and Private has
  `local/queue.json` only. No empty second queue is created.
- **Tracked outputs read only tracked records.** That covers the tracked views, the tracked manifest and
  `pack --at`.
- **No relation from a tracked record or row to a local record.** In Hybrid this holds by construction: no local kind
  (state, misses, carried) can be a `subject`, `by`, `suspect` or `supersedes` target. `memtoad check` enforces it in
  every mode, by the root a record is in as well as by its kind. Relations from local to tracked are allowed.
- **A file in the wrong root is an error,** by the table above. Carried text keeps the scope of its 2.0 file.
- **A tracked row that quotes text found only in local records is an error even when settled.** So is a tracked
  migration row whose `source` is Hybrid's ignored `session_context.md`.
- **The evidence rule** (§4.2) means a tracked row never quotes local text.
- **Tracked record text is shared knowledge, as in 2.0 Hybrid.** Decisions and lessons were already tracked there.
  Goals are new and tracked; they are owner-written, so the same rule covers them, and they widen the tracked surface
  slightly. session-historian's writing rule is that in Hybrid a tracked record states the rule and its reason, not
  session work state. **This is a writing rule, not a guarantee.** A fact that needed to stay private but had no home
  is logged as `needed-local`, the trigger for per-record scope in 3.0b.
- **A test proves the separation:** with sentinel strings planted in every local file, nothing git would commit contains
  any of them. Git is the oracle for commands that write into a live diary: the test
  searches every file git holds or would add, wherever it is. Every command must be listed as writing tracked output
  or as read-only, or the test fails.
- **Real use:** the pilot (Install B) is Shared, so the exit-criteria reviews use complete pinned packs. Local scope is
  proven by the migration checks and this repo's shadow comparison (§5.1), not by weeks of use.

### 4.12 Skills and the hooks
- **The skills read 3.0 records only** (the owner's decision in build step 12). In a 1.x or 2.0 diary each says that
  `/upgrade` moves it to 3.0, and stops; with no diary, it points to `/bootstrap`. The 2.0 and enhanced-memory paths
  are gone, so the plugin carries one way of working.
- **startup:** `memtoad check`, then `memtoad queue list`: open rows first, with their actions; then proposals, and what
  is due for another look; then the views, and whether any isn't what the records say. A diary with errors still shows
  every row it can read. A rule with an open row is in doubt until it is settled. The owner decides every row, and
  leaving it open is always offered.
- **The session-start hook** (revision 7). Sessions run for days across compactions and rarely start with `/startup`,
  so rows went unseen: the first inspection found the 3.x startup had run once in two projects in two weeks. A
  `SessionStart` hook runs `memtoad queue list --brief` on every start, resume, clear, compaction and fork. It puts one
  line per open row in Claude's context (the rule that may no longer hold and what may override it), says not to treat
  those rules as in force, and asks Claude to offer to settle them before other work. After a compaction it names them
  again but doesn't ask Claude to interrupt the task in hand: the offer waits for the next natural break, and a row the
  owner chose to leave open isn't raised again that session. Sessions compact several times a day, and asking each time
  invites tuning the list out. It prints nothing without a 3.x
  diary, without Python 3.9 or with no open row, and never blocks a session. A broken diary still shows its rows, and a
  tool that fails outright is reported as a queue that couldn't be read, never as an empty one.
- **session-historian:** capture (§4.3), the state record, and `memtoad render`.
- **committer:** `memtoad check` and `memtoad render`, then stages `diary/`. It never runs capture. If session-historian
  hasn't run this session, it says so and asks.
- **bootstrap:** the `.gitignore` rule for the chosen mode, before anything else; a first `state.md`; `memtoad check`, to
  confirm the mode with git; goals, decisions and lessons the owner approves; the pointers and the precedence statement with
  its single consented auto-memory entry (§4.7). It sets up 3.0 records only, and changes nothing in a 2.0 diary: that is
  `/upgrade` (§4.8).
- **`/tidy` is retired.** Its job is now capture plus the startup queue. The command is removed, and `list` drops it.
- **context-capture** updates `state.md` and renders; it writes nothing else. **grill-me** reads the views and the open rows,
  and treats a rule in doubt as a question. **skill-inventory** is unchanged.
- **The commit hook.** For 2.0 diaries it keeps 2.0's rule: deny `git commit` unless something under `diary/` is staged, or every staged path
  is documentation, or the project has no `diary/`. **It also passes when git ignores the whole diary directory,** which
  fixes 2.0's Private-mode bug, where it blocked every code commit. **With 3.0 records** a commit may need no diary change,
  so there it denies only when a diary change git tracks is left unstaged (the owner's decision). In a 2.0 diary its
  denial points to `/upgrade`, since the skills no longer write one; staging `diary/` by hand still passes. An answer git
  can't give is not permission.

## 5. How you know 3.0a is done, and what stage 2 builds

### 5.1 Exit criteria for 3.0a (all must hold)
1. **Migration verified.** On the pilot install, the lossless check passes with zero pointer errors, and the most
   divergent install's shadow comparison has been reviewed by the owner.
2. **No loss on every path.** The coverage check and the shadow comparison (§4.8) pass on Install A,
   Install B, this repo (Hybrid, no store), and a Private fixture.
3. **The seeded queue is cleared.** Every override the owner listed for the install was an open row before the first 3.0
   startup, and is now `applied` or `dismissed` with a reason. An empty list is the owner's explicit statement.
4. **Real use.** At least **4 weeks and 20 working sessions** on the pilot install with 3.0a, followed by an inspection
   (§4.9). The inspection also measures how many sessions open rows last, how each was settled, and whether one was
   corrected later.
5. **No override found and then lost.** At the end, a spot check finds no override that is visible in record prose
   but has neither a `supersedes` relation nor a queue row. The check is the owner plus one cross-model review of a
   pack, asked specifically to look for one.
6. **The pack is complete enough for review.** That same review reports no finding that the pack hid a known override
   or the queue.

**Released before these held.** On 2026-12-02 the owner released 3.0.0, counting the cut-over on Install B as the pilot.
Criteria 1 and 2 hold: the migration and the comparison passed on both installs, this repo and the fixtures. Criterion 3
holds: the owner settled Install B's four seeded rows on 2026-12-03 (three superseded, one retired). Criteria 4 to 6
(four weeks of use with the miss log, the spot check, and a cross-model review of a pack) were not run before the
release. They stay the check on 3.0 in real use, and their findings are what 3.0b's triggers (§5.2) count. This repo's own diary was upgraded to 3.0 records the same day, as the
first real run of `/upgrade`.

**The first inspection,** on 2026-12-18, covered the pilot install and a third project (Hybrid) from their cut-overs, about
two weeks and 130 commits. It was not yet the criterion-4 review: the period was short, and the miss log had hardly been kept.
- **Rows were settled when someone raised them, and nothing raised them.** The 3.x `/startup` ran once in the two
  projects, with no row open; sessions ran for days across compactions. Rows the agent raised mid-session with evidence
  and a recommendation were settled within the hour; rows left "for the next startup" waited six days. Hence the
  session-start hook (§4.12).
- **Detection was not the gap.** Capture noticed the overrides when they happened, and settled most on the spot: 45 of
  51 in the third project needed no row. The one costly miss was a premise about an outside library, never re-tested,
  which no search of the diary would have found.
- **Six overrides in the pilot install were written only in prose** ("narrows", "supersedes the earlier wording") with
  no `supersedes` and no row, and four left two rules in force for 5 to 12 days. That is evidence for the override
  linter's trigger (§5.2).
- **The miss log held three of about sixteen qualifying events,** none of the pilot install's nine. Hence the inspection (§4.9).
- **Project rules leak into auto-memory,** and settling a row doesn't reach it: evidence for the auto-memory audit's
  trigger (§5.2).

### 5.2 Stage 2 (3.0b): each feature has its own trigger
A feature is built only when its **trigger** is met, usually **2 or more findings of its source in an inspection**, or an explicit
need from the owner. Each feature gets a written **acceptance test** first. The reviewers' requirements for each,
recorded during the design reviews, come with it:

| Feature | Trigger | Requirements already known |
|---|---|---|
| Freshness watermark | `historian-not-run` | Advance the watermark in the same commit as the reconciled work; define the change hash exactly (index, worktree, untracked, renames, modes, submodules); refuse to advance automatically on unsupported states (non-ancestor history); a commit-time check tied to the diff, with a recorded bypass |
| Three-way view protection | `view-edit` | Keep last-render bytes; a "file equals fresh render" fast path; always offer the three choices (§4.4) |
| Override linter | `unnoticed-override` | A candidate generator only, feeding queue rows with quoted evidence; an exact grammar, tuned and measured on real override phrasing ("partly lifted", "half superseded", "superseded", "code is gone"), including overrides without links |
| Auto-memory and `CLAUDE.md` audit | `auto-memory`, `claude-md` | Enumerate entries, match them against records with evidence, require an owner disposition (delete, edit, accept, exception), and put the unresolved ones in the queue and pack; never rewrite vendor files |
| Local scope | **By mode: built in 3.0a (§4.11), on the owner's explicit need.** Per-record scope (a private fact in a Shared install) still waits for `needed-local` | Tracked views and packs never read local records; no tracked-to-local relations; uncertain scope is never silently local. For per-record scope, also: field-level handling of private queue evidence and miss lines |
| Usage log, then area hook | `detail-missed` | The hook only if it beats a no-hook baseline on task scenarios, counting token cost |
| Search suggestions | `unnoticed-override` persists after the linter | Suggestions only, never rendered; they reach the queue only when the owner accepts one |
| Code check | Forks recur (`unnoticed-override` on code) | A verification link on decisions that replace a live path; any checker gives warnings only, measured on a labelled set |

A source with **no findings in the inspections** means that feature isn't built. That is the point of measuring first.

## 6. Open
- **Fold common local workarounds into memtoad.** Install A built:
  - an Index-only startup, which the views replace;
  - extra store steps in session-historian, which become record writing;
  - name-only skill wrappers, a naming problem in the plugin's skills;
  - a project-specific store source, which stays a project-registered index source.
- **Upgrade path for 1.x and 2.0 installs:** `/upgrade` (§4.8). It has run on the fixtures, on copies of both installs,
  on this repo, and on the pilot install. The README's upgrade section covers `/tidy`'s retirement and the hook's rule.
