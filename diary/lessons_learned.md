# Lessons Learned

Generated from `diary/records/`; edit the records.

# Principles in force

## a-precondition-must-survive-the-steps-before-it (December 2, 2026)

**Rule**: When a tool tells the user to do something before running it, run that step on real data and then the tool, and check that the step doesn't trip the tool's own preconditions.

**Why**: `memtoad upgrade` asks for a `memstore export` first, and refuses while a file it will replace has uncommitted changes. Opening the store to export it rewrites `chroma.sqlite3`, which git tracks, so every real upgrade would have stopped on the export it had just asked for. The fixtures' store was a plain file that nothing opened; only a run on copies of real projects showed it. See also → a-check-must-not-block-its-own-remedy.

## a-check-must-not-block-its-own-remedy (December 1, 2026)

**Rule**: Before making a check an error that stops other actions, ask what legitimate edit can turn it on, and whether the action that clears it is one of those it stops. If so, check when the data is written, and only warn later.

**Why**: `memtoad check` made an open row's evidence an error unless a record held it verbatim, and every queue action requires a clean check. Correcting a typo in the quoted record therefore stopped every action, including the one that settles the row, and stopped rendering too. The rule had passed six steps of reviews and deliberate breaks, which test that a rule fires, not that people can get out of it.

## protection-in-an-uncommitted-file-is-local (December 1, 2026)

**Rule**: When a safety property rests on a file that travels with the repository, check that the file is committed or staged, not only that it works on this machine.

**Why**: the 3.0 tracking mode is read from `.gitignore`, so that a fresh clone gets it. Bootstrap wrote the rule, `check` confirmed it, and committer staged only `diary/`, so the rule itself was left behind. Every check passed on this machine, and the clone would have read as Shared and tracked private state. A trial agent found it by looking at what was left unstaged. See also → ignored-directories-cannot-carry-state.

## test-the-checker-by-damaging-what-it-checks (December 1, 2026)

**Rule**: Before trusting a checker's "no differences", run it on copies damaged in every way it claims to catch. When it does report a difference, look at both readings before deciding which side is wrong.

**Why**: the independent migration comparison was written to keep the migrator honest. Run on real data, it reported 59 wrong dates, and the migrator was right: the checker misread a nested parenthesis. Run on damaged copies, it missed a lost line that another file happened to repeat. Trusted as first written, it would have raised a false alarm and passed a real loss.

## checking-existing-files-misses-new-ones (November 30, 2026)

**Rule**: A safety check that walks the files on disk says nothing about a file the next step creates. Any code that writes a new file must ask the same question about the path it is about to write, before writing it.

**Why**: `memtoad check` verifies with git that every file under `local/` is ignored, and the renderer ran `check` first. But the session view didn't exist yet. With an ignore rule that negated that one path, `check` passed and the renderer then wrote private state into a file git would commit. The sentinel test missed it because its ignore rule had no negation; a review found it.

## commands-in-skills-need-literal-quoting (November 30, 2026)

**Rule**: When a skill shows a command that takes free text, show it in single quotes and say how to write an apostrophe (`'\''`). Test it once with real text that holds backticks, `$` and an apostrophe.

**Why**: the skills showed `--evidence "<quote>"`. This diary's own entries are full of backticks, which a shell runs inside double quotes. The evidence check would have refused the mangled quote, but only after the commands in it had run; owners' words and reasons have no such check. Two trials missed it, because the fixtures held no backticks.

## failures-must-not-read-as-the-permissive-answer (November 30, 2026)

**Rule**: When a command's exit code answers a safety question, name every code that counts as an answer and raise on the rest. Test it with a real failure, not only a mocked one.

**Why**: `git check-ignore` exits 0 for ignored, 1 for not ignored and 128 when it failed. `memtoad migrate` treated everything except 0 as "not ignored, so tracked", so a git failure would have put a Hybrid diary's private text into tracked records. After the fix, tests that mocked the failure still passed with the exit-code check removed; only tests with a corrupt index and a refused path caught that.

## hole-finding-reviews-add-machinery (November 30, 2026)

**Rule**: Reviews that only ask "what is wrong or missing?" make a design grow every time. At fixed points, review for cuts as well: list each mechanism with its cost and whether the failure it guards against has ever happened. Review the proposed cuts as hard as the features.

**Why**: six build steps each ended in a review that found real holes, and every fix added rules; nobody asked what could go until the owner did. The complexity review then cut about a quarter of the design. But three of the author's own simplifications were unsafe (no seed list, one shared queue, a merged verification), and only outside reviewers caught them. The author's estimate of the saving was also about double the real one.

## ignored-directories-cannot-carry-state (November 30, 2026)

