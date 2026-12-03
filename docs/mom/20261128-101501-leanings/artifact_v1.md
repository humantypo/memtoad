# Memtoad 3.0a: five implementation leanings

The 3.0a design (attached: memtoad-3.0-design.md, revision 4) is agreed. Building it raises five questions the design
does not answer. For each, this states the gap, the leaning (the author's current preferred answer), and its cost.
None of these is meant to reopen a settled choice in the design history's "Alternatives rejected" table.

## L1. 3.0a needs code, and today the only code is optional

**Gap.** The design requires a deterministic renderer (sorted, no clocks), a byte-for-byte lossless export check, a
render manifest with hash comparison, queue mechanics (unique keys per (subject, by), reopen on text-hash change), and a
`memtoad pack --at <commit>` CLI. Skills are prompts executed by Claude; none of this can be deterministic as prose.
Today the only code is `memstore`, an *optional* Python package (Python >=3.12, depends on `chromadb>=1.5,<2`). Many
2.0 installs, including this repo's own diary, don't use it.

**Leaning.** Create a core `memtoad` Python package with no third-party dependencies (stdlib only; YAML front matter
via a minimal, restricted subset parser, or ship JSON-compatible YAML). It owns records, the queue, the renderer,
the manifest, `pack`, and migration. chroma becomes an optional extra (`memtoad[search]`); `memstore`'s store/search
code moves under it, and the 2.0 `memstore` CLI is kept as a thin compatibility alias for the pilot period only.

**Cost.** Every 3.0 install needs a Python interpreter (3.12+ today; could lower to 3.10). Installed via
`pip install` from the git subdirectory, as memstore is now. Two package names exist during transition.

## L2. Tracking modes are not addressed

**Gap.** Bootstrap offers three git tracking modes: **Shared** (all diary files tracked), **Hybrid** (decisions and
lessons tracked, `session_context.md` gitignored; "recommended for teams: shared knowledge, private work state"), and
**Private** (`diary/` and `CLAUDE.md` gitignored). The design says "all records are tracked in 3.0a", makes `state.md`
a record, renders a status block into `CLAUDE.md`, and pins the pack to a clean commit.

**Leaning.**
- **Shared:** as designed.
- **Hybrid:** `records/state.md` and its rendered `session_context.md` are gitignored. Decisions, lessons, goals,
  `queue.yaml`, `reviews.yaml`, `misses.md` and the manifest are tracked. The `CLAUDE.md` status block omits the
  current-state paragraph (it would leak private state into a tracked file) and holds purpose and objectives only.
  The pack at a commit marks Current State as "not tracked in this mode"; `--worktree` includes it.
- **Private:** everything is local; `pack --at` is unavailable (no commits contain the records) and only
  `--worktree` works.

**Cost.** Three render variants of the status block and pack; the miss log is shared in Hybrid even though state
isn't.

## L3. Who assigns `level: principle | detail` at migration

**Gap.** The renderer shows in-force principles in full and everything else as one Index line. A mature install has
about 85 decisions and 185 lessons. The design says goals are written or approved by the owner one by one, never
inferred, but says nothing about how levels are set at migration.

**Leaning.** Migration defaults every record to `detail`. Claude then proposes a short list of candidate principles
(target: roughly 10 to 20 per install, each with a one-line reason), and the owner approves or edits that list as one
batch before the shadow render. Thereafter, session-historian asks the level for each new record, and the owner can
promote or demote at any time. No budget is enforced (the design rejected a hard budget); the target is advisory.

**Cost.** One owner review sitting per install at migration. Risk: the default-to-detail hides a durable rule behind
an Index line until someone promotes it.

## L4. The fate of the existing skills

**Gap.** 2.0 has `/tidy` (proposes `superseded by` / `retired` labels and folds reversals, with evidence, writing
nothing until the owner confirms), `committer` (updates and stages the diary before a commit), and a PreToolUse hook
that denies `git commit` unless `diary/` is staged (doc-only commits exempt). 3.0a replaces the label grammar with
front matter, adds the queue, and makes the three diary files rendered views.

**Leaning.**
- **`/tidy` becomes "work the queue":** walk open rows one at a time, offer each row's actions (retire, supersede,
  restate; name-the-subject or dismiss for unresolved captures), and also accept owner-found overrides as new rows
  (`found_by: owner`). It no longer edits headings.
- **`committer`** runs session-historian's capture if needed, then the renderer, then stages `diary/`.
- **The hook is unchanged in 3.0a.** It still checks only that `diary/` is staged. A check that staged views equal a
  fresh render of staged records is deferred, because it is close to the deferred freshness watermark and its known
  edge cases.

**Cost.** The hook can be satisfied by staging a stale view; a hand-edit to a view committed directly is caught only
at the next render (by the manifest).

## L5. Release path and a second pilot

**Gap.** The exit criteria need 4 weeks and 20 working sessions on the pilot install. The repo is public and
installable from a marketplace; 2.0.1 is on `main`.

**Leaning.**
- 3.0a lives on `release/3.0` and is installed on the pilot install only (by pointing it at the branch). Nothing
  merges to `main` or reaches the marketplace until all five exit criteria pass. 2.0.x users are unaffected.
- **This repo's own diary migrates as a second, small pilot** (16 decisions, a few dozen lessons, no store, Hybrid
  mode). It exercises the no-store migration path (parse 2.0 headings and labels from Markdown only) and the Hybrid
  rules from L2, which the pilot install (enhanced memory on) does not. It does not count toward the 4-week / 20-session
  exit criterion.

**Cost.** Two migrations to maintain during the pilot; the plugin's own development uses an unproven diary format.
