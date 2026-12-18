"""`memtoad upgrade`: a 1.x or 2.0 install becomes a clean 3.0 one, or nothing changes (build step 12)."""

import contextlib
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import memtoad_testkit  # noqa: F401  (puts src on sys.path)
from memtoad import check, cli, fmt, layout, upgrade

TESTS = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(TESTS, "fixtures")
NOSTORE = os.path.join(FIXTURES, "nostore", "diary")
STORE = os.path.join(FIXTURES, "store", "diary")
EXPORT = os.path.join(FIXTURES, "store", "export.jsonl")
V1 = os.path.join(FIXTURES, "v1")
BOOTSTRAP = os.path.join(TESTS, os.pardir, os.pardir, "skills", "bootstrap", "SKILL.md")
HAVE_GIT = shutil.which("git") is not None
DATE = "2026-12-01"
# The always-local assistant rules upgrade adds in Hybrid and Private (scope.ASSISTANT_LOCAL).
ASSISTANT = "\n# Memtoad: AI assistant files\n.claude/settings.local.json\nCLAUDE.local.md\n.aider.chat.history.md\n" \
            ".aider.input.history\n.specstory/\n.playwright-mcp/\n"
# Hybrid1x's fixture commits .claude/settings.local.json: upgrade doesn't add its rule, and check asks instead.
ASSISTANT_BUT_TRACKED = ASSISTANT.replace(".claude/settings.local.json\n", "")

V3_BLOCK = """## Project Memory
<!-- memtoad:version:3 -->
- [diary/session_context.md](diary/session_context.md) — current state and recent work
- [diary/architectural_decisions.md](diary/architectural_decisions.md) — design principles and non-negotiable patterns
- [diary/lessons_learned.md](diary/lessons_learned.md) — anti-patterns and hard-won insights

Commits that touch more than documentation are gated on `diary/` being staged — a plugin hook denies `git commit` otherwise. Run `/committer` first to update and stage the diary.

"""
STORE_PARAGRAPH = ("<!-- memtoad:store -->\nEnhanced memory is on: `architectural_decisions.md` and `lessons_learned.md` "
                   "are an Index plus one-paragraph digests; the full text of every entry is in the tracked store "
                   "`diary/memstore/`. Memstore command: `conda activate x && python -m memstore` (`index`, "
                   "`get <pointer>`, `search \"<query>\"`, `ingest diary`, `compact`, `set-label`, `check-pointers`). "
                   "Never run the `chroma` CLI on the store.\n")
V1_BLOCK = """## Project Memory

Cross-project decisions, lessons, and current work live in [`diary/`](diary/):
- [`diary/session_context.md`](diary/session_context.md) — current state and recent work
- [`diary/architectural_decisions.md`](diary/architectural_decisions.md) — design principles and non-negotiable patterns
- [`diary/lessons_learned.md`](diary/lessons_learned.md) — anti-patterns and hard-won insights

**Before making any git commit**, always run `/session-historian` first to update the diary with what was accomplished. The diary is the primary context source for future sessions and for `/grill-me` — skipping this step means the next session starts blind.

Commit workflow:
1. Tests pass
2. `/session-historian` — update diary
3. `git commit` — with a message informed by what `/session-historian` recorded
"""
HAND = "# My project\n\nHand-written text that upgrade must keep.\n"


def git(top, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=top,
                          check=True, capture_output=True, text=True).stdout


