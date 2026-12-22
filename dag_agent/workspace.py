"""Git handling: one integration repo, one worktree per task."""
import shutil
import subprocess
import threading
import uuid
from pathlib import Path

_lock = threading.Lock()   # git worktree commands must not overlap


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(["git", "-c", "user.name=agent", "-c", "user.email=agent@local", *args],
                       cwd=cwd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"git {args[0]} failed: {p.stderr}")
    return p.stdout


def init_repo(source: Path | None, run_dir: Path) -> Path:
    """Work on a copy, so the user's project is never modified."""
    repo = run_dir / "repo"
    if source:
        shutil.copytree(source, repo, ignore=shutil.ignore_patterns(".git", ".env", "node_modules"))
    else:
        repo.mkdir(parents=True)
    git(repo, "init", "-q")
    with open(repo / ".git" / "info" / "exclude", "a") as f:
        f.write("\n__pycache__/\n.pytest_cache/\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "base")
    return repo


def create_worktree(repo: Path, task_id: str) -> tuple[Path, str]:
    branch = f"task-{task_id}-{uuid.uuid4().hex[:6]}"
    path = repo.parent / "worktrees" / branch
    with _lock:
        git(repo, "worktree", "add", "-q", "-b", branch, str(path))
    return path, branch


def commit(worktree: Path, files: list[str]) -> None:
    existing = [f for f in files if (worktree / f).is_file()]
    if existing:
        git(worktree, "add", "-f", "--", *existing)
    git(worktree, "commit", "-q", "--allow-empty", "-m", "task")
