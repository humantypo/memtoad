"""`memtoad upgrade`: turn a 1.x or 2.0 install into a clean 3.0 one (build step 12).

`survey` finds what the earlier versions left in the project and, for a 2.0 diary, migrates it into a scratch tree and
verifies it there twice: with migrate's own check and with the independent comparison. It changes nothing in the
project. `apply` carries the plan out: it copies a backup of every file it will change or delete, writes the verified
records into place, verifies them there, removes the 2.0 files and the earlier versions' files, edits `.gitignore`,
`CLAUDE.md` and `.gitattributes`, renders the views and runs `check`. Any failure before the end puts every byte back.
The store and the 1.x bookkeeping file are deleted last, once everything else has passed.

What the earlier versions put into a project is read from this repository's history: the 1.x installer, the 1.x and
2.0 bootstrap skills and the 1.x commit hook.
"""

from __future__ import annotations

import datetime
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

from memtoad import check, fmt, gitscope, layout, migrate, render, scope

V2_STEMS = ("architectural_decisions", "lessons_learned", "session_context")
INIT_FILE = "MEMTOAD_INIT.md"
STORE_DIR = "memstore"
STORE_ATTRIBUTE = "diary/memstore/** binary"
STORE_MARK = "<!-- memtoad:store -->"
STORE_LEAD = "Enhanced memory is on:"
COMPARE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "compare_migration.py")

# The project-local copies the 1.x installer made (install.sh, 658a357 to e7f8d0a): path -> sha256 of each version.
SHIPPED_COPIES = {
    ".claude/commands/bootstrap.md": {"9a7d035503ecd7c5ba44e396763ef9fedf1be822875ac4e5d24a35a545ee4e0d"},
    ".claude/commands/grill-me.md": {"51306a14846001f067119427446125bb18588f9f63405a9cb45292faf5bce09d"},
    ".claude/commands/session-historian.md": {"32a1e07c9e4b7a4fc87f781293690d07413b4aa54cce45beecc38fe5bd4f4d15"},
    ".claude/commands/startup.md": {"38944e1e665d31b934cda92e40f1ce239cc1d29335781ac0cb4ab2d0f0400d60"},
    ".claude/skills/bootstrap/SKILL.md": {"ae368c31b2e34073ec6c99bec257642b7d4e9dbb1bfcc1d340ee5899c34bc2f1"},
    ".claude/skills/grill-me/SKILL.md": {"5cabdf4d0c69b6cddf78762fc4539e86f96299381ed2789ff8077fc807c69e09"},
    ".claude/skills/session-historian/SKILL.md": {"c5cc88511714cf8d76eb85ac31d04e08d24a89a515f9f50b75abcacf8302415b"},
    ".claude/skills/startup/SKILL.md": {"f194262860e8e970d1f57684d274275f44e3f124024e83d7e83ce42c92e1b305"},
}

_LINKS_2 = """- [diary/session_context.md](diary/session_context.md) — current state and recent work
- [diary/architectural_decisions.md](diary/architectural_decisions.md) — design principles and non-negotiable patterns
- [diary/lessons_learned.md](diary/lessons_learned.md) — anti-patterns and hard-won insights"""
_LINKS_1 = """Cross-project decisions, lessons, and current work live in [`diary/`](diary/):
- [`diary/session_context.md`](diary/session_context.md) — current state and recent work
- [`diary/architectural_decisions.md`](diary/architectural_decisions.md) — design principles and non-negotiable patterns
- [`diary/lessons_learned.md`](diary/lessons_learned.md) — anti-patterns and hard-won insights"""

# The Project Memory section's version marker; bump it when the section's text changes.
CLAUDE_VERSION = 5

# Every Project Memory section an earlier version wrote into CLAUDE.md, longest first, without trailing blank lines.
# Version 4 is added below claude_block.
OLD_SECTIONS = (
    "## Project Memory\n\n" + _LINKS_1 + """

**Before making any git commit**, always run `/session-historian` first to update the diary with what was accomplished. The diary is the primary context source for future sessions and for `/grill-me` — skipping this step means the next session starts blind.

Commit workflow:
1. Tests pass
2. `/session-historian` — update diary
3. `git commit` — with a message informed by what `/session-historian` recorded""",
    "## Project Memory\n<!-- memtoad:version:2 -->\n" + _LINKS_2 + """

**Before any git commit**, run `/committer` — it updates the diary and crafts the commit message in one step.

Commit workflow:
1. Tests pass
2. `/committer` — updates diary + commits""",
    "## Project Memory\n<!-- memtoad:version:3 -->\n" + _LINKS_2 + """

Commits that touch more than documentation are gated on `diary/` being staged — a plugin hook denies `git commit` otherwise. Run `/committer` first to update and stage the diary.""",
    "## Project Memory\n\n" + _LINKS_1,
)

