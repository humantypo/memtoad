# Memtoad 3.0 — design

Status: **design, revision 5, agreed for building stage 3.0a.**

This design came out of real use of memtoad 2.0.1 in two long-running projects, written about here only as installs.
**Install A** is the first and largest. **Install B** was forked from it, with enhanced memory turned on. It was
reviewed in three rounds of cross-model review by reviewers from two other labs (xAI's Grok and OpenAI's GPT). The
author is Claude, and each round changed the design.

Revision 5 adds what building it needed and the design didn't say: the code, local scope by tracking mode, and a
migration that provably loses nothing. Those changes were worked out as six implementation leanings in
[memtoad-3.0-leanings.md](memtoad-3.0-leanings.md) and reviewed in two more cross-model runs. The runs are kept in
`docs/mom/`.

**How the design got here, what was rejected and why, and the lessons from the reviews are in
[memtoad-3.0-design-history.md](memtoad-3.0-design-history.md). Read it before changing this design.** It explains
several choices that would otherwise look arbitrary, and it records alternatives that were tried on paper and
dropped.

3.0 is built in **two stages**.

**3.0a** is the smallest thing that attacks the failure:

- Markdown records as the source of truth, with strict JSON front matter;
- a small standard-library tool that checks, renders, packs and migrates (§4.10);
- the capture question;
- a **tracked override queue**, shown first at startup and in the review pack;
- the review pack;
- a "diary wins" instruction;
- a miss log;
- local scope by tracking mode, so existing Shared, Hybrid and Private installs migrate unchanged (§4.11);
- a migration with a line-by-line coverage check (§4.8).

**3.0b** features are built one at a time, each only when the pilot's miss log shows the failure it addresses, and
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

- **No known override can disappear.** Every known override is represented by **exactly one open row** in a queue,
  whether it came from:
  - migration: 2.0 labels, prose partial overrides, and compaction flags;
  - capture, settled or not;
  - a conflict found in review;
  - the owner.

  The row lives in the queue of the scope where the override was first found. Which queues exist depends on the
  tracking mode (§4.11). Later evidence with the same key doesn't create a separate override. An open row is shown
  first at every startup, and in every review pack that includes its queue (§4.6), until it is applied or dismissed.
  No row is ever deleted.
- **Nothing is lost in migration.** Every non-blank line of every 2.0 diary file is accounted for: carried into a
  record, converted with its mapping listed, or kept verbatim as unmapped text (§4.8).
- **One portable source.** The records are plain Markdown in the repo. Every view, the `CLAUDE.md` and `AGENTS.md`
  status blocks and the review pack are rendered from them, so Claude and a reviewer from another lab read the same
  shared memory. That holds fully in Shared mode. In Hybrid it covers the tracked records only. In Private everything
  is local, and there is no pinned pack.

**Not promised:**

- An override that nobody has noticed is still missed. Capture and the owner find overrides; 3.0a makes sure a found
  one is never lost.
- Auto-memory and hand-written `CLAUDE.md` text still load by themselves and can contradict the records within a
  session. 3.0a states precedence ("the diary wins", §4.7) and **tests it in the pilot**: every time Claude acts on
  them against the diary, it goes in the miss log. If that happens, the auto-memory audit in 3.0b is triggered.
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
- Files are written with sorted keys, two-space indentation and non-ASCII kept as is. **Canonical form is a
  formatting rule only:** the fields as written, so a field left at its default may be omitted. `check` warns on a
  file that isn't canonical.
- Files are written atomically (a temporary file, then a rename), so a crash can never truncate a queue.

**A record's text hash** is `sha256:` plus the hex SHA-256 of its body's UTF-8 bytes. Front matter isn't part of it, so
a change of level, a new `supersedes` or a retirement doesn't count as a change of text (§4.2).

`misses.md` is a plain log, not a record (§4.9).

**Nothing under a root is skipped silently.** A root holds `state.md`, the four record directories with `<id>.md`
files directly inside them, and the known files `queue.json`, `reviews.json`, `.render-manifest.json`, `misses.md`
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
Each scope has its own `queue.json`, present only in the modes that need one (§4.11). The file holds one row per
possible override:

```
{
  "id": "q-0007",
  "subject": "cache-ttl-is-five-minutes",
  "by": "cache-ttl-per-endpoint",
  "suspects": [],
  "found_by": "compaction",
  "evidence": "quoted text that shows the override",
  "source": {"file": "diary/session_context.md", "line": 41},
  "opened_at": "<commit sha>",
  "state": "open",
  "outcome": null,
  "reason": null,
  "hashes": {}
}
```