def snapshot(top, home):
    """Every file under the project and the fake home, with its bytes; .git is left out."""
    found = {}
    for base in (top, home):
        for d, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x != ".git"]
            for name in files:
                path = os.path.join(d, name)
                with open(path, "rb") as fh:
                    found[path] = fh.read()
            if not files and not dirs:
                found[d + os.sep] = b""
    return found


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class UpgradeCase(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="memtoad-upgrade-")
        self.addCleanup(shutil.rmtree, self.base)
        self.top = os.path.join(self.base, "project")
        self.home = os.path.join(self.base, "home")
        os.makedirs(self.top)
        os.makedirs(self.home)
        patcher = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                               "XDG_CONFIG_HOME": os.devnull, "HOME": self.home})
        patcher.start()
        self.addCleanup(patcher.stop)
        git(self.top, "init", "-q")
        self.diary = os.path.join(self.top, "diary")
        self.backup = os.path.join(self.base, "backup")

    def write(self, rel, text):
        path = os.path.join(self.top, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fmt.write_text(path, text)
        return path

    def read(self, rel):
        with open(os.path.join(self.top, rel), encoding="utf-8") as fh:
            return fh.read()

    def exists(self, rel):
        return os.path.exists(os.path.join(self.top, rel))

    def commit(self):
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "before the upgrade", "--allow-empty")

    def install(self, src=NOSTORE, gitignore="# Memtoad\n# diary/ is fully tracked (shared mode)\n",
                claude=V3_BLOCK + HAND):
        shutil.copytree(src, self.diary)
        if gitignore is not None:
            self.write(".gitignore", "node_modules/\n\n" + gitignore)
        if claude is not None:
            self.write("CLAUDE.md", claude)
        self.commit()

    def survey(self, **kw):
        kw.setdefault("date", DATE)
        return upgrade.survey(self.diary, **kw)

    def upgrade(self, **kw):
        """Survey into the backup and apply, as `memtoad upgrade --yes` does."""
        os.makedirs(self.backup)
        plan = self.survey(work=os.path.join(self.backup, "migrated"), **kw)
        self.assertEqual(plan.blockers, [], plan.blockers)
        upgrade.apply(plan, self.backup)
        return plan

    def assert_clean_3(self, mode):
        report = check.run(self.diary)
        self.assertEqual(report.errors, [], [p.message for p in report.errors])
        self.assertEqual(report.diary.mode, mode)
        again = self.survey()
        self.assertEqual((again.state, again.blockers), ("nothing", []))
        self.assertEqual(upgrade.inventory(self.diary), [])
        for stem in ("architectural_decisions", "lessons_learned"):
            self.assertIn("Generated from", self.read(f"diary/{stem}.md"))
        self.assertFalse(self.exists("diary/memstore"))

    def assert_3_0_section_is_replaced(self, mode):
        """A 3.0 install's section (version 4) becomes the current one when upgrade runs again."""
        current = upgrade.claude_block(mode).rstrip("\n")  # the file may end with it
        self.assertIn(current, self.read("CLAUDE.md"))
        v4 = current.replace("<!-- memtoad:version:5 -->", "<!-- memtoad:version:4 -->").replace(
            "`/committer` to commit.", "`/committer` before a commit.")
        self.write("CLAUDE.md", self.read("CLAUDE.md").replace(current, v4))
        self.commit()
        self.assertEqual(upgrade.inventory(self.diary), ["CLAUDE.md"])
        self.assertEqual(self.survey().state, "ready")
        shutil.rmtree(self.backup)
        self.upgrade()
        self.assertIn(current, self.read("CLAUDE.md"))
        self.assert_clean_3(mode)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["upgrade", "--diary", self.diary, "--date", DATE, *args])
        return code, out.getvalue() + err.getvalue()


