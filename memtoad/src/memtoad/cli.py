"""The `memtoad` command line (design §4.10)."""

from __future__ import annotations

import argparse
import os
import sys

from memtoad import __version__, check, fmt, migrate, queue, render

# Commands the design names that later build steps fill in (history doc §5).
NOT_BUILT = {
    "pack": "build step 9",
}


def _rel(path: str) -> str:
    try:
        rel = os.path.relpath(path)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel


def cmd_check(args) -> int:
    report = check.run(args.diary, write=not args.dry_run, use_git=not args.no_git)
    print(f"memtoad check: {_rel(args.diary)} (mode: {report.diary.mode}, "
          f"{len(report.diary.records)} records, {sum(len(q.rows) for q in report.diary.queues)} queue rows)")
    for problem in report.diary.problems:
        print(fmt.printable(f"{problem.level}: {_rel(problem.path)}: {problem.message}"))
    if args.dry_run:
        verb = "would reopen"
    elif report.held_back:
        verb = "would reopen, held back until the errors are fixed"
    else:
        verb = "reopened"
    for path, row_id, why in report.reopened:
        print(f"{verb}: {row_id} in {_rel(path)}: {why}")
    print(report.scope_note)
    errors, warnings = len(report.errors), len(report.warnings)
    print(f"{errors} error{'s' * (errors != 1)}, {warnings} warning{'s' * (warnings != 1)}")
    return 1 if errors else 0


def cmd_migrate(args) -> int:
    try:
        result = migrate.run(args.diary, args.out, export_path=args.export, date=args.date, tracking=args.tracking,
                             seeds_path=args.seeds)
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
          + f"; {len(result.rows)} queue rows ({len(result.labels)} from 2.0 labels, "
          f"{sum(1 for x in result.seeds if x[3] == 'created')} from seeds)")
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
        if "keep" in c.choices:
            print(f"  keep the edit: change the record {c.record} so that it renders as the edit, then render again")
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


def cmd_queue_list(args) -> int:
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
    lst.set_defaults(func=cmd_queue_list)
    add(group, "supersede", queue.supersede, "an existing record replaces the subject", by=False)
    add(group, "restate", queue.restate, "a new, approved record states the complete current rule", by=True)
    add(group, "retire", queue.retire, "the subject no longer applies", date=True, reason=True)
    add(group, "name", queue.name, "give an unresolved capture its subject", subject=True)
    add(group, "dismiss", queue.dismiss, "not an override", reason=True)

    group = sub.add_parser("objective", help="confirm or reject an objective's proposed status") \
        .add_subparsers(dest="objective_command", required=True)
    add(group, "confirm", queue.confirm, "set the proposed status")
    add(group, "reject", queue.reject, "clear the proposal")


def build_parser():
    """The parser, and the action holding its subcommands."""
    parser = argparse.ArgumentParser(prog="memtoad", description="Memtoad 3.0 records tool.")
    parser.add_argument("--version", action="version", version=f"memtoad {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    chk = sub.add_parser("check", help="validate records and queues; reopen dismissed rows whose texts changed")
    chk.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    chk.add_argument("--dry-run", action="store_true", help="report rows that would reopen, but write nothing")
    chk.add_argument("--no-git", action="store_true",
                     help="don't verify scope with git; only for a scratch tree, such as migrate's --out")
    chk.set_defaults(func=cmd_check)

    mig = sub.add_parser("migrate", help="migrate a 2.0 diary into a 3.0 records tree in an empty scratch directory")
    mig.add_argument("--diary", default="diary", help="the 2.0 diary directory (default: diary)")
    mig.add_argument("--out", required=True, help="an empty or new directory for the migrated tree and its report")
    mig.add_argument("--export", help="the JSONL file from `memstore export`, for a diary with enhanced memory")
    mig.add_argument("--date", required=True, help="the migration date, YYYY-MM-DD, used where 2.0 has no date")
    mig.add_argument("--seeds", help="owner-verified overrides to seed the queue with: a JSON list of "
                                     "{file, line, line_hash, found_by, subject, by}")
    mig.add_argument("--tracking", choices=migrate.TRACKINGS,
                     help="the 2.0 tracking mode, when the diary isn't in a git repository")
    mig.set_defaults(func=cmd_migrate)

    ren = sub.add_parser("render", help="render the views and the status block from the records")
    ren.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    ren.add_argument("--take", action="append", default=[], metavar="PATH",
                     help="overwrite this edited view with the fresh render; its edit is lost (repeatable)")
    ren.add_argument("--dry-run", action="store_true", help="report what would be written, but write nothing")
    ren.add_argument("--no-git", action="store_true",
                     help="only for a scratch tree: don't consult git, and write no status block")
    ren.set_defaults(func=cmd_render)

    _add_queue_commands(sub)

    for name, step in NOT_BUILT.items():
        stub = sub.add_parser(name, help=f"not built yet ({step})")
        stub.set_defaults(func=lambda args, name=name, step=step: _not_built(name, step))

    return parser, sub


def commands() -> list:
    return sorted(build_parser()[1].choices)


def main(argv=None) -> int:
    args = build_parser()[0].parse_args(argv)
    return args.func(args)


def _not_built(name: str, step: str) -> int:
    print(f"memtoad {name}: not built yet ({step} of the 3.0a build order)", file=sys.stderr)
    return 2
