"""When does each change start to apply?"""
from __future__ import annotations

import datetime as dt
import re

from .amendment import Amendment
from .rules import articles_in, is_closing
from .text import lower

DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
AFTER = re.compile(r"yayım\S*\s+tarih\S*\s+(?:itibaren\s+)?(\S+(?: \S+)?)\s+(gün|ay|yıl)\s+sonra")
WORDS = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "dokuz": 9, "on": 10, "on beş": 15, "otuz": 30, "altmış": 60, "doksan": 90}


def published(a: Amendment) -> dt.date:
    months = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()
    d, m, y = lower(a.issue_date).split()[:3]
    return dt.date(int(y), months.index(m) + 1, int(d))


def when(clause: str, day: dt.date) -> str | None:
    c = lower(clause)
    if "tarihinden geçerli olmak üzere" in c or not re.search(r"yayım\S* tarihinde", c):
        if m := DATE.search(c):
            return dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    if m := AFTER.search(c):
        n = int(m[1]) if m[1].isdigit() else WORDS.get(m[1])
        if n is None:
            return None
        if m[2] == "gün":
            return (day + dt.timedelta(days=n)).isoformat()
        months = day.month - 1 + n * (12 if m[2] == "yıl" else 1)
        return dt.date(day.year + months // 12, months % 12 + 1, min(day.day, 28)).isoformat()
    return day.isoformat() if re.search(r"yayım\S* tarih", c) else None


def effective(a: Amendment) -> dict:
    """{'default': date, 'articles': {amending article number: date}, 'quote': sentence}; dates are None when unclear."""
    day = published(a)
    art = next((x for x in a.articles if is_closing(x) and "yürürlüğe gir" in lower(x.text)), None)
    if art is None:
        return {"default": None, "articles": {}, "quote": ""}
    text = re.sub(r"\s+", " ", art.text)
    parts = re.split(r"\s(?=[a-zçğ]\)\s)", text)
    out = {"default": None, "articles": {}, "quote": text}
    if len(parts) == 1:
        out["default"] = when(text, day)
        return out
    for p in parts[1:]:
        date = when(p, day)
        named = [int(n) for n in articles_in(lower(p)) if n.isdigit()]
        if named and "diğer" not in lower(p):
            out["articles"] |= {n: date for n in named}
        else:
            out["default"] = date
    return out
