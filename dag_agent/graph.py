"""plan -> schedule -> worker (parallel) -> integrate -> schedule | repair | END

The task DAG is data in the state. This fixed LangGraph graph traverses it.
"""
import operator
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from . import agents, config, sandbox
from .models import Task, validate
from .workspace import commit, create_worktree, git


def add_or_clear(old: list, new: list | None) -> list:
    return [] if new is None else old + new


class State(TypedDict, total=False):
    request: str
    repo: str
    tasks: dict[str, dict]
    done: dict[str, dict]
    failed: dict[str, str]
    candidates: Annotated[list, add_or_clear]   # passed in isolation, not merged yet
    repairs: int
    trace: Annotated[list, operator.add]


def make_plan(request: str, context: str, keep: dict[str, dict]) -> dict[str, dict]:
    """Ask the planner until the DAG is valid. Tasks in `keep` are already done."""
    error = ""
    for _ in range(3):
        new = agents.plan(request, context + error).tasks
        tasks = [Task(**t) for t in keep.values()] + [t for t in new if t.id not in keep]
        problems = validate(tasks, config.MAX_TASKS + len(keep))
        if not problems:
            return {t.id: t.model_dump() for t in tasks}
        error = f"\n\nYour last plan was invalid: {problems}"
    raise RuntimeError(f"Planner could not produce a valid DAG: {problems}")


def planner(state: State):
    files = git(Path(state["repo"]), "ls-files")[:5000]
    tasks = make_plan(state["request"], f"Existing files:\n{files}", {})
    return {"tasks": tasks, "done": {}, "failed": {}, "repairs": 0,
            "trace": [{"event": "plan", "tasks": list(tasks.values())}]}


def ready(state: State) -> list[str]:
    done, failed = state["done"], state["failed"]
    return [i for i, t in state["tasks"].items()
            if i not in done and i not in failed and all(d in done for d in t["deps"])]


def dispatch(state: State):
    batch = ready(state)[:config.MAX_PARALLEL]
    if batch:
        return [Send("worker", {"repo": state["repo"], "task": state["tasks"][i],
                                "inputs": [state["done"][d] for d in state["tasks"][i]["deps"]]})
                for i in batch]
    if state["failed"] and state["repairs"] < config.MAX_REPAIRS:
        return "repair"
    return END


def worker(payload: dict):
    """One node of the DAG: run the subagent, then test it. Retry on failure."""
    task, repo = Task(**payload["task"]), Path(payload["repo"])
    result = {"id": task.id, "ok": False, "log": "", "attempts": 0}
    try:
        path, branch = create_worktree(repo, task.id)
        for attempt in range(1, config.MAX_ATTEMPTS + 1):
            summary = agents.run_worker(task, payload["inputs"], path, result["log"])
            passed, log = sandbox.run(task.acceptance, path)
            result.update(attempts=attempt, log=log, summary=summary[:1000])
            if passed:
                commit(path, task.writes)
                result.update(ok=True, branch=branch, files=task.writes)
                break
    except Exception as e:
        result["log"] = f"{type(e).__name__}: {e}"
    return {"candidates": [result],
            "trace": [{"event": "tested", **{k: result[k] for k in ("id", "ok", "attempts")}}]}


def integrate(state: State):
    """Merge one at a time. A task is DONE only if it still passes after merging."""
    repo = Path(state["repo"])
    done, failed, trace = dict(state["done"]), dict(state["failed"]), []
    for r in sorted(state["candidates"], key=lambda c: c["id"]):
        if r["ok"]:
            before = git(repo, "rev-parse", "HEAD").strip()
            try:
                git(repo, "merge", "-q", "--no-ff", "-m", f"merge {r['id']}", r["branch"])
                passed, log = sandbox.run(state["tasks"][r["id"]]["acceptance"], repo)
            except RuntimeError as e:
                passed, log = False, str(e)
            if passed:
                done[r["id"]] = {k: r[k] for k in ("id", "summary", "files")}
                trace.append({"event": "done", "id": r["id"]})
                continue
            git(repo, "reset", "-q", "--hard", before)
            r["log"] = log
        failed[r["id"]] = r["log"]
        trace.append({"event": "failed", "id": r["id"], "log": r["log"][-500:]})
    return {"done": done, "failed": failed, "candidates": None, "trace": trace}


def repair(state: State):
    keep = {i: state["tasks"][i] for i in state["done"]}
    todo = [t for i, t in state["tasks"].items() if i not in keep]
    context = (f"Completed tasks (do not repeat): {list(keep.values())}\n"
               f"Unfinished tasks: {todo}\nFailure logs: {state['failed']}\n"
               "Return ONLY replacement tasks. They may depend on completed IDs.")
    tasks = make_plan(state["request"], context, keep)
    return {"tasks": tasks, "failed": {}, "repairs": state["repairs"] + 1,
            "trace": [{"event": "repair", "tasks": [t for i, t in tasks.items() if i not in keep]}]}


def build_graph():
    g = StateGraph(State)
    g.add_node("planner", planner)
    g.add_node("worker", worker)
    g.add_node("integrate", integrate)
    g.add_node("repair", repair)
    g.add_edge(START, "planner")
    routes = ["worker", "repair", END]
    g.add_conditional_edges("planner", dispatch, routes)
    g.add_edge("worker", "integrate")
    g.add_conditional_edges("integrate", dispatch, routes)
    g.add_conditional_edges("repair", dispatch, routes)
    return g.compile()
