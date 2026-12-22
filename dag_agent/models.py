from typing import Literal
from pydantic import BaseModel, Field

Tool = Literal["list_files", "read_file", "write_file", "run_tests"]


class AgentSpec(BaseModel):
    name: str
    system_prompt: str
    tools: list[Tool]
    model: Literal["fast", "strong"] = "fast"


class Task(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,20}$")
    goal: str
    deps: list[str] = []
    writes: list[str] = Field(description="Exact relative file paths this task may write")
    acceptance: str = Field(description="Shell command that exits 0 only if the task is done")
    agent: AgentSpec


class Plan(BaseModel):
    tasks: list[Task]


def ancestors(task_id: str, by_id: dict[str, Task]) -> set[str]:
    seen, stack = set(), list(by_id[task_id].deps)
    while stack:
        dep = stack.pop()
        if dep not in seen:
            seen.add(dep)
            stack.extend(by_id[dep].deps)
    return seen


def validate(tasks: list[Task], max_tasks: int) -> list[str]:
    """Return a list of problems. An empty list means the DAG is valid."""
    by_id = {t.id: t for t in tasks}
    if not tasks or len(tasks) > max_tasks:
        return [f"Plan needs 1 to {max_tasks} tasks"]
    if len(by_id) != len(tasks):
        return ["Duplicate task IDs"]
    unknown = [f"{t.id} depends on unknown {d}" for t in tasks for d in t.deps if d not in by_id]
    if unknown:
        return unknown
    anc = {t.id: ancestors(t.id, by_id) for t in tasks}
    cycles = [f"Cycle through {i}" for i in anc if i in anc[i]]
    if cycles:
        return cycles
    errors = []
    for i, a in enumerate(tasks):
        for b in tasks[i + 1:]:
            clash = set(a.writes) & set(b.writes)
            if clash and a.id not in anc[b.id] and b.id not in anc[a.id]:
                errors.append(f"{a.id} and {b.id} run in parallel but both write {sorted(clash)}")
    return errors
