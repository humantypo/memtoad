# Memtoad 3.0a: complexity review after build steps 1 to 6 (revision 5)

**Status: the owner decided on 2026-11-30: the trimmed 3.0a, and every cut. Applied as design revision 6, which governs.**

**What this is.** Every mechanism in 3.0a that the owner could still drop, with what it costs, what it guards against,
and whether that failure has ever happened. It covers the design changes made while building, none of which were
reviewed (history doc §4), and the steps not yet built.

**Why now.** The owner's concern: "This system seems to be getting quite complex; let's make sure we are not adding
infrastructure for the sake of infrastructure."

**Who wrote it.** The author of the design and the code, who has a record of overbuilding (history doc, lessons 3 and 5)
and a sunk cost in everything listed as built. Treat each "keep" below as a claim to test.

## 1. The numbers

| | Lines |
|---|---|
| Design, when revision 5 was folded in | 586 |
| Design now | 768 |
| `memtoad` code after step 6 (of 12) | 3,057 |
| of which migration, used once per install | 1,124 |
| `memtoad` tests | 2,707 |
| For scale: 2.0's optional `memstore` package | 1,490 |
| For scale: all 2.0 skills together | 760 |

- **Users.** One owner, who is the only implementer. Three known diaries: Install A (Shared, with a store), Install B (the
  pilot; Shared, with a store, forked from A) and this plugin's own repo (Hybrid, no store, 26 entries). No known Private
  install. The plugin is public, so unknown users are possible.
- **The failures seen are two different ones:**
  - **4 follow-through misses** (Install B): overrides found, written once as advice, never shown again. A list that
    startup shows every time is aimed at these.
  - **About 10 detection misses** (Install A): overrides visible in prose that nobody had labelled. A queue doesn't find
    these. Once the owner lists them, the queue keeps them visible.
- **That a repeated list leads to settlement is the pilot's hypothesis,** not a result. The pilot measures how old open
  rows get, how each was settled, and whether a settled one was later corrected.
- **The other requirement:** project memory readable by any model, so plain files as the source.

Nothing has run on a live diary yet. The pilot needs the remaining steps first.

## 2. Built: verdicts

"Seen" means it happened in a real install. "Found" means a review or test found a hole in this design. "Never" means
neither. A cut is of the code and the design text, and goes to the owner first.

