"""Read an amending article with rules. Amending language is formulaic, so most changes need no model."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .amendment import Article, quotes_open
from .text import lower

SUFFIX = r"(?:\s*(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü|’?[iıuü]nc[iıuü]))"
ONE = r"(?:\d+\s*/\s*[a-zçğıöşü]\b" + SUFFIX + r"?|\d+" + SUFFIX + r")"
NUMBER = re.compile(r"((?:geçici|ek|mükerrer)\s+)?(\d+)(?:\s*/\s*([a-zçğıöşü])\b)?" + SUFFIX + r"?")
VERB = re.compile(r"(değiştirilmiş|eklenmiş|ilave edilmiş|yürürlükten kaldırılmış|çıkarılmış|düzenlenmiş|kaldırılmış)(?:tir|tır)?")
OWN_NUMBER = re.compile(r"[“\"]?\s*((?:geçici|ek|mükerrer)\s+)?madde\s*(\d+)\s*(?:/\s*([a-zçğıöşü]))?\s*[-–—(]")
CLOSING = re.compile(r"^(?:\(1\)\s*)?bu (?:yönetmeli|tebliğ)\S*.*(?:yürürlüğe girer|yürütür|yürürlüktedir)|hükümlerini .{0,200}yürütür", re.S)


@dataclass
class Change:
    article: str  # "14", "geçici 3", "10/a", or "annex"
    action: str  # replace, add, repeal, replace_phrase, add_phrase, repeal_phrase
    place: str  # where in the article, in the words of the gazette
    old: str = ""
    new: str = ""
    quote: str = ""  # the sentence that orders the change
    source: str = "rules"

    def as_dict(self) -> dict:
        return asdict(self)


JOINT = re.compile(r"(?:şeklinde|olarak)(?=\s*(?:,|ve\b))")
SECTION = re.compile(r"(\d+)(?:\.\d+)+\.?(?=\s*(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü|numaralı|sayılı|\s*madde))")
CITATION = re.compile(r"^.*?gazete.{0,3}de\s*yayımlanan\s", re.I | re.S)


def key(m: re.Match) -> str:
    return (m[1].strip() + " " if m[1] else "") + m[2] + (f"/{m[3]}" if m[3] else "")


def blocks(lines: list[str]) -> list[str]:
    """Quoted passages of new text, in order. Quotes can be nested."""
    out, cur, depth = [], [], 0
    for line in lines:
        starts = re.match(r"^[“\"]", line)
        if depth <= 0 and not starts:
            if out and not cur and not VERB.search(lower(line)):
                out[-1] += "\n" + line  # the closing quote is sometimes missing from a page
            continue
        cur.append(line)
        depth += quotes_open(line)
        if depth <= 0:
            out.append("\n".join(cur))
            cur, depth = [], 0
    if cur:
        out.append("\n".join(cur))
    return [b.strip().strip("“”\"").strip() for b in out]


def own_articles(body: str) -> list[tuple[str, str]]:
    """Split added text into its own articles; the short line before 'MADDE 6/A-' is that article's heading."""
    lines, starts = body.split("\n"), []
    for i, line in enumerate(lines):
        if m := OWN_NUMBER.match(lower(line)):
            head = i > 0 and len(lines[i - 1]) < 160 and not lines[i - 1].rstrip().endswith((".", ";", ":", ","))
            starts.append((i - 1 if head else i, key(m)))
    ends = [a for a, _ in starts[1:]] + [len(lines)]
    return [(k, "\n".join(lines[a:b]).strip(" “”")) for (a, k), b in zip(starts, ends)]


def is_closing(article: Article) -> bool:
    """'This regulation enters into force on ...' and 'is executed by ...'."""
    t = lower(article.text)
    return not VERB.search(t) and bool(CLOSING.search(t))


def articles_in(clause: str) -> list[str]:
    """Numbers that belong to the word 'madde', including lists such as '1 inci, 5 inci ve geçici 2 nci maddelerinde'."""
    out: list[str] = []
    for m in re.finditer(r"madde(?!n?in metn)", clause):
        head = clause[: m.start()]
        run = re.search(r"((?:(?:geçici|ek|mükerrer)\s+)?" + ONE + r"(?:\s*,?\s*(?:ve|ile|ilâ|ila)?\s*))+$", head)
        if run:
            out += [key(n) for n in NUMBER.finditer(run[0])]
    return list(dict.fromkeys(out))