| Field | Meaning |
|---|---|
| `id` | Stable row id, assigned in order, never reused. |
| `subject` | The record that may no longer hold as written. `null` only for an unresolved capture. |
| `by` | The record that overrides it; `null` when there is none yet. |
| `suspects` | Only when `subject` is `null`: candidate ids for the subject. |
| `found_by` | `compaction`, `capture`, `migration`, `conflict`, `review` or `owner`. |
| `evidence` | Quoted text that shows the override (see the evidence rule below). |
| `source` | Migration rows only: the 2.0 file and line the evidence was quoted from. |
| `opened_at` | HEAD when the row was written: "known since after this commit". |
| `state` | `open`, `applied` or `dismissed`. |
| `outcome` | When applied: `superseded`, `retired` or `restated`. |
| `reason` | Required to dismiss. |
| `hashes` | The named records' text hashes, set when applied or dismissed. |

- **The subject is the record that may no longer hold; the successor may not exist yet.** That covers:
  - a retirement with no newer record (`by: null`);
  - a migration row whose restating record hasn't been written yet (`by: null`).
- **An unresolved capture is the one case with no subject.** When a new record seems to override something but
  capture can't say what, the row has `subject: null`, `by: <the new record>`, and `suspects` listing candidate ids.
  It is resolved in one of two ways:
  - the owner names the subject, after which it is an ordinary row;
  - the owner dismisses it.
- **One open row per override, across every queue the mode has.** The key is (subject, by), or `by` alone for a
  `subject: null` row, so the two never collide with a retirement row. The key is unique across every queue the mode
  has, and every producer checks all of them before adding a row, whatever found it. So a dismissed override can't
  come back as a different kind of item, and in Hybrid an override is never shown twice. A row stays in the queue
  where it was first written: moving it could carry local evidence into a tracked file.
- **The evidence rule.** Evidence quotes text from the row's own scope, never session or conversation text.
  `memtoad check` verifies that each `evidence` string occurs verbatim in a record of the same scope as the queue
  holding the row. **The one exception is migration rows** (`found_by: migration` or `compaction`):
  - they quote the 2.0 text that produced them and record its `source`, which must be a file of the same scope;
  - `migrate` verifies the quote against the original;
  - `check` then accepts it on its provenance, because the originals may later be retired.

  So a tracked row never quotes local text.
- **`opened_at`** is HEAD at the moment the row was written, before the commit that will contain it. It records
  "known since after this commit", including for work not yet committed.
- **Rows are never deleted.** Applied and dismissed rows stay as history.
- **A dismissed row reopens** when any named record's text hash changes, because the dismissal was a judgement about
  those texts.
  - The named records are `subject` and `by`, or `by` and `suspects` for an unresolved capture.
  - `memtoad check` compares the hashes recorded at dismissal with the current ones, and sets a changed row back to
    `open`.
  - It keeps `reason` and `hashes` as history, so an open row with a `reason` is a reopened one.
  - `check` rewrites a queue file only when it reopens a row. It writes the rows sorted by number.
  - Rows that should reopen are always reported. They are written only when the diary has no errors, so `check`
    never rewrites a queue in a diary it can't fully read.
- **Row ids are unique across every queue the mode has.** The next id is the highest number in any queue plus one.
- **The evidence rule is checked strictly on open rows.** On an applied or dismissed row, evidence the records no
  longer contain is a warning, because a later edit to a record can't be allowed to break settled history.
- **Applying a row has three outcomes:**
  - **retire** the subject (one step);
  - **supersede** it with an existing record (one step);
  - **restate** it: Claude drafts a new record with the complete current rule, the owner approves it, and it
    supersedes the subject.

  Restating is two steps by nature: it is writing. Startup offers "draft the restatement now" so it isn't left for
  later. A successor must be in force. When it isn't the record the row was found with, the row's `reason` keeps that
  one. Every action works on open rows only, and refuses a key that another row has, in any state.
- **A reason that would go into a tracked record or row is refused when it, or any five words of it in a row, is found
  only in local records** (§4.11). That is a backstop: a paraphrase passes, as with any tracked text in Hybrid, so the
  writing rule still applies.
- **An unresolved capture row (`subject: null`) offers its own actions:**
  - **name the subject**: pick one of `suspects` or give an id. The row becomes ordinary and offers the three
    outcomes above;
  - **dismiss**, with a reason.

  Naming comes first, so dismissal isn't the only easy path.
- **Where it is shown:** open rows from every queue the mode has are listed first at startup, before the views, each
  with its available actions. **Startup is the one place rows are worked.** They also appear in review packs (§4.6).
