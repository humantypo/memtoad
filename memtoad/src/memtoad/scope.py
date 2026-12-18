"""The mode and scope rules (design §4.11): what is tracked, what is local, and nothing local in anything tracked."""

from __future__ import annotations

import os

from memtoad import gitscope, layout, model

# Files and kinds that live in one root only, in Hybrid. The queue, the render manifest and carried/ exist in both.
HYBRID_LOCAL_FILES = (model.STATE_FILE, "misses.md", "session_context.md")
HYBRID_TRACKED_DIRS = ("decisions", "lessons", "goals")
LOCAL_2_0_FILE = "session_context.md"  # the one 2.0 file Hybrid ignored

# The views render writes beside the roots, by mode. With records/ they are all git tracks of the diary, so they are
# what the committer stages, by name: anything else in diary/ stays out of the commit.
TRACKED_VIEWS = {"shared": ("architectural_decisions.md", "lessons_learned.md", "session_context.md"),
                 "hybrid": ("architectural_decisions.md", "lessons_learned.md")}

# Files an AI assistant or its tools write into the project that hold a conversation, this machine's own settings or
# what it saw. In Hybrid and Private none is committed unless the owner said so. Bootstrap ignores them all
# (skills/bootstrap/SKILL.md lists the same entries; a test keeps the two equal).
ASSISTANT_LOCAL = {
    ".claude/settings.local.json": "Claude Code's settings for this machine",
    "CLAUDE.local.md": "Claude Code's instructions for this machine",
    ".aider.chat.history.md": "aider's chat history",
    ".aider.input.history": "aider's prompt history",
    ".specstory/": "SpecStory's saved conversations",
    ".playwright-mcp/": "a browser tool's screenshots and page logs",
}

# Where assistants keep their configuration. Some teams share it on purpose, others keep it local, and it can hold
# more than configuration. Nothing here is an error: the owner is asked once. Instruction files at the root
# (CLAUDE.md, AGENTS.md) aren't asked about: in Hybrid, CLAUDE.md holds the Project Memory section and is shared.
ASSISTANT_CHOICE = {
    ".claude/": "Claude Code's project directory",
    ".cursor/": "Cursor's project directory",
    ".cursorrules": "Cursor's instructions",
    ".gemini/": "Gemini CLI's project directory",
    ".grok/": "Grok CLI's project directory",
    ".codex/": "Codex's project directory",
    ".windsurf/": "Windsurf's project directory",
    ".continue/": "Continue's project directory",
    ".clinerules": "Cline's instructions",
    ".roo/": "Roo Code's project directory",
    ".kiro/": "Kiro's project directory",
    ".amazonq/": "Amazon Q's project directory",
    ".junie/": "Junie's project directory",
    ".mcp.json": "MCP server settings, which can hold tokens",
}


def _files(root_path: str) -> list:
    found = []
    for dirpath, _dirs, names in os.walk(root_path):
        found.extend(os.path.join(dirpath, n) for n in names if n != ".DS_Store")
    return sorted(found)


def check_git(diary: layout.Diary, project: bool = False) -> str:
    """Set the mode from git's ignore rules and check what git really tracks. Returns a note saying what was verified.

    With `project`, also look around the diary, at what the next commit could pick up: files in diary/ that aren't the
    diary's, and an assistant's conversations and machine settings. Only the `check` command asks for this, because it
    is about commits: render, the queue and upgrade aren't held up by a stray file.

    The directories alone can't give the mode: a fresh clone of a Hybrid project has no local/, because local/ is
    never committed, and would look Shared.
    """
    try:
        top = gitscope.toplevel(diary.path) if os.path.isdir(diary.path) else ""
        if not top:
            return "scope not verified: not in a git repository"
        _check_git(diary, top, project)
    except gitscope.GitError as exc:
        diary.error(diary.path, f"scope can't be verified: {exc}")
        return "scope NOT verified: git failed"
    if diary.hidden:
        return ("scope verified with git; memtoad is hidden from git here: its rules are in .git/info/exclude, which a "
                "clone doesn't have")
    return "scope verified with git"


