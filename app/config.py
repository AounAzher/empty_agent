"""Settings, read from environment variables or a .env file in the project root."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# The ONLY folder the agent may touch.
WORKSPACE = Path(os.getenv("HITL_WORKSPACE", ROOT / "workspace")).resolve()

# Where logs and events live (outside the workspace, so the agent can't touch them).
DATA_DIR = Path(os.getenv("HITL_DATA_DIR", ROOT / "data")).resolve()

# Hidden trash folder inside the workspace. "Delete" moves files here, so undo always works.
TRASH_NAME = ".agent_trash"

# Planner: "rules" (offline, no AI), "groq" (free API), "ollama" (local model, nothing leaves the PC)
PLANNER = os.getenv("HITL_PLANNER", "rules").lower()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_URL = os.getenv("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

LLM_TIMEOUT = float(os.getenv("HITL_LLM_TIMEOUT", "30"))

# Max workspace entries described to the AI (file NAMES only, never contents).
MAX_LISTING = int(os.getenv("HITL_MAX_LISTING", "300"))
