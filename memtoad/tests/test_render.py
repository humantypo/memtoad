"""`memtoad render` (design §4.4). Written before the renderer."""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import memtoad_testkit as kit
from memtoad import cli, fmt, gitscope, migrate, render
from test_scope import HYBRID, RepoCase, git, state

START, END = "<!-- memtoad:status:start -->", "<!-- memtoad:status:end -->"
DECISIONS, LESSONS, SESSION = "diary/architectural_decisions.md", "diary/lessons_learned.md", "diary/session_context.md"
STATE_BODY = ("## Arc\n\n- It began.\n\n## Current State\n\nThe cache\nis live.\n\nA second paragraph.\n\n"
              "## Most Recent Sessions\n\nWork.\n")


def goal(rec_id, kind, body, **extra):
    return dict({"id": rec_id, "kind": kind, "date": "2026-11-28"}, **extra), body


class RenderCase(RepoCase):
    def path(self, key):
        return os.path.join(self.top, *key.split("/"))

    def text(self, key):
        with open(self.path(key), encoding="utf-8", newline="") as fh:
            return fh.read()

    def put(self, key, text):
        path = self.path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def edit(self, key, old, new):
        text = self.text(key)
        self.assertEqual(text.count(old), 1, (old, text))
        self.put(key, text.replace(old, new))

    def run_ok(self, **kw):
        result = render.run(self.diary, **kw)
        self.assertEqual((result.errors, result.conflicts), ([], []), [vars(c) for c in result.conflicts])
        return result

    def run_conflict(self, n=1, **kw):
        before = self.snapshot()
        result = render.run(self.diary, **kw)
        self.assertEqual(len(result.conflicts), n, [vars(c) for c in result.conflicts])
        self.assertEqual(self.snapshot(), before)  # all or nothing: views and manifests alike
        return result

    def snapshot(self):
        found = {}
        for dirpath, dirs, names in os.walk(self.top):
            dirs[:] = [d for d in dirs if d != ".git"]
            for name in names:
                with open(os.path.join(dirpath, name), "rb") as fh:
                    found[os.path.join(dirpath, name)] = fh.read()
        return found

    def manifest(self, root="records"):
        return json.loads(self.text(f"diary/{root}/.render-manifest.json"))

    def shared(self):
        self.add(kit.decision("rule-old", "## rule-old (June 2026; superseded by rule-new)\n\nOld text.\n",
                              date="2026-06"))
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nNew text.\n", supersedes=["rule-old"]))
        self.add(kit.decision("rule-detail", "## A detail title (August 2026)\n\nHidden detail.\n", level="detail",
                              date="2026-08"))
        self.add(kit.decision("rule-bare", "No heading here.\n", date=None))
        self.add(kit.decision("rule-gone", "Gone text.\n", date="2026-05",
                              retired={"date": "2026-11", "reason": "the code was removed"}))
        self.add(kit.lesson("lesson-one", "## lesson-one (June 2026)\n\nLesson text.\n", level="principle"))
        self.add(kit.lesson("lesson-two", "Text.\n", index="Lesson two, from the Index (May 2026)", date="2026-05"))
        self.add(goal("why", "purpose", "Keep memory usable.\n"))
        self.add(goal("ship-it", "objective", "Ship 3.0a.\n\nMore.\n", status="in progress",
                      proposed_status={"to": "done", "date": "2026-11-27"}))
        self.add(goal("not-that", "non-goal", "No hosted service.\n", revisit="2027-03"))
        self.add(state(STATE_BODY))
        for stem in ("architectural_decisions", "session_context"):
            self.add(({"id": stem, "kind": "carried", "date": "2026-11-29", "source": f"diary/{stem}.md"},
                      f"Loose text from {stem}.\n"))

    def claude_md(self, name="CLAUDE.md", inside=""):
        self.put(name, f"# Mine\r\nkept exactly  \n\n{START}\n{inside}{END}\n\ntail without newline")