| # | Mechanism | Lines (approx.) | Evidence | Verdict |
|---|---|---|---|---|
| B1 | Markdown records, JSON front matter, schema check | 500 | Seen | **Keep.** Freeze the format; nothing is added to it |
| B2 | Queue, shown first at startup | 150 | Seen (4); a holder for the other 10 | **Keep** |
| B3 | Queue actions as commands | 200 | Found: a settled row changes two files | **Keep,** without hashes. Its reason is two files that must agree, not hashes. Records are written first and each action can be rerun. A test covers a crash between the writes for supersede; the same is to be added for restate and retire. No journal and no more actions |
| B4 | Text hashes on rows, and automatic reopening of a dismissed row | 60 | Never | **Cut, as the owner's decision,** because it weakens a promise: a dismissal then stays dismissed until someone raises it again. As built it is also wrong: a body-only hash misses a changed `supersedes` or `retired` |
| B4a | One row per override: keys unique in any state and across queues | 60 | Found (GPT): new evidence for a known override is silently swallowed, whether its row is dismissed or open | **Cut the uniqueness.** Every finding gets its own row, in its own scope's queue, with its own evidence and provenance. Startup groups rows by subject. Settling one leaves the others, marked "already out of force", which settling repeats safely; dismissing one leaves the others open, as new evidence should. The history rejected duplicates because an override shows twice and closing one row leaves the other open. The leftover is shown first at every startup until it is settled too, so nothing is forgotten; a suppressed row would be. A row that repeats an open row's records *and* its evidence is not added, so recapturing the same thing doesn't pile up. Row ids stay unique across queues |
| B5 | The evidence rule | 40 | Never, and it can't record what an owner says aloud | **Keep as built, with one exception:** a `found_by: owner` row holds the owner's own words, so it needs no quote. In a tracked queue those words may still not be text found only in local records |
| B6 | Local scope: two roots, mode from git, scope checks, sentinel test | 265, and 526 of tests | Found (three leaks, closed). Users: this repo; no known Private install | **Keep as built and freeze.** Both reviewers found the author's smaller replacement unsafe: one tracked queue would leak or drop a local flag, and "is the state file ignored?" can't tell Hybrid from Private. No mode-specific feature is added beyond what exists: no mode matrix in later steps, and no real-use support for Private beyond its fixture |
| B7 | Refusing a reason that holds local words | 20 | Never; a paraphrase passes | **Cut**; the writing rule stays. Hybrid's tracked text is protected by that rule only, as §3 already says |
| B8 | Rendered views | 250 | By size, not by the stale list: Install A has about 270 records, which no session can read file by file | **Keep,** in their present form |
| B9 | Edit tracing: markers, per-block hashes, "keep the edit" | 90 | Never | **Cut** to: write nothing, show the difference, offer `--take` or abort |
| B10 | Manifests | 60 | Found (2.0 originals) | **Simplify** to one hash per view, in the root's own manifest. The last-committed-manifest rule goes: without it a restored view is an edit to confirm, which is the safe direction. A file with no entry is still never overwritten |
| B11 | Status block in CLAUDE.md and AGENTS.md | 110 | Never measured | **Cut.** Those files point at the views, with the "diary wins" sentence. Revisit on a miss from an agent that reads only them |
| B12 | Migration: verbatim copy, coverage check, verification | 700 | The owner's hard requirement | **Keep and freeze.** Line accounting isn't byte-level proof, so **the original 2.0 files are kept verbatim** until the owner retires them. That is already the design; it is the actual guarantee |
| B13 | Migration: seeding the queue | 180 | Both reviewers: needed, so that known overrides are open rows before the first 3.0 startup | **Keep, and simplify** to a list of `{file, quote, subject, by, found_by}`. The quote must occur in that 2.0 file, which is the fingerprint. The line numbers, hashes, "covered" mapping and line reclassification go: a flag line is carried like any other text, and is also a row |
| B14 | Label conversion with an applied row per label | 80 | 3 labels in all, all in this repo | **Simplify:** labels become front matter and must leave the same set out of force. No history rows |
| B15 | Dropping ", active" from Index lines | 15 | Gone from both installs | **Cut the dropping:** the line is kept verbatim. This removes a loss |
| B16 | `--tracking` outside git | 20 | All three installs are in git | **Cut**; migration requires git |
| B17 | `objective confirm` and `reject` | 30 | Never | **Cut**; the skill edits the record and `check` validates it |
| B18 | Canonical-form warnings | 20 | Never | **Cut** |
| B19 | Scrubbing control characters | 10 | Never | **Keep**; a safety boundary at no real cost |
| B20 | Carried records | 60 | The owner's hard requirement | **Keep** |

## 3. Not built yet: verdicts

