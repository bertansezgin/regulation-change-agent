"""The daily run: read the new issues, look again at recent changes the official text did not show yet, rebuild the site.

python -m regagent.daily WORK records site
WORK is a scratch folder. What must survive between runs is in records/: one file per day, and runs.jsonl, the log of every run.
"""
from __future__ import annotations

import datetime as dt
import faulthandler
import json
import sys
import time
from pathlib import Path

from . import current, gazette, prepare, publish

BACK = 3  # days read again on every run, for issues that appear late
PATIENCE = 300  # seconds for the official site; it can be very slow from abroad, and the gazette must be published anyway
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
    official = current.answers()  # does the site with the consolidated texts answer today?
    skip = {n for n, r in known.items() if not official or not unfinished(r)}  # nothing new can be learned about these
    first = min(dt.date.fromisoformat(last), today) - dt.timedelta(days=BACK)
    jobs: dict[str, Path] = {}
    new, confirmed, failed, seen = [], 0, [], {}
    through = last
    for n in range((today - first).days + 1):
        day = first + dt.timedelta(days=n)
        try:
            docs = gazette.download(day, work / "gazette", skip)
        except RuntimeError as e:  # the next run starts again from the last day that was read completely
            failed.append({"day": day.isoformat(), "error": str(e)[:200]})
            continue
        if not any("day" in f for f in failed):
            through = max(through, day.isoformat())
        for d in docs:
            path = work / "gazette" / d["day"] / d["file"]
            if d["amends"] and path.exists() and d["file"] not in skip:
                jobs[d["file"]] = path
        print(day, len(docs), "documents,", len(jobs), "to read", flush=True)
    since = (today - dt.timedelta(days=WAIT)).isoformat()
    for r in known.values():
        if official and time.monotonic() - began < PATIENCE and r["day"] >= since and unfinished(r) and r["file"] not in jobs:
            path = work / "gazette" / r["day"] / r["file"]
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                raw = gazette.fetch(r["gazette"])
            except RuntimeError as e:
                failed.append({"file": r["file"], "error": str(e)[:200]})
                continue
            if raw:
                path.write_bytes(raw)
                jobs[r["file"]] = path
    read = 0
    asked = time.monotonic()
    for name, path in sorted(jobs.items(), key=lambda j: j[0] in known):  # new documents first
        official = official and time.monotonic() - asked < PATIENCE
        if not official and name in known:
            continue  # nothing new can be learned about it today
        try:
            target = prepare.one(path, work, seen, official)
            if target["error"]:
                failed.append({"file": name, "error": target["error"]})
                official = False
                if name in known:
                    continue
                target["ref"] = None  # publish what the gazette says; it is compared on a later day
            row = publish.record(work, target)
        except Exception as e:  # one bad document must not stop the day; it is in the log and is tried again tomorrow
            failed.append({"file": name, "error": repr(e)[:200]})
            continue
        if name not in known:
            new.append(name)
        else:
            confirmed += states(row).count("confirmed") - states(known[name]).count("confirmed")
        known[name] = row
        read += 1
    save(records, known, {known[n]["day"] for n in jobs if n in known})
    line = {"at": dt.datetime.now(TURKIYE).isoformat(timespec="minutes"), "through": through, "new": new, "looked_at_again": read - len(new),
            "newly_confirmed": confirmed, "to_review": sum("review" in states(known[n]) for n in new), "official_site": official, "failed": failed, "seconds": round(time.monotonic() - began)}
    with log.open("a") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


if __name__ == "__main__":
    faulthandler.dump_traceback_later(60, repeat=True)  # a slow run says in its log where it is waiting
    work, records, site = (Path(a) for a in sys.argv[1:4])
    records.mkdir(exist_ok=True)
    line = run(work, records, dt.datetime.now(TURKIYE).date())
    publish.build(records, site)
    print(json.dumps(line, ensure_ascii=False, indent=1))
    if any("day" in f for f in line["failed"]) or len(line["failed"]) > line["looked_at_again"] + len(line["new"]):
        (work / "problem").write_text(json.dumps(line["failed"], ensure_ascii=False))  # the workflow saves what was read, then fails so that GitHub sends a mail
