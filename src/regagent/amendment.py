"""Split an amending document into its articles and find the regulation it changes."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import ORDINAL, lower, to_lines

HEAD = re.compile(r"^(?:MADDE|Madde)\s*(\d+)\s*[-–—]+\s*(.*)$")
REPEAT = r"(?:\(?\s*(?:\d+\s*\.|" + ORDINAL + r")?\s*mükerrer\s*\)?\s*)?"
CITED = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s*tarihli\s*ve\s*(\d{4,5})\s*" + REPEAT + r"sayılı\s*" + REPEAT + r"resm[iîı]\s*gazete.{0,3}de\s*yayımlanan\s*(.{10,400})", re.I | re.S)
NAME_END = re.compile(r"[’'](?:[nd]?[iıuü]n|n[iıuü]n|[dt][ea])\b|(?<=yönetmeliğ)inin\b|(?<=yönetmeli)[kğ]in\b|(?<=yönetmelik)te\b|(?<=tebliğ)[iı]?n(?:in)?\b|(?<=tebliğ)de\b", re.I)


@dataclass
class Article:
    number: int
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def command(self) -> str:
        """The instruction itself, without the quoted new text that follows it."""
        out = [self.lines[0]]
        for line in self.lines[1:]:
            if re.match(r"^[“\"”]", line) or out[-1].rstrip().endswith((".", ":")) and COMMAND_END.search(lower(out[-1])):
                break
            out.append(line)
        return " ".join(out)


COMMAND_END = re.compile(r"(değiştirilmiş|eklenmiş|kaldırılmış|çıkarılmış|düzenlenmiş)(tir|tır)?[.,:]")


@dataclass
class Amendment:
    issue_date: str
    issue_number: str
    title: str
    target_date: str | None
    target_number: str | None
    target_name: str
    articles: list[Article]


def quotes_open(s: str) -> int:
    return s.count("“") - s.count("”")


def split_articles(lines: list[str]) -> list[Article]:
    """New text can contain its own 'MADDE 37-' lines, so only the next number outside quotes starts an article."""
    out: list[Article] = []
    depth = 0
    for line in lines:
        m = HEAD.match(line)
        expected = out[-1].number + 1 if out else 1
        if m and int(m[1]) == expected and (depth <= 0 or re.search(r"(aynı|bu) (yönetmeli|tebliğ)", lower(m[2])[:40])):
            out.append(Article(expected, [m[2]]))
            depth = 0
        elif out:
            out[-1].lines.append(line)
        else:
            continue
        depth += quotes_open(line)
    return out


def regulation_name(after: str) -> str:
    """'... Yönetmeliğinin 14 üncü maddesi' -> '... Yönetmeliği'."""
    s = re.sub(r"\s+", " ", after)
    m = NAME_END.search(s)
    if not m:
        return " ".join(s.split()[:12])
    s = s[: m.start()].strip(" “”")
    return re.sub(r"(yönetmeli)[ğk]?$", lambda x: x[1] + "ği", s, flags=re.I)


def parse(markup: str) -> Amendment:
    lines = to_lines(markup)
    joined = " ".join(lines[:12])
    d = re.search(r"(\d{1,2}) (\w+) (\d{4}) \w+", joined)
    n = re.search(r"Sayı\s*:?\s*(\d{5})", joined)
    arts = split_articles(lines)
    title = next((x for x in lines if re.search(r"değişiklik yapılma", lower(x))), "")
    c = CITED.search(arts[0].text) if arts else None
    return Amendment(d[0] if d else "", n[1] if n else "", title, c[1] if c else None, c[2] if c else None, regulation_name(c[3]) if c else "", arts)