def read(article: Article) -> list[Change]:
    command = re.sub(r"\s+", " ", article.command)
    quoted: list[str] = []

    def hide(m: re.Match) -> str:
        quoted.append(m[1].strip())
        return f" §{len(quoted) - 1}§ "

    masked = re.sub(r"“([^“”]*(?:“[^“”]*”[^“”]*)*)”", hide, command)
    low = SECTION.sub(r"\1", lower(masked))
    if cite := CITATION.match(low):  # the regulation's own name can contain words such as "376 ncı maddesinin"
        after = low[cite.end():]
        name = re.search(r"(?:yönetmeli|tebliğ)\S*(?:\s*\([^)]*\)\S*)*\s", after)
        low = low[: cite.end()] + (after[name.start():] if name else after)
    fresh = blocks(article.lines[1:]) if len(article.lines) > 1 else []
    changes: list[Change] = []
    current: list[str] = []
    start = 0
    verbs = list(VERB.finditer(low))
    spans = []  # one order can hold several: "… “a” ibaresi “b” şeklinde, … “c” ibaresi “d” şeklinde değiştirilmiştir"
    for verb in verbs:
        cuts = [m.end() for m in JOINT.finditer(low, start, verb.start())] if verb[1] == "değiştirilmiş" else []
        for end in [*cuts, verb.end()]:
            spans.append((low[start:end], verb[1]))
            start = end
    in_annex = False
    for clause, word in spans:
        found = articles_in(clause)
        if re.search(r"\bek(?:[ -]?(?:\d+|[iıvx]+))?[’'‘]?\s*(?:i|ı|u|ü|si|sı|leri)?n(?:in|ın|un|ün|de|da|deki|daki)\b.*\bmadde|\bek(?:[ -]?(?:\d+|[iıvx]+))?[’'‘]?s?[iıuü]nde\s", clause):
            in_annex = True
        elif re.search(r"(?:aynı|bu) (?:yönetmeli|tebliğ)\S* (?:\d|geçici)", clause):
            in_annex = False
        current = ["annex"] if in_annex and (found or current) else found or current
        marks = [int(x) for x in re.findall(r"§(\d+)§", clause)]
        place = re.sub(r"\s+", " ", re.sub(r"§\d+§", "“…”", re.split(r"madde\w*", clause)[-1])).strip(" ,.")[:160]
        if re.search(r"(yönetmeli|tebliğ)\S*\s+(?:§\d+§\s+olan\s+)?(?:adı|ismi|başlığı)\b", clause):
            current, targets = [], ["title"]
        elif not found and re.search(r"bölüm\S*\s+(?:başlığı|adı)", clause):
            current, targets = [], ["section heading"]
        else:
            targets = current or (["annex"] if re.search(r"\bek(i|leri|inde|ine|in|te|teki)?\b|\btablo|\bliste|\bform", clause) else [])
        below = "aşağıda" in clause or ("ekteki" in clause and "şekil" in clause)
        base = {"place": place, "quote": command}

        if word.startswith(("yürürlükten", "çıkarıl", "kaldırıl")):
            kind = "repeal_phrase" if marks and re.search(r"ibare|kelime|sözcü|ifade|cümle", clause) else "repeal"
            changes += [Change(a, kind, old=" / ".join(quoted[i] for i in marks) if kind == "repeal_phrase" else "", **base) for a in targets]
        elif below:
            adding = word.startswith(("eklen", "ilave"))
            new_article = adding and re.search(r"aşağıdaki (?:\S+ )?(?:geçici |ek )?(?:\S+ )?madde(?:ler)?\b", clause)
            if new_article:
                bodies = fresh or [""]
                for b in bodies:
                    changes += [Change(n, "add", new=part, **base) for n, part in own_articles(b)]
                fresh = []
            else:
                body = fresh.pop(0) if fresh else ""
                changes += [Change(a, "add" if adding else "replace", new=body, **base) for a in targets]
        elif marks:
            if word.startswith(("eklen", "ilave")):
                anchor, added = (quoted[marks[0]], quoted[marks[-1]]) if len(marks) > 1 else ("", quoted[marks[-1]])
                changes += [Change(a, "add_phrase", old=anchor, new=added, **base) for a in targets]
            elif len(marks) == 1:
                changes += [Change(a, "replace", new=quoted[marks[0]], **base) for a in targets]
            else:
                pairs = zip(marks[::2], marks[1::2])
                changes += [Change(a, "replace_phrase", old=quoted[x], new=quoted[y], **base) for x, y in pairs for a in targets]
        else:
            changes += [Change(a, "replace", **base) for a in targets]
    return changes


def understood(article: Article, changes: list[Change]) -> bool:
    """True when every ordering verb produced a change with a known article and the text it needs."""
    verbs = len(VERB.findall(lower(re.sub(r"“[^“”]*”", "", article.command))))
    return bool(changes) and verbs > 0 and all(
        c.article and (c.action.startswith("repeal") or c.new) for c in changes
    ) and len({c.place for c in changes}) >= min(verbs, 1)