class Shared20(UpgradeCase):
    def test_the_plan_writes_nothing_and_says_what_it_will_do(self):
        self.install()
        before = snapshot(self.top, self.home)
        plan = self.survey()
        self.assertEqual((plan.state, plan.mode, plan.blockers), ("ready", "shared", []))
        self.assertEqual(snapshot(self.top, self.home), before)
        text = upgrade.describe(plan)
        for fragment in ("diary/architectural_decisions.md", "diary/session_context.md", "CLAUDE.md", ".gitignore",
                         "diary/records/", "no differences"):
            self.assertIn(fragment, text)

    def test_upgrade_leaves_a_clean_3_install(self):
        self.install()
        self.upgrade()
        self.assert_clean_3("shared")
        claude = self.read("CLAUDE.md")
        self.assertTrue(claude.startswith("## Project Memory\n<!-- memtoad:version:5 -->\n"), claude)
        self.assertTrue(claude.endswith(HAND))
        self.assertNotIn("version:3", claude)
        self.assert_3_0_section_is_replaced("shared")
        self.assertEqual(self.read(".gitignore"), "node_modules/\n\n# Memtoad\n# diary/ is fully tracked\n")
        # In Shared the session view sits where the 2.0 file was, and is generated now.
        self.assertIn("Generated from", self.read("diary/session_context.md"))

    def test_the_backup_holds_every_file_changed_or_deleted_and_the_migration_report(self):
        self.install()
        originals = {rel: self.read(rel) for rel in ("CLAUDE.md", ".gitignore", "diary/lessons_learned.md")}
        self.upgrade()
        for rel, text in originals.items():
            with open(os.path.join(self.backup, "originals", rel), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), text)
        self.assertTrue(os.path.isfile(os.path.join(self.backup, "migrated", "migration-report.md")))

    def test_rerun_says_nothing_to_do(self):
        self.install()
        self.upgrade()
        before = snapshot(self.top, self.home)
        code, out = self.cli()
        self.assertEqual(code, 0, out)
        self.assertIn("nothing to do", out.lower())
        code, out = self.cli("--yes")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing to do", out.lower())
        self.assertEqual(snapshot(self.top, self.home), before)

    def test_uncommitted_changes_block_it(self):
        self.install()
        self.write("CLAUDE.md", self.read("CLAUDE.md") + "more\n")
        plan = self.survey()
        self.assertEqual(plan.state, "blocked")
        self.assertTrue(any("CLAUDE.md" in b and "commit" in b for b in plan.blockers), plan.blockers)

    def test_a_difference_the_comparison_finds_stops_it(self):
        self.install()
        fake = os.path.join(self.base, "compare.py")
        fmt.write_text(fake, "import sys\nprint('1 entries compared; DIFFERENCES')\nsys.exit(1)\n")
        with mock.patch.object(upgrade, "COMPARE", fake):
            plan = self.survey()
        self.assertEqual(plan.state, "blocked")
        self.assertTrue(any("DIFFERENCES" in b for b in plan.blockers), plan.blockers)

    def test_a_failure_puts_every_byte_back(self):
        self.install()
        before = snapshot(self.top, self.home)
        os.makedirs(self.backup)
        plan = self.survey(work=os.path.join(self.backup, "migrated"))
        with mock.patch("memtoad.render.run", side_effect=RuntimeError("boom")):
            with self.assertRaises(upgrade.UpgradeError):
                upgrade.apply(plan, self.backup)
        self.assertEqual(snapshot(self.top, self.home), before)

    def apply_fails(self, change, mutate=None):
        """Survey, `change` the plan, and apply: it must fail with `mutate` patched and leave every byte as it was."""
        before = snapshot(self.top, self.home)
        os.makedirs(self.backup)
        plan = self.survey(work=os.path.join(self.backup, "migrated"))
        change(plan)
        with (mutate or contextlib.nullcontext)():
            with self.assertRaises(upgrade.UpgradeError) as caught:
                upgrade.apply(plan, self.backup)
        self.assertEqual(snapshot(self.top, self.home), before)
        return str(caught.exception)

    def test_records_that_changed_after_the_survey_are_caught_in_place(self):
        self.install()

        def damage(plan):
            path = os.path.join(plan.work, "records", "decisions", "retries-use-backoff.md")
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            fmt.write_text(path, text.replace("### Why", "### Because"))
        self.assertIn("don't match the 2.0 diary", self.apply_fails(damage))

    def test_check_errors_or_a_moved_mode_after_render_undo_it_all(self):
        self.install()
        real = check.run

        def lying(errors, mode):
            calls = []

            def run(diary, use_git=True):  # render's own check comes first and is told the truth
                report = real(diary, use_git=use_git)
                calls.append(use_git)
                if use_git and calls.count(True) > 1:
                    report.diary.mode = mode
                    if errors:
                        report.diary.error(diary, "planted")
                return report
            return lambda: mock.patch("memtoad.check.run", side_effect=run)
        self.assertIn("planted", self.apply_fails(lambda plan: None, lying(True, "shared")))
        shutil.rmtree(self.backup)
        self.assertIn("tracking mode private", self.apply_fails(lambda plan: None, lying(False, "private")))

    def test_a_hand_edited_section_is_left_for_the_owner(self):
        self.install(claude=V3_BLOCK.replace("Run `/committer`", "Always run `/committer`") + HAND)
        self.upgrade()
        claude = self.read("CLAUDE.md")
        self.assertIn("Always run `/committer`", claude)
        self.assertNotIn("version:5", claude)
        left = self.survey()
        self.assertEqual(left.state, "nothing")
        self.assertTrue(any("CLAUDE.md" in item for item in left.left), left.left)

    def test_a_claude_md_without_the_section_gets_it_at_the_top(self):
        self.install(claude=HAND)
        self.upgrade()
        self.assertEqual(self.read("CLAUDE.md"), upgrade.claude_block("shared") + HAND)

    def test_the_section_matches_bootstrap(self):
        with open(BOOTSTRAP, encoding="utf-8") as fh:
            self.assertIn(upgrade.claude_block("shared"), fh.read())