# .gitignore lines an earlier version wrote, and what each becomes (None: removed).
GITIGNORE_MAP = {
    "# End Memtoad": None,
    INIT_FILE: None,
    "diary/session_context.md": "diary/local/",
    "# diary/ is fully tracked (shared mode)": "# diary/ is fully tracked",
}


def _memory_section(mode: str, version: int, rule: str) -> str:
    """A Project Memory section as bootstrap writes it for `mode`, with its trailing blank line."""
    session = "- [diary/session_context.md](diary/session_context.md) — goals and current state"
    if mode == "hybrid":
        session = ("- [diary/local/session_context.md](diary/local/session_context.md) — goals and current state "
                   "(on this machine; after cloning, run `/bootstrap`)")
    elif mode == "private":
        session = "- [diary/local/session_context.md](diary/local/session_context.md) — goals and current state"
    return f"""## Project Memory
<!-- memtoad:version:{version} -->
{session}
- [diary/architectural_decisions.md](diary/architectural_decisions.md) — decisions in force
- [diary/lessons_learned.md](diary/lessons_learned.md) — lessons in force

Project rules and status live in `diary/`; where other memory disagrees, the diary wins. These files are generated from records: never edit them. {rule} A plugin hook denies `git commit` while a diary change git tracks is unstaged.

"""


def claude_block(mode: str) -> str:
    """The Project Memory section bootstrap writes (skills/bootstrap/SKILL.md, step 6), with its trailing blank line."""
    return _memory_section(mode, CLAUDE_VERSION, "Run `/startup` at the start of a session and `/committer` to commit.")


# 3.0 wrote version 4, where /committer ran "before a commit" and didn't make it.
OLD_SECTIONS = tuple(
    _memory_section(mode, 4, "Run `/startup` at the start of a session and `/committer` before a commit.").rstrip("\n")
    for mode in ("hybrid", "private", "shared")) + OLD_SECTIONS


class UpgradeError(Exception):
    """The upgrade failed while applying; every byte in the project has been put back."""


@dataclass
class Plan:
    diary: str
    project: str
    state: str = ""          # "nothing", "ready" or "blocked"
    install: str = ""        # what was found, in words
    mode: str = ""
    blockers: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    left: list = field(default_factory=list)       # what the owner has to do by hand; upgrade never does it
    deletes: list = field(default_factory=list)    # (path, why)
    edits: list = field(default_factory=list)      # (path, why, new text or None to delete the file)
    outside: list = field(default_factory=list)    # (path, why): files outside the project, deleted last
    migration: object = None                       # migrate.Result
    work: str = ""                                 # the verified scratch tree
    export: str = ""
    compared: str = ""
    head: str = ""
    uncommitted: list = field(default_factory=list)  # a finished upgrade's paths git doesn't hold yet

    def rel(self, path: str) -> str:
        return os.path.relpath(path, self.project).replace(os.sep, "/")


# ------------------------------------------------------------------------------------------------ what is here

def _read(path):
    with open(path, "rb") as fh:
        return fmt.decode(fh.read())


def _managed(diary) -> set:
    """Paths (relative to the project) a 3.0 render wrote, from the render manifests."""
    keys = set()
    for name, _ in layout.ROOTS:
        path = os.path.join(diary, name, render.MANIFEST)
        if os.path.isfile(path):
            try:
                keys |= set(render._load_manifest(path))
            except fmt.FormatError:
                pass
    return keys


def old_files(diary) -> list:
    """The 2.0 diary files: the three files at the diary's top that no render manifest lists."""
    project = os.path.dirname(diary)
    managed = _managed(diary)
    found = []
    for stem in V2_STEMS:
        path = os.path.join(diary, stem + ".md")
        if os.path.isfile(path) and os.path.relpath(path, project).replace(os.sep, "/") not in managed:
            found.append(path)
    return found


def historian_state_files(project) -> list:
    """The 1.x commit hook's bookkeeping, under ~/.claude/projects/<the project path with / as ->/."""
    names = set()
    for path in (os.path.abspath(project), os.path.realpath(project)):
        name = path.replace("/", "-")
        names.add(name[1:] if name.startswith("-") else name)
    base = os.path.join(os.path.expanduser("~"), ".claude", "projects")
    return [p for p in (os.path.join(base, n, "historian_state.json") for n in sorted(names)) if os.path.isfile(p)]


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


STORE_WORDS = ("memstore", "memtoad:store")


