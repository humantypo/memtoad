"""The `memtoad` command line (design §4.10)."""

from __future__ import annotations

import argparse
import datetime
import os
import shlex
import shutil
import sys

from memtoad import __version__, check, fmt, gitscope, migrate, pack, queue, render, upgrade



def _rel(path: str) -> str:
    try:
        rel = os.path.relpath(path)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel


def cmd_check(args) -> int:
    report = check.run(args.diary, use_git=not args.no_git, project=True)
    print(f"memtoad check: {_rel(args.diary)} (mode: {report.diary.mode}, "
          f"{len(report.diary.records)} records, {sum(len(q.rows) for q in report.diary.queues)} queue rows)")
    for problem in report.diary.problems:
        print(fmt.printable(f"{problem.level}: {_rel(problem.path)}: {problem.message}"))
    print(report.scope_note)
    if report.diary.stage:
        print("stage the diary with: git add -A -- " + " ".join(shlex.quote(_rel(p)) for p in report.diary.stage))
    for entry, what, tracked, leak in report.diary.asks:
        print(f"ask: {entry}: {what}" + (", a possible privacy leak" if leak else "") + ("; git tracks it" if tracked else "")
              + f". Ignore it ({entry} in {report.diary.ignore_file}), or keep it in git (!{entry} in "
              f"{report.diary.ignore_file})?")
    errors, warnings, asks = len(report.errors), len(report.warnings), len(report.diary.asks)
    print(f"{errors} error{'s' * (errors != 1)}, {warnings} warning{'s' * (warnings != 1)}"
          + (f", {asks} question{'s' * (asks != 1)} for the owner" if asks else ""))
    return 1 if errors else 0


def cmd_migrate(args) -> int:
    try:
        result = migrate.run(args.diary, args.out, export_path=args.export, date=args.date, seeds_path=args.seeds)
    except migrate.MigrateError as exc:
        print(f"memtoad migrate: {exc}", file=sys.stderr)
        return 2
    print(f"memtoad migrate: {_rel(args.diary)} -> {_rel(args.out)} (mode: {result.mode})")
    for source in result.sources:
        counts = {"a": 0, "b": 0, "c": 0}
        for claim in source.claims.values():
            counts[claim.category] += 1
        print(f"  {source.rel} ({source.scope}): {counts['a']} verbatim, {counts['b']} converted, "
              f"{counts['c']} carried")
    print(f"  {len(result.records)} records" + (f", {result.export_used} archived texts from the export"
                                                 if result.export_used else "")
          + f"; {len(result.labels)} 2.0 labels converted; {len(result.rows)} open queue rows from seeds")
    for message in result.errors:
        print(f"error: {message}")
    for message in result.warnings:
        print(f"warning: {message}")
    status = "verified; nothing written into the diary" if result.written and not result.errors else (
        "FAILED verification" if result.written else "FAILED; nothing written")
    print(f"{status}. Report: {_rel(os.path.join(args.out, migrate.REPORT_MD))}")
    return 1 if result.errors else 0


def cmd_render(args) -> int:
    result = render.run(args.diary, take=args.take, write=not args.dry_run, use_git=not args.no_git)
    for message in result.errors:
        print(fmt.printable(f"error: {message}"))
    for c in result.conflicts:
        print(fmt.printable(f"conflict: {c.key}: {c.detail}"))
        if c.diff:
            print(fmt.printable(c.diff), end="" if c.diff.endswith("\n") else "\n")
        print(f"choices for {c.key}:")
        if "take" in c.choices:
            print(f"  take the fresh render (the edit is lost): memtoad render --take {c.key}")
        print("  abort: leave everything as it is")
    for note in result.notes:
        print(f"note: {note}")
    for key in result.written:
        print(f"{'would write' if args.dry_run else 'wrote'}: {key}")
    print(result.scope_note)
    if result.errors or result.conflicts:
        print("nothing was written")
        return 1 if result.errors else 3
    if not result.written:
        print("every view is up to date")
    return 0


