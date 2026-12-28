# Account health desk

[![tests](https://github.com/pg2342-hub/account-health-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/pg2342-hub/account-health-desk/actions/workflows/ci.yml)

When a brand protection account goes quiet, either the fake sites stopped or the monitoring did. This desk works out which each morning, files a ticket when the fault is ours, and drafts a note, held for approval, when someone outside should hear about it.

**Work the morning queue yourself:** https://pranavgudise.dev/account-health-desk/

## Results

160 account mornings (8 accounts, 20 mornings, April to September 2026), three runs each.

| | |
|---|---|
| Right call | 159 of 160, the same in all three runs |
| Broken monitoring missed | 0 of 28 (14 planted faults, two of which hit all 8 accounts) |
| Tickets | 13 filed, 1 sent to a person for proof, 0 by mistake |
| Ticket names the real cause | 28 of 28 |
| Claude cost | $0.68 a season, 85 calls |

An alarm on alert counts alone went off 66 times, 42 of them with nothing broken, and stayed silent on 4 of the 28 mornings when something was.

The one wrong call, repeated in every run: fake sites jumped fourfold for one account, our alerts rose less, and Claude suspected a fault. The first version of the routing filed that ticket. I then changed the routing so a gap with no settings change or broken line behind it goes to a person.

**Plain rules do most of the sorting.** A dozen if statements (`rules` in `desk/checks.py`) get 157 of 160 once the outside count is in place. Claude earns its place by naming which settings change caused a gap, ignoring harmless ones, and writing the ticket and the note.

## How it works

1. `desk/checks.py` compares the last 3 working days with the 20 before: alerts, scans, parsing, takedowns, reviewer logins.
2. Web alerts are compared with a public list the desk does not control. If the list fell too, the quiet is real.
3. Claude (`desk/decide.py`) reads only the accounts with a line out of range.
4. Code routes the answer. A ticket is filed only when a line on our side backs it up. Anything a customer or their account owner would read is held. One platform change that hits every account becomes one ticket.

## What is real and what is not

- **Real:** the number of fake sites confirmed per working day, from [JPCERT/CC's public phishing list](https://github.com/JPCERTCC/phishurl-list), for the eight brands impersonated most among those seen on at least 60 working days. Only counts are stored, and brands are shown by industry. They are not customers.
- **Invented:** the accounts, collectors, alerts, social and ads numbers, reviewers, settings changes and all faults (`desk/season.py`).
- **Limits:** I planted the faults and wrote the checks, so these scores show the desk works as designed, not how it would do on faults nobody thought of. Social and ads have no outside count, so a drop there with healthy collectors goes to a person.

## Run it

```
pip install -e . pytest
python -m desk.run packs     # every account morning and its evidence, no key needed
python -m desk.run score     # rebuild results/season.json from the saved answers
python scripts/build_demo.py # rebuild the page
pytest
```

`python -m desk.run ask 3` asks Claude for any missing answers through the Batches API and needs `ANTHROPIC_API_KEY`.