def _store_users(project, deleted) -> list:
    """Project files, other than those upgrade deletes, that still name the 2.0 store: local wrappers and notes that
    would call memstore after it is gone. Listed for the owner, never changed."""
    found = []
    candidates = [os.path.join(project, n) for n in ("AGENTS.md",)]
    for sub in (".claude/skills", ".claude/commands"):
        for d, _, files in os.walk(os.path.join(project, sub)):
            candidates += [os.path.join(d, f) for f in sorted(files) if f.endswith(".md")]
    for path in candidates:
        rel = os.path.relpath(path, project).replace(os.sep, "/")
        if path in deleted or rel in SHIPPED_COPIES or not os.path.isfile(path):
            continue  # a 1.x copy is already deleted or listed
        try:
            text = _read(path)
        except (OSError, fmt.FormatError):
            continue
        if any(w in text for w in STORE_WORDS):
            found.append(f"{os.path.relpath(path, project)} still names the 2.0 store (memstore); review it by hand")
    return found


ASSISTANT_HEADING = "# Memtoad: AI assistant files"


def _answered_already(path: str, top: str, hidden: bool = False) -> bool:
    """Whether upgrade should leave an always-local entry's rule out: git tracks it, so check's question (which says it
    would be untracked) decides; or a rule that answers for the project already ignores it, such as `.aider*`
    (scope.travels). A rule in a global file doesn't count: it protects this machine only."""
    rel = gitscope.relative(path.rstrip("/"), top)
    if gitscope.tracked(rel, top):
        return True
    probe = rel + "/memtoad-probe" if path.endswith("/") else rel  # a `dir/` rule matches what is under it
    return probe in gitscope.ignored([probe], top, use_index=False) and scope.travels(
        gitscope.rule_source(probe, top).rsplit(":", 1)[0], hidden)


def missing_assistant_rules(text: str, mode: str, skip=()) -> list:
    """The always-local entries (scope.ASSISTANT_LOCAL, as bootstrap writes them) that a Hybrid or Private .gitignore
    lacks. `entry` and `!entry` (the owner's keep answer) are read from the file's text; `skip` is what git says is
    answered already (_answered_already)."""
    if mode not in ("hybrid", "private"):
        return []
    lines = {line.strip() for line in text.split("\n")}
    return [e for e in scope.ASSISTANT_LOCAL if e not in lines and "!" + e not in lines and e not in skip]


def _add_assistant_rules(out: list, missing: list) -> list:
    if ASSISTANT_HEADING in out:
        at = out.index(ASSISTANT_HEADING) + 1
        while at < len(out) and out[at].strip():
            at += 1
        return out[:at] + missing + out[at:]
    while out and out[-1] == "":
        out.pop()
    return out + ([""] if out else []) + [ASSISTANT_HEADING, *missing, ""]


def new_gitignore(text: str, mode: str, skip=(), assistant=True) -> str:
    """The .gitignore for `mode`: earlier versions' lines brought up to 3.0, and with `assistant`, the missing
    always-local assistant rules."""
    missing = missing_assistant_rules(text, mode, skip) if assistant else []
    out = []
    for line in text.split("\n"):
        bare = line.rstrip()
        if bare.startswith("# Memtoad [mode:"):
            line = "# Memtoad"
        elif bare in GITIGNORE_MAP:
            if GITIGNORE_MAP[bare] is None:
                continue
            line = GITIGNORE_MAP[bare]
        if line == "diary/local/" and line in out:
            continue
        out.append(line)
    if mode == "hybrid" and "diary/local/" not in out:
        while out and out[-1] == "":
            out.pop()
        out += (["", ] if out else []) + ["# Memtoad", "diary/local/", ""]
    if missing:
        out = _add_assistant_rules(out, missing)
    return "\n".join(out)


def new_claude_md(text: str, mode: str):
    """(new text, problems). The store paragraph goes, and an earlier section becomes the current one, where each is known."""
    problems = []
    lines = text.split("\n")
    if STORE_MARK in (l.strip() for l in lines):
        i = [l.strip() for l in lines].index(STORE_MARK)
        if i + 1 < len(lines) and lines[i + 1].strip().startswith(STORE_LEAD):
            del lines[i:i + 2]
            if 0 < i < len(lines) and lines[i - 1] == "" and lines[i] == "":
                del lines[i]
        else:
            problems.append(f"the enhanced-memory paragraph after {STORE_MARK} was edited; delete it by hand")
    text = "\n".join(lines)
    if f"<!-- memtoad:version:{CLAUDE_VERSION} -->" in text:
        return text, problems
    new = claude_block(mode)
    for old in OLD_SECTIONS:
        at = text.find(old)
        if at != -1 and (at == 0 or text[at - 1] == "\n") and text[at + len(old):at + len(old) + 1] in ("", "\n"):
            return text[:at] + new.rstrip("\n") + text[at + len(old):], problems
    if "## Project Memory" in text or "<!-- memtoad:version:" in text:
        problems.append("its Project Memory section isn't one memtoad wrote, so it was left; replace it with the "
                        "section in skills/bootstrap/SKILL.md, step 6")
        return text, problems
    return new + text, problems


