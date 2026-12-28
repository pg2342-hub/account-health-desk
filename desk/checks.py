"""Plain arithmetic: is anything about this account unusual this morning, and what does the evidence say?"""

from __future__ import annotations

from statistics import median

from .world import CHANNELS

WINDOW, BASE = 3, 20  # working days; the public list is not filled in on weekends


def evidence(rows: list[dict], log: list[dict], account: str, day: str) -> dict:
    """Last 3 working days against the 20 before them, per channel. IDs let a reader point at one line."""
    days = sorted({r["day"] for r in rows if r["day"] <= day})
    if len(days) < WINDOW + BASE:
        raise ValueError(f"{day} has only {len(days)} days behind it")
    recent, base, week = days[-WINDOW], days[-WINDOW - BASE], days[-5]
    mine = [r for r in rows if r["account"] == account and base <= r["day"] <= day]
    out, flags = {}, []

    def line(key, now, usual, unusual, unit=""):
        out[key] = {"now": now, "usual": usual, "unusual": bool(unusual), "unit": unit}
        if unusual:
            flags.append(key)

    def per_day(vals):
        return round(sum(vals) / max(1, len(vals)), 1)

    for ch in CHANNELS:
        new = [r for r in mine if r["channel"] == ch and r["day"] >= recent]
        old = [r for r in mine if r["channel"] == ch and r["day"] < recent]
        a, b = per_day([r["alerts"] for r in new]), per_day([r["alerts"] for r in old])
        # a drop or jump must be large and at least 3 alerts a day, so small accounts do not flap
        line(f"{ch}.alerts", a, b, abs(a - b) >= 3 and (a < 0.6 * b or a > 1.7 * b), "a day")
        ok = round(100 * sum(r["runs_ok"] for r in new) / sum(r["runs_due"] for r in new))
        ok_before = round(100 * sum(r["runs_ok"] for r in old) / sum(r["runs_due"] for r in old))
        line(f"{ch}.runs_ok", ok, ok_before, ok < 90, "%")
        s, sb = median(r["scanned"] for r in new), median(r["scanned"] for r in old)
        line(f"{ch}.scanned", s, sb, s < 0.7 * sb, "pages a day")
        p, pb = median(r["parse_error_pct"] for r in new), median(r["parse_error_pct"] for r in old)
        line(f"{ch}.parse_errors", p, pb, p > 10, "%")
        filed, conf = sum(r["takedowns_filed"] for r in new), sum(r["takedowns_confirmed"] for r in new)
        rate = round(100 * conf / filed) if filed else None
        filed_old, conf_old = sum(r["takedowns_filed"] for r in old), sum(r["takedowns_confirmed"] for r in old)
        line(
            f"{ch}.confirmed",
            rate,
            round(100 * conf_old / filed_old) if filed_old else None,
            filed >= 6 and rate < 70,
            "% of takedowns filed",
        )
        h = median(r["median_hours_to_confirm"] for r in new)
        line(f"{ch}.hours_to_confirm", h, median(r["median_hours_to_confirm"] for r in old), h > 30, "hours")
        al, dis = sum(r["alerts"] for r in new), sum(r["dismissed_by_customer"] for r in new)
        al_old, dis_old = sum(r["alerts"] for r in old), sum(r["dismissed_by_customer"] for r in old)
        line(
            f"{ch}.dismissed",
            round(100 * dis / al) if al else 0,
            round(100 * dis_old / al_old) if al_old else 0,
            dis >= 8 and dis > 0.25 * al,
            "% of alerts",
        )
    web_new = [r for r in mine if r["channel"] == "web" and r["day"] >= recent]
    web_old = [r for r in mine if r["channel"] == "web" and r["day"] < recent]
    s, sb = per_day([r["supply"] for r in web_new]), per_day([r["supply"] for r in web_old])
    line("web.supply", s, sb, abs(s - sb) >= 3 and (s < 0.6 * sb or s > 1.7 * sb), "fake sites a day on the public list")
    # alerts can look normal while we miss half of what is out there, so compare with the outside count too
    seen, out_there = sum(r["alerts"] for r in web_new), sum(r["supply"] for r in web_new)
    share = round(100 * seen / out_there) if out_there else None
    usual = round(100 * sum(r["alerts"] for r in web_old) / max(1, sum(r["supply"] for r in web_old)))
    line("web.caught", share, usual, out_there >= 9 and share < 0.55 * usual, "our alerts as % of the public list")
    logins = sum(r["reviewer_logins"] for r in mine if r["channel"] == "web" and r["day"] >= week)
    before = [r for r in web_old if r["day"] < week]  # so the two windows do not overlap
    line(
        "customer.logins_5d",
        logins,
        round(5 * sum(r["reviewer_logins"] for r in before) / len(before)),
        logins == 0,
        "logins in 5 working days",
    )
    wait = web_new[-1]["waiting_on_customer"]
    line(
        "customer.waiting",
        wait,
        round(median(r["waiting_on_customer"] for r in web_old)),
        wait >= 20,
        "alerts waiting on their reviewer",
    )
    changes = [
        {k: e[k] for k in ("day", "channel", "what")} for e in log if e["account"] in ("*", account) and week <= e["day"] <= day
    ]
    return {"account": account, "day": day, "evidence": out, "unusual": flags, "changes_last_5_days": changes}


def peers(packs: list[dict]) -> dict[str, int]:
    """How many accounts show the same unusual line this morning. Eight at once is a platform, not a customer."""
    count: dict[str, int] = {}
    for p in packs:
        for f in p["unusual"]:
            count[f] = count.get(f, 0) + 1
    return count


def volume_only(pack: dict) -> str:
    """The usual alarm: alerts dropped or jumped. It cannot say why."""
    e = pack["evidence"]
    return "alarm" if any(e[f"{c}.alerts"]["unusual"] for c in CHANNELS) else "quiet"


def rules(pack: dict, outside: bool = True) -> str:
    """What a dozen if statements would say. outside=False leaves out the comparison with the public list."""
    un, ev = {k for k in pack["unusual"] if outside or k not in ("web.caught", "web.supply")}, pack["evidence"]
    if any(k.split(".")[1] in ("runs_ok", "scanned", "parse_errors", "caught") for k in un):
        return "internal_fault"
    if any(k.startswith("customer.") for k in un):
        return "customer_risk"
    if any(k.endswith(".dismissed") for k in un):
        return "customer_question"
    if any(k.endswith((".confirmed", ".hours_to_confirm")) for k in un):
        return "customer_update"
    moved = [k for k in pack["unusual"] if k.endswith(".alerts")]
    if not moved:
        return "normal"
    return "real_surge" if ev[moved[0]]["now"] > ev[moved[0]]["usual"] else "real_quiet"
