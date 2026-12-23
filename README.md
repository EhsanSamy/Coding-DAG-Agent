# DAG Coding Agent (LangGraph)

A planner builds a DAG of tasks and a subagent spec for each. The graph runs ready
tasks in parallel, tests each one, merges it, and re-tests before marking it done.

## Run (Python 3.10+, Git, Docker)

    pip install -r requirements.txt      # plus your provider package
    docker build -t dag-sandbox .
    export STRONG_MODEL="provider:model-name"
    export FAST_MODEL="provider:model-name"
    # and your provider's API key variable
    python main.py "Build a todo module with add, list and delete, with pytest tests"

Edit an existing project: add `--project path/to/project`.
Output: `runs/<time>/repo` (code) and `runs/<time>/trace.json` (plan, tests, order).

## Tests (no API key)

    python -m pytest -q

## Limits of this version
- Tasks run in waves: the next wave starts when the current one finishes.
- The sandbox supports Python only. Extend the Dockerfile for other stacks.
- `SANDBOX=local` runs model-written commands on your machine. Unsafe.
- No checkpoint/resume or token budget yet.

## Team Members
- Ehsan Samy
- Naden Mohamed
- Reem Belal
