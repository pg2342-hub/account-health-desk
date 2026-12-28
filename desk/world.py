"""Eight made-up customer accounts running on real threat supply.

Supply (fake sites confirmed per working day) is real, from JPCERT/CC's public list, see
data/supply.json. Everything on our side of the fence, meaning collectors, alerts, takedowns, reviewers and faults, is
simulated here from a fixed seed, so each morning has a known right answer.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANNELS = ("web", "social", "ads")


@dataclass(frozen=True)
class Fault:
    kind: str
    account: str  # "*" means every account
    start: str
    end: str
    channel: str = "web"


# verdict a careful person would reach for each planted fault
TRUTH = {
    "collector_down": "internal_fault",
    "terms_trimmed": "internal_fault",
    "platform_layout": "internal_fault",
    "threshold_raised": "internal_fault",
    "own_sites_flagged": "customer_question",
    "reviewer_gone": "customer_risk",
    "host_slow": "customer_update",
    # not a fault: there really was less to find, or more, on a channel with no outside count
    "real_dip": "real_quiet",
    "real_jump": "real_surge",
}


def load_supply(path: Path | None = None) -> dict:
    return json.loads((path or ROOT / "data" / "supply.json").read_text())


def _noisy(rng: random.Random, mean: float, spread: float = 0.12) -> int:
    return max(0, round(rng.gauss(mean, max(0.6, mean * spread))))


def active(faults: list[Fault], account: str, day: str, channel: str | None = None) -> list[Fault]:
    return [
        f
        for f in faults
        if f.account in ("*", account)
        and f.start <= day <= f.end
        and (channel is None or f.channel == channel or f.channel == "*")
    ]


def simulate(supply: dict, faults: list[Fault], seed: int = 7) -> list[dict]:
    """One row per account, day and channel, plus reviewer and event fields on the web row."""
    rows = []
    for i, acct in enumerate(supply["accounts"]):
        rng = random.Random(seed * 1000 + i)
        base_social, base_ads = 14 + 5 * i, 5 + 2 * i
        backlog = 4
        for n, day in enumerate(supply["days"]):
            real = acct["daily"][n]
            total_alerts = 0
            for ch in CHANNELS:
                on = active(faults, acct["id"], day, ch)
                kinds = {f.kind for f in on}
                due = 24
                ok = due - (rng.random() < 0.15)
                scanned = _noisy(rng, {"web": 900, "social": 2600, "ads": 700}[ch])
                parse_err = round(max(0.0, rng.gauss(1.4, 0.5)), 1)
                found = _noisy(rng, base_social if ch == "social" else base_ads, 0.2)
                if ch == "web":
                    # we miss some sites on the public list and find a few it never had
                    found = sum(rng.random() < 0.85 for _ in range(real)) + rng.randint(0, 3)
                if "real_dip" in kinds:
                    found = round(found * 0.35)
                if "real_jump" in kinds:
                    found = round(found * 2.4)
                alerts = sum(rng.random() < 0.93 for _ in range(found))
                own = 0
                if "collector_down" in kinds:
                    ok, scanned, alerts = 0, 0, 0
                if "terms_trimmed" in kinds:
                    scanned = round(scanned * 0.42)
                    alerts = sum(rng.random() < 0.35 for _ in range(alerts))
                if "platform_layout" in kinds:
                    parse_err = round(rng.uniform(38, 55), 1)
                    alerts = sum(rng.random() < 0.4 for _ in range(alerts))
                if "threshold_raised" in kinds:
                    alerts = sum(rng.random() < 0.3 for _ in range(alerts))
                if "own_sites_flagged" in kinds:
                    own = rng.randint(9, 14)
                    alerts += own
                dismissed = own + sum(rng.random() < 0.05 for _ in range(alerts - own))
                filed = alerts - dismissed
                slow = "host_slow" in kinds
                confirmed = sum(rng.random() < (0.35 if slow else 0.95) for _ in range(filed))
                hours = round(max(3.0, rng.gauss(61 if slow else 14, 9 if slow else 2)), 1)
                total_alerts += alerts
                rows.append(
                    dict(
                        account=acct["id"],
                        day=day,
                        channel=ch,
                        runs_ok=ok,
                        runs_due=due,
                        scanned=scanned,
                        parse_error_pct=parse_err,
                        alerts=alerts,
                        dismissed_by_customer=dismissed,
                        takedowns_filed=filed,
                        takedowns_confirmed=confirmed,
                        median_hours_to_confirm=hours,
                        supply=real if ch == "web" else None,
                    )
                )
            gone = any(f.kind == "reviewer_gone" for f in active(faults, acct["id"], day))
            logins = 0 if gone else rng.randint(1, 5)
            backlog = backlog + round(total_alerts * 0.12) if gone else rng.randint(1, 7)
            rows[-3].update(reviewer_logins=logins, waiting_on_customer=backlog)
    return rows


def events(faults: list[Fault], decoys: list[dict]) -> list[dict]:
    """The change log a team would really have. Decoys are changes that broke nothing."""
    log = list(decoys)
    for f in faults:
        if f.kind == "terms_trimmed":
            log.append(
                dict(account=f.account, day=f.start, channel=f.channel, what="Search terms edited: list shortened from 38 to 15")
            )
        if f.kind == "threshold_raised":
            log.append(dict(account=f.account, day=f.start, channel=f.channel, what="Match threshold changed from 0.62 to 0.85"))
    return sorted(log, key=lambda e: (e["day"], e["account"]))
