import json
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from . import config, llm
from .models import Plan, Task
from .tools import build_tools
from dotenv import load_dotenv
load_dotenv()

PLANNER_PROMPT = f"""You plan coding work as a DAG of at most {config.MAX_TASKS} tasks.
- Use as few tasks as possible. A trivial request is one task.
- When workers share an interface, make the contract the first task.
- Parallel tasks must not write the same file.
- Each acceptance command must really check the goal. Prefer pytest.
- A test-writing task's command must be able to pass before the code it tests exists
  (e.g. python -m py_compile). The code task then depends on it and runs those tests.
- Every worker needs read_file and write_file."""


def plan(request: str, context: str) -> Plan:
    model = llm.get_model("STRONG").with_structured_output(Plan)
    return model.invoke([SystemMessage(PLANNER_PROMPT),
                         HumanMessage(f"Request:\n{request}\n\n{context}")])


def run_worker(task: Task, inputs: list[dict], root: Path, feedback: str) -> str:
    tools = build_tools(task, root)
    by_name = {t.name: t for t in tools}
    model = llm.get_model(task.agent.model).bind_tools(tools)
    prompt = (f"Goal: {task.goal}\nFiles you may write: {task.writes}\n"
              f"Acceptance command: {task.acceptance}\n"
              f"Results from dependencies: {json.dumps(inputs)}")
    if feedback:
        prompt += f"\n\nYour previous attempt failed:\n{feedback}"
    messages = [SystemMessage(task.agent.system_prompt), HumanMessage(prompt)]

    for _ in range(config.MAX_TOOL_STEPS):
        reply = model.invoke(messages)
        messages.append(reply)
        if not reply.tool_calls:
            return reply.text if isinstance(reply.text, str) else reply.text()
        for call in reply.tool_calls:
            try:
                output = by_name[call["name"]].invoke(call["args"])
            except Exception as e:
                output = f"Error: {e}"
            messages.append(ToolMessage(str(output), tool_call_id=call["id"]))
    return "Stopped: tool step limit reached"