def inventory(diary) -> list:
    """Every path an earlier version left that upgrade would remove or change, as words. Empty for a clean 3.0."""
    project = os.path.dirname(os.path.abspath(diary))
    found = [os.path.relpath(p, project) for p in old_files(diary)]
    if os.path.isdir(os.path.join(diary, STORE_DIR)):
        found.append("diary/memstore/")
    for rel, known in SHIPPED_COPIES.items():
        path = os.path.join(project, rel)
        if os.path.isfile(path) and _sha(path) in known:
            found.append(rel)
    if os.path.isfile(os.path.join(project, INIT_FILE)):
        found.append(INIT_FILE)
    found += historian_state_files(project)
    attributes = os.path.join(project, ".gitattributes")
    if os.path.isfile(attributes) and STORE_ATTRIBUTE in _read(attributes).split("\n"):
        found.append(".gitattributes")
    gitignore = os.path.join(project, ".gitignore")
    if os.path.isfile(gitignore):
        text = _read(gitignore)
        if new_gitignore(text, "") != text:
            found.append(".gitignore")
    claude = os.path.join(project, "CLAUDE.md")
    if os.path.isfile(claude):
        text = _read(claude)
        if STORE_MARK in text or any(old in text for old in OLD_SECTIONS):
            found.append("CLAUDE.md")
    return found


# ------------------------------------------------------------------------------------------------ survey

def survey(diary, export=None, seeds=None, date=None, drop_store=False, work=None) -> Plan:
    """What upgrade would do, and what stops it. Writes nothing into the project; migrates into `work`, or a
    temporary directory removed before it returns."""
    diary = os.path.abspath(diary)
    plan = Plan(diary, os.path.dirname(diary), export=os.path.abspath(export) if export else "")
    temp = None
    if work is None:
        temp = tempfile.mkdtemp(prefix="memtoad-upgrade-")
        work = os.path.join(temp, "migrated")
    try:
        _survey(plan, export, seeds, date or datetime.date.today().isoformat(), drop_store, work)
    finally:
        if temp:
            shutil.rmtree(temp)
            plan.work = ""
    if plan.blockers:
        plan.state = "blocked"
    elif plan.migration is None and not (plan.deletes or plan.edits or plan.outside):
        plan.state = "nothing"
    else:
        plan.state = "ready"
    return plan


def _survey(plan, export, seeds, date, drop_store, work):
    diary, project = plan.diary, plan.project
    try:
        top = gitscope.toplevel(project)
    except gitscope.GitError as exc:
        plan.blockers.append(str(exc))
        return
    roots = layout.find_roots(diary)
    olds = old_files(diary) if os.path.isdir(diary) else []
    if olds and not top:
        plan.blockers.append("the project isn't a git repository: upgrade needs git to tell what is tracked from what "
                             "is local, and to keep the 2.0 files. Run `git init`, commit, and run it again")
        return
    if olds and roots:
        plan.blockers.append(
            "diary/ holds both 3.0 records and 2.0 files: an earlier upgrade was interrupted, or the records were "
            "written by hand. Move diary/records/ and diary/local/ out of the diary (an interrupted upgrade's backup "
            "holds the originals and the migration), then run it again")
        return
    plan.head = gitscope.head(top) if top else ""

    if olds:
        plan.install = "a 2.0 diary (or a 1.x one, which has the same files)"
        _plan_migration(plan, export, seeds, date, drop_store, work)
        if plan.blockers:
            return
        mode = plan.mode
    elif roots:
        mode = layout.derive_mode(roots)
        plan.mode = mode
        plan.install = f"a 3.0 diary ({mode})"
    else:
        mode = ""
        plan.install = "no diary"

    _plan_files(plan, mode, top)
    if top:
        _require_committed(plan, top)
        if roots and not olds:
            # Only what upgrade writes: a stray file in diary/, or the owner's own work under .claude/, isn't the
            # upgrade's, and the skill stages this list. Under .claude/ that is the 1.x copies it deletes, by path.
            files = _diary_paths(plan) + [os.path.join(project, p) for p in (".gitignore", "CLAUDE.md", ".gitattributes")]
            plan.uncommitted = sorted(set(_changed(top, files, untracked=True))
                                      | set(_changed(top, [os.path.join(project, p) for p in SHIPPED_COPIES])))