def cmd_pack(args) -> int:
    try:
        pack.write(args.diary, args.at, args.out)
    except pack.PackError as exc:
        print(fmt.printable(f"memtoad pack: {exc}"), file=sys.stderr)
        return 1
    print(f"wrote: {_rel(args.out)}")
    return 0


def cmd_queue_list(args) -> int:
    if args.brief:
        print(queue.brief(args.diary, compacted=args.after_compaction), end="")
        return 0
    try:
        text, errors = queue.build(args.diary, args.date)
    except queue.QueueError as exc:
        print(f"memtoad: {exc}", file=sys.stderr)
        return 1
    print(text, end="")
    return 1 if errors else 0


def cmd_action(args) -> int:
    names = ("by", "date", "reason", "subject")
    try:
        args.action(args.diary, args.id, **{n: getattr(args, n) for n in names if hasattr(args, n)})
    except queue.QueueError as exc:
        print(fmt.printable(f"memtoad: {exc}"), file=sys.stderr)
        return 1
    print(f"{args.id}: done. Run memtoad render when you have finished, so the views follow.")
    return 0


def cmd_queue_add(args) -> int:
    try:
        row_id = queue.add(args.diary, args.found_by, args.evidence, args.subject, args.by, args.suspect)
    except (queue.QueueError, gitscope.GitError) as exc:
        print(fmt.printable(f"memtoad: {exc}"), file=sys.stderr)
        return 1
    print(f"{row_id}: added")
    return 0


def cmd_upgrade(args) -> int:
    backup = args.backup or os.path.join(
        os.path.expanduser("~"), ".memtoad", "backups",
        f"{os.path.basename(os.path.dirname(os.path.abspath(args.diary)))}-{datetime.datetime.now():%Y%m%d-%H%M%S}")
    work = os.path.join(backup, "migrated") if args.yes else None
    if args.yes and os.path.exists(backup) and os.listdir(backup):
        print(f"memtoad upgrade: the backup directory {backup} isn't empty", file=sys.stderr)
        return 2
    plan = upgrade.survey(args.diary, export=args.export, seeds=args.seeds, date=args.date,
                          drop_store=args.drop_store, work=work)
    print(upgrade.describe(plan), end="")
    if plan.state != "ready":
        if args.yes and os.path.isdir(backup):
            shutil.rmtree(backup)
        return 1 if plan.state == "blocked" else 0
    if not args.yes:
        print("Nothing was changed. To do all of this, run it again with --yes.")
        return 0
    try:
        done = upgrade.apply(plan, backup)
    except upgrade.UpgradeError as exc:
        print(fmt.printable(f"memtoad upgrade: {exc}"), file=sys.stderr)
        return 1
    print("Done:")
    for line in done:
        print(fmt.printable(f"  - {line}"))
    paths = upgrade.stage_paths(plan)
    if paths:
        print("Commit it all in one commit; in Hybrid and Private a clone would otherwise track what this machine "
              "keeps local. Stage it with:")
        print("  git add -A -- " + " ".join(shlex.quote(p) for p in paths))
    else:
        print("Git tracks none of it, so there is nothing to commit.")
    print("Run it again any time: it says what, if anything, is left.")
    return 0


def _add_queue_commands(sub) -> None:
    def add(group, name, action, help_text, **options):
        p = group.add_parser(name, help=help_text)
        p.add_argument("id")
        p.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
        for option, required in options.items():
            p.add_argument("--" + option, required=required)
        p.set_defaults(func=cmd_action, action=action)

    group = sub.add_parser("queue", help="show the override queue, or carry out the owner's decision on a row") \
        .add_subparsers(dest="queue_command", required=True)
    lst = group.add_parser("list", help="open rows with their actions, objectives and proposals; writes nothing")
    lst.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    lst.add_argument("--date", help="today, YYYY-MM-DD: also show what is due for another look")
    lst.add_argument("--brief", action="store_true",
                     help="one line per open row, and nothing when no row is open (the session-start hook)")
    lst.add_argument("--after-compaction", action="store_true",
                     help="with --brief: name the rows without asking to stop the task in hand")
    lst.set_defaults(func=cmd_queue_list)
    new = group.add_parser("add", help="add an open row for an override that isn't settled on the spot")
    new.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    new.add_argument("--found-by", required=True, choices=("capture", "conflict", "review", "owner"))
    new.add_argument("--evidence", required=True, help="a verbatim quote from a record, or the owner's own words")
    new.add_argument("--subject", help="the record that may no longer hold; leave out when capture can't tell")
    new.add_argument("--by", help="the record that overrides it, if there is one")
    new.add_argument("--suspect", action="append", default=[], help="a candidate subject (repeatable)")
    new.set_defaults(func=cmd_queue_add)
    add(group, "supersede", queue.supersede, "an existing record replaces the subject", by=True)
    add(group, "restate", queue.restate, "a new, approved record states the complete current rule", by=True)
    add(group, "retire", queue.retire, "the subject no longer applies", date=True, reason=True)
    add(group, "name", queue.name, "give an unresolved capture its subject", subject=True)
    add(group, "dismiss", queue.dismiss, "not an override", reason=True)


