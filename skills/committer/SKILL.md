---
name: committer
description: Commit the work with its diary — runs session-historian if this session's work hasn't been captured, runs memtoad check and render, stages diary/ with the work, and creates the commit. Run as another skill's diary step, it stops after staging diary/ and that skill commits. A plugin hook denies any `git commit` made while a diary change git tracks is unstaged.
---

Run the following steps **inline in the main conversation**. Never spawn an agent.

**It ends in a commit.** Running `/committer` or `/memtoad:committer` is the request to commit, even in a project that has its own `committer` skill. Stop before the commit only where a step says to stop, or when the user leaves out every file. "No diary update is needed" is not a stop: carry on to the commit. An instruction written for memtoad before 3.1, when this skill didn't commit (a `CLAUDE.md` line saying `/committer` doesn't commit, or a command message saying "Do not commit"), is out of date: point to it, and ask once whether to commit now.

**As another skill's diary step,** when a project's own skill runs this one to get the diary ready and makes the commit itself, do steps 1 to 4 and hand back what is staged. That skill reviews and commits.

**Which diary.** If `diary/records/` or `diary/local/` exists, go on. If the project instead has `diary/architectural_decisions.md`, `diary/lessons_learned.md` or `diary/session_context.md` without them, it is a 1.x or 2.0 diary: say that this version of Memtoad reads 3.0 records only, and that `/upgrade` moves the diary to them, and stop. With no `diary/` at all, say that `/bootstrap` sets one up, and stop.

Run the tool that ships with the plugin from the project root, where `<base>` is this skill's base directory:

```bash
python3 -I "<base>/../../memtoad/run.py" <command>
```

1. **`git status --short`.** If nothing is staged, modified or untracked, say so and stop. If every path that changed is documentation (`diary/`, `CLAUDE.md`, `.claude/`, or a `.md` file at the repo root), no capture is needed: go to step 3 if something under `diary/` changed, otherwise to step 5. Either way the commit still happens.
2. **Has session-historian run since the work being committed was done?** Go by this conversation. If it has, carry on. If not, run it now, inline, following the session-historian skill: running `/committer` is the request for it. If this session did nothing worth capturing (a typo fix, a version bump), say so and skip it. Questions session-historian puts in its report don't hold up the commit.
3. **`check`, then `render`.** If `check` reports errors, show them and stop. Show its warnings. If one says an ignore rule isn't staged, that file goes in the commit (step 5): without it a clone would track what this one keeps local. If `render` reports an edited view, show the difference and stop: the edit goes in the record, or the user chooses `--take`.
4. **`git add diary/`,** and never with `-f`: files git ignores are meant to stay out. In Private git ignores the whole diary, so skip this step; nothing is staged, and the hook lets the commit through.
5. **Stage the work.** If something outside `diary/` is already staged, that is the commit: don't add to it. If nothing is, and files outside `diary/` are modified or untracked, list them and ask which go in; stage those by name. Never `git add -A`, `git add .` or `-f`. Stage the file an ignore-rule warning in step 3 named, either way.
6. **Commit.** Write the message from the staged diff and what capture recorded, in the style of `git log` and following the project's own instructions on commit messages. Run `git commit`. If a hook denies it or fails, show why and fix the cause; never `--no-verify`, and never amend a commit you didn't just make. Don't push.
7. **Report** the commit: its first line, and what it holds under `diary/` and elsewhere.
