"""Deliverable files: what a job hands over that isn't committed to git.

Some tickets need a change the factory can't make itself, such as a schema
change or a data fix in a live database, which no agent may write to. The
builder writes those as files (SQL scripts, CSV data) in the job folder's
`deliverables/`, and the factory hands them to the team on the ticket instead
of, or as well as, a branch. intake.md's `DELIVERABLE:` line says which:
`code` (the default: a branch and a PR), `files` (only files) or `both`.

The folder is flat and its names are plain, because they become attachment
names on the ticket and are run in name order: `01-add-column.sql`,
`02-backfill.sql`, `03-rollback.sql`. config.json `deliverables` sets which
types are allowed and how big a file may be.
"""

import hashlib
import re
import shutil
from pathlib import Path

KINDS = ("code", "files", "both")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
DEFAULTS = {"types": [".sql", ".csv", ".tsv", ".json", ".txt"], "max_bytes": 10_000_000, "inline_max_chars": 60_000}


def settings(config):
    return {**DEFAULTS, **(config.get("deliverables") or {})}


def kind(job):
    """The job's deliverable: code, files or both. Jobs from before deliverables are code."""
    return job.get("deliverable") or "code"


def has_files(job):
    return kind(job) in ("files", "both")


def has_code(job):
    return kind(job) in ("code", "both")


def folder(job_dir):
    return Path(job_dir) / "deliverables"


def files(path):
    """The deliverable files in name order (the order they run in)."""
    path = Path(path)
    return sorted((p for p in path.iterdir() if p.is_file()), key=lambda p: p.name) if path.is_dir() else []


def problems(path, config):
    """Why the folder isn't a deliverable the factory can hand over, or []."""
    path, s = Path(path), settings(config)
    if not path.is_dir():
        return ["no deliverables/ folder in the job folder"]
    out = []
    types = {t.lower() for t in s["types"]}
    for p in sorted(path.iterdir(), key=lambda p: p.name):
        if p.is_dir():
            out.append(f"{p.name}/: deliverables/ can't hold folders")
        elif not NAME.match(p.name):
            out.append(f"{p.name}: use only letters, digits, '.', '_' and '-' in names")
        elif p.suffix.lower() not in types:
            out.append(f"{p.name}: {p.suffix or 'no extension'} isn't an allowed type ({', '.join(sorted(types))})")
        elif p.stat().st_size == 0:
            out.append(f"{p.name}: empty")
        elif p.stat().st_size > s["max_bytes"]:
            out.append(f"{p.name}: {p.stat().st_size} bytes, over the {s['max_bytes']} limit")
    if not out and not files(path):
        out.append("deliverables/ is empty")
    return out


def digest(path):
    """sha256 over every file's name and bytes: what the gate checked and the reviewers read."""
    h = hashlib.sha256()
    for p in files(path):
        data = p.read_bytes()
        h.update(f"{p.name}\0{len(data)}\0".encode())
        h.update(data)
    return h.hexdigest()


def snapshot(path, round_dir):
    """Copy the files into round-N/deliverables/, the record of what that round's reviews saw."""
    dest = Path(round_dir) / "deliverables"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for p in files(path):
        shutil.copy2(p, dest / p.name)
    return dest


def versioned(name, k):
    """The name a file is attached under on its k-th delivery: `01-x.sql`, then `01-x-v2.sql`."""
    if k <= 1:
        return name
    stem, dot, ext = name.rpartition(".")
    return f"{stem}-v{k}.{ext}" if dot else f"{name}-v{k}"
