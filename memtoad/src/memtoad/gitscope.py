"""What git tracks and ignores (design §4.11). Every question git can't answer raises GitError: a failure must never
read as "tracked", because that would let local text into tracked files.
"""

from __future__ import annotations

import os
import subprocess


class GitError(Exception):
    """git is missing, failed, or gave an answer that can't be used."""


def _run(args, cwd, stdin=None, ok=(0,)):
    env = dict(os.environ, LC_ALL="C")  # the "not a git repository" test below reads git's message
    try:
        res = subprocess.run(["git", *args], cwd=cwd, input=stdin, capture_output=True, env=env)
    except OSError as exc:
        raise GitError(f"git could not be run: {exc}") from None
    if res.returncode not in ok:
        raise GitError(f"git {args[0]} failed: {res.stderr.decode('utf-8', 'replace').strip() or res.returncode}")
    return res


def _split(data: bytes) -> list:
    return [os.fsdecode(x) for x in data.split(b"\0") if x]


def _join(paths) -> bytes:
    return b"".join(os.fsencode(p) + b"\0" for p in paths)


def _has_dot_git(path: str) -> bool:
    path = os.path.realpath(path)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return True
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def toplevel(path: str) -> str:
    """The repository `path` is in, resolved, or "" when it is in none. A repository git can't read is an error."""
    try:
        res = _run(["rev-parse", "--show-toplevel"], path, ok=(0, 128))
    except GitError:
        if _has_dot_git(path):
            raise
        return ""  # git isn't installed, and there is no repository to read
    if res.returncode == 0:
        return os.path.realpath(os.fsdecode(res.stdout).rstrip("\n"))
    message = res.stderr.decode("utf-8", "replace").strip()
    if "not a git repository" in message and not _has_dot_git(path):
        return ""
    raise GitError(f"git can't read the repository: {message}")


def relative(path: str, top: str) -> str:
    """`path` relative to the repository, with symlinks resolved on both sides (git reports resolved paths)."""
    return os.path.relpath(os.path.realpath(path), os.path.realpath(top)).replace(os.sep, "/")


def ignored(paths, top: str, use_index: bool = True) -> set:
    """The given repository-relative paths that git ignores. With `use_index`, a path git already tracks is never
    ignored; without it, only the ignore rules count. Paths need not exist."""
    paths = list(paths)
    if not paths:
        return set()
    args = ["check-ignore", "-z", "--stdin"] + ([] if use_index else ["--no-index"])
    return set(_split(_run(args, top, _join(paths), ok=(0, 1)).stdout))


def rule_source(path: str, top: str) -> str:
    """Where the rule that matches `path` is written, as "file:line", or "". For messages only, never for decisions:
    a negated rule is reported here too."""
    res = _run(["check-ignore", "-v", "-z", "--no-index", "--stdin"], top, _join([path]), ok=(0, 1))
    parts = res.stdout.split(b"\0")
    return f"{os.fsdecode(parts[0])}:{os.fsdecode(parts[1])}" if len(parts) >= 4 else ""


def matching_rule(path: str, top: str):
    """The last rule that matches `path`, as (file, pattern), or None. Unlike `ignored`, a negated rule (`!pattern`)
    counts: it is an answer too. A directory matches a `dir/` rule only while it exists."""
    res = _run(["check-ignore", "-v", "-n", "-z", "--no-index", "--stdin"], top, _join([path]), ok=(0, 1))
    parts = res.stdout.split(b"\0")
    if len(parts) < 4 or not parts[0]:
        return None
    return os.fsdecode(parts[0]), os.fsdecode(parts[2])


def git_path(name: str, top: str) -> str:
    """A path inside the repository's git directory, such as info/exclude, as git resolves it (worktrees included)."""
    out = os.fsdecode(_run(["rev-parse", "--git-path", name], top).stdout).strip()
    return os.path.normpath(os.path.join(top, out))


def tracked(path: str, top: str) -> list:
    """Files under a repository-relative path that are in the index, so the next commit would hold them."""
    return _split(_run(["ls-files", "-z", "--", path], top).stdout)


def unstaged(path: str, top: str) -> bool:
    """Whether a file has changes that the next commit wouldn't hold: untracked, or edited since it was staged."""
    out = _run(["status", "--porcelain", "-z", "--", path], top).stdout
    return any(entry[1:2] != b" " for entry in out.split(b"\0") if entry)


def head(top: str):
    """The current commit, or None in a repository with no commits."""
    res = _run(["rev-parse", "--verify", "-q", "HEAD"], top, ok=(0, 1))
    return os.fsdecode(res.stdout).strip() or None


def commit(name: str, top: str):
    """The full id of a commit, or None when `name` isn't one."""
    res = _run(["rev-parse", "--verify", "-q", name + "^{commit}"], top, ok=(0, 1, 128))
    sha = os.fsdecode(res.stdout).strip()
    return sha if res.returncode == 0 and sha else None


def commit_date(sha: str, top: str) -> str:
    return os.fsdecode(_run(["show", "-s", "--format=%cs", sha], top).stdout).strip()


def committed(path: str, top: str, sha: str = "HEAD") -> list:
    """Files under a repository-relative path in a commit, the last one by default."""
    if sha == "HEAD" and head(top) is None:
        return []
    return _split(_run(["ls-tree", "-r", "-z", "--full-tree", "--name-only", sha, "--", path], top).stdout)


def blob(sha: str, path: str, top: str) -> bytes:
    """A committed file's bytes, untouched by attributes or filters."""
    return _run(["cat-file", "blob", f"{sha}:{path}"], top).stdout

