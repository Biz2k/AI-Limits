"""Рабочая папка сессии на git worktree (владелец 02.12.2026, идея из навыка роя Antigravity).

Автор, который правит и собирает одновременно с другими, получает свою копию репозитория: `git worktree add` с
отдельной веткой `ai/<название>` в папке рядом с репозиторием — `<репозиторий>.worktrees\\<название>` (не внутри
него: не мешает git status владельца и сборке). Удаляется только по просьбе и без несохранённых правок; ветка
остаётся — её сливает владелец или оркестратор.
"""
import os
import re
import subprocess

import agent_sessions as S

BRANCH_PREFIX = "ai/"


def _git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=S.NO_WINDOW)
    if check and r.returncode != 0:
        raise S.SessionError(f"git {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout.strip()


def _slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:40].strip("-")
    return s or "session"


def create(cwd, name, base=None):
    """Новый worktree для папки cwd (внутри git-репозитория): {"path", "cwd", "branch", "repo", "base"}; cwd сессии —
    та же подпапка внутри worktree, что cwd внутри репозитория."""
    try:
        repo = os.path.normpath(_git(cwd, "rev-parse", "--show-toplevel"))
    except (S.SessionError, OSError) as e:
        raise S.SessionError(f"workspace worktree: «{cwd}» не в git-репозитории ({e})") from None
    base = base or "HEAD"
    base_sha = _git(repo, "rev-parse", "--verify", base + "^{commit}")
    root = repo + ".worktrees"
    slug = _slug(name)
    existing = set(_git(repo, "branch", "--list", BRANCH_PREFIX + "*", "--format=%(refname:short)").split())
    n, cand = 1, slug
    while BRANCH_PREFIX + cand in existing or os.path.exists(os.path.join(root, cand)):
        n += 1
        cand = f"{slug}-{n}"
    path, branch = os.path.join(root, cand), BRANCH_PREFIX + cand
    os.makedirs(root, exist_ok=True)
    try:
        _git(repo, "worktree", "add", "-b", branch, path, base_sha)
    except S.SessionError:
        _rmdir_empty(root)
        raise
    rel = os.path.relpath(os.path.abspath(cwd), repo)
    return {"path": path, "cwd": os.path.normpath(os.path.join(path, rel)) if rel != "." else path,
            "branch": branch, "repo": repo, "base": base, "base_sha": base_sha}


def status(wt):
    """Что в worktree сейчас: коммитов на ветке после base, несохранённых правок (git status), есть ли папка."""
    if not wt or not os.path.isdir(wt["path"]):
        return dict(wt or {}, exists=False)
    commits = _git(wt["path"], "rev-list", "--count", f"{wt['base_sha']}..HEAD", check=False)
    dirty = [x for x in _git(wt["path"], "status", "--porcelain", check=False).splitlines() if x.strip()]
    return dict(wt, exists=True, commits=int(commits or 0) if commits.isdigit() else None, uncommitted=len(dirty))


def reminder(st):
    """Напоминание оркестратору при закрытии сессии с worktree."""
    if not st.get("exists"):
        return None
    what = []
    if st.get("uncommitted"):
        what.append(f"{st['uncommitted']} uncommitted change(s)")
    if st.get("commits"):
        what.append(f"{st['commits']} commit(s) on branch {st['branch']}")
    if not what:
        return (f"The worktree {st['path']} has no changes; remove it with close_session remove_worktree=true "
                "(the branch stays).")
    return (f"The worktree {st['path']} has " + " and ".join(what) + f". Merge branch {st['branch']} into the main "
            "working copy (or have the owner do it) before removing the worktree; uncommitted changes are not on the "
            "branch until committed.")


def discard(wt):
    """Сессия не открылась — убрать только что созданные worktree и ветку (в них ничего нет)."""
    try:
        _git(wt["repo"], "worktree", "remove", "--force", wt["path"], check=False)
        _git(wt["repo"], "branch", "-D", wt["branch"], check=False)
    except OSError:
        pass
    _rmdir_empty(os.path.dirname(wt["path"]))


def _rmdir_empty(path):
    """Папка <репозиторий>.worktrees пустая — убрать (не оставлять мусор рядом с репозиторием)."""
    try:
        if os.path.isdir(path) and not os.listdir(path):
            os.rmdir(path)
    except OSError:
        pass


def remove(wt):
    """Удалить папку worktree (`git worktree remove`) — только без несохранённых правок; ветка остаётся."""
    st = status(wt)
    if not st.get("exists"):
        return st
    if st.get("uncommitted"):
        raise S.SessionError(f"в worktree {wt['path']} несохранённых правок: {st['uncommitted']} — сначала закоммитьте "
                             "или перенесите их, потом удаляйте")
    _git(wt["repo"], "worktree", "remove", wt["path"])
    _rmdir_empty(os.path.dirname(wt["path"]))
    return dict(st, exists=False, removed=True)
