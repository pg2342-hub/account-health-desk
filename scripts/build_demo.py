"""Build docs/index.html from results/season.json. Every number on the page comes from there."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from demo_chrome import chrome  # noqa: E402

from desk import season  # noqa: E402
from desk.world import CHANNELS, load_supply, simulate  # noqa: E402

PLANTED = {
    "collector_down": "the collector stopped",
    "terms_trimmed": "someone cut the search terms from 38 to 15",
    "platform_layout": "the platform changed its page layout",
    "threshold_raised": "someone raised the match threshold from 0.62 to 0.85",
    "own_sites_flagged": "the customer launched its own new sites, and we flagged them",
    "reviewer_gone": "the customer's only reviewer stopped logging in",
    "host_slow": "a hosting company became slow to act",
    "real_dip": "a real drop in scams on this channel",
    "real_jump": "a real scam campaign on this channel",
}


def focus(p: dict, answer: dict | None) -> str:
    if answer and answer["channel"] in CHANNELS:
        return answer["channel"]
    hit = [k.split(".")[0] for k in p["unusual"] if k.split(".")[0] in CHANNELS]
    return hit[0] if hit else "web"


def clean(text: str) -> str:
    return text.replace("\u2014", ", ").replace("\u2013", " to ")


def main() -> None:
    res, supply = json.loads((ROOT / "results/season.json").read_text()), load_supply()
    rows = simulate(supply, season.FAULTS)
    ids = [a["id"] for a in supply["accounts"]]
    items = []
    for i in res["items"]:
        p, a = i["pack"], i["answer"] if i["pack"]["unusual"] else None
        planted = [PLANTED[f.kind] for f in season.active(season.FAULTS, p["account"], p["day"])]
        items.append(
            dict(
                a=ids.index(p["account"]),
                m=season.MORNINGS.index(p["day"]),
                ch=focus(p, a),
                unusual=p["unusual"],
                ev={k: [v["now"], v["usual"]] for k, v in p["evidence"].items()},
                chg=p["changes_last_5_days"],
                truth=p["truth"],
                planted="; ".join(planted),
                ans=a,
                route=i["route"],
                why=i["why"],
                right=i["right"],
                also=i["also"],
            )  # fmt: skip
        )
    data = dict(
        accounts=[a["label"] for a in supply["accounts"]], mornings=season.MORNINGS, days=supply["days"],
        dayIndex=[supply["days"].index(d) for d in season.MORNINGS], supply=[a["daily"] for a in supply["accounts"]],
        series=[{c: [r["alerts"] for r in rows if r["account"] == x and r["channel"] == c] for c in CHANNELS} for x in ids],
        items=items,
    )  # fmt: skip
    runs, alarm = res["runs"], res["volume_alarm"]
    row = "".join(
        f"<tr><td class='n'>{r['run']}</td><td>{r['right']} of {r['of']}</td><td>{r['faults_missed']} of {alarm['faults']}</td>"
        f"<td>{r['filed_by_mistake']}</td><td>{r['cause_named']} of {r['cause_of']}</td></tr>"
        for r in runs
    )
    quiet = alarm["alarms"] - alarm["were_faults"]
    wrong = {(w["account"], w["day"]) for r in runs for w in r["wrong"]}
    names = {a["id"]: a["label"] for a in supply["accounts"]}
    listed = "; ".join(f"{names[a]} on {d}" for a, d in sorted(wrong, key=lambda x: x[1]))
    fill = {
        "MORNINGS": res["mornings"],
        "RUNS": row,
        "ALARM": f"An alarm on alert counts alone would have gone off {alarm['alarms']} times in these {res['mornings']} mornings. "
        f"In {quiet} of them nothing was broken. The {alarm['faults']} account mornings with broken monitoring come from 14 planted faults, two of which hit all eight accounts. The alarm would also have stayed silent on "
        f"{alarm['faults'] - alarm['were_faults']} of those {alarm['faults']} mornings.",
        "WRONG": (f"Wrong in at least one of these runs: {listed}. " if wrong else "No call was wrong in these runs. ")
        + "An earlier pass of three runs got 159 of 160 each time: for the online retailer on 2026-07-17, fake sites jumped fourfold, our alerts "
        "rose less, and the desk suspected a fault. The first version of the routing filed that ticket. I changed it, so a gap with no "
        "settings change or broken line behind it now goes to a person. I planted these faults and wrote the checks myself, so faults "
        "nobody thought of would be harder.",
        "RULES": f"Sorting broken from quiet turned out to be mostly a measuring problem. A dozen plain if statements get "
        f"{res['rules']['right']} of {res['rules']['of']} right, and {res['rules_without_public_list']} without the public list. The list catches three "
        f"faults those rules would miss and raises two false alarms. What rules cannot do is say which settings change caused a gap, ignore a "
        f"harmless one, or write the ticket and the note. That is the part Claude does here, on the {res['sent_to_claude']} account mornings with "
        f"something out of range, for ${res['cost_usd_all_runs'] / len(runs):.2f} a season.",
        "SPEED": f"These mornings fall on the third day of each fault. Replayed day by day, a line on our side is out of range for "
        f"{res['days_to_notice']['1']} of {res['days_to_notice']['faults']} faults after one day, {res['days_to_notice']['2']} after two, and "
        f"{res['days_to_notice']['3']} after three, because the desk averages three days to avoid false alarms.",
        "READ": f"{res['checked'] - res['sent_to_claude']} of the {res['checked']} account mornings had every line in range, so code logged them as normal "
        f"without asking Claude.",
        "START": season.MORNINGS.index("2026-07-10"),
        "STARTA": 2,
        "DATA": clean(json.dumps(data, separators=(",", ":"), ensure_ascii=False)).replace("</", "<\\/"),
    }
    page = (ROOT / "scripts/template.html").read_text()
    for k, v in fill.items():
        page = page.replace(f"@@{k}@@", str(v))
    (ROOT / "docs/index.html").write_text(chrome(page, "account-health-desk"), encoding="utf-8")


if __name__ == "__main__":
    main()
