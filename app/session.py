"""
The running state: current plan, undo stack, stop. One user at a time.

Flow for each step:  pending -> (Approve) -> done   -> (Undo) -> undone
                             -> (Skip)    -> skipped
                             -> (Stop)    -> stopped
Only the CURRENT step (first pending one) can be approved, so the user always
knows exactly what happens next. Steps with needs_approval=False run on their
own (Phase 2 decides which), but Stop halts that immediately.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from app import config
from app.agent import hooks
from app.agent.planner import make_plan
from app.agent.policy import apply_policy
from app.contract import Plan, Risk, Status, Step, StepEdit
from app.engine.actions import ActionError, execute, reverse
from app.engine.logs import JsonlLog
from app.engine.sandbox import SandboxError, Workspace
from app.engine.simulate import StepInvalid, VirtualFS


class SessionError(Exception):
    pass


class Session:
    def __init__(self, workspace: Path | str | None = None, data_dir: Path | str | None = None):
        self.ws = Workspace(workspace)
        self.data_dir = Path(data_dir or config.DATA_DIR)
        self.actions = JsonlLog("actions.jsonl", self.data_dir)
        self.events = JsonlLog("events.jsonl", self.data_dir)
        self._undo_file = self.data_dir / "undo_stack.json"
        self.undo_stack: list[dict] = self._load_undo()
        self.plan: Plan | None = None
        self.lock = threading.RLock()

    # ---------- persistence of undo, so it survives a restart ----------
    def _load_undo(self) -> list[dict]:
        try:
            return json.loads(self._undo_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def _save_undo(self) -> None:
        self._undo_file.write_text(json.dumps(self.undo_stack, indent=1), encoding="utf-8")

    # ---------- helpers ----------
    def _event(self, type_: str, step: Step | None = None, **extra) -> None:
        fields = {"type": type_, "plan_id": self.plan.id if self.plan else None, **extra}
        if step:
            fields.update(step_id=step.id, action=step.action.value, risk=step.risk.value)
        self.events.add(**fields)

    def _step(self, step_id: int) -> Step:
        if not self.plan:
            raise SessionError("There is no plan yet.")
        for s in self.plan.steps:
            if s.id == step_id:
                return s
        raise SessionError(f"Step {step_id} not found.")

    def current_step(self) -> Step | None:
        if not self.plan:
            return None
        return next((s for s in self.plan.steps if s.status == Status.PENDING), None)

    def _run(self, step: Step, how: str) -> None:
        try:
            record = execute(step, self.ws)
        except (ActionError, SandboxError, OSError) as e:
            step.status, step.error = Status.FAILED, str(e)
            self._event("step_failed", step, error=str(e))
            self.actions.add(result="failed", plan_id=self.plan.id, step=step.model_dump(mode="json"))
            return
        step.status, step.error = Status.DONE, None
        self.undo_stack.append({"plan_id": self.plan.id, "step": step.model_dump(mode="json"), "undo": record})
        self._save_undo()
        self.actions.add(result="done", how=how, plan_id=self.plan.id, step=step.model_dump(mode="json"))

    def _auto_run(self) -> None:
        """Run following steps that don't need approval (none in Phase 1)."""
        while True:
            cur = self.current_step()
            if cur is None or cur.needs_approval or cur.risk == Risk.HIGH:
                return
            self._event("auto_run", cur)
            self._run(cur, "auto")
            if cur.status == Status.FAILED:
                return

    # ---------- public actions ----------
    def new_plan(self, task: str, provider: str | None = None) -> Plan:
        task = task.strip()
        if not task:
            raise SessionError("Please type a task first.")
        with self.lock:
            if self.plan:
                for s in self.plan.steps:
                    if s.status == Status.PENDING:
                        s.status = Status.STOPPED
            self.plan = make_plan(task, self.ws, self.events.recent(200), provider)
            self._event("plan_created", task=task, planner=self.plan.planner,
                        n_steps=len(self.plan.steps), unsure=bool(self.plan.unsure))
            self._auto_run()
            return self.plan

    def approve(self, step_id: int) -> Plan:
        with self.lock:
            step = self._step(step_id)
            if step is not self.current_step():
                raise SessionError("Only the current step can be approved. Steps run in order.")
            self._event("approve", step)
            self._run(step, "approved")
            if step.status == Status.DONE:
                self._auto_run()
            return self.plan

    def skip(self, step_id: int) -> Plan:
        with self.lock:
            step = self._step(step_id)
            if step.status != Status.PENDING:
                raise SessionError("Only pending steps can be skipped.")
            step.status = Status.SKIPPED
            self._event("skip", step)
            self._auto_run()
            return self.plan

    def edit(self, step_id: int, change: StepEdit) -> Plan:
        """Change a pending step. It is checked again and gets a fresh risk label."""
        with self.lock:
            step = self._step(step_id)
            if step.status != Status.PENDING:
                raise SessionError("Only pending steps can be edited.")
            edited = step.model_copy(update={k: v for k, v in change.model_dump().items() if v is not None})
            vfs = VirtualFS(self.ws)
            try:
                for s in self.plan.steps:          # replay earlier pending steps first
                    if s.id >= step_id:
                        break
                    if s.status == Status.PENDING:
                        vfs.check_and_apply(s)
                checked = vfs.check_and_apply(edited)
            except StepInvalid as e:
                raise SessionError(f"That change isn't safe: {e}") from e
            if change.explanation is None:
                checked.explanation = step.explanation + " (edited)"
            checked = apply_policy([checked], self.events.recent(200))[0]
            idx = self.plan.steps.index(step)
            self.plan.steps[idx] = checked
            self._event("edit", checked, before={"source": step.source, "target": step.target})
            return self.plan

    def undo_last(self) -> dict:
        with self.lock:
            if not self.undo_stack:
                raise SessionError("Nothing to undo.")
            entry = self.undo_stack[-1]
            try:
                reverse(entry["undo"], self.ws)
            except (ActionError, SandboxError, OSError) as e:
                raise SessionError(str(e)) from e
            self.undo_stack.pop()
            self._save_undo()
            step = Step(**entry["step"])
            if self.plan and self.plan.id == entry["plan_id"]:
                for s in self.plan.steps:
                    if s.id == step.id:
                        s.status = Status.UNDONE
            self.actions.add(result="undone", plan_id=entry["plan_id"], step=entry["step"])
            self.events.add(type="undo", plan_id=entry["plan_id"], step_id=step.id,
                            action=step.action.value, risk=step.risk.value)
            return {"undone": step.explanation, "remaining": len(self.undo_stack)}

    def stop(self) -> Plan | None:
        with self.lock:
            if self.plan:
                n = 0
                for s in self.plan.steps:
                    if s.status == Status.PENDING:
                        s.status = Status.STOPPED
                        n += 1
                self._event("stop", stopped=n)
            return self.plan

    def state(self) -> dict:
        recent = self.events.recent(200)
        return {
            "plan": self.plan.model_dump(mode="json") if self.plan else None,
            "current_step": self.current_step().id if self.current_step() else None,
            "can_undo": bool(self.undo_stack),
            "undo_label": self.undo_stack[-1]["step"]["explanation"] if self.undo_stack else None,
            "planner": config.PLANNER,
            "mood": hooks.assess_mood(recent),
            "suggestions": hooks.suggest_next(self.plan, self.ws, recent) if self.plan and not self.current_step() else [],
        }