def _plan_migration(plan, export, seeds, date, drop_store, work):
    diary = plan.diary
    try:
        result = migrate.run(diary, work, export_path=export, date=date, seeds_path=seeds)
    except migrate.MigrateError as exc:
        message = str(exc)
        if "enhanced memory" in message:
            message = ("this diary has a 2.0 store (diary/memstore/). Export it first with the memstore command in "
                       "CLAUDE.md: `<memstore command> check-pointers` must report 0 errors, then "
                       "`<memstore command> export --out FILE`, with FILE outside the project; pass that file with --export")
        plan.blockers.append(message)
        return
    plan.migration, plan.mode, plan.work = result, result.mode, work
    plan.blockers += [f"migration: {e}" for e in result.errors]
    plan.warnings += [f"migration: {w}" for w in result.warnings]
    if result.errors:
        return
    plan.compared = _compare(plan)
    other = {k: v for k, v in result.export_skipped.items() if not k.startswith("diary")}
    if other and not drop_store:
        rows = sum(other.values())
        plan.blockers.append(
            f"diary/memstore/ holds {rows} " + ("rows that aren't diary entries " if rows != 1 else
                                                 "row that isn't a diary entry ") +
            f"({', '.join(f'{k}: {v}' for k, v in sorted(other.items()))}). 3.0 doesn't migrate them. To delete the "
            "store anyway, run it again with --drop-store: git keeps the store at "
            f"{plan.head[:12] or 'its last commit'} if it tracks it, and the backup and the export keep a copy")


def _compare(plan):
    args = [sys.executable, "-I", os.path.abspath(COMPARE), plan.diary, plan.work] + ([plan.export] if plan.export else [])
    if not os.path.isfile(COMPARE):
        plan.blockers.append(f"the independent comparison is missing ({os.path.abspath(COMPARE)}); reinstall the plugin")
        return ""
    res = subprocess.run(args, capture_output=True, text=True)
    first = (res.stdout.strip().split("\n") or [""])[0]
    if res.returncode != 0:
        plan.blockers.append("the independent comparison found differences between the 2.0 diary and the migrated "
                             f"records, so nothing will be changed: {res.stdout.strip() or res.stderr.strip()}")
    return first


def _plan_files(plan, mode, top):
    diary, project = plan.diary, plan.project
    tracked = (lambda p: bool(top) and bool(gitscope.tracked(p, top))) if top else (lambda p: False)

    def keeper(path):
        return f"git keeps it at {plan.head[:12]}" if plan.head and tracked(path) else "only the backup keeps a copy"

    if plan.migration is not None:
        for path in old_files(diary):
            plan.deletes.append((path, f"the 2.0 file; its text is in the records now ({keeper(path)})"))
    store = os.path.join(diary, STORE_DIR)
    if os.path.isdir(store):
        if plan.migration is None:
            plan.left.append("diary/memstore/ is still here, and no 2.0 diary is left to check it against; delete it "
                             "by hand once you have no use for it")
        else:
            plan.deletes.append((store, f"the 2.0 store; its diary entries are in the records ({keeper(store)})"))
            plan.left.append("the memstore package and chromadb stay in the project's Python environment and its "
                             "requirements; remove them if nothing else uses them")
    for rel, known in sorted(SHIPPED_COPIES.items()):
        path = os.path.join(project, rel)
        if not os.path.isfile(path):
            continue
        if _sha(path) in known:
            plan.deletes.append((path, f"a 1.x copy of a plugin skill; the plugin serves the current one ({keeper(path)})"))
        else:
            plan.left.append(f"{rel}: an edited 1.x copy of a plugin skill. It hides the plugin's own, so delete it "
                             "once you have kept what you changed")
    plan.left += _store_users(project, {p for p, _ in plan.deletes})
    init = os.path.join(project, INIT_FILE)
    if os.path.isfile(init):
        plan.deletes.append((init, f"the 1.x installer's setup notes ({keeper(init)})"))
    for path in historian_state_files(project):
        plan.outside.append((path, "the 1.x commit hook's bookkeeping; nothing reads it now (only the backup keeps "
                                   "a copy)"))

    attributes = os.path.join(project, ".gitattributes")
    if os.path.isfile(attributes):
        text = _read(attributes)
        lines = text.split("\n")
        if STORE_ATTRIBUTE in lines:
            new = "\n".join(l for l in lines if l != STORE_ATTRIBUTE)
            plan.edits.append((attributes, f"remove `{STORE_ATTRIBUTE}`", new if new.strip() else None))
    if not mode:
        return
    # Hidden: a Private project that keeps memtoad out of git through .git/info/exclude. A .gitignore line would say
    # memtoad is there, so the assistant rules go in .git/info/exclude with the rest.
    hidden = bool(top) and mode == "private" and scope.hidden(
        gitscope.relative(os.path.join(plan.diary, "records", "memtoad-probe"), top), top)
    gitignore = os.path.join(project, ".gitignore")
    text = _read(gitignore) if os.path.isfile(gitignore) else ""
    skip = [e for e in scope.ASSISTANT_LOCAL if top and _answered_already(os.path.join(project, e), top, hidden)]
    new = new_gitignore(text, mode, skip, assistant=not hidden)
    if new != text:
        why = []
        if new_gitignore(text, mode, assistant=False) != text:
            why.append("the Memtoad block, for 3.0" + (": diary/local/ stays on this machine" if mode == "hybrid" else ""))
        missing = [] if hidden else missing_assistant_rules(text, mode, skip)
        if missing:
            why.append("AI assistant files that may hold a conversation stay on this machine: " + ", ".join(missing))
        plan.edits.append((gitignore, "; ".join(why), new))
    if hidden:
        # git resolves symlinks in what it reports, so place the path under the project as upgrade names it.
        exclude = os.path.join(project, os.path.relpath(gitscope.git_path("info/exclude", top), top))
        text = _read(exclude) if os.path.isfile(exclude) else ""
        missing = missing_assistant_rules(text, mode, skip)
        if missing:
            plan.edits.append((exclude, "AI assistant files that may hold a conversation stay on this machine: "
                               + ", ".join(missing) + " (memtoad is hidden from git here, so not in .gitignore)",
                               "\n".join(_add_assistant_rules(text.split("\n"), missing))))
    claude = os.path.join(project, "CLAUDE.md")
    text = _read(claude) if os.path.isfile(claude) else ""
    new, problems = new_claude_md(text, mode)
    plan.left += [f"CLAUDE.md: {p}" for p in problems]
    if new != text:
        plan.edits.append((claude, f"the Project Memory section, version {CLAUDE_VERSION}" if text else "created, with the Project "
                           "Memory section", new))


