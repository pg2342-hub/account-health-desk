# Account health desk

[![tests](https://github.com/pg2342-hub/account-health-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/pg2342-hub/account-health-desk/actions/workflows/ci.yml)

When a brand protection account goes quiet, either the fake sites stopped or the monitoring did. This desk works out which each morning, files a ticket when the fault is ours, and drafts a note, held for approval, when someone outside should hear about it.

**Work the morning queue yourself:** https://pranavgudise.dev/account-health-desk/

## Results

160 account mornings (8 accounts, 20 mornings from May to September 2026, with April as history), three runs each.

| | |
|---|---|
| Right call | 160 of 160 in all three runs (159 in an earlier pass, below). Claude read 85 of them; the rest had every line in range |
| Broken monitoring missed | 0 of 28 (14 planted faults, two of which hit all 8 accounts) |
| Tickets | 13 filed, 1 sent to a person for proof, 0 by mistake |
| Ticket points at the planted fault (keyword check) | 28 of 28 |
| Claude cost | $0.67 a season, 85 calls |

An alarm on alert counts alone went off 66 times, 42 of them with nothing broken, and stayed silent on 4 of the 28 mornings when something was.

The one wrong call came in the earlier pass, in all three of its runs (`results/answers_first_pass.json`): fake sites jumped fourfold for one account, our alerts rose less, and Claude suspected a fault. The first version of the routing filed that ticket. I then changed the routing so a gap with no settings change or broken line behind it goes to a person. I also replaced a few assumed "usual" values with measured ones and asked again, and that is the pass scored above.

**Plain rules do most of the sorting.** A dozen if statements (`rules` in `desk/checks.py`) get 157 of 160, and 156 without the public list, which catches three faults they would miss and raises two false alarms. Claude earns its place by naming which settings change caused a gap, ignoring harmless ones, and writing the ticket and the note.

**It takes up to three working days to notice.** The scored mornings fall on the third day of each fault. Replayed day by day, a line on our side is out of range for 5 of 14 faults after one day, 12 after two, and 14 after three.

## How it works

1. `desk/checks.py` compares the last 3 working days with the 20 before: alerts, scans, parsing, takedowns, reviewer logins.
2. Web alerts are compared with a public list the desk does not control. If the list fell too, the quiet is real.
3. Claude (`desk/decide.py`) reads only the accounts with a line out of range.
4. Code routes the answer. A ticket is filed only when a line on our side backs it up. Anything a customer or their account owner would read is held. One platform change that hits every account becomes one ticket.

## What is real and what is not

- **Real:** the number of fake sites confirmed per working day, from [JPCERT/CC's public phishing list](https://github.com/JPCERTCC/phishurl-list), for the eight brands impersonated most among those seen on at least 60 working days. Only counts are stored, and brands are shown by industry. They are not customers.
- **Invented:** the accounts, collectors, alerts, social and ads numbers, reviewers, settings changes and all faults (`desk/season.py`).
- **Limits:** I planted the faults and wrote the checks, so these scores show the desk works as designed, not how it would do on faults nobody thought of. Harmful settings changes are always large (38 terms to 15, 0.62 to 0.85) and harmless ones small. Web alerts are simulated from the same public list they are compared with, so that comparison is cleaner than real life. Social and ads have no outside count, so a drop there with healthy collectors goes to a person.

## Run it

```
pip install -e . pytest
python -m desk.run packs     # every account morning and its evidence, no key needed
python -m desk.run score     # rebuild results/season.json from the saved answers
python scripts/build_demo.py # rebuild the page
pytest
```

`python -m desk.run ask 3` asks Claude for any missing answers through the Batches API and needs `ANTHROPIC_API_KEY`.
