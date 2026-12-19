"""
Risk labels, decided by plain rules (not by the AI). The AI can't make a step
look safer than it is, because whatever it says about risk is thrown away.

low    = easy to undo, touches one thing
medium = touches many files, changes a file type, or edits an existing file
high   = deletes something. Always needs approval, whatever Phase 2 learns.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from app.contract import Action, Risk, Step

if TYPE_CHECKING:
    from app.engine.simulate import VirtualFS

MANY_FILES = 10


def classify(step: Step, vfs: "VirtualFS") -> Step:
    s = step
    a = s.action

    if a == Action.DELETE:
        n = len(vfs.children(s.source)) if vfs.is_dir(s.source) else 0
        s.risk = Risk.HIGH
        s.risk_reason = (
            f"Deletes a folder with {n} item(s) inside." if vfs.is_dir(s.source)
            else "Deletes a file."
        ) + " It goes to the agent trash, so you can undo it."
        return s

    if a in (Action.MOVE, Action.RENAME) and vfs.is_dir(s.source):
        n = len(vfs.children(s.source))
        s.risk = Risk.MEDIUM if n < MANY_FILES * 5 else Risk.HIGH
        s.risk_reason = f"Moves a whole folder with {n} item(s) inside."
        return s

    if a == Action.RENAME:
        old_ext = PurePosixPath(s.source).suffix.lower()
        new_ext = PurePosixPath(s.target or "").suffix.lower()
        if old_ext != new_ext:
            s.risk = Risk.MEDIUM
            s.risk_reason = (f"Changes the file type from '{old_ext or 'none'}' to "
                             f"'{new_ext or 'none'}'. The file may stop opening correctly.")
            return s

    if a == Action.COPY_TO_SHEET and s.target in vfs.original_files:
        s.risk = Risk.MEDIUM
        s.risk_reason = "Adds rows to a sheet that already exists (a backup is kept for undo)."
        return s

    s.risk = Risk.LOW
    s.risk_reason = {
        Action.CREATE_FOLDER: "Only creates an empty folder.",
        Action.MOVE: "Moves one file. Easy to undo.",
        Action.RENAME: "Renames one file. Easy to undo.",
        Action.COPY_TO_SHEET: "Writes to a new sheet made by this plan. Your text file is not changed.",
    }.get(a, "")
    return s
