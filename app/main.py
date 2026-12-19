"""
Web server. Run with:   python run.py     then open http://127.0.0.1:8000
It only listens on this computer (127.0.0.1), never on the network.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.contract import StepEdit, TaskRequest
from app.session import Session, SessionError

app = FastAPI(title="Human-in-the-Loop Desktop Agent")
session = Session()
STATIC = config.ROOT / "app" / "static"


def _ok(fn, *args):
    try:
        fn(*args)
    except SessionError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return session.state()


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/state")
def state():
    return session.state()


@app.get("/api/workspace")
def workspace():
    return {"root": str(session.ws.root), "items": session.ws.listing()}


@app.post("/api/plan")
def plan(req: TaskRequest):
    return _ok(session.new_plan, req.task)


@app.post("/api/steps/{step_id}/approve")
def approve(step_id: int):
    return _ok(session.approve, step_id)


@app.post("/api/steps/{step_id}/skip")
def skip(step_id: int):
    return _ok(session.skip, step_id)


@app.put("/api/steps/{step_id}")
def edit(step_id: int, change: StepEdit):
    return _ok(session.edit, step_id, change)


@app.post("/api/undo")
def undo():
    try:
        result = session.undo_last()
    except SessionError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {**session.state(), **result}


@app.post("/api/stop")
def stop():
    return _ok(session.stop)


@app.get("/api/log")
def log(n: int = 30):
    return {"actions": list(reversed(session.actions.recent(n)))}


@app.get("/api/events")
def events(n: int = 200):
    """Raw user-decision events, for Phase 2 (adaptation) and Phase 3 (study analysis)."""
    return {"events": session.events.recent(n)}


@app.post("/api/demo/reset")
def demo_reset():
    """Refill the workspace with messy demo files (used between user-study participants)."""
    from scripts.seed_workspace import seed
    seed(session.ws.root, force=True)
    session.plan = None
    session.undo_stack = []
    session._save_undo()
    session.events.add(type="demo_reset")
    return session.state()


app.mount("/static", StaticFiles(directory=STATIC), name="static")
