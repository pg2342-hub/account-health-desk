"""Claude reads one account's evidence and says what happened. Code decides what may leave the desk."""

from __future__ import annotations

import json

MODEL = "claude-opus-5-6"
VERDICTS = ["normal", "real_quiet", "real_surge", "internal_fault", "customer_question", "customer_risk", "customer_update"]

SYSTEM = """You run the morning health check for a team that protects brands from impersonation. Each customer account has three channels (web, social, ads). Collectors scan pages, a classifier raises alerts, the customer's reviewer approves or dismisses them, and takedowns are filed with hosts and platforms.

You get one account on one morning: the last 3 working days beside the 20 before, which lines are unusual, recent configuration changes, and how many of the 8 accounts show the same unusual line today.

Decide what is going on:
- normal: nothing needs a person.
- real_quiet: alerts fell because there was less to find.
- real_surge: alerts rose because there was more to find.
- internal_fault: our side stopped seeing or raising things it should. Engineering must fix it.
- customer_question: we need a fact only the customer has, such as whether a site is theirs.
- customer_risk: the customer has stopped using the product. The account owner should know.
- customer_update: work is slower for a reason outside us and the customer should hear it from us.

web.supply counts fake sites of this brand on a public list kept by a national response team. It is measured outside our own collectors, so it says whether there was really less or more to find on web. web.caught is our web alerts as a share of that list. There is no such outside measure for social and ads; there, compare the collector lines and the other accounts. A configuration change is a lead, not proof: check whether the numbers moved the way that change would move them.

Cite the evidence line IDs that decide it, most important first. Do not cite a line that does not support the verdict.

Then write, in plain words a new teammate would follow:
- summary: one or two sentences on what happened and how you know.
- ticket: only for internal_fault. A title, the steps to reproduce using the numbers given, what was expected and what was seen. State the suspected cause as suspected. Otherwise null.
- customer_note: only for real_surge, customer_question, customer_risk (addressed to the account owner, an internal colleague) or customer_update. Under 90 words, no blame, no invented facts, dates or promises. Otherwise null."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "channel", "cites", "summary", "ticket", "customer_note"],
    "properties": {
        "verdict": {"type": "string", "enum": VERDICTS},
        "channel": {"type": "string", "enum": ["web", "social", "ads", "account"]},
        "cites": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
        "ticket": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["title", "steps", "expected", "seen", "suspected_cause"],
                    "properties": {
                        "title": {"type": "string"},
                        "steps": {"type": "array", "items": {"type": "string"}},
                        "expected": {"type": "string"},
                        "seen": {"type": "string"},
                        "suspected_cause": {"type": "string"},
                    },
                },
            ]
        },
        "customer_note": {"anyOf": [{"type": "null"}, {"type": "string"}]},
    },
}


def request(pack: dict, same: dict[str, int], label: str) -> dict:
    body = {
        "account": label,
        "morning": pack["day"],
        "evidence": pack["evidence"],
        "unusual": pack["unusual"],
        "accounts_of_8_with_the_same_unusual_line": {k: same[k] for k in pack["unusual"]},
        "configuration_changes_last_5_days": pack["changes_last_5_days"],
    }
    return {
        "model": MODEL,
        "max_tokens": 8000,
        "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": json.dumps(body, indent=1)}],
    }


# An internal fault must show up in something we own, or in alerts falling while outside supply did not.
OURS = ("runs_ok", "scanned", "parse_errors", "caught")


def route(pack: dict, answer: dict | None) -> tuple[str, str]:
    """Where it goes and why. Only a fault the numbers back is filed without a person."""
    if answer is None:
        return "person", "No usable answer came back."
    ev = pack["evidence"]
    bad = [c for c in answer["cites"] if c not in ev]
    if bad:
        return "person", f"It cited a line that does not exist: {bad[0]}."
    v = answer["verdict"]
    if v in ("normal", "real_quiet"):
        broken = [k for k in pack["unusual"] if k.split(".")[1] in OURS]
        if broken:
            return "person", f"It says nothing is wrong, but {broken[0]} is out of range."
        return "log", "Nothing to send."
    if v == "internal_fault":
        if not answer["ticket"]:
            return "person", "It called a fault without writing the ticket."
        ch = answer["channel"]
        broken = [m for m in OURS if f"{ch}.{m}" in pack["unusual"]]
        changed = any(c["channel"] == ch for c in pack["changes_last_5_days"])
        if broken == ["caught"] and not changed:
            return "person", "We raise fewer alerts than the public list suggests, but nothing on our side explains it."
        if broken:
            return "file", f"A line we own is out of range on {ch}."
        return "person", "The numbers alone do not prove a fault on our side."
    if not answer["customer_note"]:
        return "person", "It wanted to tell someone but wrote no note."
    return "hold", "The account owner approves anything a customer or their owner will read."


def merge_tickets(items: list[dict]) -> list[dict]:
    """One fault across many accounts is one ticket, not eight."""
    groups: dict[tuple, dict] = {}
    for it in items:
        if it["route"] != "file":
            continue
        ours = sorted(k for k in it["pack"]["unusual"] if k.split(".")[1] in OURS and k.startswith(it["answer"]["channel"]))
        key = (it["pack"]["day"], ours[0] if ours else f"{it['answer']['channel']}.alerts:{it['pack']['account']}")
        # two accounts with their own edited settings are two faults; a platform change hits everyone
        if ours and ours[0].endswith(("scanned", "caught")):
            key = (*key, it["pack"]["account"])
        g = groups.setdefault(key, {"day": key[0], "line": key[1], "accounts": [], "ticket": it["answer"]["ticket"]})
        g["accounts"].append(it["pack"]["account"])
    return list(groups.values())