- **Compaction flags and prose overrides the owner verifies become rows in the queue of their source file's scope**
  (§4.8, the seeds file), Hybrid included. A seed whose key already has a row, in any state and in any queue, gets no
  row; the migration report maps it to the existing one.

### 4.3 Capture
For every new entry, session-historian asks: "does this replace, retire or narrow an existing entry?"

Each answer has its own procedure, and each also writes an `applied` queue row (`found_by: capture`) as history:

- **replace:** the new record supersedes the old one (`supersedes: [<old id>]`). It already states the current rule.
- **narrow:** the new record restates the **complete** current rule, including what still holds, and supersedes the
  old one.
- **retire:** the old record gets `retired: {date, reason}`. No new record is needed; the new entry, if any, is
  unrelated.

If capture is unsure, it opens an `open` row at once instead of deferring in prose. If it can't tell which entry is
affected, that row has `subject: null` and `suspects` listing the candidates. So every known override is a row,
whether it was settled at once or not.

An override the owner points out during a session is recorded the same way, as a row with `found_by: owner`.

It also asks: "did this session change any objective's status?" A yes is written as `proposed_status`.

**There is no level question per record.** A new record is written as `detail` unless the owner, writing or approving
it, says it is a principle. The owner can change any level at any time.

**In Hybrid there is a writing rule:** a tracked record states the rule and its reason, not session work state
(§4.11).

session-historian **renders the views at the end of its run** (§4.4), so the session that recorded a change also sees
it.

### 4.4 Renderer
These are rendered from the records, deterministically (sorted, no clocks):

- `diary/session_context.md` (`diary/local/session_context.md` in Hybrid and Private): the state record, plus a
  generated **objectives block** with confirmed status and any proposals.
- `diary/architectural_decisions.md` and `diary/lessons_learned.md`:
  - in-force principles with their text;
  - a one-line Index, with record links, for every other in-force entry;
  - "No longer in force": superseded and retired entries, as title plus successor or reason only;
  - "Carried over from 2.0, not yet sorted": the `carried` records of the same scope, if any.
- A status block in `CLAUDE.md`, and in `AGENTS.md` if the project has one, between
  `<!-- memtoad:status:start/end -->` sentinels. It holds purpose, objectives and a one-paragraph current state. **In
  Hybrid it holds purpose and objectives only,** because current state is local.

**Tracked outputs read only tracked records** (§4.11). In Private the status block would hold local text, so the
renderer refuses to write it into a `CLAUDE.md` or `AGENTS.md` that git doesn't ignore.

Each view starts with "Generated from `diary/records/`; edit the records.", naming the root it reads.

**What a view shows** (settled in build step 5):

- **Titles** come from `index`, else the body's first heading, without 2.0's date or label parenthetical; else the id. An
  Index line shows `index` as it is, or the title and date. A principle is shown verbatim, with a heading added only
  when its body has none.
- **Order:** newest first, undated last (as in 2.0), then by id.
- **Carried text** appears once, in the view of the 2.0 file it came from, until its record is retired.
- **The session view** holds the purpose, objectives, non-goals, goals no longer in force, and the state record. A fresh
  Hybrid clone has no `local/` yet, so no session view is written there.
- **The status block's current state** is the first paragraph under `## Current State`.

**The manifest.** Every render writes a manifest, `.render-manifest.json`, **one per root**: a tracked one that lists
only tracked outputs, and a local one. For each output it holds the hash of the whole text, of each entry's block, and
of the text outside the blocks. Each entry sits between `<!-- rec:<id> -->` and `<!-- /rec:<id> -->`, or on one line
that ends with `<!-- rec:<id> -->`.

**When a file may be written:**

- A file that already equals the fresh render is accepted, and the manifest records it.
- **A file the renderer didn't produce, with no manifest entry, is never overwritten,** not even with `--take`. The
  renderer stops and reports it instead, which is how the kept 2.0 originals stay safe until the cut-over decides where
  they live (§4.8). A symbolic link at a view's path is refused too.
- A file whose hash is in the manifest, **or in the last commit's manifest,** is overwritten. Comparing with the last
  committed *file* would silently discard a hand edit that someone committed. Line endings don't count as an edit.
- Anything else is an edit. The renderer writes **nothing at all**, shows the difference, and gives the owner **three
  choices**:
  - **take the fresh render** with `memtoad render --take <path>` (the edit is lost);
  - **keep the edit:** offered only when the edit traces to one record. That means exactly one block's hash differs and
    the text outside the blocks is unchanged, so a record that changed meanwhile doesn't blur the trace. Claude drafts
    the record change, and the owner approves it. The next render then finds every block either as last rendered or as
    freshly rendered, so overwriting loses nothing. Text that holds markers of its own can't be traced;
  - **abort**, which is not rerunning.

