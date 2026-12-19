"""Run with:  python -m pytest -q"""
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.contract import Action, Risk, Status, Step, StepEdit
from app.engine.sandbox import SandboxError, Workspace
from app.engine.simulate import validate_steps
from app.session import Session, SessionError
from scripts.seed_workspace import seed


@pytest.fixture
def sess(tmp_path):
    ws = tmp_path / "ws"
    seed(ws)
    return Session(ws, tmp_path / "data")


def files(ws: Workspace):
    return {i["path"] for i in ws.listing() if i["type"] == "file"}


# ---------- sandbox ----------
@pytest.mark.parametrize("bad", ["../secret.txt", "/etc/passwd", "C:/Windows/x", "a/../../b", ".agent_trash/x"])
def test_sandbox_blocks_escapes(tmp_path, bad):
    ws = Workspace(tmp_path)
    with pytest.raises(SandboxError):
        ws.resolve(bad)


# ---------- dry run ----------
def test_dry_run_drops_bad_steps(sess):
    steps = [
        Step(id=1, action=Action.MOVE, source="ghost.pdf", target="Docs"),          # missing
        Step(id=2, action=Action.MOVE, source="marks.csv", target="../outside"),    # escape
        Step(id=3, action=Action.RENAME, source="main.py", target="budget.xlsx"),   # overwrite
        Step(id=4, action=Action.CREATE_FOLDER, target="Docs"),
        Step(id=5, action=Action.MOVE, source="marks.csv", target="Docs"),
    ]
    ok, warnings = validate_steps(steps, sess.ws)
    assert [s.action for s in ok] == [Action.CREATE_FOLDER, Action.MOVE]
    assert ok[1].target == "Docs/marks.csv"           # full path filled in
    assert len(warnings) == 3


def test_ai_risk_is_ignored_and_delete_is_high(sess):
    ok, _ = validate_steps([Step(id=1, action=Action.DELETE, source="temp1.tmp", risk=Risk.LOW)], sess.ws)
    assert ok[0].risk == Risk.HIGH


def test_rename_extension_change_is_medium(sess):
    ok, _ = validate_steps([Step(id=1, action=Action.RENAME, source="main.py", target="main.txt")], sess.ws)
    assert ok[0].risk == Risk.MEDIUM


# ---------- full flow ----------
def test_sort_then_undo_everything_restores_workspace(sess):
    before = files(sess.ws)
    plan = sess.new_plan("Sort my files by type")
    assert plan.steps and all(s.needs_approval for s in plan.steps)
    while sess.current_step():
        sess.approve(sess.current_step().id)
    assert all(s.status == Status.DONE for s in plan.steps)
    assert files(sess.ws) != before
    while sess.undo_stack:
        sess.undo_last()
    assert files(sess.ws) == before
    assert not [i for i in sess.ws.listing() if i["type"] == "dir" and i["path"] not in ("Forms", "Labs")]


def test_steps_run_in_order_only(sess):
    plan = sess.new_plan("Move all pdf files into Reports")
    with pytest.raises(SessionError):
        sess.approve(plan.steps[-1].id)


def test_delete_goes_to_trash_and_undo_brings_it_back(sess):
    plan = sess.new_plan("delete all .tmp files")
    assert all(s.risk == Risk.HIGH for s in plan.steps)
    sess.approve(1)
    assert "temp1.tmp" not in files(sess.ws)
    assert any(sess.ws.trash.iterdir())
    sess.undo_last()
    assert "temp1.tmp" in files(sess.ws)


def test_copy_to_sheet_and_undo(sess):
    plan = sess.new_plan("Copy the text files in Forms into a sheet called students")
    assert len(plan.steps) == 4 and plan.steps[1].risk == Risk.LOW
    while sess.current_step():
        sess.approve(sess.current_step().id)
    wb = load_workbook(sess.ws.root / "students.xlsx")
    rows = list(wb.active.values)
    assert rows[0][:3] == ("Source file", "Name", "CMS")
    assert len(rows) == 5
    for _ in range(4):
        sess.undo_last()
    assert not (sess.ws.root / "students.xlsx").exists()


def test_copy_into_existing_sheet_is_medium_and_restores(sess):
    first = sess.new_plan("Copy the text files in Forms into a sheet called students")
    sess.approve(1)
    plan = sess.new_plan("Copy student_02.txt into a sheet called students")
    assert plan.steps[0].risk == Risk.MEDIUM
    sess.approve(plan.steps[0].id)
    assert len(list(load_workbook(sess.ws.root / "students.xlsx").active.values)) == 3
    sess.undo_last()
    assert len(list(load_workbook(sess.ws.root / "students.xlsx").active.values)) == 2


def test_edit_is_rechecked(sess):
    plan = sess.new_plan("Move all pdf files into Reports")
    with pytest.raises(SessionError):
        sess.edit(2, StepEdit(target="../escape"))
    sess.edit(2, StepEdit(target="Archive/old.pdf"))
    assert plan.steps[1].target == "Archive/old.pdf"


def test_stop_halts_remaining_steps(sess):
    plan = sess.new_plan("Sort my files by type")
    sess.approve(1)
    sess.stop()
    assert sess.current_step() is None
    assert plan.steps[0].status == Status.DONE
    assert all(s.status == Status.STOPPED for s in plan.steps[1:])


def test_unclear_request_says_unsure(sess):
    plan = sess.new_plan("make me a coffee")
    assert not plan.steps and plan.unsure


def test_vague_delete_is_refused(sess):
    plan = sess.new_plan("delete everything")
    assert not plan.steps and "exactly which" in plan.unsure


def test_events_are_logged_for_phase_2(sess):
    sess.new_plan("Move all pdf files into Reports")
    sess.approve(1)
    sess.skip(2)
    types = [e["type"] for e in sess.events.recent()]
    assert types == ["plan_created", "approve", "skip"]


def test_llm_failure_falls_back_to_rules(sess, monkeypatch):
    from app.agent import llm

    def boom(*a, **k):
        raise llm.LLMError("offline")
    monkeypatch.setattr(llm, "chat", boom)
    plan = sess.new_plan("Sort my files by type", provider="groq")
    assert plan.planner == "rules" and plan.steps
    assert "offline rules" in plan.warnings[0]


def test_llm_plan_is_validated_and_risk_recomputed(sess, monkeypatch):
    from app.agent import llm
    reply = ('```json\n{"steps": ['
             '{"action": "delete", "source": "temp1.tmp", "risk": "low", "explanation": "Remove temp"},'
             '{"action": "format_disk", "source": "x"},'
             '{"action": "move", "source": "../../etc/passwd", "target": "x"}'
             '], "unsure": null}\n```')
    monkeypatch.setattr(llm, "chat", lambda *a, **k: reply)
    plan = sess.new_plan("clean up temp", provider="groq")
    assert plan.planner == "llm:groq"
    assert len(plan.steps) == 1 and plan.steps[0].risk == Risk.HIGH and plan.steps[0].needs_approval
    assert len(plan.warnings) == 2
