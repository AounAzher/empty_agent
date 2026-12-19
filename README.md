# Desk Agent: a Human-in-the-Loop AI Agent for Desktop Tasks

HCI & Computer Graphics group project, BSCS 14 B. Submitted to Dr. Farzana Jabeen.

| Member | CMS | Part |
|---|---|---|
| Aoun Muhammad Azher | 509885 | Part 1: Start (foundation) ✅ |
| Husnain Shakil | 501737 | Part 2 or 3 (to decide) |
| M. Faran | 506706 | Part 2 or 3 (to decide) |

You type a task in plain words. The agent shows a plan, one step at a time.
Each step has a risk label, and you can **Approve**, **Edit** or **Skip** it.
**Stop** is always on screen, every action is logged, and **every action can be undone**.
The agent only works inside one safe folder.

---

## Run it (Windows)

```bash
git clone <repo-url>
cd hitl-agent
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py                    # opens http://127.0.0.1:8000
```

The first run fills `workspace/` with messy demo files. Use **Reset demo files** in the app
(or `python -m scripts.seed_workspace --force`) to start fresh, e.g. between test participants.

**Use the AI planner:** copy `.env.example` to `.env`, then set `HITL_PLANNER=groq` and paste a free
key from console.groq.com, **or** install Ollama, run `ollama pull llama3.2`, and set
`HITL_PLANNER=ollama` (fully local, nothing leaves the PC). With no `.env` it uses offline rules,
so the app always works, even without internet.

**Run the tests:** `python -m pytest -q` (20 tests: sandbox, dry run, risk, undo, stop, AI fallback).

---

## Try these tasks

- `Sort my files by type`
- `Move all pdf files into Reports`
- `Add prefix lab_ to files in Labs` / `rename files in Labs to lowercase and replace spaces with underscores`
- `Copy the text files in Forms into a sheet called students`
- `Delete all .tmp files` (high risk: needs a tick + approve, and goes to the trash, so it can be undone)
- `make me a coffee` (the agent says it's unsure instead of guessing)

---

## Project layout

```
app/
  contract.py          THE SHARED CONTRACT: Step, Plan, Action, Risk, Status. Change only as a group.
  config.py            settings (.env)
  session.py           running state: plan, approve/skip/edit/undo/stop, logs
  main.py              web API (FastAPI)
  engine/              ── plain code, no AI. This is where safety lives.
    sandbox.py         refuses any path outside the safe folder
    simulate.py        dry-runs a plan on a virtual copy before you see it
    risk.py            low / medium / high labels by rules (the AI can't change them)
    actions.py         does one step on disk + returns how to reverse it
    logs.py            actions.jsonl (what the agent did) + events.jsonl (what YOU did)
  agent/               ── the "intelligent" side
    planner.py         request -> AI or rules -> dry run -> risk -> policy -> Plan
    llm.py, prompts.py Groq / Ollama clients and prompt
    rules_planner.py   offline planner (no AI)
    policy.py          which steps need a click  ← PART 2 makes this adaptive
    hooks.py           mood, suggestions, profile ← PART 2 fills these in
  static/              the UI (plain HTML/CSS/JS, no build step) ← PART 3 polishes this
scripts/seed_workspace.py   demo files
tests/test_core.py
docs/ROADMAP.md      what each part does
docs/CONTRACT.md     the shared contract and API
docs/HOW_IT_WORKS.md short explanation for the viva
```