def in_exclude(rule_file: str) -> bool:
    """Whether a rule is in the repository's own .git/info/exclude (or a worktree's)."""
    return rule_file.replace(os.sep, "/").endswith("info/exclude")


def hidden(probe: str, top: str) -> bool:
    """A Private project whose diary is ignored through .git/info/exclude keeps memtoad out of git on purpose: even a
    .gitignore line would say it is there. `probe` is a path under diary/records/."""
    return in_exclude(gitscope.rule_source(probe, top).rsplit(":", 1)[0])


def _check_git(diary: layout.Diary, top: str, project: bool) -> None:
    records, local = (os.path.join(diary.path, n) for n in ("records", "local"))
    rec_probe, loc_probe = (gitscope.relative(os.path.join(p, "memtoad-probe"), top) for p in (records, local))
    rules = gitscope.ignored([rec_probe, loc_probe], top, use_index=False)
    rec_ignored, loc_ignored = rec_probe in rules, loc_probe in rules

    local_set = local  # the directory whose whole content is local in this mode
    if rec_ignored and not loc_ignored:
        diary.mode = "none"
        diary.error(diary.path, "git ignores records/ but not local/, which is none of the three modes "
                                f"(rule at {gitscope.rule_source(rec_probe, top)})")
    elif rec_ignored:
        diary.mode = "private"
        local_set = diary.path  # in Private the views and the 2.0 originals beside local/ are local too
        diary.hidden = hidden(rec_probe, top)
        if not diary.hidden:  # hidden is the owner's choice, and the note says what it costs
            _warn_if_not_shared(diary, "diary/", rec_probe, gitscope.relative(diary.path, top), top)
    elif loc_ignored:
        diary.mode = "hybrid"
        _warn_if_not_shared(diary, "local/", loc_probe, gitscope.relative(local, top), top)
    else:
        diary.mode = "shared"
        if os.path.isdir(local):
            diary.error(local, f"git doesn't ignore local/; add {gitscope.relative(local, top)}/ to .gitignore before "
                               "anything is committed")

    # One `git add -f` defeats an ignore rule, so look at what git holds, not only at the rules.
    set_rel = gitscope.relative(local_set, top)
    in_index = set(gitscope.tracked(set_rel, top))
    for rel in sorted(in_index):
        diary.error(os.path.join(top, rel), "a local file is tracked by git; remove it with `git rm --cached`")
    for rel in sorted(set(gitscope.committed(set_rel, top)) - in_index):
        # Only a warning: an error would block the very commit that removes it.
        diary.warning(os.path.join(top, rel), "a local file is still in the last commit; commit its removal. "
                                              "Earlier commits keep it")
    if loc_ignored and os.path.isdir(local_set):
        files = {gitscope.relative(p, top): p for p in _files(local_set)}
        for rel in sorted(set(files) - gitscope.ignored(files, top, use_index=False)):
            diary.error(files[rel], "a local file isn't ignored by git")
    if not rec_ignored and os.path.isdir(records):
        files = {gitscope.relative(p, top): p for p in _files(records)}
        for rel in sorted(gitscope.ignored(files, top)):
            diary.error(files[rel], "git ignores this file, so it would never be committed "
                                    f"(rule at {gitscope.rule_source(rel, top)})")
    if project and diary.mode in TRACKED_VIEWS:
        _check_strays(diary, top)
    if project and diary.mode in ("shared", "hybrid", "private"):
        _check_assistant_files(diary, top)


