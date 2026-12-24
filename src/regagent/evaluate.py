"""Score predicted changes against the notes the state itself leaves in the consolidated text.

After every amendment the official text carries a note such as "(Değişik:RG-15/12/2026-33461)" at the
place that changed. Two questions follow, both answered without a person or a model:
  1. Are the predicted articles exactly the ones that carry this issue's note?
  2. Is the new wording really in that article (and the old wording gone)?
A document counts as fully right only when both hold for every article.
Annexes are kept in separate files without notes, so changes to them cannot be scored this way; they are
counted under "annex_changes_not_scored" and never as right.
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

from . import amendment, current, dates, rules
from .gazette import decode
from .text import norm


MARK = re.compile(r"^[“\"]?\s*(?:\(\d+\)|[a-zçğıöşü]{1,3}\)|\d+[.)]|(?:(?:EK|GEÇİCİ|Ek|Geçici)\s+)?(?:MADDE|Madde)\s*\d+(?:/[A-ZÇĞİÖŞÜ])?\s*[-–—]*)\s*")


def bare(line: str) -> str:
    """Drop '(1)', 'a)' or 'MADDE 5-': the official text puts its note between the mark and the sentence."""
    while (cut := MARK.sub("", line, count=1)) != line:
        line = cut
    return line


def texts_match(c: rules.Change, cur: current.Current) -> bool | None:
    """None when there is nothing to compare (a repeal leaves only the note)."""
    now = cur.plain(c.article)
    if c.action in ("replace", "add") and c.new:
        want = [norm(bare(x)) for x in c.new.split("\n")]
        want = [w for w in want if len(w) > 12] or [norm(bare(c.new))]
        return all(w in now for w in want)
    if c.action in ("replace_phrase", "add_phrase") and c.new:
        return norm(c.new) in now
    if c.action == "repeal_phrase" and c.old:
        return None
    return None


def score(changes: list[rules.Change], cur: current.Current, issue: str) -> dict:
    said = {c.article for c in changes if c.article not in ("title", "section heading", "annex")}
    official = {k.split("#")[0] for k in cur.changed_in(issue) if k and k != "annex"}
    checks = [(c, texts_match(c, cur)) for c in changes if c.article in said]
    bad = [c.as_dict() for c, ok in checks if ok is False]
    return {"said": sorted(said), "official": sorted(official), "missed": sorted(official - said), "extra": sorted(said - official),
            "annex": sum(c.article == "annex" for c in changes),
            "text_checked": sum(ok is not None for _, ok in checks), "text_wrong": bad,
            "right": said == official and not bad}


READ_ON = "2026-12-23"  # the day the official texts were downloaded
# Rules were written on "dev". A few sentences from "test" had been seen while exploring the data,
# so "clean" (issues nobody opened before the rules were frozen, git tag rules-frozen) is the number to quote.
PARTS = {"clean": ("2026-04-22", "2026-06-22"), "dev": ("2026-06-22", "2026-10-23"), "test": ("2026-10-23", "2026-12-23")}


def run(root: Path, part: str = "dev", reader=rules.read) -> list[dict]:
    out = []
    for t in json.loads((root / "targets.json").read_text()):
        if not t["ref"] or not PARTS[part][0] <= t["day"] < PARTS[part][1]:
            continue
        doc = amendment.parse(decode((root / "gazette" / t["day"] / t["file"]).read_bytes()))
        cur = current.read(current.download(t["ref"], root / "current"))
        row = {"file": t["file"], "day": t["day"], "issue": doc.issue_number, "regulation": t["ref"]["name"], "match": t["ref"]["match"]}
        if not [k for k in cur.changed_in(doc.issue_number) if k and k != "annex"]:
            out.append(row | {"status": "no note in the official articles for this issue"})
            continue
        orders = [a for a in doc.articles if not rules.is_closing(a)]
        changes, unread, later = [], [], 0
        start = dates.effective(doc)
        for a in orders:
            c = reader(a)
            if (start["articles"].get(a.number) or start["default"] or "") > READ_ON:
                noted = cur.changed_in(doc.issue_number)
                later += sum(x.article not in noted for x in c)  # the official text does not show these yet
                c = [x for x in c if x.article in noted]
            changes += c
            if not rules.understood(a, c):
                unread.append(a.number)
        out.append(row | {"status": "scored", "orders": len(orders), "unread": unread, "later": later} | score(changes, cur, doc.issue_number))
    return out


def summary(rows: list[dict]) -> dict:
    s = [r for r in rows if r["status"] == "scored"]
    tp = sum(len(set(r["said"]) & set(r["official"])) for r in s)
    said, official = sum(len(r["said"]) for r in s), sum(len(r["official"]) for r in s)
    checked, wrong = sum(r["text_checked"] for r in s), sum(len(r["text_wrong"]) for r in s)
    sure = [r for r in s if not r["unread"]]
    return {"documents": len(rows), "scored": len(s), "not_scored": collections.Counter(r["status"] for r in rows if r["status"] != "scored"),
            "articles_official": official, "article_precision": round(tp / max(1, said), 4), "article_recall": round(tp / max(1, official), 4),
            "texts_checked": checked, "texts_right": round(1 - wrong / max(1, checked), 4),
            "annex_changes_not_scored": sum(r["annex"] for r in s),
            "changes_not_in_force_yet": sum(r["later"] for r in s),
            "documents_fully_right": round(sum(r["right"] for r in s) / max(1, len(s)), 4),
            "documents_read_completely": len(sure), "fully_right_among_those": round(sum(r["right"] for r in sure) / max(1, len(sure)), 4)}


if __name__ == "__main__":
    root = Path(sys.argv[1])
    part = sys.argv[2] if len(sys.argv) > 2 else "dev"
    rows = run(root, part)
    (root / f"evaluation-{part}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print(json.dumps(summary(rows), ensure_ascii=False, indent=1))