class Hybrid1x(UpgradeCase):
    """An install by the 1.x installer: its .gitignore block, MEMTOAD_INIT.md and project-local skill copies."""

    def setUp(self):
        super().setUp()
        shutil.copytree(os.path.join(V1, ".claude"), os.path.join(self.top, ".claude"))
        self.write(".claude/settings.local.json", "{}\n")
        self.write("MEMTOAD_INIT.md", "# Memtoad Initialization\n\nSteps.\n")
        state = os.path.join(self.home, ".claude", "projects",
                             self.top.replace("/", "-").lstrip("-"), "historian_state.json")
        os.makedirs(os.path.dirname(state))
        fmt.write_text(state, "{}\n")
        self.state = state
        self.install(gitignore="# Memtoad [mode: hybrid]\nMEMTOAD_INIT.md\ndiary/session_context.md\n# End Memtoad\n",
                     claude=HAND + "\n\n" + V1_BLOCK)
        self.secret = self.read("diary/session_context.md")

    def test_upgrade_leaves_a_clean_3_install(self):
        plan = self.upgrade()
        self.assert_clean_3("hybrid")
        self.assertEqual(self.read(".gitignore"), "node_modules/\n\n# Memtoad\ndiary/local/\n" + ASSISTANT_BUT_TRACKED)
        for rel in ("MEMTOAD_INIT.md", ".claude/skills", ".claude/commands", "diary/session_context.md"):
            self.assertFalse(self.exists(rel), rel)
        self.assertTrue(self.exists(".claude/settings.local.json"))  # not memtoad's
        self.assertFalse(os.path.exists(self.state))
        self.assertTrue(self.read("CLAUDE.md").startswith(HAND))
        self.assertIn("(diary/local/session_context.md)", self.read("CLAUDE.md"))
        self.assert_3_0_section_is_replaced("hybrid")
        self.assertIn("historian_state.json", upgrade.describe(plan))

    def test_the_plan_says_what_only_the_backup_keeps_and_what_to_stage(self):
        text = upgrade.describe(self.survey())
        for rel in ("MEMTOAD_INIT.md", "diary/session_context.md"):
            line = next(l for l in text.split("\n") if f" {rel} —" in l)
            self.assertIn("only the backup keeps a copy", line)
        self.assertIn("its generated view takes its place", text)
        code, out = self.cli("--yes", "--backup", self.backup)
        self.assertEqual(code, 0, out)
        stage = next(l for l in out.split("\n") if "git add -A --" in l)
        for rel in ("diary/records", "diary/architectural_decisions.md", "diary/lessons_learned.md", ".gitignore",
                    "CLAUDE.md", ".claude/skills/startup/SKILL.md"):
            self.assertIn(" " + rel, stage)
        self.assertNotIn(" diary ", stage + " ")  # never all of diary/
        self.assertNotIn("MEMTOAD_INIT.md", stage)  # ignored, so git can't stage it
        git(self.top, *stage.split()[1:])  # it stages cleanly
        self.assertIn("Not committed yet", upgrade.describe(self.survey()))
        git(self.top, "commit", "-qm", "upgrade")
        self.assertEqual(git(self.top, "status", "--porcelain"), "")
        self.assertNotIn("Not committed yet", upgrade.describe(self.survey()))

    def test_nothing_local_reaches_git(self):
        self.upgrade()
        names = git(self.top, "ls-files", "-z", "-co", "--exclude-standard").split("\0")
        tracked = ""
        for name in filter(None, names):
            if os.path.isfile(os.path.join(self.top, name)):  # ls-files -c still lists a deleted tracked file
                with open(os.path.join(self.top, name), encoding="utf-8") as fh:
                    tracked += fh.read()
        for line in self.secret.split("\n"):
            if len(line.strip()) > 12 and not line.startswith("#"):
                self.assertNotIn(line, tracked)
        with open(os.path.join(self.backup, "originals", "diary", "session_context.md"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), self.secret)  # git never had it, so the backup keeps it

    def test_local_records_are_never_written_where_git_would_track_them(self):
        before = snapshot(self.top, self.home)
        os.makedirs(self.backup)
        plan = self.survey(work=os.path.join(self.backup, "migrated"))
        plan.edits = [(p, why, "node_modules/\n" if p.endswith(".gitignore") else new) for p, why, new in plan.edits]
        with self.assertRaises(upgrade.UpgradeError) as caught:
            upgrade.apply(plan, self.backup)
        self.assertIn("doesn't ignore diary/local/", str(caught.exception))
        self.assertEqual(snapshot(self.top, self.home), before)

    def test_a_gitignore_without_a_final_newline(self):
        self.write(".gitignore", self.read(".gitignore").rstrip("\n"))
        self.commit()
        self.upgrade()
        self.assert_clean_3("hybrid")

    def test_a_local_wrapper_that_calls_the_store_is_listed_not_deleted(self):
        self.write(".claude/skills/my-startup/SKILL.md", "Run `memstore index` first.\n")
        self.commit()
        plan = self.survey()
        self.assertTrue(any("my-startup" in item for item in plan.left), plan.left)
        self.upgrade()
        self.assertTrue(self.exists(".claude/skills/my-startup/SKILL.md"))
        self.assertTrue(any("my-startup" in item for item in self.survey().left))

    def test_a_hybrid_diary_with_no_session_file(self):
        os.remove(os.path.join(self.diary, "session_context.md"))
        self.commit()
        self.upgrade()
        self.assert_clean_3("hybrid")
        self.assertEqual(self.read(".gitignore"), "node_modules/\n\n# Memtoad\ndiary/local/\n" + ASSISTANT_BUT_TRACKED)

    def test_an_edited_skill_copy_is_left(self):
        self.write(".claude/skills/startup/SKILL.md", self.read(".claude/skills/startup/SKILL.md") + "mine\n")
        self.commit()
        self.upgrade()
        self.assertTrue(self.exists(".claude/skills/startup/SKILL.md"))
        self.assertFalse(self.exists(".claude/skills/grill-me"))
        self.assertTrue(any(".claude/skills/startup/SKILL.md" in item for item in self.survey().left))

    def test_the_shipped_copies_are_known(self):
        for d, _, files in os.walk(os.path.join(V1, ".claude")):
            for name in files:
                path = os.path.join(d, name)
                with open(path, "rb") as fh:
                    rel = os.path.relpath(path, V1).replace(os.sep, "/")
                    self.assertIn(hashlib.sha256(fh.read()).hexdigest(), upgrade.SHIPPED_COPIES[rel], rel)


