# Memtoad 3.0 — design history and lessons

Status: **all 13 build steps are done** (§5), and 3.0.0 was released on 2026-12-02 (design §5.1).

Companion to [memtoad-3.0-design.md](memtoad-3.0-design.md). The design says **what** 3.0 is. This file says **how it
got there**, which alternatives were dropped and why, and what the process taught. Read it before reopening any
settled choice. Most of the simpler-looking alternatives were already tried on paper and rejected for a stated reason.

The design was worked out on 2026-11-27 and 28 by the owner and Claude:

- an interview about what memtoad was actually failing to do;
- a survey of two real installs (Install A, the first and largest; Install B, a fork of it with enhanced memory on);
- three rounds of cross-model review by Grok (xAI) and GPT (OpenAI);
- for revision 5, two more review runs on six implementation leanings
  ([memtoad-3.0-leanings.md](memtoad-3.0-leanings.md); runs in `docs/mom/`).

In each review, both reviewers critiqued the design independently. Claude wrote down its reading of every finding,
then both reviewers checked that reading and the revision, for up to three confirmation rounds.

---

## 1. How the design evolved

| Revision | What it was | What changed it |
|---|---|---|
| **1** | A full platform: a chroma store as the single source of truth; a generated briefing; two stores (tracked and local); principle/detail levels with a hard budget; goal entries; an area hook injecting entries when files are touched; a code check (`replaces:`/`implements:`); memtoad taking over Claude Code's auto-memory `MEMORY.md` | Review 1 (24 findings). Both reviewers recommended shipping a thin consistency slice first. The owner kept the full scope, because they are the only implementer and user, and the design was fixed inside its features |
| **2** | Same features; no positive status; the existing three diary files generated instead of a new briefing file; measurements as gates on *switching features on* | Review 2, which also answered the owner's open questions about the project as a whole. Both reviewers independently called it overbuilt, said a chroma store must not be the source of truth, said memtoad must not own vendor memory, and said memory must be readable by any model. **The owner re-scoped to a portable core** |
| **3** | Markdown records as the source; generated views; a blocking list; a deterministic linter; a freshness watermark; three-way view protection; a review pack; search and the hook deferred | Review 3. The direction was agreed. The new consistency machinery was found underspecified (the blocking list wasn't stored data; the watermark and hash were undefined), and several claims were bigger than the mechanisms. **The owner chose two stages, and "restate and supersede" for partial overrides** |
| **4** | 3.0a: records, a simple renderer, capture, a **tracked override queue**, a pack that includes it, precedence stated, a miss log. 3.0b: each other feature built only when the miss log triggers it | Review 3's confirmation rounds converged: **32 of 32 findings agreed by both reviewers**. Six small issues from the last round were fixed afterwards without review (§4). Starting to build raised five questions the design didn't answer: the code, tracking modes, levels at migration, the skills, and the release path |
| **5** | Revision 4 plus: a standard-library `memtoad` tool that checks, renders, packs and migrates, using strict JSON front matter; local scope by tracking mode (two roots, a queue per scope, one row per override across queues); a migration with a line-by-line coverage check and a record-by-record shadow check; `/tidy` retired; a commit hook that needs a committer stamp | Leanings run 1: 22 of 24 findings agreed. The reviewers first cut the leanings back to Shared-only. **The owner put local scope back, because existing Hybrid and Private installs must migrate without losing information,** and made that no-loss requirement explicit. The owner also chose JSON and retired `/tidy`. Run 2, on the fixes: 16 of 16 agreed; GPT called it converged; Grok's three last issues were fixed without review (§4) |
| **6** | A cut. Dropped: text hashes and reopening; one-row-per-override keys; applied rows as history; edit tracing in views; the status block; the committer stamp; pinned and incremental packs with a review log; the reason check; the `objective` commands; line-hash seeds; `--tracking`; canonical-form warnings; the session self-report. Migration, the record format and local scope are frozen | The owner, at the halfway point: "make sure we are not adding infrastructure for the sake of infrastructure". A complexity review (43 of 44 findings agreed; Grok converged, GPT not) answered "partly yes". **The owner chose the trimmed 3.0a** over a smaller 2.1, accepted that a dismissal stays dismissed and that a change settled on the spot gets no row, and accepted the rest |
| **7** (current) | Revision 6, with the open rows named by a `SessionStart` hook at every start, resume and compaction, and a read-only inspection of real use, run on the owner's request, in place of the miss log | The first inspection of two real projects (2026-12-18): sessions rarely began with `/startup`, so open rows went unseen until an agent raised them mid-session; the miss log held three of about sixteen qualifying events; and capture had noticed the overrides, so detection, which an outside reader had proposed vector search for, was not the gap |

## 2. Alternatives rejected, and why

Don't reintroduce these without new evidence that answers the reason given.

| Alternative | Why it was rejected |
|---|---|
| A chroma or SQLite store as the source of truth | Binary, so reviewers from other labs can't read it, git can't merge it, and nothing can inspect it without the tool. It survives only as an optional index, rebuilt from the records |
| A positive status on entries (`active`, `in force`, missing status as an error) | Positive status goes stale on its own, as 2.0 already said. Install A shows it: "active" entries whose own digest says the code is gone. This was briefly reintroduced in revision 1 and caught by both reviewers |
| A compositional `amends` relation with a scope | Nothing defines how an amendment changes the rule or how several combine, and a reader sees an old rule plus patches. Replaced by **restate and supersede**: a new record with the complete current rule |
| Memtoad owning or rewriting `MEMORY.md` | It makes memtoad and Claude Code competing writers, tied to behaviour memtoad doesn't control. Auto-memory is an untrusted per-user cache: precedence is stated, then tested in the pilot |
| A second chroma store for local entries | A large build for a handful of local facts. Local scope, if it is ever needed, is Markdown, and it's a 3.0b feature |
| An area hook injecting entries on first touch of a file | No evidence that detail is needed and missed. Its first gate ("injected digests used in some sessions") was nearly vacuous. It is built only if it beats a no-hook baseline on task scenarios, counting token cost |
| Search results rendered as conflicts in startup text | Even at 80% precision, about 1 rendered conflict in 5 would be false, in high-authority text. Search never reaches a view, only an owner-accepted queue row |
| A grep-based code check (`replaces:` required, "not carried out" reports) | Code still being present doesn't show the old path is live (adapters, dead code, tests, renames). The motivating failure was an execution failure that a grep can't see. Kept as a verification link on the decision |
| A hard briefing budget with forced demotion | A counter that hides still-true rules for space, against 2.0's "no schedules, counters or age rules". The budget is soft, and every entry keeps its Index line |
| Review dates on objectives | A ritual nobody asked for. Only deferrals and non-goals get a `revisit` date, and it flags the entry without retiring it |
| Freshness watermark, three-way view protection and linter in the first release | Each round of fixes produced new edge cases (when the watermark clears, what the hash covers, the dismissal lifecycle). Deferred to 3.0b, with the reviewers' requirements recorded in design §5.2 |
| Shared-only 3.0a, with Hybrid and Private installs staying on 2.0 | Both reviewers recommended it in leanings run 1, because unsafeguarded local scope broke "all records tracked". **The owner rejected it:** existing installs must migrate without loss. Local scope was built by mode instead, with the §5.2 safeguards |
| Per-record local scope in 3.0a | Nothing yet needs a private fact in a Shared install. Scope comes from the mode and the record's kind, so no record's scope is uncertain. Per-record scope waits for `needed-local` |
| A hand-written YAML-subset parser, or PyYAML | The parser would be a new, risky surface in the source-of-truth format, and PyYAML has implicit-typing quirks. Strict JSON uses the standard library and is unambiguous. The cost is fussier hand-editing |
| Moving chroma into the new package as an extra, with a `memstore` alias | Nothing in 3.0a needs it. `memstore` stays as it is and supplies only the migration export |
| Assigning levels before the shadow render, or a "10–20 principles" target | Setting levels first makes a shadow difference ambiguous: loss or altitude? The target had no evidence behind it and was the rejected budget in weaker form. Levels start mechanically, and altitude is decided in a later sitting |
| Comparing the shadow render view against view | A 3.0 view can't equal 2.0 startup, because Index lines replace digests. The check compares record by record instead |
| A per-record level question in session-historian | A ritual. A new record is `detail` unless the owner says it is a principle |
| Live-migrating this repo's diary as a second pilot | It adds a second format during development and wouldn't count toward exit. It is a shadow check and a test fixture instead |
| Per-queue row uniqueness in Hybrid | It shows one override twice, and closing one row leaves the other open: the follow-through failure again. The key is global across queues, and the row stays where it was first written **Reversed in revision 6** (below). |
| Copying a converted compaction flag into a `carried` record for its evidence | It double-counts the line and shows sorted text as "not yet sorted". Migration rows carry `source` provenance instead **Reversed in revision 6:** a flag line is carried like any other text and is also a row. With no line reclassified there is nothing to double-count; carried text is sorted by the owner anyway. |
| `/tidy` as a second place to work the queue | It duplicates startup. `/tidy` is retired |
| A hook that passes when any tracked diary file is staged | A git hook can't see ignored files, so in Private mode it blocks every code commit, and a stale diary change satisfies it. It is replaced by the committer stamp matched against `git write-tree` **Reversed in revision 6:** 2.0's rule is kept, and passes when git ignores the whole diary, which is the bug, and with 3.0 records when no tracked diary change is left unstaged. The stamp proved only that a command ran. |
| A much smaller "2.1": the 2.0 files, one queue, and a one-time Markdown export | Both reviewers leaned to it. The export is a second copy of text the store keeps changing, which is the consistency problem 3.0 removes. The owner chose the trimmed 3.0a |
| Text hashes on rows, and reopening a dismissed row by itself | Never needed, and a body-only hash missed the changes that matter (`supersedes`, `retired`). A dismissal is the owner's act |
| One row per override, with keys unique in any state and across queues | It silently swallowed new evidence. Every finding is a row; duplicates are grouped. This reverses "per-queue row uniqueness" above: shown twice is a nuisance, suppressed is a loss |
| One tracked queue in Hybrid, or a mode read from whether the state file is ignored | Proposed by the author as a simplification. It would leak or drop a local override, and can't tell Hybrid from Private |
| Applied rows as history, and label rows | Front matter and git hold it |
| Block markers and hashes in views, "keep the edit", the last committed manifest | No view had ever been edited. Show the difference; take or abort |
| A status block in `CLAUDE.md` and `AGENTS.md` | Never measured. They point at the views |
| A committer stamp | It proved only that a command ran. One hook rule fixes the Private bug |
| `--since`, `--worktree`, a review log and content hashes for packs | git holds the baseline |
| A free-text miss log | The tags are what §5.2 counts |
| Merging the shadow comparison into the migrator's verification | A bug in the ledger could bless itself |
| Building everything behind switches ("gates on enabling, not building") | Switches limit harm, not build and maintenance cost. "Solo does not make a larger design cheaper, it only hides the cost" (Grok). Replaced by build order: 3.0a, then evidence |

## 3. Lessons

These are general lessons for memtoad's own diary and for anyone designing with it.

1. **Diagnose from failures that actually happened.** The interview asked the owner to pick only failures they had
   really hit. The real failure was *consistency*: overridden memory resurfacing as current. It wasn't missing memory,
   repeated missteps or ignored goals, and that kept the whole design pointed at the right problem.
2. **Follow-through is the bottleneck, not detection.** The four flagged supersessions had been found. They were
   written once, as advice, and never shown again. The fix is a tracked queue that keeps showing a row until it is
   resolved, not better detection.
3. **The author's recommended options shape the design.** In the interview the owner chose the option Claude marked
   "Recommended" almost every time, and revision 1 grew into a platform. Cross-model review was the counterweight. When
   interviewing, say so, and keep the recommendations proportionate to the evidence.
4. **State the promise and the non-promise.** Every round found claims bigger than their mechanisms: "impossible to
   miss", "structurally impossible", "the same memory Claude uses". Writing down what is *not* promised made the design
   honest and testable.
5. **Fixes create their own edge cases; converge by removing.** Each round of fixes to the watermark, dismissals and
   queue keys raised new issues about the fix itself. Moving mechanisms to 3.0b converged faster than adding rules.
6. **Don't fight a vendor's memory.** Vendor tools load their own memory and instruction files. Treat them as an
   untrusted cache, state the precedence, and measure whether the model follows it.
7. **Model-neutral memory means plain files.** If a reviewer from another lab can't read the source of truth without
   your tool, the memory isn't neutral. Generate the vendor-specific views from portable files, not the other way round.
8. **Grep counts over transcripts are upper bounds.** They don't show that retrieval ran, or that it was needed. Don't
   build retrieval features on them; instrument first (the miss log).
9. **Let evidence decide what to build.** Every deferred feature has a trigger, counted by an inspection of real use since revision 7 (in the miss log before), and needs a written
   acceptance test before it's built. A failure source with no misses during the pilot means its feature isn't built.
10. **Reviewers need the full picture.** Background, the decision being asked, the verified evidence, the constraints,
    and the history of earlier rounds. With those, the reviewers' findings were specific and checkable. Asking the open
    questions explicitly, as a separate list, produced the strategic critique that re-scoped the design.
11. **Say when a fix hasn't been reviewed.** A review that stops at its round limit leaves the last fixes unchecked.
    Record that rather than calling the design converged.
12. **Building exposes what a design leaves unsaid.** Revision 4 had converged, yet the first step of implementation
    raised five gaps it didn't answer: the code, modes, levels, the skills and the release path. Write the gaps down
    as leanings and review those, rather than settling them silently while coding.
13. **Summaries drift from the text they summarise.** In the leanings runs, most late findings were a change list
    contradicting the sections it summarised. Write the change list last, check it against each section, and repeat
    rules in full rather than as cross-references.
14. **The owner's hard requirement can overrule a converged recommendation.** Both reviewers favoured Shared-only.
    The owner's requirement, lossless migration of existing installs, decided it. Once stated, that requirement became
    a promise (§3) and an exit criterion, not a reason to drop safeguards.

15. **Reviews that look for holes add machinery.** Each build step's review found real holes, and each fix added rules.
    Nobody asked what could go until the owner did. At a fixed point, review for cuts, with the evidence for each
    mechanism beside its cost.
16. **The author's simplifications need review as much as the features.** Three of the author's proposed cuts were unsafe.

17. **Measure what happened, not what a session reports.** The miss log asked each session to notice its own misses and
    the owner to approve a line; it recorded almost nothing. Reading the projects' transcripts and history once found
    what the log had missed, and that the queue's one display point, `/startup`, was hardly ever reached. A mechanism
    that depends on a step people skip should be checked against how they actually work.

## 4. Review status

- **Revision 6:** the complexity review in `docs/mom/20261130-153256-memtoad-3-0-complexity-review/` gave verdicts on
  the unreviewed changes below. 43 of 44 findings agreed. **Not reviewed:** step 12's `memtoad upgrade` and `/upgrade` skill, which replace the cut-over
  with a command that leaves no originals in the project (design §4.8), and the skills dropping their 2.0 paths (§4.12); step 10's skill texts; three fixes after its last round (listed in
  the review's §9), the rewrite of the design into revision 6, the code cut, from step 9, that a quote
  is checked when a row is added and only warned about later; from step 8, the hook's conditions for Private and
  for 3.0 records; and from step 7: which queue a row goes
  to, a replacement taking the level of what it replaces, and `supersede` always naming its successor. Two trial runs of
  the skills by a fresh agent found the last two: a changed detail would have demoted a principle, and the default
  successor would have retired a rule in favour of an unrelated lesson. The items below are the record of what was unreviewed
  until then; where they differ from the design, the design governs.

- **Revision 4:** 32 of 32 findings agreed by both reviewers. Five fixes made after its final round were never
  reviewed:
  1. An unresolved capture row offers "name the subject" before "dismiss".
  2. Capture has separate procedures for replace, narrow and retire.
  3. Migrated 2.0 labels become `applied` queue rows, and compaction flags become `open` rows.
  4. The single bootstrap auto-memory entry is stated as the one exception to "memtoad writes no auto-memory".
  5. The 3.0a promise lists only the override sources 3.0a actually has.
- **Revision 5 (the leanings):**
  - run 1: 22 of 24 findings agreed;
  - run 2, on run 1's fixes: 16 of 16 agreed, and GPT called it converged.
- **Fixed after run 2's final round, never reviewed:**
  1. `migrate` processes tracked sources before ignored ones, so a colliding row is always the tracked one.
  2. §3 says each override has exactly one open row, in the scope where it was first found.
  3. A Hybrid flag that collides with an existing row is described as "in a queue row", not as a row of its own.
- **Settled at the start of the build, not reviewed** (design §4.1, §4.2, §4.11). Step 1 exposed gaps the schema
  couldn't be validated without:
  - a table of fields by kind;
  - month-precision dates;
  - a `revisit` field;
  - a `source` field on carried records;
  - the exact file format;
  - a record's text hash, which covers the body only;
  - what reopening keeps;
  - row ids unique across queues;
  - the evidence rule, strict only on open rows;
  - the mode, first derived from which roots exist (replaced in step 4, below);
  - canonical form as a formatting rule only;
  - unexpected files under a root are reported;
  - a reopen is held back while there are errors;
  - atomic writes.

  Build step 2 settled how the 2.0 files are read (design §4.8, "How the 2.0 files are read"):
  - the command's flags. `--apply` was first planned for step 3, then moved to a cut-over step designed with the
    renderer: the 2.0 skills would otherwise keep writing into files the records no longer read, and §4.4 would have
    let a first render overwrite a committed 2.0 original;
  - tracking from git, which a disagreeing `--tracking` can't override;
  - the ported parser, held to memstore's by a parity test;
  - the export read in both directions;
  - Index lines matched to digests by position;
  - only 2.0's exact region headers counted as structure;
  - a missing slug stops the migration, but an undated decision or lesson migrates with `date: null`, because the
    pilot install has 68 undated lessons;
  - which session-context sections become state;
  - a report without line text;
  - independent verification.

  Build step 3 settled the conversion (design §4.4, §4.8):
  - labels become front matter with applied rows, by 2.0's own label rule, held to memstore's by the parity test;
  - the "same set out of force" check;
  - a seeds file for prose overrides and compaction flags, with line hashes and no phrase search;
  - collisions counted in any state;
  - only `, active` dropped from Index lines;
  - the renderer never overwrites a file it didn't produce, and stops and reports instead;
  - seed collisions counted in any state and any mode, replacing the earlier "Hybrid only, open tracked row";
  - verification walks every written row against the labels and seeds, in both directions;
  - the report holds line hashes, so in Hybrid and Private it counts as local content;
  - the cut-over as build step 12.

  The real diaries' Markdown, read with the ported rule, has zero labels in both store-backed installs, so their known
  overrides all come in as seeds. This repo has three `superseded by` labels.

  A read-only check of the real diaries' Markdown (counts only, no stores opened) found:
  - no cross-file slug collisions (548 pointers in the two store-backed installs);
  - Index lines and digests matching one to one, with no ", active" suffixes left;
  - exact region headers and well-formed pointers;
  - 68 undated lessons in the pilot install, hence `date: null`.

  Build step 4 settled the mode and scope rules (design §4.11):
  - the mode comes from git's ignore rules, because a fresh Hybrid clone has no `local/` and would have read as
    Shared, putting private state into tracked records;
  - the invariant is that git tracks nothing local, checked file by file. In Private that covers the whole diary
    directory, and the renderer refuses a status block in a file git doesn't ignore;
  - a git failure is an error. `migrate` as built in step 2 read any failure as "tracked", which step 4 fixed;
  - relations and placement are enforced by root;
  - scratch trees are checked without git.

  Build step 5 settled the renderer (design §4.1, §4.4):
  - what a view shows: titles, order, carried routing, the session view's goals, the current-state paragraph;
  - block hashes in the manifest, and closing markers, so an edit can be traced to one record;
  - the last *committed manifest*, replacing "its last committed version", which would have discarded a committed hand
    edit;
  - all or nothing, with "keep" finished when every block is as last or as freshly rendered;
  - no local file is written where git would commit it, even a new one;
  - the status block's sentinel, symlink and Private rules;
  - no render while `check` has errors, and no status block for a scratch tree;
  - `retired` on carried records, which the design let the owner do but the schema didn't.

  Build step 6 settled the queue's display and actions (design §4.2, §4.10, §4.12). **One is a change of principle:**
  the code now writes rows and front matter, where §4.10 said skills write them. A settled row needs text hashes that a
  prompt would invent. The rest:
  - each action is a transaction that puts every byte back on an error;
  - a reason found only in local records can't go into a tracked file;
  - a broken diary still shows its rows;
  - the tool runs from the plugin with nothing installed, which replaces the leanings' `pip install`.

  2.0's `make_slug` only produces `[a-z0-9-]`, so every 2.0 slug is a valid id. One edge case remains for step 2: a
  heading with no letters or digits would give an empty slug.
- **Folding the leanings into the design was not reviewed either.** Revision 5's text is a rewrite of the leanings
  into the design's sections. The leanings file stays as the reviewed source.
- **Exit criterion 5 of 3.0a** (design §5.1) calls for a cross-model review of a real pack at the end of the pilot.
  Review all of these then, or sooner if implementation shows a problem.

## 5. Build order

Steps 1 to 10 are built: the formats and `check`; migration to a scratch tree; labels and seeds; the mode and scope rules;
the renderer; the queue and its actions. Steps 1 to 6 were then cut back to revision 6, and
step 7 added capture: `memtoad queue add` and the session-historian skill, and step
8 the hook's two conditions and the committer skill, step 9 the pack, and step 10
bootstrap, context-capture, grill-me and `/tidy`'s retirement. Step 12 is built as `memtoad upgrade` and the `/upgrade`
skill (design §4.8): the owner asked that pulling 3.x and running one command leave a clean 3.0 install, with the
earlier versions' files deleted, rather than a cut-over that keeps the originals next to the records. What is left:

11. **The level sitting** (§4.8). The shadow comparison is done, on copies: 272 entries in Install A, 278 in Install B and 36
    here, with no differences; it runs again on the real trees at the cut-over. A pack of either install is about 640 KB,
    too big for one review, so how exit criterion 5 is reviewed is open. Each install's
    undated lessons that another install dates get that date.
12. **The cut-over, by `/upgrade`, on each install.** `upgrade` refuses to delete a store that holds rows that aren't
    diary entries without `--drop-store`: in both installs, 1,655 rows from a project's own source whose files git doesn't
    hold, so git history is their only copy once the store is gone. That is the owner's decision. Run the comparison
    before setting the undated lessons' dates. Gate: every override the owner listed is an open row (`--seeds`), and an
    empty list is their explicit statement.
13. **The release, prepared:** the README rewritten for 3.0 with its upgrade section; the plugin at 3.0.0 with a new
    description; memstore 0.3.2, whose `index` no longer suggests `/tidy`. Merging to `main` and tagging are the owner's
    call, after the pilot cut-over. This repo's own diary was upgraded first, as the first real run of `/upgrade`.

Tests come with each step. The cut-over on Install B was done on 2026-12-02: `/upgrade` with the owner's four seeds as open
rows, its store dropped on the owner's word, its 68 undated lessons dated from Install A, and a level sitting that made
23 records principles. The owner counted that as the pilot and released 3.0.0 the same day, before the exit criteria
that need weeks of use and a pack review (design §5.1).