**The status block** is written only between sentinels that are whole lines outside a fenced block. Everything outside
them stays byte for byte, and a file without sentinels is left alone: bootstrap adds them. A symlinked `AGENTS.md` or
`CLAUDE.md` is written through, once, and never out of the project. A record whose text holds a sentinel stops the
render. In Private, git must ignore the file the text really lands in.

**It refuses to render when `check` has errors,** and when git would commit any local file it is about to write: `check`
sees only files that exist. A scratch tree (`--no-git`) never touches a status block, because the project files beside
it aren't its own, and `--no-git` is refused in a directory git doesn't ignore, where it would guess the mode.

The renderer never waits indefinitely and never blocks a commit without offering those choices. Full three-way
protection is a 3.0b feature.

### 4.5 Current state and objectives
`state.md` holds the Arc, Current State and Most Recent Sessions; session-historian writes it each run. **In Shared,
its history is git. In Hybrid and Private, `state.md` is local and keeps no history.** **Current State contains no
objective progress claims:** progress lives only in the generated objectives block (§4.4). Current State is still free
prose, so this is a **writing rule** in session-historian's instructions, not a schema guarantee. It removes the place
where Install B's split arose (Open Items as a second, hand-kept progress list), but a breach is still possible. A
breach is logged in the miss log (§4.9).

Open status proposals are listed at startup under objectives until they are confirmed (which sets `status`) or
rejected (which clears `proposed_status`). Goals are written or approved by the owner one by one, never inferred. Only
deferrals and non-goals carry a `revisit` date, which flags the entry at startup and never retires it.

### 4.6 The review pack
`memtoad pack --at <commit> [--since <commit>]`:

- **Pinned to a commit.** It is rendered from the tracked records as of `<commit>`, which must be a clean commit.
  With `--worktree`, it is rendered from the working tree instead, local records included, and labelled with a content
  hash. A worktree pack is written outside the repo (to stdout or a named path), never into a tracked location.
- **Which queues it includes:** `--at` includes the tracked queue only. `--worktree` includes every queue the mode has.
- **By mode:**
  - **Shared:** both forms are complete.
  - **Hybrid:** `--at` says "Current State is local in this mode".
  - **Private:** only `--worktree` exists. It is always a full pack, and `--since` is rejected, because there is no
    commit baseline.
- **`--since`** defaults to the most recent review **at a commit** in `diary/records/reviews.json`. That tracked,
  append-only file is separate from `state.md`, so session-historian's rewrites can't wipe it. A cross-model review of
  a pack adds a row with the commit, or for a `--worktree` pack its content hash, plus the date and where the review's
  output was kept. A worktree review is recorded but doesn't move the commit baseline, so `--since` always resolves to
  a commit. With no review at a commit yet, as on the first pack, there is no baseline: the pack includes **every**
  in-force record and says it is a full pack.
- **Contents:**
  - purpose and objectives, with proposals;
  - Current State, with a line saying how many non-diary commits came after `state.md` was last written;
  - in-force principles with their text;
  - the records changed since `--since`;
  - **every open row in the queues it includes, and the dismissed rows that touch cited records**;
  - the full text of every record cited.
- **Exclusions are stated:** auto-memory, and `CLAUDE.md` text outside the status block.

It uses plain Markdown with repo-relative links: no pointers, hooks or database. Any cross-model review tool can
attach it as context.

### 4.7 External sources: precedence stated, then tested
- **At bootstrap,** the `CLAUDE.md` Project Memory section and one ordinary auto-memory entry, written by Claude as
  Claude Code expects, both say: "Project rules and status live in `diary/`; where other memory disagrees, the diary
  wins."
- **Memtoad never rewrites or deletes** existing auto-memory files. The one exception is that single new entry at
  bootstrap: with the owner's consent, Claude creates it through Claude Code's ordinary memory mechanism, as any
  memory is created. Memtoad itself writes no auto-memory file.
- **Detection and import** of conflicting auto-memory entries are 3.0b, triggered by the miss log (§5).

