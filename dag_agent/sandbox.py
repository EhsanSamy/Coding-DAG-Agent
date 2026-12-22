import os
import subprocess
import uuid
from pathlib import Path

from . import config


def run(command: str, cwd: Path) -> tuple[bool, str]:
    """Run an LLM-written command. Returns (passed, last part of the output)."""
    name = None
    if config.SANDBOX == "docker":
        name = f"dag-{uuid.uuid4().hex[:8]}"
        user = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
        args = ["docker", "run", "--rm", "--name", name, "--network", "none",
                "--memory", "512m", *user, "-v", f"{cwd.resolve()}:/work", "-w", "/work",
                config.IMAGE, "sh", "-c", command]
        env = None
    else:
        args = command
        # Do not leak API keys into generated code
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "HOME")}
    try:
        p = subprocess.run(args, cwd=cwd, env=env, shell=name is None,
                           capture_output=True, text=True, timeout=config.TIMEOUT)
    except subprocess.TimeoutExpired:
        if name:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return False, "Command timed out"
    return p.returncode == 0, (p.stdout + p.stderr)[-4000:]
