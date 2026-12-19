# Roadmap: three parts

The project is built in three parts, in order. Each part builds on the last.
Part 1 is done and on GitHub. Husnain and Faran: pick Part 2 or Part 3 between you.

Rule for everyone: **don't change `app/contract.py` without telling the group.**
Work on your own branch (`git checkout -b part2-intelligence`) and open a pull request.

---

## Part 1: Start (foundation). Aoun ✅

Everything needed for a safe, working agent, end to end.

- [x] Repo structure, shared contract (`Step`, `Plan`), settings, `.env`
- [x] Safe folder: any path outside it is refused (`engine/sandbox.py`)
- [x] Actions: create folder, move, rename, copy text into a sheet, delete (soft, to trash)
- [x] Dry run: every plan is checked on a virtual copy first; bad AI steps are dropped and explained
- [x] Risk labels (low/medium/high) decided by code, not the AI
- [x] Undo for every action, even after a restart; nothing is ever overwritten
- [x] Action log + user-event log (`data/events.jsonl`)
- [x] Planner: Groq (free API), Ollama (local), offline rules; auto fallback if the AI fails
- [x] Agent says when it's unsure; vague deletes are refused
- [x] Basic UI: task box, step cards, Approve/Edit/Skip, always-visible Stop, Undo, log, folder view
- [x] Risky steps need a separate "I understand" tick (over-trust protection)
- [x] Keyboard basics: Enter = plan, Esc = Stop, Ctrl+Z = Undo, focus follows the current step
- [x] Demo workspace + 20 automated tests

---

## Part 2: Mid (intelligence: predictive, adaptive, emotional, learning)

All the hooks already exist and the UI already shows their output. You only write logic.
Data source: `session.events.recent()` → list of `{"type": "approve"|"skip"|"edit"|"undo"|"stop"|..., "action", "risk", "plan_id", "ts"}`.

| Feature (from proposal) | Where | What to build |
|---|---|---|
| Adaptive approvals | `agent/policy.py → needs_approval()` | e.g. ≥5 approvals and 0 undos of a LOW-risk action type → `False` (runs on its own). Any recent skip/undo of that type → back to `True`. HIGH is already forced to `True`, so don't touch `apply_policy`. |
| Emotional | `agent/hooks.py → assess_mood()` | e.g. 3+ skips/undos in 2 minutes → `{"state": "frustrated", "message": "..."}`. Also make the planner explain more simply when frustrated (pass a flag into `prompts.py`). |
| Predictive | `hooks.suggest_next()` | After a plan finishes, return 1–3 follow-up tasks (sorted → suggest renaming; sheet made → suggest moving the text files to an archive). |
| Learns about the user | `hooks.load_profile()` + new `data/profile.json` | Favourite folders, naming style, repeated tasks → one-click shortcuts. Add API routes to **view / edit / delete** the profile and a small UI panel for it. |
| Planner uses the profile | `agent/prompts.py` | Add profile hints to the prompt (e.g. "user prefers folders named by course"). |
| Privacy notice | UI + `config.py` | Show what is sent to the AI (file names only, never contents) and a one-click switch to local mode. |
| Tests | `tests/` | Add tests for each rule above. |

Done = a test user who keeps approving safe moves gets asked less, and one who keeps undoing gets a calm "should I slow down?" message.

---

## Part 3: End (accessibility, voice, polish, evaluation)

| Feature (from proposal) | What to build |
|---|---|
| Voice input | Mic button in the task box (`index.html` has a `PHASE 3` comment). The browser Web Speech API needs no server code; show a clear "listening…" state. |
| Font size & contrast | Settings panel changing the CSS variables in `style.css` (`--size`, colours); remember them in `localStorage`. |
| Screen reader pass | Test the full flow with NVDA (free, Windows). Fix labels and announcements; `#status` is already a live region. |
| Keyboard-only pass | Do every task without a mouse; fix any trap. Add a "Keyboard shortcuts" help dialog. |
| Simple language | Review every message and explanation for short, plain sentences. |
| User study | ~10 classmates, the same 3–4 tasks done by hand vs. with the agent. Measure time, mistakes and SUS. Use **Reset demo files** between participants. `data/events.jsonl` + `data/actions.jsonl` give approvals, skips, edits and undos for "how often users corrected the agent". |
| Analysis | Small script/notebook: mean time with vs. without, mistakes, SUS score (0–100), correction rate. |
| Report & slides | Nielsen heuristics mapping with screenshots, ethics/privacy section, results, limitations. |
| Demo | Screen recording of the full flow as a backup for demo day. |

Done = the full flow works with keyboard only and with NVDA, voice input works, and the study results are written up.
