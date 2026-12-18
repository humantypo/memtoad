"""The plugin's commit hook (design §4.12), run as the harness runs it: JSON on stdin, a decision on stdout."""

import json
import os
import shutil
import subprocess
import unittest

import memtoad_testkit as kit
from test_scope import HYBRID, RepoCase, git, state

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "hooks", "check-diary-staged.sh")


@unittest.skipUnless(shutil.which("jq") and os.path.exists("/bin/bash") and os.path.exists(HOOK), "needs /bin/bash, jq and the hook")
class HookCase(RepoCase):
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.top, "app.py"), "w") as fh:
            fh.write("x = 1\n")
        os.makedirs(self.diary, exist_ok=True)

    def put(self, rel, text="x\n"):
        path = os.path.join(self.top, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)

    def break_git(self, command):
        """git works, except for one command."""
        stub = os.path.join(self.tmp, "bin")
        os.makedirs(stub)
        with open(os.path.join(stub, "git"), "w") as fh:
            fh.write(f'#!/bin/bash\n[[ "$1" == "{command}" ]] && exit 128\nexec "{shutil.which("git")}" "$@"\n')
        os.chmod(os.path.join(stub, "git"), 0o755)
        os.environ["PATH"] = stub + os.pathsep + os.environ["PATH"]  # restored by RepoCase's environment patch

    def denied(self, command="git commit -m x"):
        res = subprocess.run([HOOK], input=json.dumps({"tool_input": {"command": command}, "cwd": self.top}),
                             capture_output=True, text=True)
        self.assertEqual((res.returncode, res.stderr), (0, ""))
        if not res.stdout.strip():
            return False
        return json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


class Kept(HookCase):
    """2.0's rule in a 2.0 diary, and what every project keeps."""

    def test_code_needs_the_diary(self):
        for layout in ("diary/lessons_learned.md", "diary/records/state.md"):
            self.put(layout)
            git(self.top, "add", "app.py")
            self.assertTrue(self.denied(), layout)
            git(self.top, "add", "diary")
            self.assertFalse(self.denied(), layout)
            git(self.top, "reset", "-q")

    def test_a_2_0_diary_is_pointed_at_upgrade(self):
        for layout, word in (("diary/lessons_learned.md", "/memtoad:upgrade"), ("diary/records/state.md", "/memtoad:committer")):
            self.put(layout)
            git(self.top, "add", "app.py")
            res = subprocess.run([HOOK], input=json.dumps({"tool_input": {"command": "git commit -m x"}, "cwd": self.top}),
                                 capture_output=True, text=True)
            self.assertIn(word, json.loads(res.stdout)["hookSpecificOutput"]["permissionDecisionReason"], layout)
            git(self.top, "reset", "-q")

    def test_documentation_and_other_commands_pass(self):
        self.put("README.md")
        git(self.top, "add", "README.md")
        self.assertFalse(self.denied())
        git(self.top, "add", "app.py")
        self.assertFalse(self.denied("git status"))

    def test_no_diary_passes(self):
        os.rmdir(self.diary)
        git(self.top, "add", "app.py")
        self.assertFalse(self.denied())

    def test_a_rule_for_dotfiles_is_not_private_mode(self):
        self.ignore(".*\n")
        self.put("diary/lessons_learned.md")
        git(self.top, "add", "app.py")
        self.assertTrue(self.denied())

    def test_2_0_hybrid_is_unchanged(self):
        self.ignore("diary/session_context.md\nlocal/\n")  # a generic local/ rule is not 3.0's Hybrid
        self.put("diary/session_context.md")
        git(self.top, "add", "app.py")
        self.assertTrue(self.denied())


class Private(HookCase):
    def test_a_wholly_ignored_diary_never_blocks(self):
        self.ignore("diary/\nCLAUDE.md\n")
        for layout in ("diary/lessons_learned.md", "diary/local/state.md"):  # 2.0's bug, and 3.0
            self.put(layout)
            git(self.top, "add", "app.py")
            self.assertFalse(self.denied(), layout)

    def test_an_answer_git_cannot_give_is_not_permission(self):
        self.ignore("diary/\n")
        self.put("diary/lessons_learned.md")
        git(self.top, "add", "app.py")
        self.break_git("check-ignore")
        self.assertTrue(self.denied())


class Shared(HookCase):
    def test_a_steady_diary_does_not_block(self):
        self.add(kit.decision("rule-a"))
        self.add(state())
        git(self.top, "add", "diary")
        git(self.top, "commit", "-qm", "start")
        git(self.top, "add", "app.py")
        self.assertFalse(self.denied())  # committer had nothing to stage, as on a second commit in a session
        self.add(state("Changed.\n"))
        self.assertTrue(self.denied())
        git(self.top, "add", "diary")
        self.assertFalse(self.denied())

    def test_a_steady_2_0_diary_still_blocks(self):
        self.put("diary/lessons_learned.md")
        git(self.top, "add", "diary")
        git(self.top, "commit", "-qm", "start")
        git(self.top, "add", "app.py")
        self.assertTrue(self.denied())


class Hybrid(HookCase):
    def setUp(self):
        super().setUp()
        self.ignore(HYBRID)
        self.rule = self.add(kit.decision("rule-a"))
        self.add(state(), root="local")
        git(self.top, "add", ".gitignore", "diary")
        git(self.top, "commit", "-qm", "start")
        git(self.top, "add", "app.py")

    def test_only_local_state_changed(self):
        self.add(state("Changed.\n"), root="local")
        self.assertFalse(self.denied())

    def test_a_fresh_clone_without_local(self):
        shutil.rmtree(os.path.join(self.diary, "local"))
        self.assertFalse(self.denied())

    def test_a_status_git_cannot_give_is_not_permission(self):
        self.break_git("status")
        self.assertTrue(self.denied())

    def test_an_unstaged_tracked_change_blocks(self):
        self.add(kit.decision("rule-a", "Changed.\n"))
        self.assertTrue(self.denied())
        git(self.top, "add", "diary")
        self.assertFalse(self.denied())

    def test_a_new_tracked_record_left_out_blocks(self):
        self.add(kit.decision("rule-b"))
        self.assertTrue(self.denied())

    def test_a_deleted_record_left_out_blocks(self):
        os.remove(self.rule)
        self.assertTrue(self.denied())

    def test_a_stray_file_in_the_diary_does_not_block(self):
        # The committer never stages it, and `memtoad check` reports it; denying here would deny every commit.
        self.put("diary/my_notes.md")
        self.assertFalse(self.denied())
        self.put("diary/lessons_learned.md")  # a view is the diary's, and is staged by name
        self.assertTrue(self.denied())


if __name__ == "__main__":
    unittest.main()
