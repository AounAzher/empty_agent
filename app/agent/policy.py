"""
Which steps need the user's click?

PHASE 1 (now): every step needs approval. Simple and safe.

PHASE 2 TODO: make `needs_approval` adaptive using `history` (events.jsonl):
  * the user approved this kind of LOW-risk step many times -> ask less
  * the user often rejects/undoes this kind of step          -> always ask, explain more
  * the user started rejecting again                         -> become careful again

The HIGH-risk rule is enforced in apply_policy(), outside needs_approval(),
so no learning logic can ever skip approval for a risky step.
"""
from __future__ import annotations

from app.contract import Risk, Step


def needs_approval(step: Step, history: list[dict]) -> bool:
    # PHASE 2: replace this with the adaptive trust logic.
    return True


def apply_policy(steps: list[Step], history: list[dict]) -> list[Step]:
    for s in steps:
        s.needs_approval = True if s.risk == Risk.HIGH else needs_approval(s, history)
    return steps
