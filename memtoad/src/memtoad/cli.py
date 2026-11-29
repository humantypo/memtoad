"""The `memtoad` command line (design §4.10)."""

from __future__ import annotations

import argparse
import os
import sys

from memtoad import __version__, check

# Commands the design names that later build steps fill in (history doc §5).
NOT_BUILT = {
    "render": "build step 5",
    "pack": "build step 9",
    "migrate": "build steps 2 and 3",
}


def _rel(path: str) -> str:
    try:
        rel = os.path.relpath(path)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel


def cmd_check(args) -> int:
    report = check.run(args.diary, write=not args.dry_run)
    print(f"memtoad check: {_rel(args.diary)} (mode: {report.diary.mode}, "
          f"{len(report.diary.records)} records, {sum(len(q.rows) for q in report.diary.queues)} queue rows)")
    for problem in report.diary.problems:
        print(f"{problem.level}: {_rel(problem.path)}: {problem.message}")
    if args.dry_run:
        verb = "would reopen"
    elif report.held_back:
        verb = "would reopen, held back until the errors are fixed"
    else:
        verb = "reopened"
    for path, row_id, why in report.reopened:
        print(f"{verb}: {row_id} in {_rel(path)}: {why}")
    errors, warnings = len(report.errors), len(report.warnings)
    print(f"{errors} error{'s' * (errors != 1)}, {warnings} warning{'s' * (warnings != 1)}")
    return 1 if errors else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="memtoad", description="Memtoad 3.0 records tool.")
    parser.add_argument("--version", action="version", version=f"memtoad {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    chk = sub.add_parser("check", help="validate records and queues; reopen dismissed rows whose texts changed")
    chk.add_argument("--diary", default="diary", help="the diary directory (default: diary)")
    chk.add_argument("--dry-run", action="store_true", help="report rows that would reopen, but write nothing")
    chk.set_defaults(func=cmd_check)

    for name, step in NOT_BUILT.items():
        stub = sub.add_parser(name, help=f"not built yet ({step})")
        stub.set_defaults(func=lambda args, name=name, step=step: _not_built(name, step))

    args = parser.parse_args(argv)
    return args.func(args)


def _not_built(name: str, step: str) -> int:
    print(f"memtoad {name}: not built yet ({step} of the 3.0a build order)", file=sys.stderr)
    return 2
