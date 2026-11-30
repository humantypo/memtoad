"""The mode and scope rules (design §4.11): what is tracked, what is local, and nothing local in anything tracked."""

from __future__ import annotations

import os

from memtoad import gitscope, layout, model

# Files and kinds that live in one root only, in Hybrid. The queue, the render manifest and carried/ exist in both.
HYBRID_LOCAL_FILES = (model.STATE_FILE, "misses.md", "session_context.md")
HYBRID_TRACKED_FILES = ("reviews.json",)
HYBRID_TRACKED_DIRS = ("decisions", "lessons", "goals")
LOCAL_2_0_FILE = "session_context.md"  # the one 2.0 file Hybrid ignored


def _files(root_path: str) -> list:
    found = []
    for dirpath, _dirs, names in os.walk(root_path):
        found.extend(os.path.join(dirpath, n) for n in names if n != ".DS_Store")
    return sorted(found)


def check_git(diary: layout.Diary) -> str:
    """Set the mode from git's ignore rules and check what git really tracks. Returns a note saying what was verified.

    The directories alone can't give the mode: a fresh clone of a Hybrid project has no local/, because local/ is
    never committed, and would look Shared.
    """
    try:
        top = gitscope.toplevel(diary.path) if os.path.isdir(diary.path) else ""
        if not top:
            return "scope not verified: not in a git repository"
        _check_git(diary, top)
    except gitscope.GitError as exc:
        diary.error(diary.path, f"scope can't be verified: {exc}")
        return "scope NOT verified: git failed"
    return "scope verified with git"


def _check_git(diary: layout.Diary, top: str) -> None:
    records, local = (os.path.join(diary.path, n) for n in ("records", "local"))
    rec_probe, loc_probe = (gitscope.relative(os.path.join(p, ".probe"), top) for p in (records, local))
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


def _warn_if_not_shared(diary, what, probe, rel, top):
    rule_file = gitscope.rule_source(probe, top).rsplit(":", 1)[0]
    if os.path.isabs(rule_file) or rule_file.startswith(".git/"):
        diary.warning(diary.path, f"the rule that ignores {what} is in {rule_file}, so a clone won't have it; put "
                                  f"{rel}/ in the repository's .gitignore")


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
            for name in HYBRID_TRACKED_FILES:
                path = os.path.join(root.path, name)
                if os.path.exists(path):
                    diary.error(path, "belongs in records/: in Hybrid it is tracked")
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
        name = source.get("file") if isinstance(source, dict) else None
        if diary.mode == "hybrid" and isinstance(name, str) and os.path.basename(name) == LOCAL_2_0_FILE:
            diary.error(where, f"comes from a local 2.0 file ({LOCAL_2_0_FILE}), so it belongs in the local queue")
        return
    evidence = row.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip() or row.get("state") == "open":
        return  # an open row's evidence must be in a tracked record, which check already requires
    scopes = {r.root.scope for r in diary.records if evidence in r.searchable_text()}
    if scopes == {"local"}:
        diary.error(where, "a tracked row quotes local text")