class Views(RenderCase):
    def setUp(self):
        super().setUp()
        self.shared()
        self.claude_md()
        self.result = self.run_ok()

    def test_decisions_view(self):
        text = self.text(DECISIONS)
        self.assertIn("Generated from `diary/records/`; edit the records.", text)
        self.assertIn("<!-- rec:rule-new -->\n## rule-new (November 18, 2026)\n\nNew text.\n<!-- /rec:rule-new -->", text)
        self.assertIn("## rule-bare\n\nNo heading here.", text)  # a body with no heading gets its title
        self.assertLess(text.index("New text."), text.index("No heading here."))  # newest first, undated last
        self.assertIn("- [A detail title (2026-08)](records/decisions/rule-detail.md) <!-- rec:rule-detail -->", text)
        self.assertNotIn("Hidden detail.", text)
        self.assertIn("rule-old — superseded by [rule-new](records/decisions/rule-new.md)", text)
        self.assertIn("rule-gone — retired 2026-11: the code was removed", text)
        for gone in ("Old text.", "Gone text."):
            self.assertNotIn(gone, text)
        self.assertEqual(text.count("superseded by"), 1)  # the 2.0 label isn't repeated in the title
        self.assertIn("Loose text from architectural_decisions.", text)
        self.assertNotIn("Loose text from session_context.", text)

    def test_lessons_view(self):
        text = self.text(LESSONS)
        self.assertIn("Lesson text.", text)
        self.assertIn("- [Lesson two, from the Index (May 2026)](records/lessons/lesson-two.md)", text)

    def test_session_view(self):
        text = self.text(SESSION)
        self.assertIn(STATE_BODY.rstrip("\n"), text)
        self.assertIn("Keep memory usable.", text)
        self.assertIn("**in progress** — [Ship 3.0a.](records/goals/ship-it.md) (proposed: done, 2026-11-27)", text)
        self.assertIn("[No hosted service.](records/goals/not-that.md) (revisit 2027-03)", text)
        self.assertIn("Loose text from session_context.", text)

    def test_status_block(self):
        text = self.text("CLAUDE.md")
        self.assertTrue(text.startswith(f"# Mine\r\nkept exactly  \n\n{START}\n"))
        self.assertTrue(text.endswith(f"{END}\n\ntail without newline"))
        for part in ("Keep memory usable.", "[Ship 3.0a.](diary/records/goals/ship-it.md)", "The cache\nis live."):
            self.assertIn(part, text)
        self.assertNotIn("A second paragraph.", text)
        self.assertNotIn("No hosted service.", text)

    def test_deterministic_and_repeatable(self):
        first = self.snapshot()
        self.assertEqual(self.run_ok().written, [])
        self.assertEqual(self.snapshot(), first)
        for key in (DECISIONS, LESSONS, SESSION):
            os.remove(self.path(key))
        self.run_ok()
        self.assertEqual(self.snapshot(), first)

    def test_a_record_change_rerenders_without_a_conflict(self):
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nChanged.\n", supersedes=["rule-old"]))
        self.assertEqual(self.run_ok().written, [DECISIONS])
        self.assertIn("Changed.", self.text(DECISIONS))

    def test_retired_carried_text_leaves_the_view(self):
        self.add(({"id": "architectural_decisions", "kind": "carried", "date": "2026-11-29",
                   "source": "diary/architectural_decisions.md",
                   "retired": {"date": "2026-11", "reason": "sorted"}}, "Loose text from architectural_decisions.\n"))
        self.run_ok()
        self.assertNotIn("Loose text", self.text(DECISIONS))

    def test_dry_run_writes_nothing(self):
        self.add(kit.decision("rule-x", "New rule.\n"))
        before = self.snapshot()
        self.assertEqual(self.run_ok(write=False).written, [DECISIONS])
        self.assertEqual(self.snapshot(), before)


