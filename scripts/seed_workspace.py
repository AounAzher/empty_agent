"""
Fills the workspace with a realistic messy folder for demos and the user study.

    python -m scripts.seed_workspace          (refuses if the workspace has files)
    python -m scripts.seed_workspace --force  (wipes the workspace first)
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402

LOOSE = [
    "OS Lab 3 report.pdf", "ML assignment 2.docx", "HCI_lab5_final.pdf", "lecture notes week4.txt",
    "IMG_2041.jpg", "IMG_2042.jpg", "Screenshot 2026-11-03.png", "hostel menu.png",
    "budget.xlsx", "marks.csv", "CA slides ch2.pptx", "project demo.mp4", "voice note.m4a",
    "old_backup.zip", "main.py", "temp1.tmp", "temp2.tmp", "Resume DRAFT.docx",
]

FORMS = {
    "student_01.txt": "Name: Ali Raza\nCMS: 500101\nSection: BSCS 14 B\nEmail: ali.raza@example.com\nCity: Lahore",
    "student_02.txt": "Name: Sana Malik\nCMS: 500102\nSection: BSCS 14 A\nEmail: sana.malik@example.com\nCity: Islamabad",
    "student_03.txt": "Name: Hamza Iqbal\nCMS: 500103\nSection: BSCS 14 B\nEmail: hamza.iqbal@example.com\nCity: Karachi",
    "student_04.txt": "Name: Ayesha Khan\nCMS: 500104\nSection: BSCS 14 C\nEmail: ayesha.khan@example.com\nCity: Peshawar",
}

LABS = ["lab1.pdf", "lab2.pdf", "Lab 3 Final.pdf", "lab4 submission.docx"]


def seed(root: Path | None = None, force: bool = False) -> Path:
    root = Path(root or config.WORKSPACE)
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        if not force:
            raise SystemExit(f"{root} is not empty. Use --force to wipe it and reseed.")
        for p in root.iterdir():
            shutil.rmtree(p) if p.is_dir() else p.unlink()

    for name in LOOSE:
        (root / name).write_text(f"demo file: {name}\n", encoding="utf-8")
    (root / "Forms").mkdir()
    for name, text in FORMS.items():
        (root / "Forms" / name).write_text(text + "\n", encoding="utf-8")
    (root / "Labs").mkdir()
    for name in LABS:
        (root / "Labs" / name).write_text(f"demo file: {name}\n", encoding="utf-8")
    return root


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    path = seed(force=ap.parse_args().force)
    print(f"Seeded demo workspace at {path}")
