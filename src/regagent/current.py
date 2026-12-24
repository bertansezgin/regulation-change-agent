"""The official consolidated text (mevzuat.gov.tr): find it, download it, read its change notes."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .gazette import HEADERS, decode, fetch
from .text import lower, norm, to_lines

SITE = "https://www.mevzuat.gov.tr/anasayfa"
PAUSE = 1.2  # seconds between requests to the official site
KINDS = ("TumYonetmelik", "Teblig")
ARTICLE = re.compile(r"^((?:EK|GEÇİCİ|Ek|Geçici|MÜKERRER|Mükerrer)\s+)?(?:MADDE|Madde)\s*(\d+)\s*(?:/\s*([A-ZÇĞİÖŞÜ]))?\s*(?:[-–—]|\()")
ANNEX = re.compile(r"^(?:EK|Ek)(?:LER|ler)?\s*(?:[-–—:]?\s*\(?(?:\d+|[A-ZÇĞİÖŞÜ]|[IVX]+)\b.*)?$")
NOTE = re.compile(r"\(([^()]{0,80}?)\s*:?\s*R\.?G\.?\s*[-–:]?\s*(\d{1,2}/\d{1,2}/\d{4})\s*[-–]\s*(\d{4,5})(?:[^()]{0,40}\)|(?=\s))")


def search(phrase: str, kind: str) -> list[dict]:
    body = {"draw": 1, "columns": [], "order": [], "start": 0, "length": 50, "search": {"value": "", "regex": False},
            "parameters": {"MevzuatTur": kind, "AranacakIfade": phrase, "AranacakYer": "2", "TamCumle": False, "GenelArama": False}}
    req = urllib.request.Request(f"{SITE}/MevzuatDatatable", json.dumps(body).encode(), {**HEADERS, "Content-Type": "application/json; charset=utf-8"})
    for wait in (0, 10, 30, 60):  # the site answers with an HTML page when it is asked too fast
        time.sleep(PAUSE + wait)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if "json" in r.headers.get("content-type", ""):
                    return json.loads(r.read()).get("data") or []
        except urllib.error.HTTPError as e:
            if e.code == 600:  # the site's own code for a wrong parameter
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
    raise RuntimeError("search is refusing requests")


def answers() -> bool:
    """One short try, so that a day on which the site is down does not cost half an hour of waiting."""
    try:
        with urllib.request.urlopen(urllib.request.Request("https://www.mevzuat.gov.tr/", headers=HEADERS), timeout=20) as r:
            return r.status == 200
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return False


def same_day(a: str, b: str) -> bool:
    return [int(x) for x in re.split(r"[./]", a)] == [int(x) for x in re.split(r"[./]", b)]


def overlap(a: str, b: str) -> float:
    x, y = ({w[:6] for w in re.findall(r"\w+", lower(t))} for t in (a, b))
    return len(x & y) / max(1, len(x | y))


def find(name: str, date: str, number: str) -> dict | None:
    """The regulation published on the cited date and number; the name decides when an issue holds several."""
    plain = re.sub(r"[“”\"]", " ", re.sub(r"\(.*?\)|\(.*$", " ", name)).split()
    if len(plain) > 3 and re.match(r"yönetmeli|tebliğ", lower(plain[-1])):
        plain = plain[:-1]  # 'Yönetmelik' or 'Yönetmeliği': the ending varies, the rest does not
    kinds = KINDS[::-1] if "tebliğ" in lower(name) else KINDS
    best: tuple[float, dict] | None = None
    for size in dict.fromkeys((min(len(plain), 12), min(len(plain), 5))):
        for kind in kinds:
            if best and best[0] >= 0.5:
                break
            for row in search(" ".join(plain[:size]), kind):
                if not (row.get("resmiGazeteSayisi") or "").strip().startswith(number) or not same_day(row["resmiGazeteTarihi"], date):
                    continue
                title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", row["mevAdi"])).strip()
                score = overlap(name, title)
                if best is None or score > best[0]:
                    best = (score, {"no": row["mevzuatNo"], "kind": row["mevzuatTur"], "series": row["mevzuatTertip"], "name": title, "match": round(score, 2)})
        if best and best[0] >= 0.5:
            break
    return best[1] if best and best[0] >= 0.4 else None


def download(ref: dict, root: Path) -> str:
    path = root / f"{ref['kind']}.{ref['series']}.{ref['no']}.html"
    if not path.exists():
        time.sleep(PAUSE)
        raw = fetch(f"{SITE}/MevzuatFihristDetayIframe?MevzuatTur={ref['kind']}&MevzuatNo={ref['no']}&MevzuatTertip={ref['series']}")
        if not raw or len(raw) < 3000 or b"MsoNormal" not in raw and b"adde" not in raw.lower():
            raise RuntimeError("no text came back for the regulation")
        path.write_bytes(raw)
    return decode(path.read_bytes())


@dataclass
class Current:
    articles: dict[str, str]  # key such as "14", "geçici 3", "ek 1"; "" holds what precedes or follows the articles

    def changed_in(self, issue_number: str) -> dict[str, list[str]]:
        """Articles carrying an official note that names this gazette issue."""
        out: dict[str, list[str]] = {}
        for key, text in self.articles.items():
            notes = [m[1].strip() for m in NOTE.finditer(text) if m[3] == issue_number]
            if notes:
                out[key] = notes
        return out

    def plain(self, key: str) -> str:
        return norm(NOTE.sub(" ", self.articles.get(key, "")))


def read(markup: str) -> Current:
    arts: dict[str, list[str]] = {"": []}
    key, heading = "", []
    lines = to_lines(markup)
    for i, line in enumerate(lines):
        m = ARTICLE.match(NOTE.sub("", line).strip())
        if m:
            key = (lower(m[1]).strip() + " " if m[1] else "") + m[2] + (f"/{lower(m[3])}" if m[3] else "")
            # the heading of an article is the short line before it
            prev = arts[last][-1:] if (last := next(reversed(arts))) in arts else []
            if prev and len(prev[0]) < 160 and not re.match(r"\(\d+\)|[a-zçğıöşü]\)", prev[0]) and not prev[0].endswith((".", ";", ":")):
                heading = [arts[last].pop()]
            else:
                heading = []
            if key in arts:
                key = f"{key}#{i}"
            arts[key] = heading
        elif key and re.search(r"yayımlandığı resm[iî] gazete", lower(line)) and len(line) < 120:
            key = "annex"  # the list of earlier issues closes the articles
            arts.setdefault(key, [])
        elif key and ANNEX.match(NOTE.sub("", line).strip()) and len(line) < 200 and not line.rstrip().endswith((".", ";")):
            key = "annex"
            arts.setdefault(key, [])
        arts[key].append(line)
    return Current({k: "\n".join(v) for k, v in arts.items()})