class Private20(UpgradeCase):
    def test_upgrade_leaves_a_clean_3_install(self):
        self.install(gitignore="# Memtoad\ndiary/\nCLAUDE.md\n")
        self.upgrade()
        self.assert_clean_3("private")
        self.assertFalse(self.exists("diary/records"))
        self.assertEqual(self.read(".gitignore"), "node_modules/\n\n# Memtoad\ndiary/\nCLAUDE.md\n" + ASSISTANT)
        self.assertTrue(self.read("CLAUDE.md").startswith(upgrade.claude_block("private")))
        self.assert_3_0_section_is_replaced("private")


class AssistantRules3x(UpgradeCase):
    """A project already on 3.x, set up before 3.2: /upgrade adds the always-local assistant rules."""

    def three_x(self, gitignore):
        self.install(gitignore=gitignore)
        self.upgrade()
        shutil.rmtree(self.backup)
        text = self.read(".gitignore")
        self.write(".gitignore", text.split("\n# Memtoad: AI assistant files\n")[0])  # as 3.1 left it
        self.commit()

    def test_a_hybrid_3x_install_gets_the_rules_and_then_has_nothing_to_do(self):
        self.three_x("# Memtoad\ndiary/session_context.md\n")
        plan = self.survey()
        self.assertEqual(plan.state, "ready")
        self.assertIn("AI assistant files that may hold a conversation stay on this machine",
                      upgrade.describe(plan))
        self.upgrade()
        self.assertTrue(self.read(".gitignore").endswith(ASSISTANT))
        self.commit()
        self.assert_clean_3("hybrid")

    def test_a_keep_answer_and_a_tracked_file_are_left_to_the_owner(self):
        self.three_x("# Memtoad\ndiary/\nCLAUDE.md\n")
        self.write(".gitignore", self.read(".gitignore") + "\n# Memtoad: AI assistant files\n!.aider.chat.history.md\n")
        self.write("CLAUDE.local.md", "mine\n")
        self.commit()
        self.upgrade()
        text = self.read(".gitignore")
        self.assertTrue(text.endswith("# Memtoad: AI assistant files\n!.aider.chat.history.md\n"
                                      ".claude/settings.local.json\n.aider.input.history\n.specstory/\n"
                                      ".playwright-mcp/\n"), text)

    def test_a_rule_the_project_already_has_is_not_added_again(self):
        self.three_x("# Memtoad\ndiary/session_context.md\n")
        self.write(".gitignore", self.read(".gitignore") + ".aider*\n.specstory/\n")
        self.commit()
        self.upgrade()
        text = self.read(".gitignore")
        for entry in (".aider.chat.history.md", ".aider.input.history"):
            self.assertNotIn(entry, text)
        self.assertEqual(text.count(".specstory/"), 1)
        self.assertIn(".playwright-mcp/", text)

    def test_a_note_in_the_diary_is_never_staged_by_upgrade(self):
        self.three_x("# Memtoad\ndiary/session_context.md\n")
        self.write("diary/my_notes.md", "a private note\n")
        self.write(".claude/settings.local.json", "{}\n")
        code, out = self.cli("--yes", "--backup", self.backup)
        self.assertEqual(code, 0, out)
        stage = next(l for l in out.split("\n") if "git add -A --" in l)
        git(self.top, *stage.split()[1:])
        self.assertEqual(git(self.top, "diff", "--cached", "--name-only"), ".gitignore\n")
        for line in upgrade.describe(self.survey()).split("\n"):
            if line.startswith("Not committed yet"):
                self.assertNotIn("my_notes", line)
                self.assertNotIn("settings.local", line)

    def exclude(self):
        path = os.path.join(self.top, ".git", "info", "exclude")
        return self.read(".git/info/exclude") if os.path.isfile(path) else ""

    def test_a_hidden_project_gets_the_rules_in_exclude_and_none_in_gitignore(self):
        with open(os.path.join(self.top, ".git", "info", "exclude"), "a") as fh:
            fh.write("diary/\nCLAUDE.md\n.claude/\n")
        self.write("tracked.txt", "x\n")
        self.install(gitignore=None)
        plan = self.survey()
        self.assertIn("hidden from git here", upgrade.describe(plan))
        code, out = self.cli("--yes", "--backup", self.backup)
        self.assertEqual(code, 0, out)
        self.assertFalse(self.exists(".gitignore"))  # nothing in git says memtoad is here
        self.assertTrue(self.exclude().endswith("\n# Memtoad: AI assistant files\nCLAUDE.local.md\n.aider.chat.history.md\n"
                                                ".aider.input.history\n.specstory/\n.playwright-mcp/\n"), self.exclude())
        self.assertNotIn(".git/", "".join(l for l in out.split("\n") if "git add" in l))  # never staged
        self.assertIn("  - .git/info/exclude — AI assistant files", out)
        self.assertEqual(git(self.top, "status", "--porcelain"), "")
        report = check.run(self.diary)
        self.assertEqual((report.diary.mode, report.diary.hidden, report.errors), ("private", True, []))
        self.assertEqual(self.survey().state, "nothing")

    def test_the_owners_work_under_claude_is_not_the_upgrades(self):
        self.install(gitignore="# Memtoad\ndiary/session_context.md\n")
        self.upgrade()
        self.write(".claude/agents/reviewer.md", "mine\n")
        self.commit()
        self.write(".claude/agents/reviewer.md", "mine, edited\n")
        plan = self.survey()
        self.assertEqual((plan.state, plan.uncommitted), ("nothing", []))

    def test_shared_gets_no_rules(self):
        self.install()
        self.upgrade()
        self.assertNotIn("AI assistant files", self.read(".gitignore"))
        self.commit()
        self.assertEqual(self.survey().state, "nothing")


