"""python -m desk.run packs | ask | score

packs  builds every account-morning and the evidence, no API key needed
ask    sends the unusual ones to Claude in one batch (needs ANTHROPIC_API_KEY)
score  routes the answers, compares them with the planted truth, writes results/season.json
"""

from __future__ import annotations

import json
import sys
import time

from . import season
from .checks import evidence, peers, rules, volume_only
from .decide import MODEL, merge_tickets, request, route
from .world import ROOT, events, load_supply, simulate

OUT = ROOT / "results"
PRICE = {"in": 4.0, "write": 5.0, "read": 0.2, "out": 20.0}  # dollars per million tokens, halved for batch


def packs() -> list[dict]:
    supply = load_supply()
    rows, log = simulate(supply, season.FAULTS), events(season.FAULTS, season.DECOYS)
    out = []
    for day in season.MORNINGS:
        todays = [evidence(rows, log, a["id"], day) for a in supply["accounts"]]
        same = peers(todays)
        for p in todays:
            p["same"] = {k: same[k] for k in p["unusual"]}
            p["truth"] = sorted(season.truth(p, season.FAULTS))
            p["volume_only"] = volume_only(p)
            p["rules"] = rules(p)
            out.append(p)
    return out


def ask(runs: int = 1) -> None:
    import anthropic

    client = anthropic.Anthropic()
    labels = {a["id"]: a["label"] for a in load_supply()["accounts"]}
    todo = [p for p in packs() if p["unusual"]]
    path = OUT / "answers.json"
    raw = json.loads(path.read_text()) if path.exists() else {}
    raw = {k: v for k, v in raw.items() if v.get("answer")}  # keep good answers, ask only for what is missing
    reqs = [
        {"custom_id": f"{p['account']}_{p['day']}_r{r}", "params": request(p, p["same"], labels[p["account"]])}
        for p in todo
        for r in range(1, runs + 1)
        if f"{p['account']}_{p['day']}_r{r}" not in raw
    ]
    if not reqs:
        return print("nothing to ask")
    batch = client.messages.batches.create(requests=reqs)
    print(batch.id, len(reqs), "requests")
    while client.messages.batches.retrieve(batch.id).processing_status != "ended":
        time.sleep(20)
    for res in client.messages.batches.results(batch.id):
        if res.result.type != "succeeded":
            raw[res.custom_id] = {"error": res.result.type}
            continue
        m = res.result.message
        text = next((b.text for b in m.content if b.type == "text"), "")
        try:
            answer = json.loads(text) if m.stop_reason == "end_turn" else None
        except json.JSONDecodeError:
            answer = None
        raw[res.custom_id] = {
            "stop": m.stop_reason,
            "answer": answer,
            "usage": m.usage.model_dump(
                include={"input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"}
            ),
        }
    OUT.mkdir(exist_ok=True)
    path.write_text(json.dumps(dict(sorted(raw.items())), indent=1) + "\n")


def cost(raw: dict) -> float:
    t = 0.0
    for v in raw.values():
        u = v.get("usage") or {}
        t += u.get("input_tokens", 0) * PRICE["in"] + (u.get("cache_creation_input_tokens") or 0) * PRICE["write"]
        t += (u.get("cache_read_input_tokens") or 0) * PRICE["read"] + u.get("output_tokens", 0) * PRICE["out"]
    return round(t / 1e6 / 2, 2)


CAUSE = {
    "collector_down": ("no successful", "0%", "0 pages", "stopped", "not running"),
    "terms_trimmed": ("38 to 15", "search terms", "term list", "shortened"),
    "platform_layout": ("layout", "markup", "structure", "format", "parse"),
    "threshold_raised": ("threshold", "0.85"),
}


def names_cause(pack: dict, answer: dict | None) -> bool | None:
    """For a planted internal fault: does the ticket point at the thing that was really changed?"""
    kinds = [f.kind for f in season.active(season.FAULTS, pack["account"], pack["day"]) if f.kind in CAUSE]
    if not kinds:
        return None
    text = json.dumps((answer or {}).get("ticket") or "").lower()
    return any(w in text for k in kinds for w in CAUSE[k])


