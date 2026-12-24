"""The daily job without the network."""
import datetime as dt
import json

import pytest

from regagent import daily


@pytest.fixture(autouse=True)
def site_is_up(monkeypatch):
    monkeypatch.setattr(daily.current, "answers", lambda: True)


def rec(file, state):
    return {"day": "2026-12-20", "file": file, "regulation": "X", "gazette": "http://g/" + file, "official": "http://m", "items": [{"state": "read", "order": "", "changes": [{"state": state}]}]}


def test_waiting_documents_are_read_again_and_one_failure_does_not_stop_the_run(tmp_path, monkeypatch):
    records, work = tmp_path / "records", tmp_path / "work"
    records.mkdir()
    daily.save(records, {f: rec(f, s) for f, s in (("20261220-1.htm", "waiting"), ("20261220-2.htm", "confirmed"), ("20261220-10.htm", "waiting"))}, {"2026-12-20"})
    monkeypatch.setattr(daily.gazette, "download", lambda day, root, skip: [])
    monkeypatch.setattr(daily.gazette, "fetch", lambda url: b"x")
    monkeypatch.setattr(daily.prepare, "one", lambda path, root, seen, official: {"file": path.name, "ref": {}, "error": "site down" if "-10" in path.name else None})
    monkeypatch.setattr(daily.publish, "record", lambda root, t: rec(t["file"], "confirmed"))
    line = daily.run(work, records, dt.date(2026, 12, 24))
    assert (line["looked_at_again"], line["newly_confirmed"], [f["file"] for f in line["failed"]]) == (1, 1, ["20261220-10.htm"])
    saved = json.loads((records / "2026-12-20.json").read_text())
    assert [(r["file"], daily.states(r)) for r in saved] == [("20261220-1.htm", ["confirmed"]), ("20261220-2.htm", ["confirmed"]), ("20261220-10.htm", ["waiting"])]
    assert len((records / "runs.jsonl").read_text().splitlines()) == 1


def test_an_unreadable_day_is_not_marked_as_read(tmp_path, monkeypatch):
    records = tmp_path / "records"
    records.mkdir()
    (records / "runs.jsonl").write_text(json.dumps({"through": "2026-12-22"}) + "\n")

    def download(day, root, skip):
        if day.isoformat() == "2026-12-23":
            raise RuntimeError("could not download")
        return []

    monkeypatch.setattr(daily.gazette, "download", download)
    line = daily.run(tmp_path / "work", records, dt.date(2026, 12, 24))
    assert line["through"] == "2026-12-22" and line["failed"][0]["day"] == "2026-12-23"


def test_new_documents_are_published_even_when_the_official_site_is_down(tmp_path, monkeypatch):
    records, work = tmp_path / "records", tmp_path / "work"
    records.mkdir()
    folder = work / "gazette" / "2026-12-24"
    folder.mkdir(parents=True)
    names = ["20261224-1.htm", "20261224-2.htm"]
    for n in names:
        (folder / n).write_text("x")
    monkeypatch.setattr(daily.gazette, "download", lambda day, root, skip: [{"day": "2026-12-24", "file": n, "amends": True} for n in names] if day.day == 24 else [])
    asked = []

    def one(path, root, seen, official):
        asked.append(official)
        return {"file": path.name, "ref": None, "error": "search is refusing requests" if official else None}

    monkeypatch.setattr(daily.prepare, "one", one)
    monkeypatch.setattr(daily.publish, "record", lambda root, t: rec(t["file"], "unchecked") | {"day": "2026-12-24", "official": None})
    line = daily.run(work, records, dt.date(2026, 12, 24))
    assert (line["new"], line["official_site"], asked) == (names, False, [True, False])
    assert all(daily.unfinished(r) for r in daily.load(records).values())
