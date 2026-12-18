"""Acceptance test for local scope by mode (design §4.11, §5.2). Written before the feature.

The invariant: nothing local ever reaches anything git tracks. The sentinel test plants a distinct marker in every kind
of local file and looks for it in every tracked output. `TRACKED_PRODUCERS` lists everything that writes tracked
output; a command that becomes real must be added there, and a test fails until it is.
"""

import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import memtoad_testkit as kit
from memtoad import check, cli, fmt, gitscope, migrate, scope

HAVE_GIT = shutil.which("git") is not None
# The developer's own git configuration (a global excludes file, say) must not decide what these tests see.
ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
       "XDG_CONFIG_HOME": os.devnull}  # git reads $XDG_CONFIG_HOME/git/ignore without any config
HYBRID = "diary/local/\n"
DATE = "2026-11-30"


def git(top, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=top,
                          check=True, capture_output=True, text=True).stdout


def messages(report, level=None):
    return [p.message for p in report.diary.problems if level is None or p.level == level]


def state(body="Current state.\n"):
    return {"id": "state", "kind": "state", "date": DATE}, body


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class RepoCase(kit.DiaryCase):
    """self.diary sits in a real git repository at self.top."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.top = self.tmp
        git(self.top, "init", "-q")

    def ignore(self, text):
        fmt.write_text(os.path.join(self.top, ".gitignore"), text)
        git(self.top, "add", "-f", ".gitignore")  # a rule may hide the file itself

    def assert_error(self, fragment, report=None):
        report = report or check.run(self.diary)
        found = messages(report, "error")
        self.assertTrue(any(fragment in m for m in found), f"{fragment!r} not in {found}")
        return report

    def hybrid(self):
        self.ignore(HYBRID)
        self.add(kit.decision("rule-a", "Rule A holds.\n"))
        self.add(kit.decision("rule-b", "Rule B holds.\n"))
        self.add(state(), root="local")


class Mode(RepoCase):
    def test_shared(self):
        self.add(kit.decision("a"))
        self.add(state())
        report = check.run(self.diary)
        self.assertEqual((report.diary.mode, report.diary.problems), ("shared", []))
        self.assertIn("verified with git", report.scope_note)

    def test_hybrid(self):
        self.hybrid()
        report = check.run(self.diary)
        self.assertEqual((report.diary.mode, report.diary.problems), ("hybrid", []))

    def test_a_rule_for_dotfiles_does_not_move_the_mode(self):
        self.ignore(".*\n")
        self.add(kit.decision("a"))
        self.assertEqual(check.run(self.diary).diary.mode, "shared")

    def test_private(self):
        self.ignore("diary/\nCLAUDE.md\n")
        self.add(kit.decision("a"), root="local")
        self.add(state(), root="local")
        report = check.run(self.diary)
        self.assertEqual((report.diary.mode, report.diary.problems), ("private", []))

    def test_a_fresh_hybrid_clone_is_hybrid_not_shared(self):
        self.hybrid()
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "x")
        clone = tempfile.mkdtemp(prefix="memtoad-clone-")
        self.addCleanup(shutil.rmtree, clone)
        git(clone, "clone", "-q", self.top, "c")
        diary = os.path.join(clone, "c", "diary")
        self.assertEqual(os.listdir(diary), ["records"])  # local/ never reaches a clone
        self.assertEqual(check.run(diary).diary.mode, "hybrid")
        # The leak this prevents: a state record written into the tracked root of that clone.
        fmt.write_text(os.path.join(diary, "records", "state.md"), fmt.emit_record(*state()))
        self.assert_error("belongs in local/", check.run(diary))

    def test_hybrid_before_any_tracked_record_is_not_private(self):
        self.ignore(HYBRID)
        self.add(state(), root="local")
        self.assertEqual(check.run(self.diary).diary.mode, "hybrid")

    def test_records_ignored_but_not_local_is_an_error(self):
        self.ignore("diary/records/\n")
        self.add(kit.decision("a"))
        self.assert_error("git ignores records/ but not local/")

    def test_outside_git_the_roots_decide_and_the_note_says_unverified(self):
        shutil.rmtree(os.path.join(self.top, ".git"))
        self.add(kit.decision("a"))
        report = check.run(self.diary)
        self.assertEqual((report.diary.mode, report.diary.problems), ("shared", []))
        self.assertIn("not verified", report.scope_note)

    def test_git_verification_can_be_skipped_for_a_scratch_tree(self):
        self.ignore("diary/\n")
        self.add(kit.decision("a"))  # a scratch tree under an ignored directory
        report = check.run(self.diary, use_git=False)
        self.assertEqual(report.diary.problems, [])
        self.assertIn("not verified", report.scope_note)

    def test_a_rule_that_does_not_travel_with_clones_is_a_warning(self):
        self.hybrid()
        os.remove(os.path.join(self.top, ".gitignore"))
        with open(os.path.join(self.top, ".git", "info", "exclude"), "a") as fh:
            fh.write(HYBRID)
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertTrue(any("a clone won't have it" in m for m in messages(report, "warning")), messages(report))


class UncommittedRules(RepoCase):
    """A clone gets the committed .gitignore, so a rule that is only on this machine protects only this machine."""

    def assert_warned(self, expected):
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertEqual(any("isn't staged" in m for m in messages(report, "warning")), expected, messages(report))

    def test_hybrid_and_private(self):
        for text, root in ((HYBRID, "records"), ("diary/\n", "local")):
            shutil.rmtree(self.diary)
            fmt.write_text(os.path.join(self.top, ".gitignore"), text)
            self.add(kit.decision("a"), root=root)
            git(self.top, "rm", "-qf", "--cached", "--ignore-unmatch", ".gitignore")
            self.assert_warned(True)  # untracked
            git(self.top, "add", ".gitignore")
            self.assert_warned(False)

    def test_a_rule_added_to_a_tracked_file(self):
        self.ignore("*.log\n")
        git(self.top, "commit", "-qm", "x")
        self.add(kit.decision("a"))
        fmt.write_text(os.path.join(self.top, ".gitignore"), "*.log\n" + HYBRID)
        self.assert_warned(True)
        git(self.top, "add", ".gitignore")
        self.assert_warned(False)
        git(self.top, "commit", "-qm", "y")
        self.assert_warned(False)

    def test_shared_has_no_rule_to_lose(self):
        fmt.write_text(os.path.join(self.top, ".gitignore"), "*.log\n")
        self.add(kit.decision("a"))
        self.assert_warned(False)


class Leaks(RepoCase):
    def test_shared_with_an_unignored_local_root(self):
        self.add(kit.decision("a"))
        self.add(state(), root="local")
        self.assert_error("git doesn't ignore local/")

    def test_force_added_local_file(self):
        self.hybrid()
        git(self.top, "add", "-f", "diary/local/state.md")
        report = self.assert_error("is tracked by git")
        self.assertEqual(report.diary.mode, "hybrid")  # the mode answer doesn't move

    def test_a_staged_removal_is_a_warning_so_the_fix_can_be_committed(self):
        self.hybrid()
        git(self.top, "add", "-f", "diary/local/state.md")
        git(self.top, "commit", "-qm", "leak")
        git(self.top, "rm", "-q", "--cached", "diary/local/state.md")
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertTrue(any("still in the last commit" in m for m in messages(report, "warning")), messages(report))

    def test_negated_rule(self):
        self.hybrid()
        self.ignore("diary/local/*\n!diary/local/state.md\n")
        self.assert_error("isn't ignored by git")

    def test_an_ignored_record_would_never_be_committed(self):
        self.hybrid()
        self.ignore(HYBRID + "*.json\n")
        self.write_queue([])
        self.assert_error("would never be committed")

    def test_git_failure_is_an_error_not_a_guess(self):
        self.hybrid()
        with mock.patch.object(gitscope, "_run", side_effect=gitscope.GitError("git failed: boom")):
            self.assert_error("boom")


class PrivateLeaks(RepoCase):
    """In Private the whole diary is local, not only local/."""

    def private(self):
        self.ignore("diary/\nCLAUDE.md\n")
        self.add(kit.decision("a"), root="local")
        fmt.write_text(os.path.join(self.diary, "lessons_learned.md"), "a view, or a 2.0 original\n")

    def test_a_force_added_view(self):
        self.private()
        self.assertEqual(check.run(self.diary).diary.problems, [])
        git(self.top, "add", "-f", "diary/lessons_learned.md")
        report = self.assert_error("is tracked by git")
        self.assertEqual(report.diary.mode, "private")

    def test_an_unignored_view(self):
        self.private()
        self.ignore("diary/*\n!diary/lessons_learned.md\nCLAUDE.md\n")
        self.assert_error("isn't ignored by git")

    def test_a_committed_view_is_a_warning(self):
        self.private()
        git(self.top, "add", "-f", "diary/lessons_learned.md")
        git(self.top, "commit", "-qm", "leak")
        git(self.top, "rm", "-q", "--cached", "diary/lessons_learned.md")
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertTrue(any("still in the last commit" in m for m in messages(report, "warning")))

    def test_a_diary_hidden_through_exclude_is_noted_not_warned(self):
        # Keeping memtoad out of git on purpose: even a .gitignore line would say it is there.
        self.private()
        os.remove(os.path.join(self.top, ".gitignore"))
        with open(os.path.join(self.top, ".git", "info", "exclude"), "a") as fh:
            fh.write("diary/\n")
        report = check.run(self.diary)
        self.assertEqual((report.diary.problems, report.diary.hidden), ([], True))
        self.assertIn("hidden from git", report.scope_note)
        self.assertIn("a clone doesn't have", report.scope_note)

    def test_a_global_rule_for_the_diary_still_warns(self):
        self.private()
        os.remove(os.path.join(self.top, ".gitignore"))
        excludes = os.path.join(self.tmp, "global-ignore")
        fmt.write_text(excludes, "diary/\n")
        git(self.top, "config", "core.excludesFile", excludes)
        report = check.run(self.diary)
        self.assertFalse(report.diary.hidden)
        self.assertTrue(any("a clone won't have it" in m for m in messages(report, "warning")), messages(report))


class AroundTheDiary(RepoCase):
    """What a commit could pick up beside the diary. Only the `check` command looks (project=True)."""

    def put(self, rel, text="x\n"):
        path = os.path.join(self.top, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fmt.write_text(path, text)
        return path

    def project(self):
        return check.run(self.diary, project=True)

    def test_a_note_in_the_diary_is_an_error_and_is_never_staged(self):
        self.hybrid()
        self.put("diary/my_notes.md")
        self.put("diary/scratch/more.md")
        self.assertEqual(check.run(self.diary).errors, [])  # render and the queue aren't held up
        report = self.project()
        found = [p.path for p in report.errors if "not a diary file" in p.message]
        self.assertEqual(sorted(os.path.relpath(p, self.top) for p in found),
                         ["diary/my_notes.md", "diary/scratch/more.md"])
        self.assertEqual(report.diary.stage, [os.path.join(self.diary, "records")])

    def test_the_views_and_an_ignored_note_are_fine(self):
        self.hybrid()
        for view in ("architectural_decisions.md", "lessons_learned.md"):
            self.put("diary/" + view)
        self.put("diary/my_notes.md")
        self.ignore(HYBRID + "diary/my_notes.md\n")
        report = self.project()
        self.assertEqual(report.diary.problems, [])
        self.assertEqual([os.path.relpath(p, self.diary) for p in report.diary.stage],
                         ["records", "architectural_decisions.md", "lessons_learned.md"])

    def test_a_2_0_session_file_left_in_hybrid_is_not_a_view(self):
        self.hybrid()
        self.put("diary/session_context.md")
        self.assertTrue(any("not a diary file" in m for m in messages(self.project(), "error")))

    def test_shared_stages_its_session_view_and_a_deleted_view(self):
        self.add(kit.decision("a"))
        self.add(state())
        for view in ("architectural_decisions.md", "session_context.md"):
            self.put("diary/" + view)
        git(self.top, "add", "diary")
        git(self.top, "commit", "-qm", "x")
        os.remove(os.path.join(self.diary, "architectural_decisions.md"))
        self.assertEqual([os.path.relpath(p, self.diary) for p in self.project().diary.stage],
                         ["records", "architectural_decisions.md", "session_context.md"])

    def test_a_staged_note_is_an_error_and_a_committed_one_a_warning(self):
        self.hybrid()
        self.put("diary/my_notes.md")
        git(self.top, "add", "diary/my_notes.md")
        self.assertTrue(any("it is staged" in m for m in messages(self.project(), "error")))
        git(self.top, "commit", "-qm", "x")
        report = self.project()
        self.assertEqual(report.errors, [])
        self.assertTrue(any("git tracks it" in m for m in messages(report, "warning")))

    def test_private_stages_nothing(self):
        self.ignore("diary/\nCLAUDE.md\n")
        self.add(state(), root="local")
        self.put("diary/my_notes.md")
        report = self.project()
        self.assertEqual((report.diary.problems, report.diary.stage), ([], []))

    def test_a_tracked_conversation_is_an_error_in_hybrid_and_private(self):
        for rules in (HYBRID, "diary/\nCLAUDE.md\n"):
            with self.subTest(rules=rules):
                self.ignore(rules)
                self.add(state(), root="local")
                for rel in (".aider.chat.history.md", ".specstory/history/a.md", ".claude/settings.local.json"):
                    self.put(rel)
                    git(self.top, "add", "-f", rel)
                found = [os.path.relpath(p.path, os.path.realpath(self.top)) for p in self.project().errors]
                self.assertEqual(sorted(found), [".aider.chat.history.md", ".claude/settings.local.json",
                                                 ".specstory/history/a.md"])
                git(self.top, "rm", "-rq", "--cached", ".")

    def asked(self):
        return [ask[0] for ask in self.project().diary.asks]

    def test_an_unanswered_conversation_is_a_question_until_gitignore_answers_it(self):
        self.hybrid()
        self.put("CLAUDE.local.md")
        report = self.project()
        self.assertEqual((report.diary.problems, report.diary.asks),
                         ([], [("CLAUDE.local.md", "Claude Code's instructions for this machine", False, True)]))
        self.ignore(HYBRID + "CLAUDE.local.md\n")
        self.assertEqual(self.asked(), [])

    def test_keeping_it_in_git_is_an_answer_too(self):
        self.hybrid()
        self.put(".aider.chat.history.md")
        git(self.top, "add", ".aider.chat.history.md")
        self.put(".cursor/rules/a.mdc")
        self.assertEqual(sorted(self.asked()), [".aider.chat.history.md", ".cursor/"])
        self.ignore(HYBRID + "!.aider.chat.history.md\n!.cursor/\n")
        report = self.project()
        self.assertEqual((report.diary.problems, report.diary.asks), ([], []))

    def test_keeping_a_directory_does_not_bring_back_its_local_file(self):
        self.hybrid()
        self.put(".claude/settings.json")
        self.put(".claude/settings.local.json")
        self.assertEqual(sorted(self.asked()), [".claude/", ".claude/settings.local.json"])
        self.ignore(HYBRID + ".claude/settings.local.json\n!.claude/\n")
        self.assertEqual(self.asked(), [])
        self.assertEqual(gitscope.ignored([".claude/settings.local.json"], self.top), {".claude/settings.local.json"})

    def test_a_rule_for_what_is_inside_answers_it(self):
        self.hybrid()
        self.put(".gemini/settings.json")
        self.ignore(HYBRID + ".gemini/*\n")
        self.assertEqual(self.asked(), [])

    def test_private_asks_too(self):
        self.ignore("diary/\nCLAUDE.md\n")
        self.add(state(), root="local")
        self.put(".mcp.json", "{}\n")
        self.assertEqual(self.asked(), [".mcp.json"])

    def test_shared_asks_only_about_possible_conversations_and_nothing_is_an_error(self):
        self.add(kit.decision("a"))
        self.add(state())
        for rel in (".aider.chat.history.md", ".claude/settings.json", ".mcp.json", "CLAUDE.md"):
            self.put(rel)
            git(self.top, "add", rel)
        report = self.project()
        self.assertEqual((report.errors, report.diary.asks),
                         ([], [(".aider.chat.history.md", "aider's chat history", True, True)]))

    def test_a_rule_that_does_not_travel_with_clones_is_no_answer(self):
        self.hybrid()
        self.put(".claude/settings.local.json")
        self.put(".claude/settings.json")
        with open(os.path.join(self.top, ".git", "info", "exclude"), "a") as fh:
            fh.write(".claude/settings.local.json\n!.claude/\n")
        self.assertEqual(sorted(self.asked()), [".claude/", ".claude/settings.local.json"])

    def test_a_committed_conversation_is_a_warning_so_its_removal_can_be_committed(self):
        self.hybrid()
        self.put(".aider.input.history")
        git(self.top, "add", ".aider.input.history")
        git(self.top, "commit", "-qm", "leak")
        git(self.top, "rm", "-q", "--cached", ".aider.input.history")
        self.ignore(HYBRID + ".aider*\n")
        report = self.project()
        self.assertEqual(report.errors, [])
        self.assertTrue(any("still in the last commit" in m for m in messages(report, "warning")))

    def test_shared_settings_are_asked_about_and_instruction_files_are_not(self):
        self.hybrid()
        for rel in ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".claude/commands/x.md"):
            self.put(rel)
            git(self.top, "add", rel)
        report = self.project()
        self.assertEqual((report.diary.problems, report.diary.asks),
                         ([], [(".claude/", "Claude Code's project directory", True, False)]))

    def test_check_prints_the_line_to_stage_the_diary(self):
        self.hybrid()
        self.put("diary/lessons_learned.md")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["check", "--diary", self.diary])
        line = next(l for l in out.getvalue().splitlines() if l.startswith("stage the diary with:"))
        self.assertTrue(line.endswith(f"git add -A -- {os.path.join(self.diary, 'records')} "
                                      f"{os.path.join(self.diary, 'lessons_learned.md')}"), line)

    def test_bootstrap_ignores_every_always_local_entry(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "skills", "bootstrap",
                            "SKILL.md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        block = text.split("```\n# Memtoad: AI assistant files\n", 1)[1].split("```", 1)[0]
        self.assertEqual(block.split(), list(scope.ASSISTANT_LOCAL))

    def hide(self, rules):
        """Private, with everything in .git/info/exclude and nothing in .gitignore."""
        self.add(state(), root="local")
        with open(os.path.join(self.top, ".git", "info", "exclude"), "a") as fh:
            fh.write("diary/\nCLAUDE.md\n" + rules)

    def test_in_a_hidden_project_exclude_answers_and_questions_name_it(self):
        self.hide(".claude/\n")
        self.put(".claude/settings.local.json")
        self.put(".mcp.json", "{}\n")
        report = self.project()
        self.assertTrue(report.diary.hidden)
        self.assertEqual([a[0] for a in report.diary.asks], [".mcp.json"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["check", "--diary", self.diary])
        self.assertIn("Ignore it (.mcp.json in .git/info/exclude), or keep it in git (!.mcp.json in "
                      ".git/info/exclude)?", out.getvalue())

    def test_a_tracked_conversation_in_a_hidden_project_names_exclude(self):
        self.hide("")
        self.put(".aider.chat.history.md")
        git(self.top, "add", ".aider.chat.history.md")
        self.assertTrue(any("add .aider.chat.history.md to .git/info/exclude" in m
                            for m in messages(self.project(), "error")))

    def test_check_prints_each_question(self):
        self.hybrid()
        self.put(".specstory/history/a.md")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["check", "--diary", self.diary])
        lines = out.getvalue().splitlines()
        self.assertIn("ask: .specstory/: SpecStory's saved conversations, a possible privacy leak. Ignore it (.specstory/ in .gitignore), "
                      "or keep it in git (!.specstory/ in .gitignore)?", lines)
        self.assertEqual(lines[-1], "0 errors, 0 warnings, 1 question for the owner")


class RealGitFailures(RepoCase):
    """No mocks: git itself fails."""

    def break_index(self):
        with open(os.path.join(self.top, ".git", "index"), "wb") as fh:
            fh.write(b"not an index")

    def test_check_with_a_corrupt_index(self):
        self.hybrid()
        self.break_index()
        report = self.assert_error("scope can't be verified")
        self.assertIn("NOT verified", report.scope_note)

    def test_migrate_with_a_corrupt_index(self):
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nostore", "diary")
        shutil.copytree(src, self.diary, dirs_exist_ok=True)
        self.ignore("diary/session_context.md\n")
        self.break_index()
        out = os.path.join(self.tmp, "out")
        with self.assertRaises(migrate.MigrateError):
            migrate.run(self.diary, out, date=DATE)
        self.assertFalse(os.path.exists(out))

    def test_check_in_a_broken_repository(self):
        self.hybrid()
        fmt.write_text(os.path.join(self.top, ".git", "config"), "[core\nnot a config\n")
        self.assert_error("scope can't be verified")

    def test_check_in_a_repository_git_no_longer_recognises(self):
        self.hybrid()
        os.remove(os.path.join(self.top, ".git", "HEAD"))  # git now says "not a git repository"
        self.assert_error("scope can't be verified")

    def test_a_path_git_refuses_is_an_error(self):
        with self.assertRaises(gitscope.GitError):
            gitscope.ignored(["../outside"], self.top)

    def test_git_missing_inside_a_repository_is_an_error(self):
        self.hybrid()
        with mock.patch.dict(os.environ, {"PATH": ""}):
            self.assert_error("git could not be run")

    def test_git_missing_outside_a_repository_is_only_unverified(self):
        shutil.rmtree(os.path.join(self.top, ".git"))
        self.add(kit.decision("a"))
        with mock.patch.dict(os.environ, {"PATH": ""}):
            report = check.run(self.diary)
        self.assertEqual(report.diary.problems, [])
        self.assertIn("not verified", report.scope_note)

    def test_a_tracked_probe_name_does_not_move_the_mode(self):
        self.hybrid()
        fmt.write_text(os.path.join(self.root("local"), "memtoad-probe"), "x")
        git(self.top, "add", "-f", "diary/local/memtoad-probe")
        report = self.assert_error("is tracked by git")
        self.assertEqual(report.diary.mode, "hybrid")


class Placement(RepoCase):
    def test_hybrid(self):
        self.hybrid()
        self.add(kit.lesson("stray"), root="local")
        self.write_record(*state(), root="records")
        for name in ("misses.md", "session_context.md"):
            fmt.write_text(os.path.join(self.root("records"), name), "x\n")
        report = check.run(self.diary)
        paths = sorted(os.path.relpath(p.path, self.diary) for p in report.errors if "belongs in" in p.message)
        self.assertEqual(paths, sorted([
            os.path.join("local", "lessons", "stray.md"),
            os.path.join("records", "misses.md"), os.path.join("records", "session_context.md"),
            os.path.join("records", "state.md")]))

    def test_hybrid_carried_text_keeps_its_files_scope(self):
        self.hybrid()
        for stem, root in (("session_context", "records"), ("lessons_learned", "local")):
            self.write_record({"id": stem, "kind": "carried", "date": DATE, "source": f"diary/{stem}.md"}, "x\n",
                              root=root)
        found = [p for p in check.run(self.diary).errors if "belongs in" in p.message]
        self.assertEqual(len(found), 2, found)

    def test_private_has_nothing_under_records(self):
        self.ignore("diary/\n")
        self.add(kit.decision("a"), root="local")
        self.add(kit.decision("b"))
        self.assert_error("belongs in local/")


class Relations(RepoCase):
    def test_tracked_record_can_not_supersede_a_local_one(self):
        self.hybrid()
        self.add(kit.decision("local-rule"), root="local")
        self.add(kit.decision("rule-c", supersedes=["local-rule"]))
        self.assert_error("a tracked record can't refer to a local one")

    def test_tracked_row_can_not_name_a_local_record(self):
        self.hybrid()
        self.add(kit.decision("local-rule"), root="local")
        self.write_queue([
            kit.row("q-0001", "local-rule", None, "Rule A holds.", found_by="owner"),
            kit.row("q-0002", "rule-a", "local-rule", "Rule A holds."),
            kit.row("q-0003", None, "rule-b", "Rule B holds.", suspects=["local-rule"])])
        report = check.run(self.diary)
        self.assertEqual(sum("a tracked row can't name a local record" in m for m in messages(report, "error")), 3)

    def test_local_may_refer_to_tracked(self):
        self.hybrid()
        self.add(state("Rule A seems narrowed.\n"), root="local")
        self.write_queue([kit.row("q-0001", "rule-a", None, "seems narrowed", found_by="owner")], root="local")
        self.assertEqual(check.run(self.diary).diary.problems, [])

    def test_a_settled_tracked_row_quoting_local_text_is_an_error(self):
        self.hybrid()
        self.add(state("private words\n"), root="local")
        self.write_queue([kit.row("q-0001", "rule-a", None, "private words", found_by="owner", state="applied",
                                  outcome="retired")])
        self.assert_error("quotes local text")

    def test_an_owners_words_in_a_tracked_row_may_not_be_local_text(self):
        self.hybrid()
        self.add(state("private words\n"), root="local")
        self.write_queue([kit.row("q-0001", "rule-a", None, "private words", found_by="owner")])
        self.assert_error("quotes local text")

    def test_a_tracked_migration_row_from_the_local_file_is_an_error(self):
        self.hybrid()
        self.write_queue([kit.row("q-0001", "rule-a", None, "a flag", found_by="compaction",
                                  source="diary/session_context.md")])
        self.assert_error("comes from a local 2.0 file")


# ---------------------------------------------------------------------------------------------------- sentinels

def tree_text(root):
    found = {}
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            path = os.path.join(dirpath, name)
            with open(path, encoding="utf-8") as fh:
                found[path] = fh.read()
    return found


def committable_text(top):
    """Everything git holds or would add: the oracle for a live diary, whatever directory a leak lands in."""
    names = git(top, "ls-files", "-z", "-co", "--exclude-standard").split("\0")
    found = {}
    for name in filter(None, names):
        with open(os.path.join(top, name), encoding="utf-8") as fh:
            found[name] = fh.read()
    return found


def sentinel_hybrid_20(case):
    """A Hybrid 2.0 diary whose ignored file is full of sentinels: (its lines, a seeds file)."""
    case.ignore("diary/session_context.md\n")
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nostore", "diary")
    shutil.copytree(src, case.diary, dirs_exist_ok=True)
    path = os.path.join(case.diary, "session_context.md")
    lines = case.read(path).split("\n")
    lines = [l if not l or l.startswith(("#", "*Last")) else f"{l} SENTINEL-src-{i}" for i, l in enumerate(lines)]
    flag = next(l for l in lines if "Possible supersession" in l)
    fmt.write_text(path, "\n".join(lines))
    seeds = os.path.join(case.tmp, "seeds.json")
    fmt.write_text(seeds, fmt.dumps([{"file": "diary/session_context.md", "quote": flag, "found_by": "compaction",
                                      "subject": "cache-is-per-endpoint"},
                                     {"file": "diary/architectural_decisions.md", "quote": "An odd trailing line",
                                      "found_by": "migration", "subject": "cache-is-per-endpoint"}]))
    return lines, seeds


def migrated_tree(case):
    """Migrate a Hybrid 2.0 diary whose ignored file is full of sentinels."""
    lines, seeds = sentinel_hybrid_20(case)
    out = os.path.join(case.tmp, "out")
    result = migrate.run(case.diary, out, date=DATE, seeds_path=seeds)
    case.assertEqual(result.errors, [])
    # Headings carry no marker, so also look for any whole line of the ignored file.
    tracked = "\n".join(tree_text(os.path.join(out, "records")).values()).split("\n")
    for line in lines:
        if len(line.strip()) > 12:
            case.assertNotIn(line, tracked)
    return out


def upgraded(case):
    """Upgrade a Hybrid 2.0 install in place, as `memtoad upgrade --yes` does."""
    from memtoad import upgrade
    _, seeds = sentinel_hybrid_20(case)
    backup = tempfile.mkdtemp(prefix="memtoad-backup-")  # outside the repository, as the default is
    case.addCleanup(shutil.rmtree, backup)
    seeds = shutil.move(seeds, backup)  # the owner's list isn't part of the project
    git(case.top, "add", "-A")
    git(case.top, "commit", "-qm", "2.0")
    plan = upgrade.survey(case.diary, seeds=seeds, date=DATE, work=os.path.join(backup, "migrated"))
    case.assertEqual(plan.blockers, [])
    upgrade.apply(plan, os.path.join(backup, "b"))
    report = check.run(case.diary)
    case.assertEqual(report.errors, [])
    # Only the unstaged .gitignore warning: seeded rows still quote records that hold their evidence.
    case.assertEqual([p.message for p in report.warnings if ".gitignore" not in p.message], [])
    return case.diary


def hybrid_diary(case):
    """A Hybrid diary with sentinels in every kind of local file."""
    case.ignore(HYBRID)
    for name in ("rule-a", "rule-b", "rule-c"):
        case.add(kit.decision(name, f"{name} holds.\n"))
    case.add(({"id": "why", "kind": "purpose", "date": DATE}, "Why.\n"))
    case.add(state("## Current State\n\nSENTINEL-paragraph\n"), root="local")
    case.write_record({"id": "session_context", "kind": "carried", "date": DATE,
                       "source": "diary/session_context.md"}, "SENTINEL-carried\n", root="local")
    fmt.write_text(os.path.join(case.root("local"), "misses.md"), "SENTINEL-miss\n")
    case.write_queue([kit.row("q-0001", "rule-c", None, "rule-c holds.", found_by="owner")])
    case.write_queue([kit.row(f"q-000{n}", subject, by, "SENTINEL-paragraph", found_by="owner")
                      for n, subject, by in ((2, "rule-a", "rule-b"), (3, "rule-b", None), (4, "rule-c", "rule-b"))],
                     root="local")
    case.assertEqual(check.run(case.diary).diary.problems, [])
    return case.diary


def rendered_diary(case):
    from memtoad import render
    hybrid_diary(case)
    result = render.run(case.diary)
    case.assertEqual((result.errors, result.conflicts), ([], []))
    case.assertIn("SENTINEL-paragraph", case.read(os.path.join(case.root("local"), "session_context.md")))
    names = git(case.top, "ls-files", "-co", "--exclude-standard").split()
    for name in ("diary/architectural_decisions.md", "diary/records/.render-manifest.json"):
        case.assertIn(name, names)
    case.assertNotIn("session_context", case.read(os.path.join(case.root("records"), ".render-manifest.json")))
    return case.diary


def worked_queues(case):
    """Settle the rows of both queues."""
    from memtoad import queue
    hybrid_diary(case)
    for evidence, kw in (("SENTINEL-carried", {}), ("SENTINEL-spoken words", {"found_by": "owner"})):
        queue.add(case.diary, **dict({"found_by": "capture", "evidence": evidence, "subject": "rule-a", "by": "rule-b"}, **kw))
    queue.supersede(case.diary, "q-0002", by="rule-b")
    queue.dismiss(case.diary, "q-0004", reason="SENTINEL-reason")
    queue.retire(case.diary, "q-0003", date=DATE, reason="an owner's reason")
    queue.dismiss(case.diary, "q-0001", reason="still holds")
    return case.diary


def packed(case):
    from memtoad import pack
    hybrid_diary(case)
    git(case.top, "add", "-A")
    git(case.top, "commit", "-qm", "x")
    out = os.path.join(case.top, "pack.md")  # not ignored, so the oracle reads it
    pack.write(case.diary, "HEAD", out)
    case.assertIn("rule-c holds.", case.read(out))
    return case.diary


# Everything that writes tracked output: command -> (producer, live). Each producer takes a RepoCase and returns a tree
# holding records/ and local/. A live producer writes into the diary, so git says what is tracked; migrate's output is
# a scratch tree, where records/ is.
TRACKED_PRODUCERS = {"migrate": (migrated_tree, False), "render": (rendered_diary, True), "queue": (worked_queues, True),
                     "pack": (packed, True), "upgrade": (upgraded, True)}
READ_ONLY = ("check",)  # commands that write nothing at all


class Sentinels(RepoCase):
    def assert_separated(self, name):
        producer, live = TRACKED_PRODUCERS[name]
        tree = producer(self)
        local = "".join(tree_text(os.path.join(tree, "local")).values())
        self.assertIn("SENTINEL-", local)  # the control: the markers really are on the local side
        tracked = committable_text(self.top) if live else tree_text(os.path.join(tree, "records"))
        self.assertTrue(any("queue.json" in path for path in tracked), tracked.keys())
        for path, text in tracked.items():
            self.assertNotIn("SENTINEL", text, path)

    def test_migrate(self):
        self.assert_separated("migrate")

    def test_render(self):
        self.assert_separated("render")

    def test_queue(self):
        self.assert_separated("queue")

    def test_pack(self):
        self.assert_separated("pack")

    def test_upgrade(self):
        self.assert_separated("upgrade")

    def test_the_live_oracle_sees_a_leak_outside_records(self):
        hybrid_diary(self)
        fmt.write_text(os.path.join(self.top, "CLAUDE.md"), "SENTINEL in a status block\n")
        self.assertIn("SENTINEL", "".join(committable_text(self.top).values()))

    def test_read_only_commands_write_nothing(self):
        hybrid_diary(self)
        before = tree_text(self.diary)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["check", "--diary", self.diary])
            cli.main(["queue", "list", "--diary", self.diary])
        self.assertEqual(tree_text(self.diary), before)

    def test_every_command_is_classified(self):
        for name in cli.commands():
            self.assertTrue(name in TRACKED_PRODUCERS or name in READ_ONLY,
                            f"{name}: add it to TRACKED_PRODUCERS with its own sentinel test, or to READ_ONLY")
        self.assertEqual(set(TRACKED_PRODUCERS) - set(cli.commands()), set())


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class MigrateFailsClosed(RepoCase):
    def test_a_git_failure_never_reads_as_tracked(self):
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nostore", "diary")
        shutil.copytree(src, self.diary, dirs_exist_ok=True)
        out = os.path.join(self.tmp, "out")
        with mock.patch.object(gitscope, "ignored", side_effect=gitscope.GitError("git failed: boom")):
            with self.assertRaisesRegex(migrate.MigrateError, "boom"):
                migrate.run(self.diary, out, date=DATE)
        self.assertFalse(os.path.exists(out))

    def test_a_broken_repository_is_not_taken_for_no_repository(self):
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nostore", "diary")
        shutil.copytree(src, self.diary, dirs_exist_ok=True)
        fmt.write_text(os.path.join(self.top, ".git", "config"), "[core\nnot a config\n")
        with self.assertRaises(migrate.MigrateError):
            migrate.run(self.diary, os.path.join(self.tmp, "out"), date=DATE)


class CliNote(RepoCase):
    def test_the_cli_says_whether_scope_was_verified(self):
        self.add(kit.decision("a"))
        for argv, expected in (([], "verified with git"), (["--no-git"], "not verified")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["check", "--diary", self.diary, *argv])
            self.assertIn(expected, out.getvalue())


if __name__ == "__main__":
    unittest.main()