def build_parser():
    """The parser, and the action holding its subcommands."""
    parser = argparse.ArgumentParser(prog="memtoad", description="Memtoad 3.0 records tool.")
    parser.add_argument("--version", action="version", version=f"memtoad {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    chk = sub.add_parser("check", help="validate records and queues; writes nothing")
    chk.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    chk.add_argument("--no-git", action="store_true",
                     help="don't verify scope with git; only for a scratch tree, such as migrate's --out")
    chk.set_defaults(func=cmd_check)

    mig = sub.add_parser("migrate", help="migrate a 2.0 diary into a 3.0 records tree in an empty scratch directory")
    mig.add_argument("--diary", default="diary", help="the 2.0 diary directory (default: diary)")
    mig.add_argument("--out", required=True, help="an empty or new directory for the migrated tree and its report")
    mig.add_argument("--export", help="the JSONL file from `memstore export`, for a diary with enhanced memory")
    mig.add_argument("--date", required=True, help="the migration date, YYYY-MM-DD, used where 2.0 has no date")
    mig.add_argument("--seeds", help="the overrides the owner listed: a JSON list of {file, quote, found_by, subject, by}")
    mig.set_defaults(func=cmd_migrate)

    ren = sub.add_parser("render", help="render the views from the records")
    ren.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    ren.add_argument("--take", action="append", default=[], metavar="PATH",
                     help="overwrite this edited view with the fresh render; its edit is lost (repeatable)")
    ren.add_argument("--dry-run", action="store_true", help="report what would be written, but write nothing")
    ren.add_argument("--no-git", action="store_true",
                     help="only for a scratch tree: don't consult git")
    ren.set_defaults(func=cmd_render)

    _add_queue_commands(sub)

    pck = sub.add_parser("pack", help="write one file for a reviewer, from the tracked records at a commit")
    pck.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    pck.add_argument("--at", required=True, metavar="COMMIT", help="the commit to read")
    pck.add_argument("--out", required=True, metavar="FILE", help="the file to write; it must not exist")
    pck.set_defaults(func=cmd_pack)

    upg = sub.add_parser("upgrade", help="turn a 1.x or 2.0 install into a clean 3.0 one; says what it will do first")
    upg.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    upg.add_argument("--yes", action="store_true", help="do it; without this, only say what would be done")
    upg.add_argument("--export", help="the JSONL file from `memstore export`, for a diary with a 2.0 store")
    upg.add_argument("--seeds", help="the overrides the owner listed: a JSON list of {file, quote, found_by, subject, by}")
    upg.add_argument("--drop-store", action="store_true",
                     help="delete the 2.0 store even though it holds rows that aren't diary entries")
    upg.add_argument("--date", help="today, YYYY-MM-DD (default: today), used where 2.0 has no date")
    upg.add_argument("--backup", help="where the backup goes (default: ~/.memtoad/backups/<project>-<time>)")
    upg.set_defaults(func=cmd_upgrade)

    return parser, sub


def commands() -> list:
    return sorted(build_parser()[1].choices)


def main(argv=None) -> int:
    args = build_parser()[0].parse_args(argv)
    return args.func(args)
