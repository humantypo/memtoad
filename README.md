# Memtoad

Persistent, readable project memory for Claude Code. Decisions, lessons, goals and current state live as small Markdown records in your repository, and Claude reads three files generated from them at the start of every session. No cloud sync, no database, nothing to install beyond the plugin.

> **3.0: memory that can't quietly go stale.**
> - **Records, not hand-kept files.** Each decision, lesson and goal is its own file under `diary/records/`. The three diary files you read are generated from them, so they never drift from the source.
> - **An override can't disappear.** When a rule may no longer hold and nobody has settled it, it becomes an open row in the **override queue**. Every open row is named whenever a session starts, resumes or is compacted, and shown first at every `/startup`, until you settle or dismiss it.
> - **Local scope.** In Hybrid and Private modes, what stays on this machine is decided by git's ignore rules, and a check makes sure nothing local reaches a tracked file.
> - **One small tool, standard library only.** `memtoad` checks, renders, packs and upgrades. It needs Python 3.9 or later; macOS's own `python3` is enough.
> - **Upgrading from 1.x or 2.0?** Run [`/upgrade`](#from-1x-or-20). It says what it will do, then leaves a clean 3.0 install.
>
> **3.1:** `/committer` now makes the commit: capture if needed, then check, render, stage and commit. In a project set up with 3.0, run `/upgrade` once to bring the Project Memory section of `CLAUDE.md` up to date.
>
> **3.2: no conversation in git.** `/committer` stages the diary by name, so a notes file left in `diary/` stays out of the commit, and `check` reports it. Every AI assistant file a project holds gets an answer in `.gitignore`, once: `check` asks about each one no rule covers, in Shared only those that may hold a conversation, and `/committer` writes your answer, ignore or keep. In Hybrid and Private, bootstrap ignores the files that hold conversations and machine settings from the start, and `/upgrade` adds those rules to a project set up earlier and runs the same questions as a one-time audit. See [Tracking modes](#tracking-modes).
>
> **3.2.1:** `/upgrade`'s independent comparison now reads a 2.0 heading's date where the migration does, right after the author's slug, so a heading with a later dated note, such as `(July 2026) — SUPERSEDED (August 6, 2026)`, no longer stops the upgrade.
>
> **3.3: open rows reach every session.** Sessions often run for days without `/startup`, so open rows went unseen. A hook now names each open row whenever a session starts, resumes or is compacted, and tells Claude to offer to settle them before other work (after a compaction, at the next natural break); with none open it says nothing. The miss log is retired: session-historian no longer offers miss lines, and what to build next is decided by a read-only [inspection of real use](#measuring-real-use) you ask for. A Private project that keeps memtoad hidden from git through `.git/info/exclude` gets its assistant-file rules and answers there, never in `.gitignore`.

---

## What it is

Memtoad gives Claude persistent project memory across sessions without depending on provider-side memory features, external storage, or complex tooling. It keeps:

- **What's happening now:** current state, recent sessions, and the project's purpose and objectives
- **Why things are the way they are:** architectural decisions with their reasoning
- **What to never repeat:** anti-patterns and hard-won lessons

Entries are never deleted. One that stops applying is superseded by a newer record or retired with a reason, so the diary stays trustworthy while still showing what was tried and what didn't work.

### Design philosophy

Claude already has access to your code, your git history, and your file system. What it cannot reconstruct from those sources is the *narrative arc* of the project: the design choices that weren't obvious, the failure modes you discovered the hard way, the deferred work and why it was deferred.

Memtoad fills exactly that gap. The diary is not a substitute for git history, inline comments, or documentation. It supplements them by capturing context that wouldn't survive in any of those places.

The failure that matters most is a rule that quietly stopped being true. 2.0 labelled entries `superseded` or `retired` when someone noticed. 3.0 makes sure that once anyone notices, through capture, a review or the owner's word, the finding can't be lost: it is settled in the records or stays on the list shown at every start.

### Why named Memtoad

The name is a portmanteau of *Memento* and *Toad*. Memento — the film — encodes memory into persistent physical artifacts (tattoos, polaroids, notes) because short-term recall can't be trusted across sessions. Toad — from Arnold Lobel's *Frog and Toad* — is the deliberate one: the list-maker, the keeper of plans, the character who writes things down so he doesn't forget. Frog improvises. Toad remembers.

Claude is Frog. The diary is Toad's list.

---

## Installation

Memtoad is a Claude Code plugin, distributed via its own marketplace manifest (`.claude-plugin/marketplace.json`). Install it once and it's available in every project:

```
/plugin marketplace add humantypo/memtoad
/plugin install memtoad@memtoad
```

The skills run the `memtoad` tool straight from the plugin (`python3 -I <plugin>/memtoad/run.py`), so nothing is installed per project. They need `python3` 3.9 or later, and git.

To update an installed plugin: `claude plugin marketplace update memtoad`, then `claude plugin update memtoad@memtoad`, then restart Claude Code. Installed plugins are pinned copies, so a new version doesn't reach them on its own. The plugin applies to every project on the machine: after updating, run `/upgrade` once in each project, as in [Upgrading a project](#upgrading-a-project).

### Set up a new project

Open Claude Code in the project directory and run:

```
/bootstrap
```

It asks which tracking mode you want and writes the `.gitignore` rule first, then creates `diary/` and a first `state.md`, and checks the mode with git. It reads the project's docs and git log, and asks you about purpose and objectives, current state, decisions and lessons, one question at a time, writing only what you approve. In Hybrid and Private it also ignores the AI assistant files that may hold a conversation, and it asks once about any other assistant file the project already holds. It finishes by adding a Project Memory section to `CLAUDE.md`. Commit `.gitignore` together with `diary/` in the first commit.

### Upgrading a project

After updating the plugin (above), restart Claude Code and run **`/upgrade`** once in each project. It always shows what it will do first, and changes nothing until you agree. Run it again any time: it says what, if anything, is left.

#### From 3.x

In a project already on 3.0 or later, `/upgrade`:

- brings the Project Memory section of `CLAUDE.md` up to date when a later version reworded it. A section you've edited by hand is left for you;
- in Hybrid and Private, adds the `.gitignore` rules for AI assistant files that may hold a conversation (from 3.2). It leaves out a file git tracks, one you chose to keep, and one a rule of yours already covers;
- runs the privacy audit: it asks once about each assistant file or directory the project holds that no rule in `.gitignore` answers, and writes your answer, ignore or keep (see [Tracking modes](#tracking-modes)). It runs even when there is nothing else to do;
- commits what changed, through `/committer`.

#### From 1.x or 2.0

The 3.0 skills read records only. In a project with a 1.x or 2.0 diary they say so and stop, so upgrade first:

1. In the project, run **`/upgrade`**. It runs `memtoad upgrade`, which changes nothing at first: it migrates the diary into a scratch directory, checks the result twice (its own check, and an independent comparison that shares no code with it), and lists what it will create, delete and edit, what it leaves for you, and anything that stops it.
2. Deal with anything that stops it:
   - **Uncommitted changes** to a file it will replace: commit them, so git keeps the originals.
   - **Enhanced memory** (a 2.0 store in `diary/memstore/`): the full text of compacted entries is only in the store. The skill runs `check-pointers` and `export` with the memstore command named in `CLAUDE.md`, once you agree, and passes the export to the upgrade. That is memstore's last job.
   - **Store rows that aren't diary entries** (from a project's own memstore source): 3.0 doesn't migrate them. The store is deleted only if you say so (`--drop-store`); git history, the export and the backup still hold them.
   - **A migration error** (a duplicate slug, an entry without one, a malformed label): fix it in the 2.0 diary, with your approval line by line.
3. Agree, and it does it. Every file it changes or deletes is first copied to a backup outside the project (`~/.memtoad/backups/<project>-<time>/`, with the migration report). It writes the records, checks them again in place, deletes the 2.0 diary files and store and what 1.x left behind (the installer's skill copies, `MEMTOAD_INIT.md`, the old hook's `historian_state.json`), updates `.gitignore`, the Project Memory section of `CLAUDE.md` and `.gitattributes`, renders the views and runs `memtoad check`. If anything fails, every byte goes back.
4. **The privacy audit,** as for 3.x. In Hybrid and Private, step 3 has already added the `.gitignore` rules for AI assistant files that may hold a conversation; then it asks once about each assistant file the project holds that no rule answers.
5. Everything it changed goes in **one commit**: it offers to make it then, staging exactly what it changed and committing through `/committer`. In Hybrid and Private, a clone made before the new `.gitignore` is committed would track what this machine keeps local.

Run again, it says what is left for you (an old skill copy you edited, a `CLAUDE.md` section you rewrote, files that still call memstore) or not yet committed.

What changes in how you work:
- **`/tidy` is gone.** Its job is now capture at session end plus the override queue at startup.
- **Enhanced memory is gone.** Records replace the Index-plus-digests files: a principle shows in full at every start, and any other entry is one Index line, one file away. The memstore package and chromadb can be removed from the project's environment once nothing else uses them.
- **The commit hook** no longer needs a diary change in every code commit. It denies a commit only while a diary change git tracks is left unstaged.
- Entries 2.0 read in full at startup become `principle`; compacted ones become `detail`. Undated 2.0 entries stay undated: dates are never invented. Without a store, an entry's id is its heading's leading slug even when text follows the date (`## some-rule (July 2026) (→ ADR-0001)` becomes `some-rule`), since that is the slug cross-references use. Text that sat outside any entry is kept word for word in a `carried` record until you sort it.

**If you have a list of overrides** found by reading the diary (rules a later entry changed without saying so, or 2.0's "Possible supersession, not applied" lines), pass it as `--seeds <file>`: a JSON list of `{file, quote, found_by, subject, by}`. Each becomes an open row. Without it, no rows are opened.

---

## How it works

### Records

Each entry is a Markdown file with strict JSON front matter between `---` lines:

```
---
{
  "date": "2026-10-11",
  "id": "retry-policy-is-exponential-backoff",
  "index": "Retries use exponential backoff",
  "kind": "decision",
  "level": "principle"
}
---
## retry-policy-is-exponential-backoff (October 11, 2026)

The rule, the reason, the exact names, the prohibitions.
```

| Kind | Where | What |
|---|---|---|
| `decision`, `lesson` | `decisions/`, `lessons/` | a rule and its reason. `level` is `principle` (shown in full at every start) or `detail` (one Index line) |
| `purpose`, `objective`, `non-goal` | `goals/` | what the project is for and is working towards. Objectives have a `status`: `planned`, `in progress`, `done` or `dropped` |
| `state` | `state.md` | the Arc, Current State and Most Recent Sessions |
| `carried` | `carried/` | text from a 1.x or 2.0 diary that wasn't part of any entry, kept word for word |

- **`revisit`** (decisions and non-goals): an optional date. `queue list --date` flags the entry as due for another look; it never retires it.
- **Whether an entry applies has no status word.** It is in force unless another record lists it in `supersedes`, or it has `retired: {"date", "reason"}`.
- **A narrowed rule is restated, not patched.** The new record states the complete current rule, including what still holds, and supersedes the old one. Nobody has to compose an old rule with its amendments.
- Ids are kebab-case slugs, unique across the diary and never reused. Cross-references are written `(→ slug)`.
- `memtoad check` validates every record: the schema, ids, `supersedes` targets, reasons, and the scope rules.

### The views

`memtoad render` generates three files from the records. **Never edit them;** edit the records.

- **`diary/architectural_decisions.md`** and **`diary/lessons_learned.md`:** principles in force with their full text; an Index line, with a link to its record, for every other entry in force; then "No longer in force", each with its successor or reason.
- **The session view** (`diary/session_context.md`, or `diary/local/session_context.md` in Hybrid and Private): purpose, objectives with their status and any proposed change, non-goals, goals no longer in force, then the state record.

Each view ends with any carried text from a 1.x or 2.0 diary not yet sorted.

A manifest records what was rendered. A view someone edited by hand is never overwritten silently: render shows the difference, and you put the edit in the record or take the fresh render (`--take`). A file render didn't write is never overwritten at all.

### Tracking modes

| Mode | Tracked (`diary/records/`) | On this machine only (`diary/local/`) | `.gitignore` |
|---|---|---|---|
| **Shared** | everything | — | `# diary/ is fully tracked` |
| **Hybrid** | decisions, lessons, goals | `state.md`, the session view, session notes | `diary/local/` |
| **Private** | — | everything | `diary/` and `CLAUDE.md` |

The mode comes from git's ignore rules, not a setting, so a fresh clone gets it right. Tracked views read only tracked records, a tracked queue row never quotes local text, and in Hybrid and Private `check` warns while the `.gitignore` rule isn't staged.

`check` also looks at what a commit could pick up beside the diary, and prints the `git add` line that stages the diary by name:

- **A file in `diary/` that isn't the diary's** (a notes file, say) is an error while git would track it, and a warning once git does. Move it out of `diary/`, or ignore it. In Private git ignores all of `diary/`.
- **Every AI assistant file the project holds gets an answer in `.gitignore`, once.** Some hold a whole conversation, this machine's settings or what a browser tool saw: `.claude/settings.local.json`, `CLAUDE.local.md`, aider's `.aider.chat.history.md` and `.aider.input.history`, SpecStory's `.specstory/` and `.playwright-mcp/`. In Hybrid and Private, bootstrap and `/upgrade` ignore these. Others are assistant directories and settings a team may share on purpose: `.claude/`, `.cursor/`, `.gemini/`, `.grok/`, `.codex/`, `.windsurf/`, `.continue/`, `.roo/`, `.kiro/`, `.amazonq/`, `.junie/`, `.cursorrules`, `.clinerules` and `.mcp.json`. For each one the project holds that no rule in the repository's `.gitignore` answers, `check` prints an `ask:` line: in Hybrid and Private for all of them, in Shared only for those that may hold a conversation, as a possible privacy leak. `/committer`, bootstrap and `/upgrade` ask you: **ignore it**, which adds the entry to `.gitignore` (and untracks it if git tracks it), or **keep it in git**, which adds `!entry`. Either way the answer is written once and not asked again; a rule only in `.git/info/exclude` or a global ignore file protects one machine, so it doesn't count. In Hybrid and Private, a conversation file git tracks without a `!` rule is an error; one only in the last commit is a warning. Earlier commits keep whatever they held; only rewriting history removes it. Instruction files at the root (`CLAUDE.md`, `AGENTS.md`) aren't asked about: they carry the project's direction, and in Hybrid `CLAUDE.md` holds the Project Memory section.
- **Private, hidden.** Some projects keep memtoad out of git entirely: `diary/`, `CLAUDE.md` and `.claude/` are ignored through `.git/info/exclude`, because even a `.gitignore` line would tell others private notes are kept. `check` recognises this when the diary's rule is in `.git/info/exclude`, says memtoad is hidden (a clone has none of these rules, so set them up again after cloning) and doesn't warn about it. There, a rule in `.git/info/exclude` answers an assistant-file question, and `/upgrade` and `/committer` write the assistant rules and your answers to `.git/info/exclude`, never to `.gitignore`.

Only the `check` command looks at these. `render`, the queue and `upgrade` aren't held up by them.

### The override queue

`queue.json` (one per scope) holds one row per finding that a rule may no longer hold as written: which record (`subject`), what overrides it (`by`), the `evidence` quoted from a record or in the owner's own words, and who found it (`capture`, `owner`, `review`, `migration`, ...).

- **Every session hears about them.** A hook names each open row, one line each, whenever a session starts, resumes, is cleared or is compacted, and tells Claude to offer to settle them before other work. Sessions often run for days without `/startup`, and a row nobody sees is never settled. With no open row it prints nothing.
- **`/startup` shows every open row first,** with its evidence and actions, before the briefing, and offers to work them one at a time. Leaving one open is always an option.
- **You decide each row;** the tool carries the decision out, changing the record and the row together:
  - `supersede`: an existing record states the whole current rule instead;
  - `restate`: Claude drafts the complete current rule as a new record, you approve it, and it supersedes the subject;
  - `retire`: it no longer applies, with your reason;
  - `dismiss`: not an override, with your reason. It stays dismissed.
- Rows are never deleted.

### Measuring real use

What to build next is decided by a **read-only inspection** of projects that use memtoad, run when you ask for one and before any deferred feature is built. Claude reads each project's git history, queue, Claude Code transcripts and auto-memory, writes nothing in the project, and reports counts and one-line paraphrases: how many sessions each row was open and how it was settled, which overrides were settled on the spot, written only in prose or missed, and where stale memory misled a session. The design describes the procedure (§4.9). It replaced the miss log (`misses.md`), which depended on each session noticing and asking, and recorded almost nothing; a `misses.md` from an earlier version is left where it is and no longer written.

### The review pack

`memtoad pack --at <commit> --out <file>` writes one self-contained file from the tracked records at a commit, for a reviewer: open rows, dismissed rows whose subject is still in force, goals and state, and the full text of every record in force.

### The `memtoad` tool

Standard library only, Python 3.9+. The skills run it as `python3 -I <plugin>/memtoad/run.py <command>`; `-I` keeps a project's own modules from shadowing it.

| Command | What it does |
|---|---|
| `check` | validate records, queues, the mode and the scope rules; print the `git add` line that stages the diary by name, and an `ask:` line for each AI assistant file `.gitignore` doesn't answer yet; writes nothing |
| `render [--take PATH] [--dry-run]` | write the views from the records |
| `queue list [--date YYYY-MM-DD] [--brief]` | open rows with their actions, status proposals, and what is due for another look; `--brief` gives one line per open row and nothing when none is open, for the session-start hook (`--after-compaction` drops the request to stop the task in hand) |
| `queue add --found-by ... --evidence ...` | open a row |
| `queue supersede / restate / retire / name / dismiss <row>` | carry out the owner's decision on a row |
| `pack --at COMMIT --out FILE` | the review pack |
| `migrate --out DIR --date YYYY-MM-DD [--export FILE] [--seeds FILE]` | migrate a 2.0 diary into a scratch directory, verified; writes nothing into the diary |
| `upgrade [--yes] [--export FILE] [--seeds FILE] [--drop-store] [--backup DIR] [--date YYYY-MM-DD]` | turn a 1.x or 2.0 install into a clean 3.0 one, or bring a 3.x install up to date (the Project Memory section, the assistant-file rules); without `--yes` it only says what it would do |

---

## The skills

### `bootstrap` — sets up a project

Run once in a new project. It sets up 3.0 records, and changes nothing in a project with a 1.x or 2.0 diary (that is `/upgrade`).

1. **Asks which files git tracks** (Shared, Hybrid or Private) and writes the `.gitignore` rule before creating anything.
2. **Writes a first `state.md`** and checks with git that the mode is the one you chose. In Hybrid and Private it also ignores the AI assistant files that may hold a conversation, and it asks once about any other assistant file the project holds.
3. **Inspects** the docs, manifest and git log, then **asks**, one question at a time, about purpose and objectives, state, decisions and lessons. It writes only what you approve, and asks which decisions and lessons are principles.
4. **Writes the records and renders the views.**
5. **Points other memory at the diary:** the Project Memory section in `CLAUDE.md` (and `AGENTS.md`, if there is one) says the diary wins where other memory disagrees; and, only if you agree, one entry in Claude's auto-memory.

**File**: `skills/bootstrap/SKILL.md`. **When**: once, after installing the plugin. Re-running it fills in what is missing.

### `upgrade` — moves an install to the current version

Runs `memtoad upgrade` as described in [Upgrading a project](#upgrading-a-project): the plan first, the store export if there is one, your go-ahead, then the upgrade, the privacy audit and the one commit it needs. In a project already on 3.x it brings the Project Memory section and the assistant-file rules up to date, and runs the privacy audit even when there is nothing else to do.

**File**: `skills/upgrade/SKILL.md`. **When**: once per project, after updating the plugin.

### `startup` — loads the diary at session start

Runs inline: `memtoad check` (it offers to answer any one-time `.gitignore` question about AI assistant files, or leaves them for `/committer`), then `memtoad queue list`, which shows **every open row** first, with its actions, then status proposals and anything due for another look. Then it reads the three views and gives a concise briefing: current state, objectives, open questions, and the rules that bear on what you're about to do. A rule with an open row is treated as in doubt. It offers to work the open rows one at a time; you decide each.

**File**: `skills/startup/SKILL.md`. **When**: at the start of any non-trivial session.

### `session-historian` — records the session

Runs inline, because the main conversation already has the session's context.

- **New decisions and lessons** as records, only when something genuinely new was decided or learned, with the reason. A record that replaces another takes its level; anything else is `detail` unless you call it a principle.
- **Capture:** for every record the session added or changed, it asks whether it replaces, retires or narrows another. What is clear is settled in the records. What isn't becomes an open row (`memtoad queue add`), never a note in prose. An override you mention in passing becomes a row with your words.
- **Objectives:** it proposes a status change; it sets one only on your word.
- **`state.md`:** the Arc when a milestone finishes, Current State, and notes for today and the session before. In Hybrid, anything private goes only in `state.md`.
- Then `check` and `render`.

It never writes per-file change lists, "Status: COMPLETE" announcements, verification steps, or anything git already holds.

**File**: `skills/session-historian/SKILL.md`. **When**: at the end of any significant session.

### `committer` — commits the work with its diary

Runs inline. If session-historian hasn't run since the work being committed, it runs it; running `/committer` is the request. Then `memtoad check`: before anything else it asks you about each `ask:` line, ignore or keep, and writes the answer to `.gitignore` for this commit. Then `memtoad render`, and it stages the diary by name with the `git add` line `check` prints (`records/` and the views, never all of `diary/`); an unstaged `.gitignore` rule goes in the commit too. If you've staged the work, that is what it commits; if not, it lists the changed files and asks which go in, and never runs `git add -A`. It writes the message from the diff and what capture recorded, commits, and doesn't push. A project with its own committer skill can still hand its diary step to this one: run that way, it stops after staging the diary, and the project's skill reviews and commits. An older `CLAUDE.md` line saying `/committer` doesn't commit gets pointed out, with one question.

**File**: `skills/committer/SKILL.md`. **When**: to commit, after tests pass.

### The commit hook

A `CLAUDE.md` instruction to run `/committer` is easy to skip, and a commit made some other way skips the diary, so the plugin ships a hook (`hooks/check-diary-staged.sh`, `PreToolUse` on `Bash`) that registers for every project with the plugin installed. On `git commit` it passes when the project has no `diary/`, when only documentation is staged, or when git ignores the whole diary (Private). With 3.0 records it denies a commit only while a change to `diary/records/` or a view is left unstaged, pointing to `/committer`. It looks at the same paths `/committer` stages: a stray file elsewhere in `diary/` is `check`'s to report, not a reason to deny every commit. In a 1.x or 2.0 diary it points to `/upgrade` instead; staging `diary/` by hand still lets that commit through.

### The session-start hook

`/startup` shows the override queue, but in real projects sessions run for days across compactions and rarely start with it, so open rows went unseen. The plugin's second hook (`hooks/show-open-rows.sh`, `SessionStart`) runs whenever a session starts, resumes, is cleared, is compacted or is forked. It runs `memtoad queue list --brief` in the project and puts its lines in Claude's context: each open row with the rule that may no longer hold and what may override it, and an instruction not to treat those rules as in force and to offer to settle the rows before other work. After a compaction it names them again without asking Claude to stop the task in hand: the offer waits for the next natural break, and a row you chose to leave open isn't asked about again that session. It prints nothing when the project has no 3.x diary, when `python3` is missing or older than 3.9, or when no row is open, and it never blocks a session. A broken diary still shows the rows it can read, and if the tool fails outright the hook says the queue couldn't be read, never nothing.

### `grill-me` — interrogates a plan using project context

Reads the views and the open rows first, and names in a sentence or two the decisions and lessons that bear on the task, so you can correct a misreading before it starts. A rule with an open row is raised as a question, not a constraint; an entry no longer in force only when the plan would repeat what it records as not having worked. Then it interviews you with `AskUserQuestion`, one question at a time, with 2–4 concrete options, until every branch of the plan is resolved.

**File**: `skills/grill-me/SKILL.md`. **When**: before a significant feature, or when you say "grill me".

### `context-capture` — checkpoints work in progress

Runs inline and updates `state.md` with what is in progress, just completed and next, then renders. It writes no records and no rows. Use it before context is compressed or when switching tasks.

**File**: `skills/context-capture/SKILL.md`.

### `skill-inventory` — audits every visible skill

Spawns a subagent to sweep the environment for skills: this project's own, those from installed plugins (resolved via `~/.claude/plugins/installed_plugins.json` and their cached `skills/*/SKILL.md` files), and provider built-ins with no backing file (`/compact`, `/clear`, ...). It runs as a spawn because it is a cold filesystem sweep unrelated to the conversation.

It classifies each as **local**, **plugin** (with name, version, commit, and whether the marketplace has moved on) or **built-in**, and reports an inventory table, what's new since the last run, overlapping skills, gaps against a software-lifecycle checklist, hard and soft stops, each skill's tool footprint, which skills invoke which, and staleness. It keeps first- and last-seen dates per skill in a `skill_inventory_state.json` under `~/.claude/projects/`, per machine on purpose.

**File**: `skills/skill-inventory/SKILL.md`. **When**: on demand.

### `list` — shows available commands

**File**: `skills/list/SKILL.md`.

### Command wrappers

Each skill has a thin wrapper in `commands/` that exposes it as a slash command.

| Command | What it does |
|---|---|
| `/bootstrap` | Set up 3.0 records for this project and write the first ones |
| `/upgrade` | Move a 1.x or 2.0 install to a clean 3.0 one; says what it will do first |
| `/startup` | Load project context, the override queue first |
| `/session-historian` | Record the session's decisions, lessons, rows and state |
| `/committer` | Capture if needed, then check, render, stage and commit |
| `/grill-me` | Stress-test a plan with diary-informed questions |
| `/context-capture` | Checkpoint work in progress to `state.md` |
| `/skill-inventory` | Audit all visible skills — local, plugin, built-in |
| `/list` | Show all available Memtoad commands |

---

## CLAUDE.md integration

Bootstrap and upgrade put this section at the top of the project's `CLAUDE.md`. In Hybrid and Private the first link is `diary/local/session_context.md`; in Hybrid it adds "(on this machine; after cloning, run `/bootstrap`)".

```markdown
## Project Memory
<!-- memtoad:version:5 -->
- [diary/session_context.md](diary/session_context.md) — goals and current state
- [diary/architectural_decisions.md](diary/architectural_decisions.md) — decisions in force
- [diary/lessons_learned.md](diary/lessons_learned.md) — lessons in force

Project rules and status live in `diary/`; where other memory disagrees, the diary wins. These files are generated from records: never edit them. Run `/startup` at the start of a session and `/committer` to commit. A plugin hook denies `git commit` while a diary change git tracks is unstaged.
```

The version marker lets a later version recognise and replace the section. A section you've edited is left alone and reported.

---

## File structure

```
memtoad/                              (this repository)
├── .claude-plugin/
│   ├── plugin.json                   # plugin manifest
│   └── marketplace.json              # marketplace manifest (for /plugin marketplace add)
├── hooks/
│   ├── hooks.json                    # registers the hooks below
│   ├── check-diary-staged.sh         # PreToolUse: the commit hook
│   └── show-open-rows.sh             # SessionStart: names the open rows
├── skills/
│   ├── bootstrap/SKILL.md            # sets up 3.0 records for a project
│   ├── upgrade/SKILL.md              # moves an install to the current version, with a privacy audit
│   ├── startup/SKILL.md              # the override queue first, then the views and a briefing
│   ├── session-historian/SKILL.md    # records, capture, rows, state
│   ├── committer/SKILL.md            # capture, check, render, stage and commit
│   ├── grill-me/SKILL.md             # plan interrogator
│   ├── context-capture/SKILL.md      # work-in-progress checkpoint
│   ├── skill-inventory/SKILL.md      # skill and plugin audit
│   └── list/SKILL.md                 # lists the commands
├── commands/                         # one thin wrapper per skill
├── memtoad/                          # the records tool (standard library only, Python 3.9+)
│   ├── run.py                        # runs the tool from the plugin, nothing installed
│   ├── compare_migration.py          # checks a migrated tree against its 2.0 diary, sharing no code with the tool; upgrade runs it
│   ├── src/memtoad/                  # formats and check, the scope rules, render, queue, pack, migrate, upgrade
│   └── tests/                        # python3 -m unittest discover -s memtoad/tests
├── memstore/                         # the 2.0 enhanced-memory package, kept for exporting a 2.0 store at upgrade
├── docs/                             # the 3.0 design, its history, and cross-model review runs
└── diary/                            # this repository's own diary
```

In a project:

```
diary/
├── architectural_decisions.md        # generated view
├── lessons_learned.md                # generated view
├── session_context.md                # generated view (Shared; in local/ otherwise)
├── records/                          # tracked: decisions/, lessons/, goals/, carried/, queue.json, .render-manifest.json;
│                                     #   in Shared also state.md
└── local/                            # Hybrid and Private, ignored by git: state.md, the session view, queue.json,
                                      #   .render-manifest.json; in Private also every record directory
```

---

## memstore (2.0 enhanced memory)

`memstore/` is the package behind 2.0's optional enhanced memory: a chroma database, tracked in git under `diary/memstore/`, holding the full text of compacted entries. 3.0 doesn't use it. Its one remaining job is `export`, which `/upgrade` needs to move a store-backed 2.0 diary to records; you can also keep it for your own search of an old store.

```
pip install "memstore @ git+https://github.com/humantypo/memtoad.git@v2.0.1#subdirectory=memstore"
python -m memstore check-pointers
python -m memstore export --out /tmp/store.jsonl
```

memstore opens a store only with a chromadb release that keeps the store's on-disk format, read from the store's own `migrations` table before chromadb touches it; it refuses one that would migrate the store. Its other commands (`index`, `get`, `search`, `ingest`, `compact`, `set-label`, `restore`, `upgrade-store`, `status`, `import`, `reindex`) are as in 2.0. Tests: `python -m pytest memstore/tests`.

---

## Design principles

These constrain how the system evolves. If you fork or extend it, respect them.

**Supplement, don't duplicate.** The diary captures what git history and code cannot: the narrative arc and the non-obvious why. Implementation details belong in the code; timelines belong in the git log.

**Records are the source; views are generated.** One place to write, so nothing drifts. A generated view is never edited, and an edit someone makes anyway is never lost silently.

**No known override can disappear.** A finding is settled in the records, dismissed with the owner's reason, or an open row shown at every start. Rows are never deleted.

**The owner decides; the tool carries it out.** Claude drafts, proposes and asks. It never settles a row, writes a goal, or invents a reason, a date or a status on its own. The tool changes a record and its row together, or not at all.

**Label, don't delete.** An entry that stops being true is superseded or retired, and keeps its text. What was tried and why it stopped working is half of what the diary is for.

**Restate, don't patch.** A narrowed rule gets a new record with the complete current rule, so a reader never has to compose an old rule with its amendments.

**Git decides what is shared.** The tracking mode comes from git's ignore rules, and nothing local may reach a tracked file. Shared state, such as the queue, lives in git, not in per-machine files.

**No conversation in git.** Tracked records hold rules and their reasons, not the conversation that produced them. Files an AI assistant writes that may hold a conversation are asked about until `.gitignore` answers them, once, in every mode; in Hybrid and Private they are ignored from the start. The diary is staged by name, so nothing else in `diary/` rides along.

**A session log, not a journal.** The state record holds the current session and the one before it, plus work in flight. Where the project has been lives in its Arc, its records and git.

**Inline, not spawned, except skill-inventory.** The skills that read or write the diary run in the main conversation, which has the context and can ask the owner. Skill-inventory spawns for a cold sweep unrelated to the conversation.

**Commit with the code, not after.** `/committer` commits the diary with the work, and a hook denies any other commit that leaves a diary change behind. Don't put the commit hash in the diary; git holds it.

**Slugs, not numbers.** `(→ null-key-defers-failure)` tells you what it is; `(→ Lesson 228)` tells you nothing.

**Plugin, not installed.** Skills and the tool ship with the plugin, so improving Memtoad is one update for every project. Only `diary/` is per project.

The full design, its history and the rejected alternatives are in [docs/memtoad-3.0-design.md](docs/memtoad-3.0-design.md) and [docs/memtoad-3.0-design-history.md](docs/memtoad-3.0-design-history.md).