class Edits(RenderCase):
    def setUp(self):
        super().setUp()
        self.shared()
        self.run_ok()

    def test_an_edit_in_one_block_traces_to_its_record(self):
        self.edit(DECISIONS, "New text.", "New text, edited.")
        c = self.run_conflict().conflicts[0]
        self.assertEqual((c.key, c.reason, c.record, c.choices), (DECISIONS, "edited", "rule-new", ("take", "keep", "abort")))
        self.assertIn("-New text, edited.", c.diff)

    def test_an_edit_to_an_index_line_traces(self):
        self.edit(DECISIONS, "[A detail title (2026-08)]", "[A better title]")
        self.assertEqual(self.run_conflict().conflicts[0].record, "rule-detail")

    def test_an_edit_outside_blocks_or_across_two_cannot_be_kept(self):
        original = self.text(DECISIONS)
        for old, new in (("# Architectural Decisions", "# Our Decisions"), ("New text.", "X"),
                         ("<!-- /rec:rule-new -->\n", "")):
            self.put(DECISIONS, original)
            self.edit(DECISIONS, old, new)
            if old == "New text.":
                self.edit(DECISIONS, "No heading here.", "Y")
            c = self.run_conflict().conflicts[0]
            self.assertEqual((c.record, c.choices), (None, ("take", "abort")), old)

    def test_a_record_change_elsewhere_does_not_blur_the_trace(self):
        self.edit(DECISIONS, "New text.", "New text, edited.")
        self.add(kit.decision("rule-bare", "Changed meanwhile.\n", date=None))
        self.assertEqual(self.run_conflict().conflicts[0].record, "rule-new")

    def test_keep_finishes_when_the_record_produces_the_edit(self):
        self.edit(DECISIONS, "New text.", "New text, edited.")
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nNew text, edited.\n",
                              supersedes=["rule-old"]))
        self.run_ok()
        self.edit(DECISIONS, "New text, edited.", "Again.")  # the accepted text is now the last render
        self.assertEqual(self.run_conflict().conflicts[0].record, "rule-new")

    def test_keep_finishes_when_another_record_changed_too(self):
        self.edit(DECISIONS, "New text.", "New text, edited.")
        self.add(kit.decision("rule-bare", "Changed meanwhile.\n", date=None))
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nNew text, edited.\n",
                              supersedes=["rule-old"]))
        self.run_ok()
        for part in ("New text, edited.", "Changed meanwhile."):
            self.assertIn(part, self.text(DECISIONS))

    def test_a_half_kept_edit_is_still_a_conflict(self):
        self.edit(DECISIONS, "New text.", "New text, edited, with more.")
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nNew text, edited.\n",
                              supersedes=["rule-old"]))
        self.run_conflict()

    def test_an_edit_outside_the_blocks_is_not_lost_when_a_block_is_kept(self):
        self.edit(DECISIONS, "# Architectural Decisions", "# Our Decisions")
        self.edit(DECISIONS, "New text.", "New text, edited.")
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nNew text, edited.\n",
                              supersedes=["rule-old"]))
        self.run_conflict()

    def test_take_touches_only_the_named_path(self):
        self.edit(DECISIONS, "New text.", "X")
        self.edit(LESSONS, "Lesson text.", "Y")
        self.run_conflict(1, take=[DECISIONS])
        self.run_ok(take=[DECISIONS, LESSONS])
        self.assertIn("New text.", self.text(DECISIONS))

    def test_take_of_an_unknown_path_is_an_error(self):
        result = render.run(self.diary, take=["diary/nope.md"])
        self.assertTrue(result.errors)

    def test_a_committed_hand_edit_is_still_an_edit(self):
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "render")
        self.edit(DECISIONS, "New text.", "Edited and committed.")
        git(self.top, "commit", "-qam", "edit")
        self.run_conflict()

    def test_restoring_the_committed_render_is_not_an_edit(self):
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "render")
        self.add(kit.decision("rule-new", "## rule-new (November 18, 2026)\n\nChanged.\n", supersedes=["rule-old"]))
        self.run_ok()
        git(self.top, "checkout", "-q", "HEAD", "--", DECISIONS)
        self.run_ok()
        self.assertIn("Changed.", self.text(DECISIONS))

    def test_an_edit_inside_and_outside_a_block_cannot_be_kept(self):
        self.edit(DECISIONS, "# Architectural Decisions", "# Our Decisions")
        self.edit(DECISIONS, "New text.", "X")
        self.assertIsNone(self.run_conflict().conflicts[0].record)

    def test_line_endings_alone_are_not_an_edit(self):
        self.put(DECISIONS, self.text(DECISIONS).replace("\n", "\r\n"))
        self.run_ok()
        self.add(kit.decision("rule-bare", "Changed.\n", date=None))
        self.run_ok()

    def test_marker_text_in_a_body_only_costs_the_keep_choice(self):
        self.add(kit.decision("rule-bare", "Docs:\n<!-- /rec:rule-bare -->\nmore\n", date=None))
        self.run_ok()
        self.put(DECISIONS, self.text(DECISIONS).replace("\n", "\r\n"))  # no blocks to compare: the hash decides
        self.add(kit.lesson("lesson-three", "x\n"))
        self.add(kit.decision("rule-detail", "## Another title (August 2026)\n", level="detail", date="2026-08"))
        self.run_ok()
        self.edit(DECISIONS, "New text.", "X")
        self.assertEqual(self.run_conflict().conflicts[0].choices, ("take", "abort"))