def _require_committed(plan, top):
    # The store is left out: opening it to export rewrites chroma.sqlite3, and what the upgrade takes from it is the
    # export, verified against the diary. The backup and the export keep the store as it was.
    store = os.path.join(plan.diary, STORE_DIR)
    paths = [p for p, _ in plan.deletes if p != store] + [p for p, _, _ in plan.edits if not _in_git_dir(p, top)]
    if not paths:
        return
    changed = _changed(top, paths)
    if changed:
        plan.blockers.append("these have changes that aren't committed: " + ", ".join(changed) + ". Commit them first "
                             "(the 2.0 diary with /committer), so that git holds what upgrade replaces")


def _in_git_dir(path, top) -> bool:
    """A file inside the repository's git directory, such as info/exclude: git neither tracks nor stages it."""
    return gitscope.relative(path, top).split("/", 1)[0] == ".git"


def _changed(top, paths, untracked=False) -> list:
    """The paths under `paths` that git shows as changed: staged, unstaged, and with `untracked`, new."""
    rels = [gitscope.relative(p, top) for p in paths]
    res = gitscope._run(["status", "--porcelain", "--untracked-files=" + ("all" if untracked else "no"), "-z", "--",
                         *rels], top)
    return sorted({entry[3:] for entry in gitscope._split(res.stdout) if len(entry) > 3})


def _diary_paths(plan) -> list:
    """What git tracks of the diary in the plan's mode: records/ and the views (scope.TRACKED_VIEWS). Never all of
    diary/, where a file that isn't the diary's would come along."""
    return [os.path.join(plan.diary, "records")] + [os.path.join(plan.diary, v)
                                                    for v in scope.TRACKED_VIEWS.get(plan.mode, ())]


def stage_paths(plan) -> list:
    """What to `git add -A` for the upgrade's one commit: what git tracked and the upgrade changed, and what is new and
    not ignored. Ignored paths are left out, since git won't stage them."""
    top = gitscope.toplevel(plan.project)
    if not top:
        return []
    candidates = _diary_paths(plan) + [p for p, _ in plan.deletes] + [p for p, _, _ in plan.edits]
    found = []
    for path in dict.fromkeys(p for p in candidates if not _in_git_dir(p, top)):
        rel = gitscope.relative(path, top)
        if gitscope.tracked(path, top) or (os.path.exists(path) and rel not in gitscope.ignored([rel], top)):
            found.append(plan.rel(path))
    return found


# ------------------------------------------------------------------------------------------------ describe