### 4.8 Migration
`memtoad migrate` **writes nothing into place.** It builds the migrated tree and a report in a scratch directory, and
checks it. Writing a verified tree into the diary is the **cut-over** (build step 12). It is one step because it must
also decide where the originals live, stop the 2.0 skills, and do the first render together: until then, the 2.0
skills would keep writing into files the records no longer read.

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
   - **2.0 heading labels become front matter.** `(…; superseded by <slug>)` becomes `supersedes: [<old id>]` on the
     successor record, and `(…; retired <Mon YYYY>: <reason>)` becomes `retired: {date, reason}`. **Each conversion
     also writes an `applied` queue row** (`found_by: migration`, with its outcome), so these known overrides are rows
     too. The check verifies that the set of entries out of force is the same before and after, so no labelled entry
     comes back into force.
   - **Compaction flags** written into session_context become `open` rows (`found_by: compaction`), once the owner
     has verified each one in the seeds file ("How the 2.0 files are read", below). Each goes in the queue of the
     source file's scope: the tracked queue in Shared, the local queue in Hybrid. The flag line is the row's evidence,
     with `source` provenance (§4.2).
     - **Collision:** a seed whose key already has a row, in any state and any queue, gets no second row. The report
       maps it to that row. Its text isn't copied anywhere, so in Hybrid no local text enters a tracked row; it stays
       in the retained 2.0 originals.
   - **Order:** `migrate` processes tracked sources before ignored ones. So when an override is found in both, its row
     is always the tracked one, and `pack --at` shows it.
   - **Status words** added to Index lines (", active") are dropped.
   - **Every prose partial override** in the diary ("partly lifted since", "half superseded") that the owner verifies
     in the seeds file becomes a **queue row** (`found_by: migration`), with the line quoted as evidence and `by` set
     or null. Together with the compaction flags, that **seeds the queue** with the overrides already known.
   - **Auto-memory is not migrated in 3.0a:** its entries aren't diary records. Its invented labels belong to the 3.0b
     audit (§5.2).
   - **Levels are assigned mechanically, as a starting default.** An entry that isn't compacted, which stock 2.0
     startup reads in full, becomes `principle`. A compacted entry, which stock startup sees as a digest, becomes
     `detail`.
3. **The coverage check.** Every non-blank line of every 2.0 diary file is accounted for in the report, in exactly one
   of three categories:
   - **(a) carried verbatim** into a named record;
   - **(b) converted,** with the mapping listed: a heading label into front matter, an Index or digest line into a
     record field, or a compaction flag into a queue row (or, on a collision, onto an existing row);
   - **(c) unmapped.**

   **Unmapped text is never dropped.** It goes verbatim into a `carried` record, one per source file, with that file's
   scope: `records/carried/<file>.md` for a tracked 2.0 file, `local/carried/<file>.md` for an ignored one. The views
   of the same scope show it until the owner sorts it into records or retires it. Two more rules:
   - **Scope matches the old tracking.** A 2.0 file that was tracked produces only tracked records and rows, and an
     ignored one only local output. The check compares the old `.gitignore` coverage with the new placement.
   - **What migration doesn't touch is reported too:** auto-memory and hand-written `CLAUDE.md` text are left
     unchanged and listed, so "not migrated" is visible rather than silent.
4. **Shadow check.** On the pilot install, the most divergent install (Install A) and this repo, and before anything
   is written:
   - **A record-by-record comparison,** independent of levels and layout. For each 2.0 entry, it compares five things
     against the entry's record: the full text (from the file or the export), the Index line, the digest, the date,
     and whether it is in or out of force. Any difference is a migration error, by construction. A 3.0 view can't
     equal 2.0 startup byte for byte, so views are not compared.
   - **The rendered views are then reviewed by the owner by eye,** for layout and altitude. This is not a correctness
     check.
   - **Local wrappers are outside both checks.** A wrapper that changes what startup loads (Install A's Index-only
     startup) is listed in the report as a deviation.
5. **The level sitting.** It comes after the shadow check passes, once per install:
   - Claude proposes promotions and demotions, and lists plausible candidates it would leave unchanged, each with a
     one-line reason. **No numeric target and no budget.**
   - The owner decides each one, can add any, and closes the sitting by confirming that every rule needed at startup
     is shown in full.
   - Level changes go in each record's front matter. In Shared and Hybrid the reasons, including deliberate
     non-promotions, go in that sitting's commit message. In Private nothing is in git, so only the current levels
     persist.
6. **Rollback.** The originals, and the old store, are kept next to the new tree until the owner retires them, which
   happens only after the report has been reviewed. Rollback is git.

The tool ships with fixtures for each path: Shared with a store, Hybrid without a store, Private, and an install with
an extra index source. Each fixture has a planted "odd" line that must come out unmapped and carried.

**How the 2.0 files are read** (settled in build step 2):

