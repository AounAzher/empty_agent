"""
Turns a request in plain words into a checked Plan.

  1. Ask the AI (Groq or Ollama) for steps, or use the offline rules.
  2. Parse its JSON. Throw away anything it said about risk.
  3. Dry-run the steps (engine/simulate.py). If some fail, ask the AI once to fix them.
  4. Label risk in code, then ask the approval policy which steps need a click.
If the AI is down or returns junk, fall back to the offline rules and say so.
"""
from __future__ import annotations

import json
import re
import uuid

from pydantic import ValidationError

from app import config
from app.agent import llm, prompts
from app.agent.policy import apply_policy
from app.agent.rules_planner import plan_with_rules
from app.contract import Action, Plan, Step
from app.engine.sandbox import Workspace
from app.engine.simulate import validate_steps


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def _to_steps(data: dict) -> tuple[list[Step], list[str]]:
    steps, problems = [], []
    valid_actions = {a.value for a in Action}
    for i, raw in enumerate(data.get("steps") or [], start=1):
        if not isinstance(raw, dict):
            problems.append(f"Step {i} was not an object.")
            continue
        action = str(raw.get("action", "")).strip().lower()
        if action not in valid_actions:
            problems.append(f"Step {i} used an unknown action '{action}'.")
            continue
        try:
            steps.append(Step(
                id=i, action=action,
                source=raw.get("source") or None,
                target=raw.get("target") or None,
                explanation=str(raw.get("explanation") or "").strip()[:200],
            ))  # risk is NOT read from the AI on purpose
        except ValidationError as e:
            problems.append(f"Step {i} was malformed: {e.errors()[0]['msg']}")
    return steps, problems


def _plan_with_llm(task: str, ws: Workspace, provider: str) -> tuple[list[Step], str | None, list[str]]:
    messages = [
        {"role": "system", "content": prompts.SYSTEM_PROMPT},
        {"role": "user", "content": prompts.user_prompt(task, ws.tree_text(config.MAX_LISTING))},
    ]
    reply = llm.chat(messages, provider)
    data = _extract_json(reply)
    steps, problems = _to_steps(data)
    checked, dropped = validate_steps(steps, ws)

    if problems or dropped:                      # one repair attempt
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": prompts.retry_prompt(problems + dropped)}]
        try:
            reply2 = llm.chat(messages, provider)
            data2 = _extract_json(reply2)
            steps2, problems2 = _to_steps(data2)
            checked2, dropped2 = validate_steps(steps2, ws)
            if len(problems2) + len(dropped2) <= len(problems) + len(dropped):
                data, checked, problems, dropped = data2, checked2, problems2, dropped2
        except (llm.LLMError, json.JSONDecodeError):
            pass

    unsure = data.get("unsure")
    unsure = str(unsure).strip() if unsure else None
    return checked, unsure, problems + dropped


def make_plan(task: str, ws: Workspace, history: list[dict] | None = None,
              provider: str | None = None) -> Plan:
    provider = (provider or config.PLANNER).lower()
    plan = Plan(id=uuid.uuid4().hex[:8], task=task)

    if provider in ("groq", "ollama"):
        try:
            steps, unsure, warnings = _plan_with_llm(task, ws, provider)
            plan.planner = f"llm:{provider}"
            plan.steps, plan.unsure, plan.warnings = steps, unsure, warnings
        except (llm.LLMError, json.JSONDecodeError, ValueError) as e:
            plan.warnings.append(f"The AI planner failed ({e}). Used offline rules instead.")
            provider = "rules"

    if provider == "rules":
        raw, unsure = plan_with_rules(task, ws)
        steps, dropped = validate_steps(raw, ws)
        plan.planner = "rules"
        plan.steps, plan.unsure = steps, unsure
        plan.warnings += dropped

    if not plan.steps and not plan.unsure:
        plan.unsure = "I couldn't make a safe plan for that. Could you say it another way?"

    plan.steps = apply_policy(plan.steps, history or [])
    return plan
