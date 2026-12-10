#!/usr/bin/env python3
"""Build what gets shared on OneDrive, into dist/:

  dist/dambro-analyst.skill, dist/dambro-research-import.skill
      each skill folder plus the current tool (scripts/masterdb.py) and its reference (references/master-database.md)
  dist/mailsync.zip
      mailsync/ with masterdb.py beside it, ready to run with `python3 -m mailsync` from the unzipped folder

The repo keeps one copy of the tool and of its reference; the copies inside the skills are generated here and never committed."""
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
TOOL = os.path.join(ROOT, "masterdb", "masterdb.py")
DOC = os.path.join(ROOT, "docs", "master-database.md")
SKIP = ("__pycache__", ".DS_Store", ".pyc")


def zip_dir(src, dest, arc_root):
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for f in sorted(files):
                if f.endswith(SKIP) or f in SKIP:
                    continue
                full = os.path.join(base, f)
                z.write(full, os.path.join(arc_root, os.path.relpath(full, src)))


def build():
    os.makedirs(DIST, exist_ok=True)
    built = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in sorted(os.listdir(os.path.join(ROOT, "skills"))):
            src = os.path.join(ROOT, "skills", name)
            if not os.path.isfile(os.path.join(src, "SKILL.md")):
                continue
            work = os.path.join(tmp, name)
            shutil.copytree(src, work, ignore=shutil.ignore_patterns(*SKIP))
            os.makedirs(os.path.join(work, "scripts"), exist_ok=True)
            os.makedirs(os.path.join(work, "references"), exist_ok=True)
            shutil.copy(TOOL, os.path.join(work, "scripts", "masterdb.py"))
            shutil.copy(DOC, os.path.join(work, "references", "master-database.md"))
            dest = os.path.join(DIST, name + ".skill")
            zip_dir(work, dest, name)
            built.append(dest)
        work = os.path.join(tmp, "mailsync-dist")
        shutil.copytree(os.path.join(ROOT, "mailsync"), os.path.join(work, "mailsync"), ignore=shutil.ignore_patterns(*SKIP))
        shutil.copy(TOOL, os.path.join(work, "masterdb.py"))
        shutil.copy(os.path.join(ROOT, "requirements.txt"), work)
        dest = os.path.join(DIST, "mailsync.zip")
        zip_dir(work, dest, "mailsync-tool")
        built.append(dest)
    return built


if __name__ == "__main__":
    for p in build():
        print(os.path.relpath(p, ROOT))
    sys.exit(0)