- **The command:** `memtoad migrate --diary DIR --out DIR --date YYYY-MM-DD [--export FILE] [--tracking MODE]`.
  - `--out` must be empty or new, and outside the diary.
  - `--date` is the migration date. It is used where 2.0 has no date, so output is deterministic.
  - `--seeds FILE` gives the owner-verified overrides (below).
  - There is no `--apply`. Writing into place is the cut-over.
- **Tracking comes from git** (`git check-ignore` on each 2.0 file).
  - Inside a repository git decides: a `--tracking` that disagrees stops the migration, and verification reads git
    again rather than trusting the flag.
  - Outside a repository, `--tracking` is required. Only 2.0's three modes are accepted: all tracked, only `session_context.md` ignored, or all ignored.
  Anything else stops.
- **Entries are split exactly as 2.0 split them.** The parser is a port of memstore's, and a parity test holds it to
  the original. An entry runs to the next heading, so a line after an entry's closing `---` belongs to that entry.
- **A compacted entry's full text comes from the export,** matched by its pointer. The pointer must be exactly
  `mem:diary/<file>#<id>`, so the digest can be stored without it and the line rebuilt. Each export row that is a
  diary entry must be claimed by exactly one record: a row nothing points to stops the migration. Other rows, such as
  search chunks and project-specific sources, are counted in the report and not migrated.
- **Index lines map to digests by position,** as 2.0 wrote them, and each must start with its digest's lead. On any
  mismatch the Index lines are carried over unsorted, with a warning.
- **Only 2.0's own region header lines are structure.** A customised header is carried.
- **2.0 labels become front matter,** using 2.0's own label rule:
  - the label is read from a compacted entry's digest lead and from a full entry's heading;
  - `superseded by` adds the old id to the successor's `supersedes`, and `retired` sets `retired`;
  - full month names, three-letter forms and "Sept" all become `YYYY-MM`.

  Each conversion gets an applied row: the heading or lead is quoted as evidence, with `source`, and it carries the
  hashes of both bodies. The body keeps its verbatim heading, so no text hash moves. Migration stops on a malformed
  label, because it would otherwise read as in force, and on a `superseded by` that names no entry. Verification
  re-reads the 2.0 labels and requires the same set of entries out of force before and after.
- **Prose overrides and compaction flags come from a seeds file,** because 2.0 has no grammar for them. Finding them
  is the reading work of the migration session; the tool has no phrase search, which would be the 3.0b override
  linter.
  - Each seed names `file`, `line`, `line_hash` (the hash printed for that line in `migration-report.json`),
    `found_by` (`migration` or `compaction`), `subject` and `by`.
  - The tool quotes the line itself as evidence, and refuses a seed whose hash no longer matches its line.
  - `subject` and `by` must name decisions or lessons.
  - A seeded line that would otherwise be carried becomes (b), mapped to its row. A line that is already verbatim in
    a record stays there and also gets a row.
  - Rows are placed in the queue of the file's scope, tracked files first.
  - A seed whose key already has a row in any state gets no row and is mapped to the existing one in the report.
- **Status words:** only 2.0's `, active` suffix is dropped from an Index line. The report counts each drop, and
  verification rebuilds the line from the `index` field plus the dropped suffix.
- **An entry with no slug stops the migration,** naming the line, and so does a slug used in both files.
- **An undated entry keeps `date: null`** and is listed as a warning. Dates are never invented. 2.0 allowed undated
  entries and sorted them last; the pilot install has 68 undated lessons.
- **The session context:** the sections Arc, Current State and Most Recent Sessions become the state record.
  Everything else is carried, including Open Items. The `Last updated` line gives the state's date, and `--date` is
  the fallback.
- **The report** (`migration-report.md` and `.json`, at the top of `--out`) gives line numbers, categories, targets and
  each line's hash, for writing seeds. It never quotes line text. A hash of a short line can still be confirmed by
  guessing, though, so in Hybrid and Private mode the report counts as local content and isn't committed.
- **Verification is independent of the line ledger.** It re-reads the 2.0 files, the export and the written tree,
  checks each line at its exact place in its record or field, checks each record's scope against its file's, and runs
  `memtoad check` on the result.

### 4.9 The miss log
`misses.md` is tracked in Shared (`diary/records/misses.md`) and local in Hybrid and Private (`diary/local/misses.md`),
because it is built from session events. It gets one line per incident where stale or conflicting memory surfaced,
written when the owner corrects Claude or Claude notices, with the owner's OK. Each line has the date, what surfaced,
how it was caught, and its **source**:

