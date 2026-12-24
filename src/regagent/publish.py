"""Turn the records into a small static site (Turkish, no scripts from other sites)."""
from __future__ import annotations

import datetime as dt
import html
import json
import sys
from pathlib import Path

from . import amendment, current, dates, guard, rules
from .evaluate import texts_match
from .gazette import BASE, decode

VERBS = {"replace": "Yeniden yazıldı", "add": "Eklendi", "repeal": "Yürürlükten kaldırıldı", "replace_phrase": "İbare değişti", "add_phrase": "İbare eklendi", "repeal_phrase": "İbare kaldırıldı"}
MONTHS = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
STATES = {"confirmed": "Resmî metinle doğrulandı", "waiting": "Resmî metin henüz güncellenmedi", "review": "İnsan kontrolü bekliyor", "unchecked": "Resmî metinle karşılaştırılamıyor"}


def day_name(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def record(root: Path, t: dict) -> dict:
    """Everything the page shows for one amending document."""
    doc = amendment.parse(decode((root / "gazette" / t["day"] / t["file"]).read_bytes()))
    cur = current.read(current.download(t["ref"], root / "current")) if t["ref"] else None
    start = dates.effective(doc)
    noted = set(cur.changed_in(doc.issue_number)) if cur else set()
    items = []
    for a in doc.articles:
        if rules.is_closing(a):
            continue
        changes = rules.read(a)
        bad = [p for c in changes for p in guard.problems(c, a)]
        if not rules.understood(a, changes) or bad:
            items.append({"state": "review", "order": a.command, "changes": []})
            continue
        rows = []
        for c in changes:
            ok = texts_match(c, cur) if cur and c.article in noted else None
            state = "confirmed" if c.article in noted and ok is not False else "unchecked" if c.article in ("annex", "title", "section heading") or not cur else "review" if ok is False else "waiting"
            rows.append(c.as_dict() | {"state": state})
        items.append({"state": "read", "order": a.command, "changes": rows, "from": start["articles"].get(a.number, start["default"])})
    y, m, _ = t["day"].split("-")
    return {"day": t["day"], "file": t["file"], "issue": doc.issue_number, "regulation": (t["ref"] or {}).get("name") or t["target_name"],
            "gazette": f"{BASE}/{y}/{m}/{t['file']}", "official": f"https://www.mevzuat.gov.tr/mevzuat?MevzuatNo={t['ref']['no']}&MevzuatTur={t['ref']['kind']}&MevzuatTertip={t['ref']['series']}" if t["ref"] else None,
            "start_quote": start["quote"], "items": items}


CSS = """
:root{--ink:#1d2321;--soft:#5b6663;--line:#d9dedb;--paper:#fbfbf9;--card:#fff;--old:#fbe9e4;--new:#e3f1e8;--accent:#a3232b}
@media(prefers-color-scheme:dark){:root{--ink:#e8ebe9;--soft:#9da8a4;--line:#333b38;--paper:#151918;--card:#1c211f;--old:#43261f;--new:#1d3a2a;--accent:#ef8b86}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.6 Charter,Georgia,serif}
main,header{max-width:780px;margin:auto;padding:0 20px}header{padding-top:44px}h1{font-size:34px;line-height:1.15;margin:0 0 10px}
h2{font-size:22px;margin:44px 0 8px;padding-top:14px;border-top:2px solid var(--ink)}h3{font-size:19px;line-height:1.35;margin:26px 0 4px}
p{margin:8px 0}a{color:var(--accent)}.soft,.meta{color:var(--soft)}.meta{font:14px/1.5 system-ui,sans-serif}
.change{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:12px 16px;margin:12px 0}
.change b{font-size:17px}.text{white-space:pre-line;overflow-wrap:anywhere;padding:8px 12px;margin:8px 0;border-radius:4px}.old{background:var(--old);text-decoration:line-through;text-decoration-thickness:1px}.new{background:var(--new)}
summary{cursor:pointer;font:14px system-ui,sans-serif;color:var(--soft)}table{border-collapse:collapse;width:100%;font:15px/1.5 system-ui,sans-serif}td,th{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
nav a{margin-right:16px;font:15px system-ui,sans-serif}footer{max-width:780px;margin:60px auto 40px;padding:0 20px;font:14px/1.5 system-ui,sans-serif;color:var(--soft)}
"""
NOTE = "Bu sayfa resmî bir kaynak değildir ve hukuki görüş yerine geçmez. Bağlayıcı metin Resmî Gazete'dir."


def esc(s: str | None) -> str:
    return html.escape(s or "")


def page(title: str, body: str) -> str:
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style>
<header><nav><a href="index.html">Son değişiklikler</a><a href="dogruluk.html">Doğruluk</a></nav></header><main>{body}</main><footer>{NOTE}</footer></html>"""


def where(c: dict) -> str:
    names = {"annex": "Ek", "title": "Yönetmeliğin adı", "section heading": "Bölüm başlığı"}
    return names.get(c["article"]) or f"Madde {c['article'].upper()}" if c["article"][0].isdigit() or c["article"] in names else c["article"].replace("geçici", "Geçici Madde").replace("ek ", "Ek Madde ")


def long(text: str, css: str) -> str:
    block = f'<div class="text {css}">{esc(text)}</div>'
    return block if len(text) < 700 else f'<details><summary>Metni göster ({len(text)} karakter)</summary>{block}</details>'


def show(r: dict) -> str:
    links = f'<a href="{esc(r["gazette"])}">Resmî Gazete</a>' + (f' · <a href="{esc(r["official"])}">güncel metin</a>' if r["official"] else "")
    out = [f'<h3>{esc(r["regulation"])}</h3><p class="meta">Sayı {esc(r["issue"])} · {links}</p>']
    for it in r["items"]:
        if it["state"] == "review":
            out.append(f'<div class="change"><b>Kesin okunamadı</b><p class="meta">{STATES["review"]}</p><p>{esc(it["order"][:600])}</p></div>')
            continue
        for c in it["changes"]:
            start = f'Yürürlük: {day_name(it["from"])}' if it.get("from") else "Yürürlük tarihi metinde gün olarak yazmıyor"
            out.append(f'<div class="change"><b>{esc(where(c))}</b> · {VERBS[c["action"]]}<p class="meta">{start} · {STATES[c["state"]]}</p>'
                       + (long(c["old"], "old" if c["action"] != "add_phrase" else "") if c["old"] else "") + (long(c["new"], "new") if c["new"] else "")
                       + f'<details><summary>Kaynak cümle</summary><p>{esc(it["order"])}</p></details></div>')
    return "\n".join(out)


def build(records: Path, site: Path, days: int = 30) -> list[dict]:
    from .daily import load

    site.mkdir(parents=True, exist_ok=True)
    rows = list(load(records).values())
    (site / "records.json").write_text(json.dumps(rows, ensure_ascii=False))
    by_day: dict[str, list[dict]] = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    log = records / "runs.jsonl"
    runs = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    when = f" Son okuma: {day_name(runs[-1]['at'][:10])}, {runs[-1]['at'][11:16]}." if runs else ""
    body = [f"<h1>Yönetmeliklerde ne değişti?</h1><p>Resmî Gazete'deki yönetmelik ve tebliğ değişiklikleri: hangi madde nasıl değişti, ne zaman yürürlükte, kaynak cümlesi hangisi. Her sabah kendiliğinden güncellenir.{when}</p>"]
    for d in sorted(by_day, reverse=True)[:days]:
        body.append(f"<h2>{day_name(d)}</h2>" + "\n".join(show(r) for r in by_day[d]))
    (site / "index.html").write_text(page("Yönetmeliklerde ne değişti?", "\n".join(body)))
    accuracy(records.parent / "results", site)
    return rows


def accuracy(results: Path, site: Path) -> None:
    from .evaluate import PARTS, summary

    names = {"clean": "Kurallar bitmeden hiç açılmamış", "test": "Birkaç cümlesi önceden görülmüş", "dev": "Kurallar buna bakılarak yazıldı"}
    rows = []
    for part, (a, b) in PARTS.items():
        f = results / f"evaluation-{part}.json"
        if f.exists():
            m = summary(json.loads(f.read_text()))
            pct = [f"%{100 * m[k]:.1f}".replace(".", ",") for k in ("article_recall", "article_precision", "texts_right", "documents_fully_right")]
            rows.append(f"<tr><td>{day_name(a)} – {day_name((dt.date.fromisoformat(b) - dt.timedelta(days=1)).isoformat())}<br><span class='soft'>{names[part]}</span></td><td>{m['scored']}</td><td>{m['articles_official']}</td>" + "".join(f"<td>{x}</td>" for x in pct) + "</tr>")
    body = f"""<h1>Ne kadar doğru?</h1><p>Devletin mevzuat sitesi, değişen maddenin yanına onu değiştiren Resmî Gazete'nin sayısını yazar. Buradaki sonuçlar o notlarla otomatik karşılaştırılır.</p>
<table><tr><th>Dönem</th><th>Belge</th><th>Değişen madde</th><th>Bulunan</th><th>İsabet</th><th>Metni aynı</th><th>Tamamen doğru belge</th></tr>{''.join(rows)}</table>
<h2>Bu sayılar neyi göstermez</h2><p>Ek tablolar ve formlar ayrı dosyada tutulduğu ve not taşımadığı için ölçülemez; doğru sayılmaz, ayrı sayılır. Mevzuat sitesinde bulunamayan yönetmelikler ve henüz yürürlüğe girmemiş değişiklikler de ölçüme girmez. Sonradan bir daha değişen maddeler hata görünebilir.</p>
{agent_exam(results)}"""
    (site / "dogruluk.html").write_text(page("Ne kadar doğru?", body))


def agent_exam(results: Path) -> str:
    names = {"qwen3_8b-think": "Qwen3 8B, 4 bit, düşünerek (kullanılan)", "qwen3_8b": "Qwen3 8B, 4 bit", "qwen3_8b-q8_0": "Qwen3 8B, 8 bit", "qwen3_4b": "Qwen3 4B, 4 bit"}
    rows = []
    for k, name in names.items():
        f = results / f"exam-test-{k}.json"
        if f.exists():
            m = json.loads(f.read_text())["summary"]
            rows.append(f"<tr><td>{name}</td><td>{m['right']} / {m['questions']}</td><td>{m['missed'].replace('/', ' / ')}</td><td>{m['false_alarm'].replace('/', ' / ')}</td><td>{m['left_to_a_person']}</td></tr>")
    if not rows:
        return ""
    return f"""<h2>“Beni ilgilendiriyor mu?” ajanı</h2><p>Kendi bilgisayarında çalışan bir yapay zekâ modeli, kişinin anlattığı işe bakıp değişikliğin onu ilgilendirip ilgilendirmediğine karar verir. Alıntıyı model yazmaz: yalnız parçanın numarasını gösterir, metni kod basar.</p>
<table><tr><th>Model</th><th>Doğru</th><th>Kaçırdı</th><th>Boş uyarı</th><th>İnsana bıraktı</th></tr>{''.join(rows)}</table>
<p>48 soru az; bir iki soruluk fark rastlantı olabilir. Sorular ve doğru cevaplar model çalıştırılmadan önce yönetmelik metninden çıkarıldı ve donduruldu; her cevabın dayandığı cümle kodla doğrulandı, ama bağımsız bir hukukçu bakmadı. Sık görülen hata: “şunlar kapsam dışıdır” cümlesinin atlanması.</p>"""


if __name__ == "__main__":
    print(len(build(Path(sys.argv[1]), Path(sys.argv[2]))), "documents")
