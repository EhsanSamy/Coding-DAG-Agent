import os

MAX_TASKS = 8
MAX_PARALLEL = 3
MAX_ATTEMPTS = 3          # 1 try + 2 retries
MAX_REPAIRS = 2
MAX_TOOL_STEPS = 15
TIMEOUT = 120             # seconds per command
SANDBOX = os.getenv("SANDBOX", "docker")      # "docker" or "local" (unsafe)
IMAGE = os.getenv("SANDBOX_IMAGE", "dag-sandbox")
