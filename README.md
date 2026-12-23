# Regulation Change Agent

Reads the Official Gazette of Türkiye and works out what each amendment changes: which regulation, which
article, the old and new wording, and the date it starts to apply. Every result carries the sentence it came from.

## How it is checked

The state's consolidated texts (mevzuat.gov.tr) mark each changed place with the gazette issue that changed it,
for example `(Değişik:RG-15/12/2026-33461)`. The evaluation compares the predictions with those marks, and the
new wording with the official wording. No person or model grades the results.

| Issues | Documents | Changed articles | Recall | Precision | Documents fully right |
|---|---|---|---|---|---|
| 22 Apr – 21 Jun 2026, not opened before the rules were frozen | 94 | 501 | 99.8% | 99.8% | 93.6% |
| 23 Oct – 22 Dec 2026, a few sentences had been seen | 81 | 445 | 99.8% | 99.8% | 93.8% |

A document counts as fully right only if every changed article is found, none is added, and all new wording matches.

Not covered: annexes and tables (separate files without marks), regulations that are not on the official site,
and changes that are not in force yet. They are counted and reported, never scored as right.

## How it works

1. `gazette` downloads each issue. 2. `amendment` splits it into orders and reads the cited date and number of the regulation.
3. `rules` reads the order; amending language is formulaic and rules read about 97% of the orders without a model.
4. `guard` rejects any wording that is not in the source. 5. `dates` finds when each change applies.
6. `evaluate` scores against the official text. 7. `publish` writes the site.

`agent` is a language model loop with tools for orders the rules cannot read. It works with any OpenAI-compatible
server. It is tested with a scripted model; no real model has been evaluated yet.

    python -m regagent.gazette 2026-10-23 2026-12-22 data/gazette
    python -m regagent.prepare data
    python -m regagent.evaluate data test
    python -m regagent.publish data site

This is not an official source and not legal advice.
