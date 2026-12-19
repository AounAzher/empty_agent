"""
Dry run. Before the user sees a plan, every step is played out on a *virtual*
copy of the workspace (just sets of path names, nothing touched on disk).
This catches bad AI output early: missing files, overwrites, paths outside
the workspace, a folder moved into itself, wrong file types.

It also fills in full target paths, e.g. "move a.pdf -> Docs" becomes
"move a.pdf -> Docs/a.pdf", so the user sees exactly what will happen.
"""
from __future__ import annotations

from pathlib import PurePosixPath

from app.contract import Action, Step
from app.engine.risk import classify
from app.engine.sandbox import SandboxError, Workspace

SHEET_SOURCES = {".txt", ".csv", ".md"}


class StepInvalid(Exception):
    pass


def _parent(p: str) -> str:
    parent = PurePosixPath(p).parent.as_posix()
    return "" if parent == "." else parent


def _name(p: str) -> str:
    return PurePosixPath(p).name


def _join(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name


class VirtualFS:
    def __init__(self, ws: Workspace):
        self.ws = ws
        self.files: set[str] = set()
        self.dirs: set[str] = set()
        for item in ws.listing():
            (self.dirs if item["type"] == "dir" else self.files).add(item["path"])
        self.original_files = set(self.files)   # what existed before this plan

    # ---------- queries ----------
    def exists(self, p: str) -> bool:
        return p == "" or p in self.files or p in self.dirs

    def is_dir(self, p: str) -> bool:
        return p == "" or p in self.dirs

    def children(self, folder: str) -> list[str]:
        pre = folder + "/"
        return [p for p in self.files | self.dirs if p.startswith(pre)]

    # ---------- helpers ----------
    def _clean(self, p: str | None) -> str:
        full = self.ws.resolve(p)                # raises SandboxError if unsafe
        return self.ws.rel(full) if full != self.ws.root else ""

    def _ensure_parents(self, p: str) -> None:
        parent = _parent(p)
        while parent:
            if parent in self.files:
                raise StepInvalid(f"'{parent}' is a file, so it can't contain other files.")
            self.dirs.add(parent)
            parent = _parent(parent)

    def _move(self, src: str, dst: str) -> None:
        if src in self.dirs:
            for child in self.children(src):
                new = dst + child[len(src):]
                if child in self.files:
                    self.files.discard(child)
                    self.files.add(new)
                else:
                    self.dirs.discard(child)
                    self.dirs.add(new)
            self.dirs.discard(src)
            self.dirs.add(dst)
        else:
            self.files.discard(src)
            self.files.add(dst)

    # ---------- the main check ----------
    def check_and_apply(self, step: Step) -> Step:
        """Validate one step, fill in full paths and risk, then apply it virtually."""
        try:
            s = step.model_copy()
            a = s.action

            if a == Action.CREATE_FOLDER:
                tgt = self._clean(s.target or s.source)
                if tgt in self.files:
                    raise StepInvalid(f"A file named '{tgt}' already exists.")
                if tgt in self.dirs:
                    raise StepInvalid(f"Folder '{tgt}' already exists.")
                s.source, s.target = None, tgt
                s = classify(s, self)
                self._ensure_parents(tgt)
                self.dirs.add(tgt)
                return s

            src = self._clean(s.source)
            if src == "":
                raise StepInvalid("The whole workspace can't be used as a source.")
            if not self.exists(src):
                raise StepInvalid(f"'{src}' does not exist.")
            s.source = src

            if a == Action.DELETE:
                s.target = None
                s = classify(s, self)
                if src in self.dirs:
                    for child in self.children(src):
                        self.files.discard(child)
                        self.dirs.discard(child)
                    self.dirs.discard(src)
                else:
                    self.files.discard(src)
                return s

            if a in (Action.MOVE, Action.RENAME):
                if not s.target:
                    raise StepInvalid("The step has no target.")
                raw = s.target.strip().replace("\\", "/")
                if a == Action.RENAME and "/" not in raw:
                    tgt = self._clean(_join(_parent(src), raw))
                else:
                    tgt = self._clean(raw)
                    if a == Action.MOVE and self.is_dir(tgt):
                        tgt = _join(tgt, _name(src))
                if tgt == src:
                    raise StepInvalid("Source and target are the same.")
                if self.exists(tgt):
                    raise StepInvalid(f"'{tgt}' already exists. The agent never overwrites files.")
                if src in self.dirs and tgt.startswith(src + "/"):
                    raise StepInvalid("A folder can't be moved inside itself.")
                s.target = tgt
                s = classify(s, self)
                self._ensure_parents(tgt)
                self._move(src, tgt)
                return s

            if a == Action.COPY_TO_SHEET:
                if src in self.dirs:
                    raise StepInvalid("Copy to sheet needs a file, not a folder.")
                if PurePosixPath(src).suffix.lower() not in SHEET_SOURCES:
                    raise StepInvalid("Only .txt, .csv or .md files can be copied into a sheet.")
                tgt = self._clean(s.target or "data.xlsx")
                if PurePosixPath(tgt).suffix.lower() != ".xlsx":
                    tgt += ".xlsx"
                if tgt in self.dirs:
                    raise StepInvalid(f"'{tgt}' is a folder.")
                s.target = tgt
                s = classify(s, self)
                self._ensure_parents(tgt)
                self.files.add(tgt)
                return s

            raise StepInvalid(f"Unknown action '{a}'.")
        except SandboxError as e:
            raise StepInvalid(str(e)) from e


def validate_steps(steps: list[Step], ws: Workspace) -> tuple[list[Step], list[str]]:
    """Keep the steps that pass the dry run (renumbered), and explain the ones dropped."""
    vfs = VirtualFS(ws)
    ok: list[Step] = []
    warnings: list[str] = []
    for step in steps:
        try:
            ok.append(vfs.check_and_apply(step))
        except StepInvalid as e:
            label = step.explanation or f"{step.action.value} {step.source or step.target}"
            warnings.append(f"Dropped a step ({label}): {e}")
    for i, s in enumerate(ok, start=1):
        s.id = i
    return ok, warnings