| Source | What it means |
|---|---|
| `unnoticed-override` | A record overridden, with no queue row |
| `queue-ignored` | The row was open but was acted against |
| `historian-not-run` | State was stale because no capture happened |
| `view-edit` | An edit to a generated view was lost or caused confusion |
| `auto-memory` | Claude acted on auto-memory against the diary |
| `claude-md` | Claude acted on hand-written `CLAUDE.md` text against the diary |
| `needed-local` | A fact that should have been private had no home |
| `detail-missed` | Needed detail wasn't loaded |

session-historian also adds a one-line self-report each session: whether stored memory was needed, and whether it was
found.

### 4.10 The code
3.0a needs deterministic code: the renderer, the hash manifest, the lossless and coverage checks, the queue invariants
and the pack. A prompt can't do that deterministically.

- **A new `memtoad` Python package,** standard library only, Python 3.9 or later. macOS's `/usr/bin/python3` is 3.9,
  so a Mac needs nothing extra. Tests run on the floor version.
- **The code reads, validates, renders and keeps the books; it does not author.** Skills and the owner write records
  and decide about rows. **The tool then carries a decision out** (`memtoad queue`, `memtoad objective`), because a
  settled row holds text hashes and its key is unique across queues, which a prompt can't get right. It never writes a
  rule's text, and every reason comes from the caller. The commands:
  - `memtoad check`: the schema and required fields, one open row per key across queues, reasons on dismissals,
    `supersedes` targets that exist, the evidence rule, and the scope rules (§4.11). It also reopens dismissed rows
    whose named records changed. That is the only write `check` makes.
  - `memtoad queue list`: read-only (§4.12). `queue supersede`, `restate`, `retire`, `name` and `dismiss` carry out one
    decision on one open row, and `memtoad objective confirm` and `reject` settle a status proposal (§4.5). Each
    requires a diary that passes `check`, writes the record before the queue, reruns `check`, and puts every byte back
    if that finds an error. So a crash in between leaves the row open, and rerunning finishes it.
  - `memtoad render`: the views and the status block, with the manifest and the three choices (§4.4).
  - `memtoad pack` (§4.6).
  - `memtoad migrate` (§4.8).
- **One format: strict JSON** for front matter, `queue.json` and `reviews.json`. It is parsed with the standard `json`
  module, duplicate keys are rejected, and it is written with sorted keys and fixed indentation. Tests cover round
  trips and malformed input.
- **Nothing is installed.** The plugin ships the source, and a skill runs it as `python3 -I <plugin>/memtoad/run.py`.
  `-I` keeps a project's own `json.py` or `memtoad/` from taking its place.
- **memstore is unchanged** (2.0.1). It is needed one last time, to produce the migration export for a store-backed
  install, and stays available for the owner's own search.

### 4.11 Tracking modes and local scope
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
  that a clone won't have (in `.git/info/exclude` or a global file) is a warning.
- **The leak invariant is that git tracks nothing local.** The local set is `diary/local/` in Hybrid and the whole
  diary directory in Private, where the views and the 2.0 originals are local too. An ignore rule alone doesn't ensure
  it: one `git add -f` defeats the rule for that file. `check` therefore requires:
  - no file of the local set in the index. One that is only in the last commit is a warning, so the commit that
    removes it isn't blocked;
  - every file of the local set ignored;
  - no untracked file under `records/` ignored, because it would never be committed.
- **A question git can't answer is an error,** never "tracked". This holds for `check` and `migrate`.
- **A scratch tree is checked without git** (`check --no-git`), because the surrounding repository's rules say nothing
  about it. The output always says whether scope was verified.
- **Scope comes from the mode and the record's kind.** No record has its own scope flag, so no record's scope can be
  uncertain or silently local.

| | `records/` (tracked) | `local/` (gitignored) |
|---|---|---|
| **Shared** | everything | nothing |
| **Hybrid** | decisions, lessons, goals, tracked `carried/`, `queue.json`, `reviews.json`, the tracked manifest | `state.md`, `session_context.md`, `misses.md`, `queue.json` for rows from ignored sources, the local manifest, local `carried/` |
| **Private** | nothing | everything; `CLAUDE.md` stays ignored, as in 2.0 |

- **Which queues each mode has:** Shared has `records/queue.json` only, Hybrid has both, and Private has
  `local/queue.json` only. No empty second queue is created.
