"""Find and download the official current text for every amendment on disk."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import amendment, current
from .gazette import decode


def one(path: Path, root: Path, seen: dict, official: bool = True) -> dict:
    a = amendment.parse(decode(path.read_bytes()))
    row = {"file": path.name, "day": path.parent.name, "issue": a.issue_number, "title": a.title, "target_name": a.target_name,
           "target_date": a.target_date, "target_number": a.target_number, "articles": len(a.articles), "ref": None, "error": None}
    if a.target_number and official:
        try:
            key = (a.target_date, a.target_number, a.target_name)
            if key not in seen:
                seen[key] = current.find(a.target_name, a.target_date, a.target_number)
            row["ref"] = seen[key]
            if row["ref"]:
                current.download(row["ref"], root / "current")
        except Exception as e:  # one unreachable page must not stop the batch; it is retried on the next run
            row["error"] = repr(e)[:200]
    return row


def main(root: Path) -> None:
    out = root / "targets.json"
    known = {r["file"]: r for r in json.loads(out.read_text())} if out.exists() else {}
    todo = [p for p in sorted((root / "gazette").glob("*/*.htm")) if p.name not in known or known[p.name]["error"]]
    seen = {(r["target_date"], r["target_number"], r["target_name"]): r["ref"] for r in known.values() if r["ref"]}
    for n, path in enumerate(todo, 1):
        row = one(path, root, seen)
        known[row["file"]] = row
        if n % 5 == 0 or n == len(todo):
            out.write_text(json.dumps(sorted(known.values(), key=lambda r: (r["day"], r["file"])), ensure_ascii=False, indent=1))
            print(n, "/", len(todo), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
