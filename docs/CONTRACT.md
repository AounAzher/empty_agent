# Shared contract

Defined in `app/contract.py`. Everything (engine, agent, UI) uses these shapes.

## Step

```json
{
  "id": 3,
  "action": "move",
  "source": "OS Lab 3 report.pdf",
  "target": "Reports/OS Lab 3 report.pdf",
  "explanation": "Move OS Lab 3 report.pdf into Reports.",
  "risk": "low",
  "risk_reason": "Moves one file. Easy to undo.",
  "needs_approval": true,
  "status": "pending",
  "error": null
}
```

| Field | Who sets it | Values |
|---|---|---|
| `action` | AI / rules | `create_folder`, `move`, `rename`, `copy_to_sheet`, `delete` |
| `source`, `target` | AI / rules, then made into full paths by the dry run | relative to the safe folder, `/` separators |
| `risk`, `risk_reason` | **`engine/risk.py` only** | `low`, `medium`, `high` |
| `needs_approval` | `agent/policy.py` (HIGH is always `true`) | bool |
| `status` | session | `pending`, `done`, `skipped`, `failed`, `undone`, `stopped` |

## Plan

`{ id, task, steps: [Step], planner: "rules" | "llm:groq" | "llm:ollama", unsure: str | null, warnings: [str] }`

## API (all JSON, at http://127.0.0.1:8000)

| Method | Path | Does |
|---|---|---|
| GET | `/api/state` | current plan, current step, undo info, mood, suggestions |
| POST | `/api/plan` `{"task": "..."}` | make a new plan |
| POST | `/api/steps/{id}/approve` | run the current step |
| POST | `/api/steps/{id}/skip` | skip a pending step |
| PUT | `/api/steps/{id}` `{"source"?, "target"?, "explanation"?}` | edit a pending step (checked again) |
| POST | `/api/undo` | undo the last action |
| POST | `/api/stop` | stop the plan; nothing else runs |
| GET | `/api/workspace` | files in the safe folder |
| GET | `/api/log` | recent actions |
| GET | `/api/events` | recent user decisions (for Part 2 and the study) |
| POST | `/api/demo/reset` | refill the safe folder with demo files |

Every state-changing route returns the same shape as `/api/state`, so the UI just re-renders.