| # | Mechanism | Verdict |
|---|---|---|
| N1 | Capture (step 7) | **Simplify, as the owner's decision where §3's promise changes:** an open row when unsure, or for what the owner points out and isn't settled at once. A change settled on the spot is front matter plus git, with no row, so §3's promise becomes: every known override is settled in the records, dismissed with the owner's reason, or an open row. Capture asks its question for new records and for records the session changed, whether in text, `supersedes` or `retired`. An edit made outside a session, and not noticed, isn't asked about: that is a stated non-promise |
| N2 | Miss log | **Simplify:** one dated line with **one source tag** and free text. The tags stay, because §5.2's triggers count them. The per-session self-report goes |
| N3 | Committer stamp and hook | **Cut the stamp.** The owner wants the Private-mode bug fixed in 3.0, so the hook passes when git ignores the whole diary directory. Shared and Hybrid keep the 2.0 rule: deny `git commit` unless something under `diary/` is staged, or every staged path is documentation (2.0's skip-list), or the project has no `diary/` |
| N4 | Review pack | **Simplify** to one self-contained Markdown file for a named commit: the open rows with their evidence and provenance, the dismissed rows whose records are still in force, with their reasons, the state and goals, and the **full text of every in-force record**. No `--since`, `--worktree`, `reviews.json` or content hashes. It is a pass over the records, not over the views, which hold only Index lines for details |
| N5 | Bootstrap | Writes the `.gitignore` rule for the chosen mode and creates the directories. Nothing else per mode |
| N6 | Shadow check and level sitting | **Keep the comparison independent,** as a one-shot script over the three diaries that shares no code with the migrator's ledger. Not part of the package. The sitting is a conversation |
| N7 | Cut-over | **Keep,** with a gate: every override the owner has listed for the install is a row before the first 3.0 startup. An empty list must be the owner's explicit statement, so exit criterion 3 can't pass vacuously |
| N8 | 3.0b | Nothing is designed further. Its table stays as a list of ideas with triggers |

## 4. What this gives up, and whether a hard requirement needs it

| Given up | Hard requirement? |
|---|---|
| Reopening a dismissed row by itself when a text changes (B4) | No, but it narrows a promise, so it is the owner's decision. Partly replaced by N1's question on edits |
| Applied rows as history (B14, N1) | No. Front matter and git hold it |
| Tracing a hand edit to its record (B9) | No |
| The verbatim-quote check for rows the owner dictates (B5) | No |
| The check on reasons in Hybrid (B7) | No. It never stopped a paraphrase |
| A status block for agents that read only CLAUDE.md or AGENTS.md (B11) | No. "Readable by any model" is met by the records and views |
| Commit-to-commit packs and a review log (N4) | No. A pack for a commit stays, with full text |
| Hook enforcement in Private (N3) | No. There it could only block every code commit |
| The stamp's proof that committer ran on the staged tree (N3) | No |
| A row for every override that capture settles on the spot (N1) | No: the records hold it. But it changes §3's wording, so it is part of the owner's decision |
| The last-committed-manifest rule (B10) | No. A restored view is then an edit to confirm |
| Canonical-form warnings (B18) and the per-session self-report (N2) | No |
| A migration path for a diary outside git (B16) | No known one |

**Kept although the author had proposed cutting or weakening it:** seeding (B13), the local queue and the mode from git
(B6), an independent comparison (N6), the evidence rule (B5), source tags (N2), full record text in the pack (N4), and B19.

**By the author's estimate** this removes about 550 of the 3,057 lines built and their tests, most of steps 8 and 9, and
about half of step 7. It removes far less than revision 1 claimed, because the local-scope cut was unsafe.

## 5. The alternative both reviewers raised: "2.1 plus an export"

Keep the 2.0 files as the source, add one queue that startup shows first, and export the store's full text to Markdown
once. It is much smaller and is aimed at the seen follow-through failure.

- **For it:** far less machinery. Nothing else in 3.0a is proven.
- **Against it:** the export is a second copy of text that the store keeps changing. Keeping the two in step is the same
  consistency and follow-through problem 3.0 exists to remove, and making the export the source is 3.0a's records.
- **What is left to build** is comparable in kind: either way a queue at startup, a way to add rows, and a move of every
  compacted text out of the store. That some of 3.0a exists already is not counted as a reason.
- **The author recommends the trimmed 3.0a,** on the second-copy argument alone. Grok recommends against building 3.0a as specified and would accept
  "records, queue and a dumb migrator". GPT recommends a "minimal 2.1-plus" or the narrow portable core. **This is the
  owner's decision.**

## 6. The unreviewed design changes (history §4)

| Change | Verdict |
|---|---|
| After revision 4: an unresolved capture offers "name the subject" first | Keep |
| After revision 4: separate procedures for replace, narrow and retire | Keep the procedures, without their applied rows (N1) |
| After revision 4: labels become applied rows, flags become open rows | Labels: no rows (B14). Flags: open rows, from the seeds list (B13) |
| After revision 4: the single bootstrap auto-memory entry | Keep |
| After revision 4: §3 lists only the sources 3.0a has | Keep the list; its promise is reworded (N1) |
| After run 2: one open row per override, in the scope where it was first found | **Replaced** (B4a): each finding is a row in its own scope's queue |
| After run 2: a colliding Hybrid flag is "in a queue row" | Moot: nothing collides (B4a) |
| Folding the leanings into the design | Keep; this audit replaces the parts named in §8 |
| Step 1: fields by kind, dates, file format, unexpected files reported, atomic writes | Keep |
| Step 1: body-only text hash, what reopening keeps, reopen held back on errors | Moot if B4 is cut; wrong as built if it isn't (front matter that changes force must count) |
| Step 1: strict evidence on open rows | Keep, except owner rows (B5) |
| Step 1: canonical form | Drop the warnings |
| After run 2: tracked sources first | Moot (B4a) |
| Step 1: row ids unique across queues | Keep |
| After run 2 and step 3: collisions in any state | **Wrong** (B4a) |
| Step 2: git decides tracking; ported parser; export both ways; positional Index; exact region headers; independent verification | Keep |
| Step 2: `--apply` moved to a cut-over step | Keep (N7) |
| Step 2: a missing slug stops; an undated entry keeps `date: null` | Keep |
| Step 2: which session-context sections become state; a report without line text | Keep |
| Step 2: `--tracking` | Cut (B16) |
| Step 3: labels as front matter, same set out of force | Keep; no applied rows |
| Step 3: seeds by line hash; report holds line hashes | Replaced (B13). The report then holds no hashes, so it no longer leaks short local lines |
| Step 3: `, active` dropped | Cut (B15) |
| Step 4: mode from git, nothing local tracked, git failure is an error | Keep; it closed real leaks |
| Step 5: never overwrite an unknown file, all or nothing, no local file where git would commit it | Keep |
| Step 5: block hashes, closing markers, "keep", last committed manifest, status-block rules | Cut (B9, B10, B11) |
| Step 6: **the tool writes rows and front matter** | Keep, with a corrected reason: two files must agree. Not hashes |
| Step 6: reasons with local text refused | Cut (B7) |
| Step 6: run from the plugin, nothing installed; a broken diary still shows its rows | Keep |

## 7. Constraints already decided by the owner

- Existing installs must migrate without losing information. Local scope exists for that reason alone.
- Markdown records, JSON front matter, `/tidy` retired, and two stages (3.0a, then 3.0b on evidence).
- 2.0 gets no patch for the hook, because 3.0 fixes it.
- The pilot's 68 undated lessons get the dates the same lessons carry in Install A.
- A cut is allowed even where the owner chose the feature, but it goes to the owner as a decision.

## 8. What changes in the design

**This audit is a proposal; the design is unchanged until the owner approves it.** Once approved, these are applied
together, with the code and tests, before step 7 is built. Where the two differ until then, the design still describes
what is built.

| Design section | Change |
|---|---|
| §3 | The override promise: settled in the records, dismissed with the owner's reason, or an open row. If the owner accepts B4, a dismissal stays dismissed. New non-promise: an edit made outside a session and not noticed isn't asked about |
| §4.1 | Drop the canonical-form warnings. **If B4 is accepted,** drop the text hash; if not, correct it to count `supersedes` and `retired` |
| §4.2 | Drop "applied rows as history", and the key uniqueness (B4a). Add that startup groups rows by subject, that settling or dismissing one leaves the others, and that an exact repeat of an open row isn't added. **If B4 is accepted,** drop `hashes` and reopening; if not, keep them with the corrected hash. The evidence rule gains the owner exception; the reason check goes |
| §4.3 | Capture as N1; no applied rows |
| §4.4 | Drop block markers, block hashes, "keep", the last committed manifest, and the whole status block with its sentinel, symlink and Private rules. One hash per view; "take" or abort |
| §4.6 | The pack as N4 |
| §4.7 | CLAUDE.md and AGENTS.md point at the views, with "the diary wins" |
| §4.8 | Seeds as B13: no `line`, `line_hash`, report hashes, reclassified lines or any-state suppression. Labels without rows. Status words are **not** dropped: the Index line is kept verbatim, in both places the section mentions them. Git is required. The originals are kept verbatim and are the guarantee. The shadow comparison is an independent one-shot script |
| §4.9 | One source tag per line; no self-report, here and in §4.12 |
| §4.10 | The reason for tool writes; `objective` commands go |
| §4.11 | Frozen as built. Drop the reason check |
| §4.12 | No stamp. The hook passes when git ignores the whole diary directory, else the 2.0 rule; its stamp tests go. Session-historian without the self-report |
| §5.1 | Criterion 3 counts the owner's seed list, and an empty list is an explicit statement. The pilot measures row age, settlement and later corrections |
| §5.2 | Unchanged, as a list of ideas with triggers |
| History doc | A revision-6 row, the cuts with their reasons in the rejected-alternatives table, and the build order's steps 7 to 12 |

## 9. Review status

Reviewed by Grok and GPT in `docs/mom/20261130-153256-memtoad-3-0-complexity-review/`: one review and three confirm
rounds. **43 of 44 findings agreed. Grok: converged. GPT: not converged,** on one finding: that §6 still lacked a verdict
for some step-2 items.

**Fixed afterwards, not reviewed:** the missing step-2 verdicts in §6; the rule for rows that share a subject (B4a and
§8's §4.2 row); and N1 marked as the owner's decision where the promise changes.