class NeverOverwrites(RenderCase):
    def test_a_file_with_no_manifest_entry(self):
        self.shared()
        self.put(DECISIONS, "# Architectural Decisions\n\nA 2.0 original.\n")
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "2.0")  # committed, so the old rule would have overwritten it
        c = self.run_conflict().conflicts[0]
        self.assertEqual((c.reason, c.choices), ("unmanaged", ("abort",)))
        self.run_conflict(take=[DECISIONS])  # not even when asked

    def test_an_identical_file_is_adopted(self):
        self.shared()
        self.run_ok()
        os.remove(self.path("diary/records/.render-manifest.json"))
        self.run_ok()
        self.assertIn(DECISIONS, self.manifest()["outputs"])

    def test_a_symlinked_view_is_refused(self):
        self.shared()
        self.run_ok()
        os.remove(self.path(DECISIONS))
        self.put("elsewhere.md", "x\n")
        os.symlink(self.path("elsewhere.md"), self.path(DECISIONS))
        self.assertEqual(self.run_conflict().conflicts[0].reason, "symlink")

    def test_check_errors_stop_the_render(self):
        self.shared()
        self.add(kit.decision("bad", supersedes=["missing"]))
        before = self.snapshot()
        self.assertTrue(render.run(self.diary).errors)
        self.assertEqual(self.snapshot(), before)

    def test_an_unreadable_manifest_stops_the_render(self):
        self.shared()
        self.run_ok()
        for bad in ("<<<<<<< HEAD\n", "[]\n", '{"outputs": {"x": 1}}\n'):
            self.put("diary/records/.render-manifest.json", bad)
            before = self.snapshot()
            self.assertTrue(render.run(self.diary).errors, bad)
            self.assertEqual(self.snapshot(), before)


class StatusBlock(RenderCase):
    def setUp(self):
        super().setUp()
        self.shared()

    def test_no_sentinels_is_left_alone(self):
        self.put("CLAUDE.md", f"# Mine\n\nDocs mention `{START}` inline.\n\n```\n{START}\n{END}\n```\n")
        before = self.text("CLAUDE.md")
        self.assertTrue(any("CLAUDE.md" in n for n in self.run_ok().notes))
        self.assertEqual(self.text("CLAUDE.md"), before)

    def test_malformed_sentinels_stop(self):
        for body in (f"{START}\n", f"{END}\n{START}\n", f"{START}\n{END}\n{START}\n{END}\n"):
            self.put("CLAUDE.md", body)
            self.assertEqual(self.run_conflict().conflicts[0].reason, "malformed")

    def test_foreign_text_between_sentinels_is_not_overwritten(self):
        self.claude_md(inside="my own notes\n")
        self.assertEqual(self.run_conflict().conflicts[0].reason, "unmanaged")

    def test_an_edited_block_is_a_conflict_but_text_outside_is_free(self):
        self.claude_md()
        self.run_ok()
        self.edit("CLAUDE.md", "# Mine", "# Still mine")
        self.run_ok()
        self.edit("CLAUDE.md", "Keep memory usable.", "Edited.")
        c = self.run_conflict().conflicts[0]
        self.assertEqual((c.key, c.record), ("CLAUDE.md", "why"))
        self.run_ok(take=["CLAUDE.md"])
        self.assertIn("# Still mine", self.text("CLAUDE.md"))

    def test_a_sentinel_inside_a_record_stops(self):
        self.claude_md()
        self.add(goal("why", "purpose", f"Text\n{END}\nmore\n"))
        before = self.snapshot()
        self.assertTrue(render.run(self.diary).errors)
        self.assertEqual(self.snapshot(), before)

    def test_agents_md_symlink_survives_and_is_written_once(self):
        self.claude_md()
        os.symlink("CLAUDE.md", self.path("AGENTS.md"))
        self.run_ok()
        self.assertTrue(os.path.islink(self.path("AGENTS.md")))
        self.assertEqual(self.text("CLAUDE.md").count(START), 1)
        self.assertIn("CLAUDE.md", self.manifest()["outputs"])
        self.assertNotIn("AGENTS.md", self.manifest()["outputs"])
        self.run_ok()

    def test_claude_md_as_the_symlink_survives(self):
        self.claude_md("AGENTS.md")
        os.symlink("AGENTS.md", self.path("CLAUDE.md"))
        self.run_ok()
        self.assertTrue(os.path.islink(self.path("CLAUDE.md")))
        self.assertIn("Keep memory usable.", self.text("AGENTS.md"))

    def test_a_link_out_of_the_project_is_not_followed(self):
        other = tempfile.mkdtemp(prefix="memtoad-other-")
        self.addCleanup(shutil.rmtree, other)
        target = os.path.join(other, "CLAUDE.md")
        fmt.write_text(target, f"{START}\n{END}\n")
        os.symlink(target, self.path("CLAUDE.md"))
        self.assertTrue(any("CLAUDE.md" in n for n in self.run_ok().notes))
        with open(target) as fh:
            self.assertEqual(fh.read(), f"{START}\n{END}\n")


