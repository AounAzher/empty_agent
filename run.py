"""Start the app:  python run.py   then open http://127.0.0.1:8000"""
import webbrowser

import uvicorn

from app import config

if __name__ == "__main__":
    config.WORKSPACE.mkdir(parents=True, exist_ok=True)
    if not any(config.WORKSPACE.iterdir()):
        from scripts.seed_workspace import seed
        seed()
        print(f"Created a demo workspace at {config.WORKSPACE}")
    print(f"Planner: {config.PLANNER}   Workspace: {config.WORKSPACE}")
    webbrowser.open("http://127.0.0.1:8000")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
