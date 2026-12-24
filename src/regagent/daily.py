"""The daily run: read the new issues, look again at recent changes the official text did not show yet, rebuild the site.

python -m regagent.daily WORK records site
WORK is a scratch folder. What must survive between runs is in records/: one file per day, and runs.jsonl, the log of every run.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

from . import gazette, prepare, publish

BACK = 3  # days read again on every run, for issues that appear late
WAIT = 60  # days during which an unconfirmed document is looked at again
TURKIYE = dt.timezone(dt.timedelta(hours=3))


def load(records: Path) -> dict[str, dict]:
    return {r["file"]: r for f in sorted(records.glob("20*.json")) for r in json.loads(f.read_text())}


def save(records: Path, known: dict[str, dict], days: set[str]) -> None:
    for day in days:
        rows = sorted((r for r in known.values() if r["day"] == day), key=lambda r: [int(x) for x in r["file"][:-4].split("-")])
        if rows:
            (records / f"{day}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))


def unfinished(r: dict) -> bool:
    return not r["official"] or any(c["state"] == "waiting" for it in r["items"] for c in it["changes"])


def states(r: dict) -> list[str]:
    return [c["state"] for it in r["items"] for c in (it["changes"] or [it])]


def run(work: Path, records: Path, today: dt.date) -> dict:
    began = time.monotonic()
    known = load(records)
    log = records / "runs.jsonl"
    last = json.loads(log.read_text().splitlines()[-1])["through"] if log.exists() and log.read_text().strip() else max((r["day"] for r in known.values()), default=today.isoformat())
    first = min(dt.date.fromisoformat(last), today) - dt.timedelta(days=BACK)
    jobs: dict[str, Path] = {}
    for n in range((today - first).days + 1):
        day = first + dt.timedelta(days=n)
        for d in gazette.download(day, work / "gazette"):
            path = work / "gazette" / d["day"] / d["file"]
            if d["amends"] and path.exists() and (d["file"] not in known or unfinished(known[d["file"]])):
                jobs[d["file"]] = path
    since = (today - dt.timedelta(days=WAIT)).isoformat()
    for r in known.values():
        if r["day"] >= since and unfinished(r) and r["file"] not in jobs:
            path = work / "gazette" / r["day"] / r["file"]
            path.parent.mkdir(parents=True, exist_ok=True)
            if raw := gazette.fetch(r["gazette"]):
                path.write_bytes(raw)
                jobs[r["file"]] = path
    new, confirmed, failed, seen = [], 0, [], {}
    for name, path in jobs.items():
        try:
            target = prepare.one(path, work, seen)
            if target["error"]:
                raise RuntimeError(target["error"])
            row = publish.record(work, target)
        except Exception as e:  # one bad document must not stop the day; it is in the log and is tried again tomorrow
            failed.append({"file": name, "error": repr(e)[:200]})
            continue
        if name not in known:
            new.append(name)
        else:
            confirmed += states(row).count("confirmed") - states(known[name]).count("confirmed")
        known[name] = row
    save(records, known, {known[n]["day"] for n in jobs if n in known})
    line = {"at": dt.datetime.now(TURKIYE).isoformat(timespec="minutes"), "through": today.isoformat(), "new": new, "looked_at_again": len(jobs) - len(new) - len(failed),
            "newly_confirmed": confirmed, "to_review": sum("review" in states(known[n]) for n in new), "failed": failed, "seconds": round(time.monotonic() - began)}
    with log.open("a") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


if __name__ == "__main__":
    work, records, site = (Path(a) for a in sys.argv[1:4])
    records.mkdir(exist_ok=True)
    line = run(work, records, dt.datetime.now(TURKIYE).date())
    publish.build(records, site)
    print(json.dumps(line, ensure_ascii=False, indent=1))
    if line["failed"] and len(line["failed"]) > line["looked_at_again"] + len(line["new"]):
        sys.exit("most documents failed; the run is marked red so that GitHub sends a mail")
