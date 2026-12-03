---
name: committer
description: Get the diary ready for a commit — checks whether session-historian has run, runs memtoad check and render, and stages diary/. Does not create the commit; a plugin hook denies `git commit` while a diary change git tracks is unstaged.
---

Run the following steps **inline in the main conversation**. Never spawn an agent.

**Which diary.** If `diary/records/` or `diary/local/` exists, go on. If the project instead has `diary/architectural_decisions.md`, `diary/lessons_learned.md` or `diary/session_context.md` without them, it is a 1.x or 2.0 diary: say that this version of Memtoad reads 3.0 records only, and that `/upgrade` moves the diary to them, and stop. With no `diary/` at all, say that `/bootstrap` sets one up, and stop.

Run the tool that ships with the plugin from the project root, where `<base>` is this skill's base directory:

```bash
python3 -I "<base>/../../memtoad/run.py" <command>
```

1. **`git status --short`.** If nothing is staged, modified or untracked, say so and stop. If something is staged, and every staged path is documentation (`diary/`, `CLAUDE.md`, `.claude/`, or a `.md` file at the repo root), say no diary update is needed, and go to step 3 only if something under `diary/` changed.
2. **Has session-historian run since the work being committed was done?** Go by this conversation. If not, or you can't tell, say so and ask whether to run it first. **Never run it, or any capture, unasked.** If the user says no, carry on.
3. **`check`, then `render`.** If `check` reports errors, show them and stop. Show its warnings. If one says an ignore rule isn't staged, ask the user to stage that file before committing: without it a clone would track what this one keeps local. If `render` reports an edited view, show the difference and stop: the edit goes in the record, or the user chooses `--take`.
4. **`git add diary/`,** and never with `-f`: files git ignores are meant to stay out. In Private git ignores the whole diary, so skip this step; nothing is staged, and the hook lets the commit through.
5. **Report** what is staged under `diary/`, and what is staged elsewhere. Don't commit, and don't stage anything outside `diary/`.