- **Tracked outputs read only tracked records.** That covers the tracked views, the status block, the tracked
  manifest and `pack --at`.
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
- **A test proves the separation:** with sentinel strings planted in every local file, no tracked render, the manifest
  or `pack --at` contains any of them. Git is the oracle for commands that write into a live diary: the test
  searches every file git holds or would add, wherever it is. Every command must be listed as writing tracked output
  or as read-only, or the test fails.
- **Real use:** the pilot (Install B) is Shared, so the exit-criteria reviews use complete pinned packs. Local scope is
  proven by the migration checks and this repo's shadow check (§5.1), not by weeks of use.

### 4.12 Skills and the commit hook
- **startup:** runs `memtoad check`, then `memtoad queue list`: open rows from every queue the mode has come first, each
  with its actions; then objectives with any proposals, and anything whose `revisit` date is due; then the views, and
  whether any of them isn't what the records say.
  - **A diary with errors still shows every row it can read,** with the errors first, and rows `check` can't read are
    shown as they are.
  - A rule with an open row is treated as in doubt until the row is settled.
  - The owner decides every row. Leaving it open is always offered, so a session is never held up.
  - A 2.0 diary keeps the 2.0 startup; records are recognised by `diary/records/` or `diary/local/`.
- **session-historian:**
  - the capture procedures, including rows the owner points out (§4.3);
  - objective proposals;
  - the state record;
  - `memtoad render` at the end of the run;
  - the miss-log self-report.
- **committer:** runs `memtoad check` and `memtoad render`, stages `diary/`, and writes the stamp below. **It never
  runs capture.** If session-historian hasn't run this session, it says so and asks.
- **bootstrap:** the records layout, the three modes as in §4.11, and the precedence statement with its single
  consented auto-memory entry (§4.7).
- **`/tidy` is retired.** Its job is now capture plus the startup queue. The command is removed, and `list` drops it.
- **grill-me and context-capture** read the rendered views as before. **skill-inventory** is unchanged.
- **The commit hook has one rule for every mode.** A git hook can't see changes to ignored files, and the 2.0 hook
  denies every code commit in Private mode, because nothing under an ignored `diary/` can be staged.
  - **The rule:** after check, render and staging, committer writes `git write-tree` (the hash of the staged index) to
    the gitignored `diary/.committer-stamp`. The hook passes **only** when the stamp equals the current
    `git write-tree`, or when the commit is doc-only (the same skip-list as 2.0). Otherwise it denies.
  - **What it proves:** committer ran on exactly this staged tree, and nothing more. It doesn't prove that capture ran
    or that the views are fresh. Freshness stays the deferred 3.0b watermark.
  - **Tests:** each mode × {code-only commit after committer, code-only commit without it, doc-only commit, index
    changed after committer}.

## 5. How you know 3.0a is done, and what stage 2 builds

### 5.1 Exit criteria for 3.0a (all must hold)
1. **Migration verified.** On the pilot install, the lossless check passes with zero pointer errors, and the most
   divergent install's shadow check has been reviewed by the owner.
2. **No loss on every path.** The coverage check and the record-by-record shadow check (§4.8) pass on Install A,
   Install B, this repo (Hybrid, no store), and a Private fixture.
3. **The seeded queue is cleared.** Every row seeded at migration is `applied` or `dismissed` with a reason.
4. **Real use.** At least **4 weeks and 20 working sessions** on the pilot install with 3.0a, with the miss log kept
   throughout.
5. **No override found and then lost.** At the end, a spot check finds no override that is visible in record prose
   but has neither a `supersedes` relation nor a queue row. The check is the owner plus one cross-model review of a
   pack, asked specifically to look for one.
6. **The pack is complete enough for review.** That same review reports no finding that the pack hid a known override
   or the queue.

3.0a lives on `release/3.0` and is installed only on the pilot until all six hold. Nothing merges to `main` or
reaches the marketplace before then. This repo's own diary stays on 2.0.1 until 3.0 exits; a copy of it is a test
fixture.

### 5.2 Stage 2 (3.0b): each feature has its own trigger
A feature is built only when its **trigger** is met, usually **2 or more pilot misses from its source**, or an explicit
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

A source with **no misses during the pilot** means that feature isn't built. That is the point of measuring first.

## 6. Open
- **Fold common local workarounds into memtoad.** Install A built:
  - an Index-only startup, which the views replace;
  - extra store steps in session-historian, which become record writing;
  - name-only skill wrappers, a naming problem in the plugin's skills;
  - a project-specific store source, which stays a project-registered index source.
- **Upgrade path for 2.0.x installs:** `memtoad migrate` (§4.8), proven on the pilot conversions and the fixtures. The
  README's upgrade section also has to cover `/tidy`'s retirement and the new commit hook rule.