def days_to_notice() -> dict[int, int]:
    """Replay every planted internal fault day by day: how many show a line of ours out of range by day 1, 2 and 3?"""
    supply = load_supply()
    rows, days = simulate(supply, season.FAULTS), supply["days"]
    faults = [f for f in season.FAULTS if season.TRUTH[f.kind] == "internal_fault"]
    out = {}
    for n in (1, 2, 3):
        hit = 0
        for f in faults:
            day = days[days.index(f.start) + n - 1]
            who = "a1" if f.account == "*" else f.account
            un = evidence(rows, [], who, day)["unusual"]
            hit += any(k.startswith(f.channel + ".") and k != "web.supply" for k in un)
        out[n] = hit
    return out | {"faults": len(faults)}


def also(pack: dict, answer: dict | None) -> list[str]:
    """Lines out of range outside the channel the answer is about, so a second problem is not lost behind the first."""
    if not answer or answer.get("channel") is None:
        return []
    home = "customer" if answer["channel"] == "account" else answer["channel"]
    return [k for k in pack["unusual"] if not k.startswith(home + ".") and k not in answer["cites"]]


def score() -> dict:
    raw = json.loads((OUT / "answers.json").read_text())
    runs = sorted({int(k.rsplit("_r", 1)[1]) for k in raw})
    all_packs, tallies = packs(), []
    first = []
    for r in runs:
        items, right, wrong = [], 0, []
        for p in all_packs:
            if not p["unusual"]:
                a, where, why = {"verdict": "normal"}, "log", "Every line in range, so no model call."
            else:
                a = raw[f"{p['account']}_{p['day']}_r{r}"].get("answer")
                where, why = route(p, a)
            ok = bool(a) and a["verdict"] in p["truth"]
            right += ok
            items.append(
                {"pack": p, "answer": a, "route": where, "why": why, "right": ok, "cause": names_cause(p, a), "also": also(p, a)}
            )
            if not ok:
                wrong.append(
                    {"account": p["account"], "day": p["day"], "said": a and a["verdict"], "truth": p["truth"], "route": where}
                )
        filed_wrong = [i for i in items if i["route"] == "file" and "internal_fault" not in i["pack"]["truth"]]
        missed = [i for i in items if "internal_fault" in i["pack"]["truth"] and i["route"] not in ("file", "person")]
        tallies.append(
            dict(
                run=r,
                right=right,
                of=len(items),
                wrong=wrong,
                filed_by_mistake=len(filed_wrong),
                faults_missed=len(missed),
                cause_named=sum(i["cause"] is True for i in items),
                cause_of=sum(i["cause"] is not None for i in items),
                tickets=len(merge_tickets(items)),
                held=sum(i["route"] == "hold" for i in items),
                to_person=sum(i["route"] == "person" for i in items),
            )
        )
        if r == 1:
            first = items
    alarms = [p for p in all_packs if p["volume_only"] == "alarm"]
    fault = [p for p in all_packs if "internal_fault" in p["truth"]]
    out = dict(
        model=MODEL,
        mornings=len(season.MORNINGS),
        accounts=8,
        checked=len(all_packs),
        sent_to_claude=sum(bool(p["unusual"]) for p in all_packs),
        cost_usd_all_runs=cost(raw),
        runs=tallies,
        items=first,
        tickets=merge_tickets(first),
        rules=dict(right=sum(p["rules"] in p["truth"] for p in all_packs), of=len(all_packs)),
        rules_without_public_list=sum(rules(p, outside=False) in p["truth"] for p in all_packs),
        days_to_notice=days_to_notice(),
        volume_alarm=dict(alarms=len(alarms), were_faults=sum("internal_fault" in p["truth"] for p in alarms), faults=len(fault)),
    )
    (OUT / "season.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "packs"
    if cmd == "packs":
        ps = packs()
        for p in ps:
            if p["unusual"]:
                print(p["day"], p["account"], p["truth"], p["unusual"])
        print(len(ps), "account-mornings,", sum(bool(p["unusual"]) for p in ps), "unusual")
    elif cmd == "ask":
        ask(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    else:
        s = score()
        print(
            json.dumps(
                {
                    k: s[k]
                    for k in (
                        "checked",
                        "sent_to_claude",
                        "cost_usd_all_runs",
                        "runs",
                        "rules",
                        "rules_without_public_list",
                        "days_to_notice",
                        "volume_alarm",
                    )
                },
                indent=1,
            )
        )
