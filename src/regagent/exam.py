"""Ask the relevance questions in exam/relevance.json and score the answers.

python -m regagent.exam data exam/relevance.json dev|test MODEL [think]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import current, publish, relevance
from .ollama import Local
from .relevance import found_in


def load(root: Path, file: Path, part: str | None = None) -> list[dict]:
    targets = {t["file"][:-4]: t for t in json.loads((root / "targets.json").read_text())}
    out, cache = [], {}
    for q in json.loads(file.read_text()):
        if part and part not in (q["part"], q["id"]):
            continue
        if q["doc"] not in cache:
            t = targets[q["doc"]]
            rec = publish.record(root, t)
            changes = [c if it["state"] != "review" else None for it in rec["items"] for c in (it["changes"] or [None])]
            unread = [{"article": "?", "action": "okunamadı", "old": "", "new": "", "quote": it["order"]} for it in rec["items"] if it["state"] == "review"]
            cache[q["doc"]] = (rec["regulation"], current.read(current.download(t["ref"], root / "current")), [c for c in changes if c] + unread)
        out.append(q | dict(zip(("name", "cur", "changes"), cache[q["doc"]])))
    return out


def labels_hold(questions: list[dict]) -> list[str]:
    """Every expected answer must rest on a sentence that is in the source, in one of the articles it names."""
    return [q["id"] for q in questions if not set(found_in(q["because"], q["cur"], q["changes"])) & set(q["articles"])]


def summary(rows: list[dict]) -> dict:
    decided = [r for r in rows if r["said"] is not None]
    yes, no = [r for r in rows if r["affected"]], [r for r in rows if not r["affected"]]
    right = [r for r in decided if r["said"] == r["affected"]]
    return {"questions": len(rows), "right": len(right), "left_to_a_person": len(rows) - len(decided),
            "missed": f"{sum(r['said'] is False for r in yes)}/{len(yes)}", "false_alarm": f"{sum(r['said'] is True for r in no)}/{len(no)}",
            "right_with_expected_article": sum(r["article"] in r["articles"] for r in right),
            "answers_sent_back": sum(r["refused"] for r in rows), "seconds_per_question": round(sum(r["seconds"] for r in rows) / max(1, len(rows)), 1)}


def run(questions: list[dict], model, out: Path | None = None) -> list[dict]:
    rows = json.loads(out.read_text())["rows"] if out and out.exists() else []  # a stopped run goes on where it was
    done = {r["id"] for r in rows}
    for q in questions:
        if q["id"] in done:
            continue
        began = time.monotonic()  # stands still while the computer sleeps
        v = relevance.decide(q["who"], q["name"], q["cur"], q["changes"], model)
        rows.append({k: q[k] for k in ("id", "who", "affected", "articles")} | {"said": v.affected, "article": v.article, "quote": v.quote,
                    "explanation": v.explanation, "refused": v.refused, "applies": v.applies, "opened": v.opened, "steps": v.steps, "trace": v.trace, "seconds": round(time.monotonic() - began, 1)})
        r = rows[-1]
        print("ok " if r["said"] == r["affected"] else "?? " if r["said"] is None else "XX ", r["id"], r["article"], r["steps"], r["seconds"], flush=True)
        if out:
            out.write_text(json.dumps({"summary": summary(rows), "rows": rows}, ensure_ascii=False, indent=1))
    return rows


if __name__ == "__main__":
    root, file, part, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    model = Local(name, think="think" in sys.argv[5:])
    out = root / f"exam-{part}-{name.replace(':', '_').replace('/', '_')}{'-think' if model.think else ''}.json"
    rows = run(load(root, file, part), model, out)
    speed = {"read_tokens_per_s": round(model.read / max(model.read_s, 1e-9)), "write_tokens_per_s": round(model.wrote / max(model.write_s, 1e-9), 1), "longest_context": model.longest}
    out.write_text(json.dumps({"model": name, "think": model.think, "summary": summary(rows) | speed, "rows": rows}, ensure_ascii=False, indent=1))
    print(json.dumps(summary(rows) | speed, indent=1))
