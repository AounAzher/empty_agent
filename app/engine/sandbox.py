"""
The safe folder. Every path from the AI or the user goes through `resolve()`.
If a path tries to leave the workspace (../, absolute paths, symlinks out),
it is refused here, in plain code, no matter what the AI said.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath

from app import config


class SandboxError(Exception):
    """Raised when a path is not allowed."""


class Workspace:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root or config.WORKSPACE).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.trash = self.root / config.TRASH_NAME

    # ---------- paths ----------
    def resolve(self, rel: str | None, *, allow_trash: bool = False) -> Path:
        if rel is None or not str(rel).strip():
            raise SandboxError("A path is missing.")
        text = str(rel).strip().replace("\\", "/")
        pure = PurePosixPath(text)
        if pure.is_absolute() or (len(text) > 1 and text[1] == ":"):
            raise SandboxError(f"'{rel}' is an absolute path. Only paths inside the workspace are allowed.")
        if ".." in pure.parts:
            raise SandboxError(f"'{rel}' tries to leave the workspace.")
        full = (self.root / Path(*pure.parts)).resolve()
        if full != self.root and self.root not in full.parents:
            raise SandboxError(f"'{rel}' points outside the workspace.")
        if not allow_trash and (full == self.trash or self.trash in full.parents):
            raise SandboxError("The agent trash folder can't be used directly.")
        return full

    def rel(self, full: Path) -> str:
        return full.resolve().relative_to(self.root).as_posix()

    # ---------- listing ----------
    def listing(self, limit: int | None = None) -> list[dict]:
        """Every file and folder (names only), skipping the trash."""
        out: list[dict] = []
        for p in sorted(self.root.rglob("*")):
            if p == self.trash or self.trash in p.parents:
                continue
            out.append({
                "path": self.rel(p),
                "type": "dir" if p.is_dir() else "file",
                "size": p.stat().st_size if p.is_file() else None,
            })
            if limit and len(out) >= limit:
                break
        return out

    def tree_text(self, limit: int | None = None) -> str:
        """Short text listing for the AI prompt (names only, never file contents)."""
        items = self.listing(limit)
        lines = [f"{'[dir] ' if i['type'] == 'dir' else ''}{i['path']}" for i in items]
        return "\n".join(lines) if lines else "(workspace is empty)"