class Store20(UpgradeCase):
    def setUp(self):
        super().setUp()
        self.install(src=STORE, claude=V3_BLOCK.replace("insights\n\n", "insights\n" + STORE_PARAGRAPH + "\n") + HAND)
        self.write(".gitattributes", "*.png binary\ndiary/memstore/** binary\n")
        self.commit()
        self.diary_only = os.path.join(self.base, "diary-only.jsonl")
        with open(EXPORT, encoding="utf-8") as fh:
            fmt.write_text(self.diary_only, "".join(l for l in fh if '"id": "diary/' in l))

    def test_without_an_export_it_says_how_to_make_one(self):
        plan = self.survey()
        self.assertEqual(plan.state, "blocked")
        self.assertTrue(any("export" in b for b in plan.blockers), plan.blockers)

    def test_rows_that_are_not_diary_entries_need_the_owners_word(self):
        plan = self.survey(export=EXPORT)
        self.assertEqual(plan.state, "blocked")
        self.assertTrue(any("project_rows" in b and "--drop-store" in b for b in plan.blockers), plan.blockers)
        self.assertEqual(self.survey(export=EXPORT, drop_store=True).blockers, [])

    def test_a_store_changed_by_its_export_does_not_stop_it(self):
        with open(os.path.join(self.diary, "memstore", "README"), "a", encoding="utf-8") as fh:
            fh.write("chroma touched this\n")
        self.assertEqual(self.survey(export=self.diary_only).blockers, [])

    def test_upgrade_leaves_a_clean_3_install(self):
        self.upgrade(export=self.diary_only)
        self.assert_clean_3("shared")
        self.assertEqual(self.read(".gitattributes"), "*.png binary\n")
        claude = self.read("CLAUDE.md")
        self.assertNotIn("memtoad:store", claude)
        self.assertNotIn("\n\n\n", claude)
        self.assertTrue(os.path.isfile(os.path.join(self.backup, "export.jsonl")))
        self.assertTrue(os.path.isdir(os.path.join(self.backup, "originals", "diary", "memstore")))


