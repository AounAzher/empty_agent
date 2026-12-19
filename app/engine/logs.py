"""
Two append-only logs (JSON Lines, one event per line) in the data folder:

  actions.jsonl  what the agent did to files      -> shown in the UI action log
  events.jsonl   what the USER did (approve, skip, edit, undo, stop, ...)
                 -> Phase 2 reads this to adapt (trust, frustration, profile)
                 -> Phase 3 reads it for the user study numbers
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app import config


class JsonlLog:
    def __init__(self, name: str, data_dir: Path | None = None):
        self.path = Path(data_dir or config.DATA_DIR) / name
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def add(self, **fields) -> dict:
        entry = {"ts": datetime.now().isoformat(timespec="seconds"), **fields}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def recent(self, n: int = 50) -> list[dict]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()[-n:]
        out = []
        for ln in lines:
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
        return out
