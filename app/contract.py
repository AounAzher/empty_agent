"""
The shared contract. Every part of the project (engine, agent, UI) speaks in
these shapes. If you need to change them, tell the whole group first.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Action(str, Enum):
    CREATE_FOLDER = "create_folder"   # target = new folder path
    MOVE = "move"                     # source -> target (folder or full path)
    RENAME = "rename"                 # source -> target (new name, same folder if no "/")
    COPY_TO_SHEET = "copy_to_sheet"   # source = .txt/.csv, target = .xlsx
    DELETE = "delete"                 # source -> agent trash (always undoable)


class Risk(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Status(str, Enum):
    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"
    UNDONE = "undone"
    STOPPED = "stopped"


class Step(BaseModel):
    id: int
    action: Action
    source: Optional[str] = None      # path relative to the workspace, "/" separators
    target: Optional[str] = None
    explanation: str = ""             # one short, plain sentence for the user
    risk: Risk = Risk.LOW             # ALWAYS set by engine/risk.py, never by the AI
    risk_reason: str = ""
    needs_approval: bool = True       # set by agent/policy.py (Phase 2 makes this adaptive)
    status: Status = Status.PENDING
    error: Optional[str] = None


class Plan(BaseModel):
    id: str
    task: str
    steps: list[Step] = Field(default_factory=list)
    planner: str = "rules"            # "rules", "llm:groq", "llm:ollama", ...
    unsure: Optional[str] = None      # the agent says when it is not sure
    warnings: list[str] = Field(default_factory=list)  # steps dropped by validation, etc.


class StepEdit(BaseModel):
    source: Optional[str] = None
    target: Optional[str] = None
    explanation: Optional[str] = None


class TaskRequest(BaseModel):
    task: str