class States(UpgradeCase):
    def test_no_install_at_all(self):
        self.write("README.md", "x\n")
        self.commit()
        plan = self.survey()
        self.assertEqual(plan.state, "nothing")
        self.assertIn("/bootstrap", upgrade.describe(plan))

    def test_an_interrupted_upgrade_is_named(self):
        self.install()
        os.makedirs(os.path.join(self.diary, "records"))
        plan = self.survey()
        self.assertEqual(plan.state, "blocked")
        self.assertTrue(any("interrupted" in b for b in plan.blockers), plan.blockers)

    def test_git_is_required(self):
        shutil.rmtree(os.path.join(self.top, ".git"))
        shutil.copytree(NOSTORE, self.diary)
        plan = self.survey()
        self.assertEqual(plan.state, "blocked")
        self.assertTrue(any("git" in b for b in plan.blockers), plan.blockers)

    def test_the_cli_asks_for_yes_first(self):
        self.install()
        before = snapshot(self.top, self.home)
        code, out = self.cli()
        self.assertEqual(code, 0, out)
        self.assertIn("--yes", out)
        self.assertEqual(snapshot(self.top, self.home), before)
        code, out = self.cli("--yes", "--backup", self.backup)
        self.assertEqual(code, 0, out)
        self.assertIn(self.backup, out)
        self.assertTrue(layout.load(self.diary).records)
        self.assertTrue(re.search(r"commit", out))


if __name__ == "__main__":
    unittest.main()