def describe(plan) -> str:
    out = [f"memtoad upgrade: {plan.project}"]
    out.append(f"Found: {plan.install}" + (f", tracking mode {plan.mode}" if plan.mode else "") + ".")
    if plan.state == "nothing":
        if plan.install == "no diary":
            out.append("Nothing to do: there is no Memtoad diary here. To start one, run /bootstrap.")
        else:
            out.append("Nothing to do: this is a clean 3.0 install.")
            if plan.uncommitted:
                shown = plan.uncommitted[:6]
                more = len(plan.uncommitted) - len(shown)
                out.append("Not committed yet: " + ", ".join(shown) + (f" and {more} more" if more else "")
                           + ". Commit them in one commit, with /memtoad:committer.")
        _section(out, "Left for you", plan.left)
        return "\n".join(out) + "\n"
    r = plan.migration
    if r is not None and not r.errors:
        entries = sum(1 for b in r.records if b.meta.get("kind") in ("decision", "lesson"))
        out.append(f"Migration: {entries} decisions and lessons, each its own record, plus the current state and any "
                   "text outside entries; verified" + (f". Independent comparison: {plan.compared}" if plan.compared
                                                       else "") + ".")
        creates = []
        for scope, where, note in (("tracked", "diary/records/", ""), ("local", "diary/local/", " (git ignores it)")):
            mine = [b for b in r.records if b.scope == scope]
            if mine:
                carried = sum(1 for b in mine if b.meta.get("kind") == "carried")
                creates.append(f"{where}: {len(mine)} records" + (
                    f", {carried} of them carried (text that was outside any entry, kept word for word until you sort "
                    "it)" if carried else "") + _rows(r, scope) + note)
        creates.append("the views diary/architectural_decisions.md, diary/lessons_learned.md and "
                       + ("diary/session_context.md" if plan.mode == "shared" else "diary/local/session_context.md")
                       + ", generated from the records")
        _section(out, "Will create", creates)
    views = {os.path.join(plan.diary, s + ".md") for s in V2_STEMS[:2] + (V2_STEMS[2:] if plan.mode == "shared" else ())}
    _section(out, "Will delete", [f"{plan.rel(p)}{'/' if os.path.isdir(p) else ''} — {why}"
                                  + ("; its generated view takes its place" if p in views and plan.migration else "")
                                  for p, why in plan.deletes]
             + [f"{p} — {why}" for p, why in plan.outside])
    _section(out, "Will edit", [f"{plan.rel(p)} — {why}" + (" (it is then empty, so it is deleted)" if new is None
                                                            else "") for p, why, new in plan.edits])
    _section(out, "Left for you", plan.left)
    undated = [w for w in plan.warnings if "undated in 2.0" in w]
    others = [w for w in plan.warnings if w not in undated]
    if undated:
        others.append(f"{len(undated)} entr{'ies are' if len(undated) != 1 else 'y is'} undated in 2.0 and stay"
                      f"{'s' * (len(undated) == 1)} undated (dates are never invented); the migration report lists "
                      "them")
    _section(out, "Warnings", others)
    _section(out, "Stopped", plan.blockers)
    return "\n".join(out) + "\n"


def _rows(result, scope):
    n = sum(1 for row in result.rows if row["_scope"] == scope)
    return f" and {n} open queue row{'s' * (n != 1)}" if n else ""


def _section(out, title, items):
    if items:
        out.append(f"{title}:")
        out += [fmt.printable(f"  - {item}") for item in items]


# ------------------------------------------------------------------------------------------------ apply

def _copy_into_backup(path, backup, project):
    rel = os.path.relpath(path, project)
    dest = os.path.join(backup, "originals", rel) if not rel.startswith("..") else \
        os.path.join(backup, "outside", path.lstrip(os.sep))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isdir(path):
        shutil.copytree(path, dest, symlinks=True)
    else:
        shutil.copy2(path, dest)


class _Journal:
    """The bytes of every file the upgrade touches, and the directories it creates, so a failure can undo it all."""

    def __init__(self):
        self.files = {}
        self.dirs = []

    def keep(self, path):
        if path not in self.files:
            if os.path.isfile(path):
                with open(path, "rb") as fh:
                    self.files[path] = (fh.read(), os.stat(path).st_mode)
            else:
                self.files[path] = None

    def write(self, path, text):
        self.keep(path)
        fmt.write_text(path, text)

    def remove(self, path):
        self.keep(path)
        os.remove(path)

    def mkdir(self, path):
        if not os.path.exists(path):
            self.dirs.append(path)
            os.makedirs(path)

    def undo(self):
        for path in reversed(self.dirs):
            shutil.rmtree(path, ignore_errors=True)
        for path, kept in self.files.items():
            if kept is None:
                if os.path.isfile(path):
                    os.remove(path)
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as fh:
                    fh.write(kept[0])
                os.chmod(path, kept[1])