class Modes(RenderCase):
    def hybrid(self):
        self.ignore(HYBRID)
        self.add(kit.decision("rule-a", "Rule A holds.\n"))
        self.add(goal("why", "purpose", "Keep memory usable.\n"))
        self.add(state(STATE_BODY), root="local")
        self.add(({"id": "session_context", "kind": "carried", "date": "2026-11-29",
                   "source": "diary/session_context.md"}, "Local leftovers.\n"), root="local")
        self.claude_md()

    def test_hybrid(self):
        self.hybrid()
        self.put(SESSION, "the 2.0 original\n")
        self.run_ok()
        self.assertEqual(self.text(SESSION), "the 2.0 original\n")  # the view is under local/
        view = self.text("diary/local/session_context.md")
        for part in ("is live.", "Local leftovers.", "Keep memory usable."):
            self.assertIn(part, view)
        self.assertIn("Keep memory usable.", self.text("CLAUDE.md"))
        self.assertNotIn("is live.", self.text("CLAUDE.md"))
        self.assertNotIn("is live.", self.text(DECISIONS))
        self.assertEqual(set(self.manifest()["outputs"]), {DECISIONS, LESSONS, "CLAUDE.md"})
        self.assertEqual(set(self.manifest("local")["outputs"]), {"diary/local/session_context.md"})

    def test_tracked_outputs_see_only_tracked_records(self):
        from memtoad import layout
        self.hybrid()
        diary = layout.load(self.diary)
        self.assertEqual({r.root.scope for r in render._visible(diary, "tracked")}, {"tracked"})
        self.assertEqual({r.root.scope for r in render._visible(diary, "local")}, {"tracked", "local"})

    def test_a_fresh_hybrid_clone_never_writes_a_tracked_session_view(self):
        self.hybrid()
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "x")
        clone = tempfile.mkdtemp(prefix="memtoad-clone-")
        self.addCleanup(shutil.rmtree, clone)
        git(clone, "clone", "-q", self.top, "c")
        result = render.run(os.path.join(clone, "c", "diary"))
        self.assertEqual((result.errors, result.conflicts), ([], []))
        self.assertFalse(os.path.exists(os.path.join(clone, "c", SESSION)))
        self.assertNotIn("local", git(os.path.join(clone, "c"), "status", "--short"))

    def private(self, ignore="diary/\nCLAUDE.md\n"):
        self.ignore(ignore)
        self.add(kit.decision("rule-a", "Rule A holds.\n"), root="local")
        self.add(goal("why", "purpose", "Keep memory usable.\n"), root="local")
        self.add(state(STATE_BODY), root="local")
        self.claude_md()

    def test_private(self):
        self.private()
        self.run_ok()
        self.assertIn("is live.", self.text("CLAUDE.md"))
        self.assertIn("Rule A holds.", self.text(DECISIONS))
        self.assertIn("is live.", self.text("diary/local/session_context.md"))
        self.assertFalse(os.path.exists(self.path("diary/records")))
        self.assertEqual(git(self.top, "ls-files", "-co", "--exclude-standard").split(), [".gitignore"])

    def test_private_refuses_a_claude_md_git_does_not_ignore(self):
        self.private("diary/\n")
        before = self.text("CLAUDE.md")
        result = self.run_ok()
        self.assertTrue(any("CLAUDE.md" in n and "doesn't ignore" in n for n in result.notes), result.notes)
        self.assertEqual(self.text("CLAUDE.md"), before)

    def test_private_refuses_a_force_added_claude_md(self):
        self.private()
        git(self.top, "add", "-f", "CLAUDE.md")
        before = self.text("CLAUDE.md")
        self.run_ok()
        self.assertEqual(self.text("CLAUDE.md"), before)

    def test_private_refuses_through_a_symlink_to_a_tracked_file(self):
        self.private()
        os.rename(self.path("CLAUDE.md"), self.path("NOTES.md"))
        os.symlink("NOTES.md", self.path("CLAUDE.md"))  # the link is ignored, its target isn't
        before = self.text("NOTES.md")
        self.run_ok()
        self.assertEqual(self.text("NOTES.md"), before)

    def assert_refused(self, fragment, **kw):
        before = self.snapshot()
        for write in (False, True):
            result = render.run(self.diary, write=write, **kw)
            self.assertTrue(any(fragment in e for e in result.errors), result.errors)
            self.assertEqual(self.snapshot(), before)

    def test_hybrid_refuses_a_session_view_git_would_commit(self):
        self.hybrid()
        self.ignore("diary/local/*\n!diary/local/session_context.md\n")
        self.assert_refused("would be committed")

    def test_hybrid_refuses_a_local_manifest_git_would_commit(self):
        self.hybrid()
        self.ignore("diary/local/*\n!diary/local/.render-manifest.json\n")
        self.assert_refused("would be committed")

    def test_private_refuses_a_view_git_would_commit(self):
        self.private("diary/*\n!diary/lessons_learned.md\nCLAUDE.md\n")
        self.assert_refused("would be committed")

    def test_a_local_path_already_in_the_index_is_refused(self):
        self.hybrid()
        self.put("diary/local/.render-manifest.json", '{"outputs": {}}\n')
        git(self.top, "add", "-f", "diary/local/.render-manifest.json")
        os.remove(self.path("diary/local/.render-manifest.json"))
        self.assert_refused("")

    def test_a_git_failure_while_checking_paths_writes_nothing(self):
        self.hybrid()
        real, calls = gitscope.ignored, []

        def fail_late(paths, top, use_index=True):
            paths = list(paths)
            if any(p.endswith("session_context.md") for p in paths):
                calls.append(paths)
                raise gitscope.GitError("boom")
            return real(paths, top, use_index)
        with mock.patch.object(gitscope, "ignored", fail_late):
            self.assert_refused("boom")
        self.assertTrue(calls)

    def test_no_git_is_refused_on_a_live_diary(self):
        self.hybrid()
        shutil.rmtree(self.path("diary/records"))  # by its directories alone this reads as Private
        self.assert_refused("--no-git", use_git=False)

    def test_a_scratch_tree_never_touches_the_project_beside_it(self):
        self.ignore("diary/\n")  # a scratch tree inside the project, ignored
        self.shared()
        self.claude_md()
        before = self.text("CLAUDE.md")
        self.run_ok(use_git=False)
        self.assertEqual(self.text("CLAUDE.md"), before)

    def test_a_migrated_scratch_tree_renders(self):
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "store")
        out = os.path.join(self.top, "out")
        self.ignore("out/\n")
        migrate.run(os.path.join(src, "diary"), out, date="2026-11-29", export_path=os.path.join(src, "export.jsonl"))
        result = render.run(out, use_git=False)
        self.assertEqual((result.errors, result.conflicts), ([], []))
        with open(os.path.join(out, "architectural_decisions.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("- [Queue is tracked (Nov 18, 2026)](records/decisions/queue-is-tracked.md)", text)
        self.assertIn("Queue is advice — superseded by", text)


class Cli(RenderCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["render", "--diary", self.diary, *argv])
        return code, out.getvalue() + err.getvalue()

    def test_exit_codes_and_choices(self):
        self.shared()
        self.assertEqual(self.run_cli()[0], 0)
        self.edit(DECISIONS, "New text.", "Edited.")
        code, out = self.run_cli()
        self.assertEqual(code, 3)
        for part in ("-Edited.", "rule-new", "--take " + DECISIONS, "keep", "abort", "nothing was written"):
            self.assertIn(part, out)
        self.assertEqual(self.run_cli("--take", DECISIONS)[0], 0)
        self.add(kit.decision("bad", supersedes=["missing"]))
        self.assertEqual(self.run_cli()[0], 1)

    def test_a_crash_between_writes_is_recoverable(self):
        self.shared()
        real = fmt.write_text

        def crash(path, text):
            if path.endswith(".render-manifest.json"):
                raise OSError("disk full")
            real(path, text)
        with mock.patch.object(fmt, "write_text", crash):
            with self.assertRaises(OSError):
                render.run(self.diary)
        self.run_ok()  # every view equals the fresh render, so it is adopted


if __name__ == "__main__":
    unittest.main()