**Rule**: Never derive a setting from the presence of a gitignored file or directory. A fresh clone doesn't have it, so the clone reads as the opposite setting. Derive it from something that is committed, such as the ignore rule itself.

**Why**: the 3.0 design derived the tracking mode from which of `records/` and `local/` exist. In Hybrid, `local/` is ignored, so a teammate's clone holds only `records/` and reads as Shared. The next session would then have written private state into a tracked file. Every test passed, because each built both directories by hand; only cloning a real repository showed it.

## mutation-results-need-a-passing-baseline (November 30, 2026)

**Rule**: Before trusting a mutation run, show that the unmutated code passes in the same harness, for instance with a mutant that changes nothing and must survive. "Every mutant was caught" is also what a broken harness reports.

**Why**: the step 6 run reported 0 survivors of 43 while the unmutated package was failing 16 of its own tests, because a patch had doubled the backslashes in a regex. Every mutant "failed" for that reason. It was noticed only because the test run printed in the same command; a harness run on its own would have looked perfect.

## test-the-steady-state (November 30, 2026)

**Rule**: Test a workflow from the state it leaves behind, not only from a fresh start: run it, commit everything, and run it again with nothing to do.

**Why**: the 3.0 committer and the commit hook were tested together in all three modes, and passed. Each run began from a newly migrated, untracked tree, so there was always something to stage. On a second commit in a Shared project, committer had nothing to stage, and the hook denied the commit and said to run committer. A review found it; the pilot would have hit it on the first day.

## trial-a-skill-with-a-fresh-agent (November 30, 2026)

**Rule**: Before shipping a skill's text, have an agent that hasn't seen the conversation follow it in a throwaway project, with a made-up session that includes the awkward cases, and ask it where it had to guess. Fix what could do harm, and leave the rest.

**Why**: 214 tests and every deliberate break passed, and the first trial still showed that following the text literally demoted a principle to a one-line entry. The second showed that a command's default would have retired a rule in favour of an unrelated lesson. Both were in the gap between correct code and a reader's reasonable choice, which no unit test covers.

## escape-sequences-can-land-as-literal-characters (November 29, 2026)

**Rule**: After writing code that names an invisible character by its escape (`\ufeff`, zero-width spaces, `\u00a0`), grep the file for the escape text itself. If it isn't there, the character was written literally; replace it with the escape.

**Why**: in memtoad's `fmt.py`, `text.startswith("\ufeff")` was written as a literal byte-order mark between the quotes. The code worked, and the tests for rejecting a BOM passed, so nothing failed. But the check was invisible in the editor and in diffs, and a later edit could delete or retype it without anyone seeing. It was found only because `grep -n ufeff` returned nothing.

## git-reports-resolved-paths (November 29, 2026)

**Rule**: Before comparing or relativising a path against one git printed (`rev-parse --show-toplevel`), pass both through `realpath`. git resolves symlinks, and `abspath` doesn't.

**Why**: on macOS the temp directory is under `/var`, a symlink to `/private/var`. `memtoad migrate` computed each carried record's `source` with `relpath(abspath(file), toplevel)` and got `../../../../var/folders/…/diary/session_context.md` instead of `diary/session_context.md`. That is a wrong, machine-specific path written into a tracked record. Nothing errored; only a test asserting the exact value caught it.

## check-before-the-side-effect (November 18, 2026)

**Rule**: A guard against an irreversible side effect must run before the call that causes it. Find out what the call does on its own (open, connect, import, init) before placing the check after it.

**Why**: memstore's chromadb version guard ran after `chromadb.PersistentClient(path=...)`, and constructing that client is what applies migrations to the store. So the guard refused only after the one-way change had already happened, and a passing test of the refusal hid that. Only an experiment showed it: a store with one migration removed was immediately re-migrated on open. The fix reads the store's state with plain `sqlite3` first (→ store-compatibility-from-migrations).

## gated-paths-make-bad-change-signals (November 18, 2026)

**Rule**: Never derive "when did X last happen" from changes to a path that another mechanism forces into every commit. Check which hooks, gates or tools touch the path before using its history as a signal; use a marker that changes only when X happens.

**Why**: the plan for a shared historian cadence was "the last commit touching `diary/`", and it was approved before anyone noticed the conflict. The commit gate (`check-diary-staged.sh`) denies any non-doc commit unless `diary/` is staged, and with enhanced memory a mere `search` dirties the store's sqlite file. So nearly every commit touches `diary/`, the count since stays near zero, and the time-based FULL triggers silently never fire. Nothing would have errored; capture would just have quietly thinned. The fix was a dedicated `Last full review:` line (→ review-cadence-from-git-marker).

## untracked-diary-files-are-the-only-copy (November 18, 2026)