def apply(plan, backup) -> list:
    """Carry the plan out. Returns what was done, as lines; raises UpgradeError after putting everything back."""
    if plan.state != "ready":
        raise UpgradeError(f"nothing to apply: the plan is {plan.state}")
    if plan.migration is not None and not os.path.isdir(plan.work):
        raise UpgradeError("the verified migration is gone: survey with a work directory that is kept")
    os.makedirs(backup, exist_ok=True)
    for path, _ in plan.deletes:
        _copy_into_backup(path, backup, plan.project)
    for path, _, _ in plan.edits:
        if os.path.exists(path):
            _copy_into_backup(path, backup, plan.project)
    for path, _ in plan.outside:
        _copy_into_backup(path, backup, plan.project)
    if plan.export:
        shutil.copy2(plan.export, os.path.join(backup, "export.jsonl"))

    journal = _Journal()
    later = [p for p, _ in plan.deletes if os.path.isdir(p)]
    try:
        _apply(plan, journal)
    except Exception as exc:  # noqa: BLE001 - whatever failed, the project goes back to how it was
        journal.undo()
        raise UpgradeError(f"{exc}; nothing in the project was changed (the backup is at {backup})") from None
    for path in later:
        shutil.rmtree(path)
    for path, _ in plan.outside:
        os.remove(path)
        _prune(os.path.dirname(path), os.path.dirname(os.path.dirname(path)))
    done = [f"backup: {backup}"]
    if plan.migration is not None:
        done.append(f"wrote {len(plan.migration.records)} records, checked them in place against the 2.0 diary, "
                    "rendered the views, and ran memtoad check: 0 errors")
    done += [f"deleted {plan.rel(p)}" for p, _ in plan.deletes] + [f"deleted {p}" for p, _ in plan.outside]
    done += [f"edited {plan.rel(p)}" if new is not None else f"deleted {plan.rel(p)}" for p, _, new in plan.edits]
    fmt.write_text(os.path.join(backup, "upgrade.txt"), describe(plan) + "Done:\n"
                   + "".join(f"  - {line}\n" for line in done))
    return done


def _prune(path, stop):
    """Remove `path` and its parents while they are empty, up to and not including `stop`."""
    path, stop = os.path.abspath(path), os.path.abspath(stop)
    while path != stop and path.startswith(stop + os.sep) and os.path.isdir(path) and not os.listdir(path):
        os.rmdir(path)
        path = os.path.dirname(path)


def _apply(plan, journal):
    diary, project, mode = plan.diary, plan.project, plan.mode
    edits = {p: new for p, _, new in plan.edits}
    gitignore = os.path.join(project, ".gitignore")
    if plan.migration is not None:
        top = gitscope.toplevel(project)
        if mode == "hybrid":
            # diary/local/ must be ignored before anything is written there; the old rule stays until its file is gone.
            if gitignore in edits:
                lines = edits[gitignore].split("\n")
                if "diary/session_context.md" not in lines:
                    at = lines.index("diary/local/") + 1 if "diary/local/" in lines else len(lines)
                    lines.insert(at, "diary/session_context.md")
                journal.write(gitignore, "\n".join(lines))
            probe = gitscope.relative(os.path.join(diary, "local", "memtoad-probe"), top)
            if probe not in gitscope.ignored([probe], top):
                raise RuntimeError("git doesn't ignore diary/local/ after the .gitignore edit")
        for name, _ in layout.ROOTS:
            src = os.path.join(plan.work, name)
            if os.path.isdir(src):
                journal.dirs.append(os.path.join(diary, name))
                shutil.copytree(src, os.path.join(diary, name))
        before = len(plan.migration.errors)
        migrate.verify(plan.migration, diary, plan.export or None)
        if len(plan.migration.errors) > before:
            raise RuntimeError("the records in place don't match the 2.0 diary: "
                               + "; ".join(plan.migration.errors[before:before + 5]))
    for path, _ in plan.deletes:
        if os.path.isfile(path):
            journal.remove(path)
            if os.path.relpath(path, project).startswith(".claude"):
                _prune(os.path.dirname(path), os.path.join(project, ".claude"))
    for path, new in edits.items():
        if new is None:
            journal.remove(path)
        else:
            journal.write(path, new)
    if layout.find_roots(diary):
        for stem in V2_STEMS:
            journal.keep(os.path.join(diary, stem + ".md"))
        for name, _ in layout.ROOTS:
            journal.keep(os.path.join(diary, name, render.MANIFEST))
        journal.keep(os.path.join(diary, "local", "session_context.md"))
        result = render.run(diary)
        if result.errors or result.conflicts:
            raise RuntimeError("render: " + "; ".join(result.errors + [f"{c.key}: {c.detail}" for c in result.conflicts]))
        report = check.run(diary)
        if report.errors:
            raise RuntimeError("check: " + "; ".join(p.message for p in report.errors[:5]))
        if mode and report.diary.mode != mode:
            raise RuntimeError(f"git now gives tracking mode {report.diary.mode}, not {mode}")
