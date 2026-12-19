# How it works (viva notes)

## The life of one request

```
"Move all pdf files into Reports"
        │
        ▼
 1. PLAN      planner.py asks the AI (or the offline rules) for steps.
              Only file NAMES are sent, never file contents (privacy).
        │
        ▼
 2. DRY RUN   simulate.py plays the steps on a fake copy of the folder.
              Missing file? Overwrite? Path outside the folder? → step dropped, user told why.
        │
        ▼
 3. RISK      risk.py labels each step by fixed rules. Whatever the AI said about risk is ignored.
        │
        ▼
 4. POLICY    policy.py decides which steps need a click (all of them for now; HIGH always does).
        │
        ▼
 5. USER      Approve / Edit / Skip each step in order. Stop any time.
        │
        ▼
 6. RUN       actions.py does the step and records how to reverse it → Undo works.
              "Delete" only moves to a hidden trash. Nothing is ever overwritten.
        │
        ▼
 7. LOG       actions.jsonl (what happened) + events.jsonl (what the user chose).
```

## Why safety doesn't depend on the AI

The AI only *suggests*. Three layers of plain code stand between it and your files:
the **sandbox** (can't leave the folder), the **dry run** (can't run broken steps), and
**risk rules + approval** (can't skip the user on risky steps). Even a completely wrong or
malicious AI reply can't delete a file without the user ticking "I understand" and approving,
and even then it's only moved to the trash.

## Nielsen's heuristics in the build

| Heuristic | Where |
|---|---|
| Visibility of system status | current step highlighted, status bar (also read by screen readers), action log |
| User control and freedom | Approve / Edit / Skip, always-visible Stop, Undo (Ctrl+Z) |
| Error prevention | safe folder, dry run, no overwrites, risk labels, tick-to-confirm on risky steps |
| Recognition rather than recall | the whole plan is on screen; example tasks as buttons |
| Help users recover from errors | every action undoable; failed steps explain why in plain words |
| Match with the real world | plain-sentence explanations, no jargon |

## Likely questions

- **What if the AI makes up a file?** The dry run sees it doesn't exist and drops the step.
- **What if the internet is down?** The planner falls back to offline rules and says so.
- **Why one step at a time?** So the user always knows exactly what happens next (visibility + control).
- **Why does undo still work after a restart?** The undo stack is saved to `data/undo_stack.json`.
