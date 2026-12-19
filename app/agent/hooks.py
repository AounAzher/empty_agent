"""
Empty hooks for PHASE 2. The API and UI already call these and show whatever
they return, so Phase 2 only has to fill in the logic. Nothing else changes.

All of them read `events` = recent lines from data/events.jsonl, e.g.
  {"ts": "...", "type": "approve", "action": "move", "risk": "low", "plan_id": "..."}
  types: plan_created, approve, skip, edit, undo, stop, step_failed, auto_run
"""
from __future__ import annotations

from app.contract import Plan
from app.engine.sandbox import Workspace


def assess_mood(events: list[dict]) -> dict:
    """
    PHASE 2 (emotional intelligence): many skips/undos in a short time -> the user
    is probably confused or unhappy. Return e.g.
      {"state": "frustrated", "message": "Should I slow down? Here's what this plan does in simple words: ..."}
    The UI shows `message` in a calm banner when it isn't None.
    """
    return {"state": "calm", "message": None}


def suggest_next(plan: Plan | None, ws: Workspace, events: list[dict]) -> list[str]:
    """
    PHASE 2 (predictive): after a plan finishes, suggest follow-up tasks,
    e.g. after sorting files -> "Rename the files in Images with a date prefix".
    The UI shows each string as a one-click button that fills the task box.
    """
    return []


def load_profile() -> dict:
    """
    PHASE 2 (evolves with the user): small local profile (data/profile.json):
    favourite folders, naming style, repeated tasks (-> shortcuts), approve/reject counts.
    The user must be able to see, edit and delete it.
    """
    return {}