**Rule**: Before trimming or rewriting a diary file, check whether git tracks it (`git ls-files --error-unmatch`). In hybrid mode `session_context.md` is untracked, and in private mode the whole `diary/` is, so whatever a rewrite drops is gone for good. Show the user what will be dropped.

**Why**: the first curation proposal said dropped session notes were safe because "everything else lives in git". The red team pointed at this repo's own `.gitignore`, which ignores `diary/session_context.md`. The recommended team mode is exactly the one where the claim is false. An automatic, unconfirmed trim would have lost notes with nobody seeing it (→ session-log-is-active-work).

## port-checklists-miss-data-conventions (November 2026)

**Rule**: When porting code out of a host project, look for the host's *data formats* as well as its named specifics (paths, env names, sources). The memstore port checklist removed every name from the originating project, but the diary parser still encoded that project's diary habits: `###` lessons as peer entries, `**Month YYYY Lessons**` dividers, `Lesson N:` title prefixes. Memtoad has never used any of them, and the `###`-peer rule actively split memtoad lessons that have sub-headings.

**Why**: Format tolerances look generic ("it just accepts more"), so a name-based sweep passes them. A tolerance that changes how a valid input of the target format is parsed is a bug, not leniency. Check each parser rule against the target project's own templates (here, the README and bootstrap templates).

## ported-tests-can-run-against-the-original (November 2026)

**Rule**: Verify a package ported from another repo in a fresh virtualenv (or with `PYTHONPATH=src`), never in the originating project's environment. The working env had the originating project's own `memstore` installed editable, so `python -m pytest memstore/tests` here imported the original's source tree and went 39/40 green against the *wrong code*. The one failure only surfaced because the original's extra ingest source, registered as an entry point, leaked into a test.

**Why**: Same package name, same module layout: nothing about a passing run tells you which copy was imported. A green run in the host env says nothing about the port. Check `python -c "import memstore; print(memstore.__file__)"` before trusting results. Also tell users that `python -m memstore` in that env still runs the original.

## plugin-installs-are-pinned-not-live (August 2026)

**Rule**: Never describe pushing to GitHub as updating already-installed copies of the plugin. Each install is pinned to a `version` + `gitCommitSha` in `~/.claude/plugins/installed_plugins.json`, and the code actually read at runtime is a cached copy under `~/.claude/plugins/cache/`. Propagating a change requires `claude plugin marketplace update` then `claude plugin update` per machine, followed by a restart. Critically, `claude plugin update` gates on the `version` field in `.claude-plugin/plugin.json` changing — a content-only push with the version left unbumped will not be picked up as an available update, even though the commit sha moved. Bump the version (semver: new skill/feature = minor, fix = patch) as part of any commit that should actually reach installed copies.

**Why**: It's easy to assume the plugin model behaves like a live symlink to the GitHub repo, especially since the whole point of the plugin conversion (→ plugin-not-installed) was to kill the "frozen firmware" problem of copy-in-project installs. It's a real improvement — one update command per machine instead of a re-install per project — but it is not automatic, and documentation or user-facing claims that imply push-to-deploy would be wrong.

## archive-files-are-never-read (June 2026)

**Rule**: Do not archive diary files by date or size — archived content is never read and accumulates silently.

**Why**: Our experience with predecessor system archived diary files when they exceeded a size threshold, producing 35 files and 1.8MB of content. The startup skill was hardcoded to load only three files. No skill ever loaded the archive files. The content that most needed to persist — lessons from early decisions — was exactly the content most likely to be archived and never retrieved. The archive gave the illusion of preservation while providing none of the benefit. (→ three-files-no-archiving)


# Index of the other entries in force

- [A mechanism that depends on a step people skip measures nothing; check it against how sessions actually run](records/lessons/measure-what-happened-not-what-a-session-reports.md)
- [Isolating a test repo from global git config must also set XDG_CONFIG_HOME, or the user's ignore file still applies](records/lessons/git-test-isolation-includes-xdg-ignore.md)
- [When two independent implementations follow one rule, test both on the input that tells the rule apart from its neighbours](records/lessons/test-a-shared-rule-on-its-hard-case.md)

# No longer in force

Superseded or retired: history and what did not work, never current rules.

- install-script-is-the-last-enforcement-point — superseded by [committer-diary-prep-only](records/decisions/committer-diary-prep-only.md)

# Carried over from 2.0, not yet sorted

Anti-patterns, failure modes, and hard-won rules. Most recent at top. Add an entry only when
a lesson is non-obvious — if it's standard practice or documented in the framework, skip it.

Cross-references use (→ slug-name) notation. A lesson that no longer applies is labelled in its
heading like a decision, never deleted.
