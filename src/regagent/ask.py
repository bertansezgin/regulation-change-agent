"""Ask what recent changes mean for you: python -m regagent.ask "Yeraltında kömür çıkaran bir ocak işletiyoruz." [--days 7] [--model qwen3:8b]

Runs on your own computer with a local model; what you write about yourself goes nowhere else.
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from . import current, daily, publish, relevance
from .ollama import Local


def ref(official: str) -> dict:
    q = dict(x.split("=") for x in official.split("?")[1].split("&"))
    return {"no": q["MevzuatNo"], "kind": q["MevzuatTur"], "series": q["MevzuatTertip"]}


def changes_of(r: dict) -> list[dict]:
    unread = [{"article": "?", "action": "okunamadı", "old": "", "new": "", "quote": it["order"]} for it in r["items"] if it["state"] == "review"]
    return [c for it in r["items"] for c in it["changes"]] + unread


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("who", help="işini bir iki cümleyle anlat")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--model", default="qwen3:8b")
    p.add_argument("--server", default="http://127.0.0.1:11434")
    p.add_argument("--records", type=Path, default=Path("records"))
    p.add_argument("--cache", type=Path, default=Path("data/current"))
    p.add_argument("--fast", action="store_true", help="düşünmeden cevapla: daha hızlı, daha az güvenilir")
    a = p.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    model = Local(a.model, think=not a.fast, base=a.server)
    since = (dt.datetime.now(daily.TURKIYE).date() - dt.timedelta(days=a.days)).isoformat()
    rows = [r for r in daily.load(a.records).values() if r["day"] >= since and r["official"]]
    print(f"{since} gününden bu yana {len(rows)} belge okunuyor.\n")
    for r in rows:
        v = relevance.decide(a.who, r["regulation"], current.read(current.download(ref(r["official"]), a.cache)), changes_of(r), model)
        if v.affected is False:
            print(f"·  İlgilendirmiyor: {r['regulation']}")
            continue
        print(f"\n{'!  İLGİLENDİRİYOR' if v.affected else '?  EMİN DEĞİL, bir insan bakmalı'}: {r['regulation']} ({publish.day_name(r['day'])})")
        if v.quote:
            print(f"   Madde {v.article}: “{v.quote[:600]}”")
        print(f"   {r['gazette']}\n")


if __name__ == "__main__":
    main()
