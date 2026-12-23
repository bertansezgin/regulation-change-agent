"""Turkish legal text helpers: HTML to lines, normalisation, ordinals."""
from __future__ import annotations

import html
import re
import unicodedata

DROP = re.compile(r"<(script|style|head|title)\b.*?</\1>|<!--.*?-->", re.S | re.I)
BLOCK = re.compile(r"</(p|div|tr|h\d|li|table)>|<br\s*/?>", re.I)


def to_lines(markup: str) -> list[str]:
    s = BLOCK.sub("\n", re.sub(r"[\r\n]+", " ", DROP.sub(" ", markup)))
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ").replace("\u00ad", "")
    return [t for t in (re.sub(r"\s+", " ", x).strip() for x in s.split("\n")) if t]


def lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def norm(s: str) -> str:
    """Comparison form: no case, accents (â, î, û), punctuation or spacing differences."""
    s = unicodedata.normalize("NFKC", lower(s))
    s = s.translate(str.maketrans("âîû’‘´`", "aiu''''"))
    return re.sub(r"[^0-9a-zçğıöşü%/]+", "", s)


ONES = {"birinci": 1, "ikinci": 2, "üçüncü": 3, "dördüncü": 4, "beşinci": 5, "altıncı": 6, "yedinci": 7, "sekizinci": 8, "dokuzuncu": 9}
TENS = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60}
ORDINALS = dict(ONES) | {"onuncu": 10, "yirminci": 20, "otuzuncu": 30, "kırkıncı": 40}
ORDINALS |= {t + sep + o: tv + ov for t, tv in TENS.items() for o, ov in ONES.items() for sep in ("", " ")}
ORDINAL = "(?:" + "|".join(sorted(ORDINALS, key=len, reverse=True)) + ")"
