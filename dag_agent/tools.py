"""Tools are built per task, so each worker is locked to its own worktree."""
from pathlib import Path

from langchain_core.tools import tool

from . import sandbox
from .models import Task


def safe_path(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or ".git" in path.parts[len(root.resolve().parts):]:
        raise ValueError(f"Path not allowed: {relative}")
    return path


def build_tools(task: Task, root: Path) -> list:
    @tool
    def list_files() -> str:
        """List the project files."""
        files = [p.relative_to(root).as_posix() for p in root.rglob("*")
                 if p.is_file() and not {".git", "__pycache__", ".pytest_cache"} & set(p.parts[len(root.parts):])]
        return "\n".join(files[:300]) or "(empty project)"

    @tool
    def read_file(path: str) -> str:
        """Read a text file."""
        return safe_path(root, path).read_text(encoding="utf-8")[:20000]

    @tool
    def write_file(path: str, content: str) -> str:
        """Create or replace a file that this task owns."""
        if path not in task.writes:
            return f"Denied. You may only write: {task.writes}"
        target = safe_path(root, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {path}"

    @tool
    def run_tests() -> str:
        """Run this task's acceptance command."""
        passed, log = sandbox.run(task.acceptance, root)
        return f"{'PASSED' if passed else 'FAILED'}\n{log}"

    every = [list_files, read_file, write_file, run_tests]
    return [t for t in every if t.name in task.agent.tools]