def _check_strays(diary: layout.Diary, top: str) -> None:
    """Set what to stage, and report anything else in diary/ that git would track: it isn't part of the diary, and a
    note left there could hold anything."""
    known = [os.path.join(diary.path, "records")] + [os.path.join(diary.path, n) for n in TRACKED_VIEWS[diary.mode]]
    diary.stage = [p for p in known if os.path.exists(p) or gitscope.tracked(gitscope.relative(p, top), top)]
    roots = {os.path.join(diary.path, name) for name, _scope in layout.ROOTS}
    strays = {}
    for dirpath, dirs, names in os.walk(diary.path):
        dirs[:] = sorted(d for d in dirs if os.path.join(dirpath, d) not in roots)
        for name in names:
            path = os.path.join(dirpath, name)
            if name != ".DS_Store" and path not in known:
                strays[gitscope.relative(path, top)] = path
    ignored = gitscope.ignored(strays, top)  # a file git tracks is never ignored
    diary_rel = gitscope.relative(diary.path, top)
    in_index, in_head = set(gitscope.tracked(diary_rel, top)), set(gitscope.committed(diary_rel, top))
    for rel in sorted(set(strays) - ignored):
        if rel in in_index and rel not in in_head:
            diary.error(strays[rel], "not a diary file, and it is staged: unstage it with `git rm --cached`, "
                                     "then move it out of the diary or add it to .gitignore")
        elif rel in in_index:
            diary.warning(strays[rel], "not a diary file, and git tracks it; if it holds anything private, move it out "
                                       "and remove it with `git rm --cached`")
        else:
            diary.error(strays[rel], "not a diary file, and git would track it: move it out of the diary, or add it "
                                     "to .gitignore")


def travels(rule_file: str, hidden_project: bool = False) -> bool:
    """A rule that answers for the project: one in its .gitignore files, which every clone has. One in .git/info/exclude
    or a global file (Claude Code writes `**/.claude/settings.local.json` into ~/.config/git/ignore) protects this
    machine only, except that in a hidden project .git/info/exclude is where all of memtoad's rules live."""
    if hidden_project and in_exclude(rule_file):
        return True
    return bool(rule_file) and not os.path.isabs(rule_file) and not rule_file.startswith(".git/")


def _check_assistant_files(diary: layout.Diary, top: str) -> None:
    """Every assistant file the project holds gets an answer, once: a rule in the repository's .gitignore that ignores
    it, or a negated one (`!entry`) that keeps it in git. Until then it is a question for the owner (diary.asks). In
    Hybrid and Private that covers ASSISTANT_CHOICE too, and a conversation git tracks is an error. In Shared only the
    files that may hold a conversation are asked about, as possible privacy leaks, and nothing is an error."""
    project = os.path.dirname(os.path.abspath(diary.path))
    keeps_local = diary.mode in ("hybrid", "private")
    entries = [(e, w, True) for e, w in ASSISTANT_LOCAL.items()]
    if keeps_local:
        entries += [(e, w, False) for e, w in ASSISTANT_CHOICE.items()]
    for entry, what, local in entries:
        path = os.path.join(project, entry.rstrip("/"))
        rel = gitscope.relative(path, top)
        in_index = set(gitscope.tracked(rel, top))
        on_disk = _files(path) if os.path.isdir(path) else [path] if os.path.isfile(path) else []
        if not in_index and not on_disk:
            continue
        rule = gitscope.matching_rule(rel, top)
        rule = rule if rule is not None and travels(rule[0], diary.hidden) else None
        kept = rule is not None and rule[1].startswith("!")

        def ignored_inside():  # by a rule such as `.gemini/*`; one subprocess per file, so only when needed
            names = [gitscope.relative(p, top) for p in on_disk]
            return not in_index and set(names) <= gitscope.ignored(names, top, use_index=False) and all(
                travels(gitscope.rule_source(n, top).rsplit(":", 1)[0], diary.hidden) for n in names)

        if keeps_local and local and not kept:
            for found in sorted(in_index):
                diary.error(os.path.join(top, found), f"holds {what}, and git tracks it; remove it with "
                                                      f"`git rm --cached` and add {entry} to {diary.ignore_file}")
            for found in sorted(set(gitscope.committed(rel, top)) - in_index):
                diary.warning(os.path.join(top, found), f"holds {what} and is still in the last commit; commit its "
                                                        "removal. Earlier commits keep it")
        if rule is None and not ignored_inside():
            diary.asks.append((entry, what, bool(in_index), local))


