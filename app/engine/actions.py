"""
Runs ONE approved step on the real disk and returns how to reverse it.

Safety rules enforced here (in code, not by the AI):
  * every path goes through the sandbox again (the disk may have changed since planning)
  * nothing is ever overwritten
  * "delete" moves to the agent trash, never a real delete
  * before an existing sheet is edited, a backup copy is saved for undo
"""
from __future__ import annotations

import csv
import io
import shutil
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

from app.contract import Action, Step
from app.engine.sandbox import Workspace


class ActionError(Exception):
    pass


# An undo record is a list of reverse operations, run from last to first:
#   {"op": "move", "from": <rel>, "to": <rel>}           move something back
#   {"op": "rmdir", "path": <rel>}                       remove a folder the agent created
#   {"op": "restore", "backup": <rel>, "to": <rel>}      put a backed-up file back
#   {"op": "trash", "path": <rel>}                       move a file the agent created to trash
UndoRecord = list[dict]


def _trash_path(ws: Workspace, original: Path) -> Path:
    ws.trash.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    flat = ws.rel(original).replace("/", "__")
    return ws.trash / f"{stamp}__{flat}"


def _make_parents(ws: Workspace, path: Path, undo: UndoRecord) -> None:
    missing = []
    parent = path.parent
    while parent != ws.root and not parent.exists():
        missing.append(parent)
        parent = parent.parent
    for folder in reversed(missing):
        folder.mkdir()
        undo.append({"op": "rmdir", "path": ws.rel(folder)})


def _move(ws: Workspace, src_rel: str, dst_rel: str) -> UndoRecord:
    src = ws.resolve(src_rel)
    dst = ws.resolve(dst_rel)
    if not src.exists():
        raise ActionError(f"'{src_rel}' no longer exists.")
    if dst.exists():
        raise ActionError(f"'{dst_rel}' already exists. Nothing was overwritten.")
    undo: UndoRecord = []
    _make_parents(ws, dst, undo)
    shutil.move(str(src), str(dst))
    undo.append({"op": "move", "from": dst_rel, "to": src_rel})
    return undo


# ---------- reading text files into rows ----------
def _parse_text(path: Path) -> tuple[str, object]:
    """Returns ("record", {key: value}) for 'Key: value' files, else ("rows", [[...], ...])."""
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if path.suffix.lower() == ".csv":
        return "rows", [row for row in csv.reader(io.StringIO(text)) if any(c.strip() for c in row)]
    kv = [ln for ln in lines if ":" in ln and not ln.lower().startswith("http")]
    if lines and len(kv) >= max(1, int(len(lines) * 0.6)):
        record: dict[str, str] = {}
        for ln in kv:
            k, v = ln.split(":", 1)
            record[k.strip()] = v.strip()
        return "record", record
    rows = []
    for ln in lines:
        if "\t" in ln:
            rows.append([c.strip() for c in ln.split("\t")])
        elif "," in ln:
            rows.append([c.strip() for c in next(csv.reader([ln]))])
        else:
            rows.append([ln])
    return "rows", rows


def _copy_to_sheet(ws: Workspace, src_rel: str, dst_rel: str) -> UndoRecord:
    src = ws.resolve(src_rel)
    dst = ws.resolve(dst_rel)
    if not src.is_file():
        raise ActionError(f"'{src_rel}' no longer exists.")
    undo: UndoRecord = []
    kind, data = _parse_text(src)

    if dst.exists():
        backup = _trash_path(ws, dst)
        shutil.copy2(dst, backup)
        undo.append({"op": "restore", "backup": ws.rel(backup), "to": dst_rel})
        wb = load_workbook(dst)
        sheet = wb.active
    else:
        _make_parents(ws, dst, undo)
        wb = Workbook()
        sheet = wb.active
        sheet.title = "Data"
        undo.append({"op": "trash", "path": dst_rel})

    if kind == "record":
        header = [c.value for c in sheet[1]] if sheet.max_row >= 1 and sheet["A1"].value else []
        if not header:
            header = ["Source file"]
        for key in data:
            if key not in header:
                header.append(key)
        for col, name in enumerate(header, start=1):
            sheet.cell(row=1, column=col, value=name)
        row = [src.name] + [data.get(h, "") for h in header[1:]]
        sheet.append(row)
    else:
        if sheet.max_row == 1 and sheet["A1"].value is None:
            sheet.delete_rows(1)
        for r in data:
            sheet.append([src.name] + list(r))

    wb.save(dst)
    return undo


# ---------- public API ----------
def execute(step: Step, ws: Workspace) -> UndoRecord:
    a = step.action
    if a == Action.CREATE_FOLDER:
        tgt = ws.resolve(step.target)
        if tgt.exists():
            raise ActionError(f"'{step.target}' already exists.")
        undo: UndoRecord = []
        _make_parents(ws, tgt, undo)
        tgt.mkdir()
        undo.append({"op": "rmdir", "path": step.target})
        return undo
    if a in (Action.MOVE, Action.RENAME):
        return _move(ws, step.source, step.target)
    if a == Action.DELETE:
        src = ws.resolve(step.source)
        if not src.exists():
            raise ActionError(f"'{step.source}' no longer exists.")
        dst = _trash_path(ws, src)
        shutil.move(str(src), str(dst))
        return [{"op": "move", "from": ws.rel(dst), "to": step.source}]
    if a == Action.COPY_TO_SHEET:
        return _copy_to_sheet(ws, step.source, step.target)
    raise ActionError(f"Unknown action '{a}'.")


def reverse(record: UndoRecord, ws: Workspace) -> None:
    """Undo one executed step. Runs the reverse operations from last to first."""
    for op in reversed(record):
        kind = op["op"]
        if kind == "move":
            src = ws.resolve(op["from"], allow_trash=True)
            dst = ws.resolve(op["to"])
            if not src.exists():
                raise ActionError(f"Can't undo: '{op['from']}' is gone.")
            if dst.exists():
                raise ActionError(f"Can't undo: '{op['to']}' exists again. Move it away and retry.")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
        elif kind == "rmdir":
            folder = ws.resolve(op["path"])
            if folder.exists():
                try:
                    folder.rmdir()
                except OSError as e:
                    raise ActionError(f"Can't undo: folder '{op['path']}' is not empty.") from e
        elif kind == "restore":
            backup = ws.resolve(op["backup"], allow_trash=True)
            shutil.copy2(backup, ws.resolve(op["to"]))
        elif kind == "trash":
            path = ws.resolve(op["path"])
            if path.exists():
                shutil.move(str(path), str(_trash_path(ws, path)))
        else:
            raise ActionError(f"Unknown undo operation '{kind}'.")
