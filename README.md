# Regulation Change Agent

Reads the Official Gazette of Türkiye every morning, works out which article of which regulation changed, and tells
you whether the change concerns you. Every result shows the sentence it came from.

**Live site (Turkish):** https://bertansezgin.github.io/regulation-change-agent/ · **Run log:** [records/runs.jsonl](records/runs.jsonl)

## Two parts

**1. What changed?** Plain rules, no model. Amending language is formulaic, and the rules read about 97% of the orders.
Code rejects any wording that is not in the source; what cannot be read goes to a review list instead of the site.

**2. Does it concern me?** A local open-source model, because this needs understanding. You describe your business in a
sentence or two. The model sees the scope article and the changes, may open other articles, and marks every change yes,
no or maybe. Three things are kept away from it:

- It never writes a quotation. It points at a numbered passage and code prints the passage.
- It cannot name an article that does not exist or a passage it was not shown; the server only accepts JSON that code has listed.
- It does not make the final call. Code does: one "yes" is an alert, a "maybe" goes to a person, never to "no".

The model's own explanation is kept in the logs but not shown to the reader: it can be wrong even when the decision is right.

A real run on the gazette of 24 December 2026, for someone who wrote "I am a contractor building flats on my own land and
will apply for a building permit" (in Turkish). It went through eight amended regulations and stopped at the right one:

    ·  İlgilendirmiyor: ELEKTRİK, SU VE GAZ SAYAÇLARI MUAYENE YÖNETMELİĞİ
    !  İLGİLENDİRİYOR: PLANLI ALANLAR İMAR YÖNETMELİĞİ (24 Aralık 2026)
       Madde 57: “b) Ayrıca ilgili mühendis ve mimarlarca hazırlanan; asansör avan projesi, ısı ve su yalıtım projesi …”
    ·  İlgilendirmiyor: (six more)

## How well does it work?

**What changed.** The state's consolidated texts mark each changed place with the gazette issue that changed it, for
example `(Değişik:RG-15/12/2026-33461)`. The evaluation compares the results with those marks and with the official wording.

| Issues | Documents | Changed articles | Recall | Precision | Documents fully right |
|---|---|---|---|---|---|
| 22 Apr – 21 Jun 2026, not opened before the rules were frozen | 94 | 501 | 99.8% | 99.8% | 93.6% |
| 23 Oct – 22 Dec 2026, a few sentences had been seen | 81 | 445 | 99.8% | 99.8% | 93.8% |

A document is fully right only if every changed article is found, none is added, and all new wording matches.
Not covered: annexes and tables (separate files without marks), regulations missing from the official site, and changes
not in force yet. They are counted and reported, never scored as right.

**Does it concern me.** 48 questions about 24 regulations, one person who is affected and one near miss for each, such
as a maker of sports food for a rule on medical food. Questions and answers were fixed before any model ran on them.

| Model (Ollama, Apple M3, 16 GB) | Right | Missed | False alarm | Left to a person | Seconds per question (median) |
|---|---|---|---|---|---|
| **Qwen3 8B, 4-bit, thinking (used)** | 40 / 48 | 1 / 24 | 5 / 24 | 2 | 48 |
| Qwen3 8B, 4-bit | 37 / 48 | 2 / 24 | 5 / 24 | 4 | 22 |
| Qwen3 8B, 8-bit | 38 / 48 | 0 / 24 | 7 / 24 | 3 | 45 |
| Qwen3 4B, 4-bit | 40 / 48 | 6 / 24 | 2 / 24 | 0 | 23 |

- The 4B model has the same total as the one in use, but it stays silent on 6 of 24 relevant changes. A missed change costs more than an extra alert, so the total alone is the wrong number to choose by.
- Opening articles is possible, not proven useful: in thinking mode the model opened none and answered all 48 questions in one step from what code had put in front of it. The 4B model opened articles in all 48 and still missed the most.
- The mode in use was chosen on these same 48 questions, so its score is a little optimistic.
- 4-bit and 8-bit are within one or two questions of each other. With 48 questions that is not a real difference.
- Most false alarms come from skipping an exclusion ("this regulation does not cover …"). See `results/` for every answer.
- The expected answers were taken from the regulation texts with the help of an AI assistant, and code checked that each one rests on a sentence in the source. No lawyer has reviewed them.

## Run it on your own server

    docker compose run --rm ask "Yeraltında kömür çıkaran bir ocak işletiyoruz." --days 7

The first start downloads the model (about 5 GB). What you write about yourself stays on your machine; the only outside
requests are for public texts on mevzuat.gov.tr. Without Docker, with Ollama running and `qwen3:8b` pulled:

    PYTHONPATH=src python -m regagent.ask "..." --days 7

## Repeat the measurements

    export PYTHONPATH=src
    python -m regagent.gazette 2026-04-22 2026-12-22 data/gazette && python -m regagent.prepare data
    python -m regagent.evaluate data clean
    python -m regagent.exam data exam/relevance.json test qwen3:8b think

The official texts keep changing, so a later run can differ slightly from the tables. No runtime dependencies; Python 3.11 or newer.

## Where things are

`gazette` download · `amendment` split into orders · `rules` read an order · `guard` reject unsourced wording · `dates` when it applies ·
`current` official text · `daily` the morning run · `publish` the site · `relevance` the decision · `ask` use it · `evaluate`, `exam` the measurements

`agent` is an experimental model loop for the few orders the rules cannot read; it has not been measured and the site does not use it.

This is not an official source and not legal advice.
