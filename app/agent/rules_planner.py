"""
Offline planner: no AI, just patterns. It means the app always works
(no internet, no API key, demo day Wi-Fi dies), and it's a baseline to
compare the AI planner against in the report.

Understands requests like:
  "sort my files by type"            "organize the Downloads folder"
  "move all pdf files into Reports"  "move images from Downloads to Photos"
  "add prefix lab_ to files in Labs" "make file names lowercase" / "replace spaces with underscores"
  "copy the text files in Forms into a sheet called students"
  "delete all .tmp files"
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from app.contract import Action, Step
from app.engine.sandbox import Workspace

CATEGORIES: dict[str, set[str]] = {
    "Documents": {".pdf", ".doc", ".docx", ".odt", ".rtf"},
    "Text": {".txt", ".md"},
    "Spreadsheets": {".xls", ".xlsx", ".csv", ".ods"},
    "Presentations": {".ppt", ".pptx", ".odp", ".key"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".heic"},
    "Audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"},
    "Video": {".mp4", ".mov", ".avi", ".mkv", ".webm"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Code": {".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".html", ".css", ".ipynb", ".json"},
}

WORD_TO_EXTS: dict[str, set[str]] = {
    "image": CATEGORIES["Images"], "photo": CATEGORIES["Images"], "picture": CATEGORIES["Images"],
    "document": CATEGORIES["Documents"], "doc": CATEGORIES["Documents"],
    "text": CATEGORIES["Text"], "note": CATEGORIES["Text"],
    "spreadsheet": CATEGORIES["Spreadsheets"], "excel": CATEGORIES["Spreadsheets"],
    "slide": CATEGORIES["Presentations"], "presentation": CATEGORIES["Presentations"],
    "audio": CATEGORIES["Audio"], "music": CATEGORIES["Audio"], "song": CATEGORIES["Audio"],
    "video": CATEGORIES["Video"], "movie": CATEGORIES["Video"],
    "archive": CATEGORIES["Archives"], "zip": CATEGORIES["Archives"],
    "code": CATEGORIES["Code"],
}

EXAMPLES = [
    "Sort my files by type",
    "Move all pdf files into Reports",
    "Add prefix lab_ to files in Labs",
    "Copy the text files in Forms into a sheet called students",
]


def category_of(name: str) -> str:
    ext = PurePosixPath(name).suffix.lower()
    for cat, exts in CATEGORIES.items():
        if ext in exts:
            return cat
    return "Other"


class _Ctx:
    def __init__(self, ws: Workspace):
        items = ws.listing()
        self.files = [i["path"] for i in items if i["type"] == "file"]
        self.dirs = [i["path"] for i in items if i["type"] == "dir"]

    def find_dir(self, name: str) -> str | None:
        name = name.strip().strip("'\"").strip("/").lower()
        for d in self.dirs:
            if d.lower() == name:
                return d
        for d in self.dirs:
            if PurePosixPath(d).name.lower() == name:
                return d
        return None

    def files_in(self, folder: str) -> list[str]:
        return [f for f in self.files if (PurePosixPath(f).parent.as_posix() if "/" in f else "") == folder]


def _scope(task: str, ctx: _Ctx, words=("in", "from", "inside", "of")) -> str:
    """Which folder the request is about ('' = top of the workspace)."""
    for w in words:
        for m in re.finditer(rf"\b{w}\s+(?:the\s+|my\s+)?['\"]?([\w\-./ ]+?)['\"]?(?:\s+folder)?(?=\s+(?:to|into|in|as|with|and|by)\b|[.,!?]|$)", task, re.I):
            found = ctx.find_dir(m.group(1))
            if found:
                return found
    return ""


def _ext_filter(task: str) -> set[str] | None:
    t = task.lower()
    exts = {"." + e for e in re.findall(r"\.([a-z0-9]{1,5})\b", t)}
    for m in re.finditer(r"\b([a-z0-9]{2,5})\s+files?\b", t):
        word = m.group(1)
        if word in {"the", "all", "my", "any", "these", "those", "some", "text", "code", "zip"}:
            continue
        if word in {e.strip(".") for v in CATEGORIES.values() for e in v}:
            exts.add("." + word)
    for word, group in WORD_TO_EXTS.items():
        if re.search(rf"\b{word}s?\b", t):
            exts |= group
    return exts or None


def _named_files(task: str, ctx: _Ctx) -> list[str]:
    t = task.lower()
    return [f for f in ctx.files if PurePosixPath(f).name.lower() in t]


def _pick(task: str, ctx: _Ctx, folder: str) -> list[str]:
    named = _named_files(task, ctx)
    if named:
        return named
    exts = _ext_filter(task)
    files = ctx.files_in(folder)
    if exts:
        files = [f for f in files if PurePosixPath(f).suffix.lower() in exts]
    return files


def _join(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name


def plan_with_rules(task: str, ws: Workspace) -> tuple[list[Step], str | None]:
    ctx = _Ctx(ws)
    t = task.strip()
    low = t.lower()
    steps: list[Step] = []

    def add(action, source=None, target=None, explanation=""):
        steps.append(Step(id=len(steps) + 1, action=action, source=source, target=target, explanation=explanation))

    # 1. copy text into a sheet
    if re.search(r"\b(copy|put|collect|extract|gather|add)\b", low) and re.search(r"\b(sheet|spreadsheet|excel|xlsx)\b", low):
        folder = _scope(t, ctx)
        named = [f for f in _named_files(t, ctx) if PurePosixPath(f).suffix.lower() in {".txt", ".csv", ".md"}]
        sources = named or [f for f in ctx.files_in(folder) if PurePosixPath(f).suffix.lower() in {".txt", ".csv", ".md"}]
        m = re.search(r"\b(?:called|named)\s+['\"]?([\w\- ]+?)(?:\.xlsx)?['\"]?\s*$", t, re.I)
        sheet = (m.group(1).strip().replace(" ", "_") if m else "data") + ".xlsx"
        if not sources:
            return [], "I couldn't find any .txt, .csv or .md files to copy. Which files do you mean?"
        for f in sources:
            add(Action.COPY_TO_SHEET, f, sheet, f"Copy the data from {PurePosixPath(f).name} into {sheet}.")
        return steps, None

    # 2. delete (never a vague "delete everything")
    if re.search(r"\b(delete|remove|trash|get rid of)\b", low):
        folder = _scope(t, ctx)
        named = _named_files(t, ctx)
        exts = _ext_filter(t)
        if not named and not exts:
            return [], "Deleting is risky, so I need to know exactly which files. For example: 'delete all .tmp files'."
        for f in _pick(t, ctx, folder):
            add(Action.DELETE, f, None, f"Delete {PurePosixPath(f).name} (it goes to the trash).")
        return steps, None if steps else "I didn't find any files matching that."

    # 3. rename
    if re.search(r"\b(rename|prefix|suffix|lowercase|lower case|underscores?)\b", low):
        folder = _scope(t, ctx)
        files = _pick(t, ctx, folder)
        prefix = re.search(r"prefix\s+['\"]?([^\s'\"]+)['\"]?", t, re.I)
        suffix = re.search(r"suffix\s+['\"]?([^\s'\"]+)['\"]?", t, re.I)
        lower = re.search(r"lower\s*case", low)
        underscores = re.search(r"underscore", low)
        if not (prefix or suffix or lower or underscores):
            return [], ("How should I rename them? I can add a prefix or suffix, make names lowercase, "
                        "or replace spaces with underscores. (The AI planner can do more.)")
        for f in files:
            p = PurePosixPath(f)
            stem, ext = p.stem, p.suffix
            if underscores:
                stem = re.sub(r"\s+", "_", stem)
            if lower:
                stem, ext = stem.lower(), ext.lower()
            if prefix and not stem.startswith(prefix.group(1)):
                stem = prefix.group(1) + stem
            if suffix and not stem.endswith(suffix.group(1)):
                stem = stem + suffix.group(1)
            new = stem + ext
            if new != p.name:
                add(Action.RENAME, f, new, f"Rename {p.name} to {new}.")
        return steps, None if steps else "Those files already have the names you asked for."

    # 4. move X to Y
    m = re.search(r"\bmove\b.*?\b(?:to|into)\s+(?:the\s+|a\s+)?(?:folder\s+)?['\"]?([\w\-./ ]+?)['\"]?(?:\s+folder)?\s*$", t, re.I)
    if m:
        dest_name = m.group(1).strip()
        dest = ctx.find_dir(dest_name) or dest_name.replace(" ", "_")
        folder = _scope(t, ctx, words=("from", "in", "inside"))
        if folder == dest:
            folder = ""
        files = [f for f in _pick(t, ctx, folder) if not f.startswith(dest + "/")]
        if not _named_files(t, ctx) and not _ext_filter(t):
            return [], f"Which files should I move into {dest}? For example: 'move all pdf files into {dest}'."
        if not files:
            return [], "I didn't find any files matching that."
        if dest not in ctx.dirs:
            add(Action.CREATE_FOLDER, None, dest, f"Create a folder called {dest}.")
        for f in files:
            add(Action.MOVE, f, dest, f"Move {PurePosixPath(f).name} into {dest}.")
        return steps, None

    # 5. organize by type
    if re.search(r"\b(sort|organi[sz]e|tidy|clean|arrange|group|declutter)\b", low):
        folder = _scope(t, ctx)
        files = ctx.files_in(folder)
        if not files:
            return [], "That folder has no loose files to organize."
        groups: dict[str, list[str]] = {}
        for f in files:
            groups.setdefault(category_of(f), []).append(f)
        for cat, members in sorted(groups.items()):
            dest = _join(folder, cat)
            if dest not in ctx.dirs:
                add(Action.CREATE_FOLDER, None, dest, f"Create a folder called {cat}.")
            for f in members:
                add(Action.MOVE, f, dest, f"Move {PurePosixPath(f).name} into {cat}.")
        return steps, None

    return [], ("I'm not sure what to do. In offline mode I understand requests like: "
                + "; ".join(f"'{e}'" for e in EXAMPLES) + ".")
