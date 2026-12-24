"""Download issues of the Official Gazette (resmigazete.gov.tr) and keep them on disk."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://www.resmigazete.gov.tr/eskiler"
HEADERS = {"User-Agent": "Mozilla/5.0 (regulation-change-agent; research)"}
AMENDS = re.compile(r"(yönetmeli|tebliğ).*değişiklik yapıl", re.I)


def fetch(url: str, tries: int = 5) -> bytes | None:
    """Return the page, or None when the site says it does not exist."""
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=15) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(2 ** (attempt + 1))  # 2, 4, 8, 16, 32 s: the site drops connections now and then
    raise RuntimeError(f"could not download {url}")


def decode(raw: bytes) -> str:
    """Older pages are in Windows-1254, newer ones in UTF-8."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1254", "replace")


def index(day: dt.date) -> list[dict]:
    """Documents published on a day: file name, title, address."""
    raw = fetch(f"{BASE}/{day:%Y/%m/%Y%m%d}.htm")
    if raw is None:
        return []
    out = []
    for href, label in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', decode(raw), re.S):
        name = href.split("/")[-1]
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(label))).strip(" –-—")
        if re.fullmatch(r"\d{8}-\d+(-\d+)?\.(htm|pdf)", name) and "/ilanlar/" not in href and "lân" not in title:
            out.append({"day": day.isoformat(), "file": name, "title": title, "url": f"{BASE}/{day:%Y/%m}/{name}"})
    return out


def download(day: dt.date, root: Path, skip: set[str] = frozenset()) -> list[dict]:
    """Save the day's index and every document that amends a regulation or communiqué, except those in skip."""
    folder = root / day.isoformat()
    done = folder / "index.json"
    if done.exists():
        return json.loads(done.read_text())
    folder.mkdir(parents=True, exist_ok=True)
    docs = index(day)
    for d in docs:
        d["amends"] = bool(AMENDS.search(d["title"].replace("İ", "i").replace("I", "ı")))
        if d["amends"] and d["file"].endswith(".htm") and d["file"] not in skip:
            raw = fetch(d["url"])
            if raw:
                (folder / d["file"]).write_bytes(raw)
            time.sleep(1)  # the site stops answering when it is asked too fast
    done.write_text(json.dumps(docs, ensure_ascii=False, indent=1))
    return docs


if __name__ == "__main__":
    import sys

    start, end, root = dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2]), Path(sys.argv[3])
    while start <= end:
        download(start, root)
        start += dt.timedelta(days=1)
