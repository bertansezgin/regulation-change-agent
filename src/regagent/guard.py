"""Nothing is published unless code can find it in the source."""
from __future__ import annotations

import re

from .amendment import Article
from .rules import Change
from .text import norm


def problems(c: Change, article: Article) -> list[str]:
    source = norm(article.text)
    out = []
    if not c.quote or norm(c.quote) not in source:
        out.append("the quoted order is not in the gazette text")
    if c.new and any(norm(x) not in source for x in c.new.split("\n")):
        out.append("the new wording is not in the gazette text")
    if c.old and any(norm(x) not in source for x in c.old.split(" / ")):
        out.append("the old wording is not in the gazette text")
    number = c.article.split("/")[0].split()[-1] if c.article.split() else ""
    if number.isdigit() and not re.search(rf"(?<!\d){number}(?!\d)", article.text):
        out.append("the article number is not in the gazette text")
    return out