def _warn_if_not_shared(diary, what, probe, rel, top):
    rule_file = gitscope.rule_source(probe, top).rsplit(":", 1)[0]
    if os.path.isabs(rule_file) or rule_file.startswith(".git/"):
        diary.warning(diary.path, f"the rule that ignores {what} is in {rule_file}, so a clone won't have it; put "
                                  f"{rel}/ in the repository's .gitignore")
    elif gitscope.unstaged(rule_file, top):
        diary.warning(diary.path, f"the rule that ignores {what} is in {rule_file}, which isn't staged; commit it, or a "
                                  "clone will track what this one keeps local")


def check_placement(diary: layout.Diary) -> None:
    """Scope comes from the mode and the kind, so a file in the wrong root is an error."""
    for root in diary.roots:
        if diary.mode == "private" and root.scope == "tracked":
            for path in _files(root.path):
                diary.error(path, "belongs in local/: in Private everything is local")
        elif diary.mode == "hybrid" and root.scope == "tracked":
            for name in HYBRID_LOCAL_FILES:
                path = os.path.join(root.path, name)
                if os.path.exists(path):
                    diary.error(path, "belongs in local/: in Hybrid it is local")
        elif diary.mode == "hybrid":
            for subdir in HYBRID_TRACKED_DIRS:
                for path in _files(os.path.join(root.path, subdir)):
                    diary.error(path, "belongs in records/: in Hybrid it is tracked")
    if diary.mode == "hybrid":
        for record in diary.records:
            source = record.meta.get("source")
            if record.kind != "carried" or not isinstance(source, str):
                continue
            want = "local" if os.path.basename(source) == LOCAL_2_0_FILE else "tracked"
            if record.root.scope != want:
                diary.error(record.path, f"belongs in {'local' if want == 'local' else 'records'}/: carried text keeps "
                                         "the scope of the 2.0 file it came from")


def check_relations(diary: layout.Diary, by_id: dict) -> None:
    """Nothing tracked refers to, or quotes, anything local. Local may refer to tracked."""
    def is_local(name):
        return name in by_id and by_id[name].root.scope == "local"

    for record in diary.records:
        targets = model.field_value(record.meta, "supersedes")
        if record.root.scope != "tracked" or not isinstance(targets, list):
            continue
        for target in targets:
            if isinstance(target, str) and is_local(target):
                diary.error(record.path, f"supersedes {target!r}: a tracked record can't refer to a local one")
    for queue in diary.queues:
        if queue.root.scope != "tracked":
            continue
        for row in queue.rows:
            if not isinstance(row, dict):
                continue
            where = f"{queue.path} {row.get('id')}"
            for name in model.named_ids(row):
                if isinstance(name, str) and is_local(name):
                    diary.error(where, f"names {name!r}: a tracked row can't name a local record")
            _check_quote(diary, row, where)


def _check_quote(diary: layout.Diary, row: dict, where: str) -> None:
    if row.get("found_by") in model.MIGRATION_FOUND_BY:
        source = row.get("source")
        if diary.mode == "hybrid" and isinstance(source, str) and os.path.basename(source) == LOCAL_2_0_FILE:
            diary.error(where, f"comes from a local 2.0 file ({LOCAL_2_0_FILE}), so it belongs in the local queue")
        return
    evidence = row.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        return
    if {r.root.scope for r in diary.records if evidence in r.searchable_text()} == {"local"}:
        diary.error(where, "a tracked row quotes local text; put the quoted text back in a tracked record, or take it out of "
                           "the local one")
