# Memtoad 3.0a: complexity review after build steps 1 to 6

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
- **The failure 3.0 exists for:** a known override is written down once as advice, never applied, and never shown
  again. Seen: 4 flags in Install B; about 10 unlabelled overrides in Install A.
- **What would have fixed those 14:** a list of open overrides that startup shows every time until each is settled.
- **The other requirement:** project memory readable by any model, so plain files as the source.

Nothing has run on a live diary yet. The pilot needs steps 7 to 12 first.

## 2. Built: what each mechanism costs, and the evidence for it

"Seen" means it happened in a real install. "Found" means a review or test found a hole in this design. "Never" means
neither.

| # | Mechanism | Cost (approx. code lines, without tests) | Guards against | Evidence | Author's proposal |
|---|---|---|---|---|---|
| B1 | Markdown records, JSON front matter, schema check | 500 | Binary, unmergeable, vendor-tied memory | Seen | **Keep** |
| B2 | Queue, shown first at startup | 150 | Overrides found and then forgotten | Seen (14) | **Keep** |
| B3 | Queue actions as commands, with rollback | 200 | A prompt inventing hashes; half-done actions | Follows from B4 | **Simplify** with B4 |
| B4 | Text hashes on settled rows, and reopening a dismissed row when a text changes | 60, and the main reason B3 exists | A dismissal outliving the texts it judged | Never | **Cut**: a dismissal stays dismissed, and a new override is a new row. Then rows need no hashes |
| B5 | The evidence rule: a verbatim quote in a same-scope record, checked by the tool | 40 | Invented evidence; local text in tracked rows | Never | **Cut** the check; keep evidence as a required quote |
| B6 | Local scope: Hybrid and Private, two roots, two queues, two manifests, cross-queue keys, scope rules from git, sentinel test | 450 across files, 526 of tests | Private state leaking into git | Found (several holes, all in this mechanism itself). Users: this repo (Hybrid); no known Private install | **Simplify**: Hybrid keeps only `state.md`, `misses.md` and the session view local; **one queue**, tracked. Private is "Shared, with the whole diary ignored", so it uses the same single root. The mode then needs no derivation beyond "is the state file ignored?" |
| B7 | Refusing a reason whose words appear only in local records | 20 | Local text in tracked reasons | Never; a paraphrase passes anyway | **Cut**; the writing rule stays |
| B8 | Rendered views | 250 | Skills and people reading many small files; drift between views | Seen (a second, stale progress list) | **Keep** |
| B9 | Edit tracing: opening and closing markers on every entry, per-block hashes, "keep the edit" | 90, and markers in every view | Losing a hand edit to a view | Never (views don't exist yet) | **Cut** to: stop, show the difference, and offer `--take` or abort. Claude can read the difference and change the record |
| B10 | One manifest per root, plus the last committed manifest | 60 | Overwriting a file the renderer didn't write | Found (would have overwritten 2.0 originals) | **Simplify** to one manifest with one hash per view |
| B11 | The status block in CLAUDE.md and AGENTS.md | 110 | Agents that read only those files | Never measured; a requirement from revision 3 | **Ask** |
| B12 | Migration: verbatim copy, coverage check, independent verification | 700 | Losing information in migration | The owner's hard requirement | **Keep** |
| B13 | Migration: the seeds file (line hashes, collisions, "covered", verification of rows both ways) | 180 | Quoting the wrong line when seeding rows | Never | **Cut**: step 7 needs a "add a queue row" command anyway; use it after migration. Flag lines are simply carried |
| B14 | Migration: label conversion, with an applied row per label | 80 | Labelled entries coming back into force | Real labels: 3 in this repo, 0 in A and B | **Simplify**: convert labels to front matter; drop the history rows |
| B15 | Migration: dropping the ", active" status word | 15 | Stale status words | Seen once; gone from both installs when checked | **Cut** |
| B16 | Migration: `--tracking` for diaries outside git | 20 | A diary not in a repository | Never | **Cut**: require git |
| B17 | `objective confirm` and `reject` commands | 30 | A wrong hand edit of two fields | Never | **Cut**; edit the record, and `check` validates it |
| B18 | Canonical-form warnings | 20 | Noisy diffs | Never | **Cut** |
| B19 | Scrubbing control characters from output | 10 | A record altering the terminal | Never | **Cut** or keep; tiny |
| B20 | Carried records with their own kind, view section and scope | 60 | Unmapped text dropped in migration | The owner's hard requirement | **Keep** |

## 3. Not built yet

| # | Mechanism | As designed | Author's proposal |
|---|---|---|---|
| N1 | session-historian capture (step 7) | Replace, narrow, retire and unsure, each with its own queue row, including an `applied` row for settled ones | **Simplify**: an open row only when unsure, or for what the owner points out. A settled change is already in the front matter and in git |
| N2 | Miss log with eight source codes, and a per-session self-report (step 7) | It decides what 3.0b builds | **Simplify**: one dated line per miss, free text. Drop the codes and the self-report |
| N3 | Committer stamp and hook (step 8) | `git write-tree` stamp, in every mode | **Keep** the stamp idea: it fixes 2.0's hook, which blocks code commits in Private mode. The owner has decided 2.0 gets no patch, because 3.0 fixes it |
| N4 | `memtoad pack`, `reviews.json`, `--at`, `--since`, `--worktree`, content hashes (step 9) | A commit-pinned review pack | **Cut to** a command that concatenates the views and the open rows. They are plain Markdown already; a reviewer can be given the commit |
| N5 | Bootstrap for three modes (step 10) | | Follows B6 |
| N6 | Shadow check and the level sitting (step 11) | A second, record-by-record comparison of what step 2 already verifies, then the owner picks principles | **Merge** the comparison into migration's verification; keep the sitting |
| N7 | Cut-over (step 12) | | **Keep** |
| N8 | 3.0b's eight features | Built only on miss-log triggers | **Keep deferred**; don't design them further |

## 4. What would be left

If every proposal here were taken: records and `check`; one queue, shown first at startup; views; a lossless migration;
Shared, plus "whole diary ignored", plus a local state file; a review pack that is a concatenation. By the author's
estimate that removes 900 to 1,100 of the 3,057 lines built, most of the unbuilt pack and capture rules, and about a
third of the design.

**What it would give up:** reopening dismissed rows, tracing a hand edit to its record, applied rows as history, a tool
check on evidence, and a local queue in Hybrid (whose only known Hybrid diary has no flags to put in it).

## 5. Constraints already decided by the owner

- Existing installs must migrate without losing information. Local scope exists for that reason alone.
- Markdown records, JSON front matter, `/tidy` retired, and two stages (3.0a, then 3.0b on evidence).
- 2.0 gets no patch for the hook.
- The pilot's 68 undated lessons will get dates: all 68 exist in Install A under the same id, with dates.
- A cut is allowed even where the owner chose the feature, but it goes to the owner as a decision.
