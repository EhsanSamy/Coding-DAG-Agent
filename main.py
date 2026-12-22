import argparse
import json
import time
from pathlib import Path

from dag_agent.graph import build_graph
from dag_agent.workspace import init_repo


def main():
    ap = argparse.ArgumentParser(description="DAG coding agent")
    ap.add_argument("request")
    ap.add_argument("--project", type=Path, help="existing project to copy and edit")
    args = ap.parse_args()

    run_dir = Path("runs", time.strftime("%Y%m%d-%H%M%S")).resolve()
    repo = init_repo(args.project, run_dir)
    state = build_graph().invoke({"request": args.request, "repo": str(repo)},
                                 {"recursion_limit": 100})

    (run_dir / "trace.json").write_text(json.dumps(state["trace"], indent=2))
    unfinished = [i for i in state["tasks"] if i not in state["done"]]
    print(f"Done: {list(state['done'])}\nUnfinished: {unfinished}\nCode: {repo}")
    raise SystemExit(1 if unfinished else 0)


if __name__ == "__main__":
    main()
