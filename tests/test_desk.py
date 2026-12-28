import copy

import pytest

from desk import season
from desk.checks import evidence, rules
from desk.decide import merge_tickets, request, route
from desk.run import also, packs
from desk.world import Fault, events, load_supply, simulate

PACKS = packs()


def pick(account, n):
    return next(p for p in PACKS if p["account"] == account and p["day"] == season.MORNINGS[n])


def answer(verdict, channel="web", cites=(), ticket=None, note=None):
    return dict(verdict=verdict, channel=channel, cites=list(cites), summary="", ticket=ticket, customer_note=note)


TICKET = dict(title="t", steps=["s"], expected="e", seen="s", suspected_cause="c")


def test_same_seed_same_season():
    assert packs() == PACKS


def test_supply_has_counts_only():
    s = load_supply()
    assert len(s["accounts"]) == 8
    assert all(set(a) == {"id", "label", "daily"} and len(a["daily"]) == len(s["days"]) for a in s["accounts"])
    assert all(isinstance(n, int) for a in s["accounts"] for n in a["daily"])


def test_every_planted_fault_shows_up_as_unusual():
    for p in PACKS:
        if season.active(season.FAULTS, p["account"], p["day"]):
            assert p["unusual"], (p["account"], p["day"])


def test_fault_is_caught_before_alerts_drop_enough_for_an_alarm():
    p = pick("a4", 5)
    assert "web.alerts" not in p["unusual"] and "web.caught" in p["unusual"]


def test_evidence_never_reads_the_future():
    supply = load_supply()
    rows, log = simulate(supply, season.FAULTS), events(season.FAULTS, season.DECOYS)
    day = season.MORNINGS[6]
    past = [r for r in rows if r["day"] <= day]
    assert evidence(rows, log, "a2", day) == evidence(past, [e for e in log if e["day"] <= day], "a2", day)


def test_too_little_history_is_an_error():
    supply = load_supply()
    with pytest.raises(ValueError):
        evidence(simulate(supply, []), [], "a1", supply["days"][10])


def test_truth_and_planted_kinds_are_not_sent_to_the_model():
    p = pick("a1", 15)
    text = str(request(p, p["same"], "Card issuer A"))
    assert "truth" not in text and "threshold_raised" not in text and "'rules'" not in text


def test_file_needs_a_line_we_own():
    p = pick("a7", 9)  # threshold raised on social: only alerts moved
    assert route(p, answer("internal_fault", "social", ["social.alerts"], TICKET))[0] == "person"
    p = pick("a3", 9)
    assert route(p, answer("internal_fault", "web", ["web.scanned"], TICKET))[0] == "file"


def test_saying_all_is_well_over_a_broken_line_goes_to_a_person():
    assert route(pick("a3", 9), answer("real_quiet"))[0] == "person"


def test_made_up_citation_or_missing_answer_goes_to_a_person():
    p = pick("a3", 9)
    assert route(p, answer("internal_fault", "web", ["web.vibes"], TICKET))[0] == "person"
    assert route(p, None)[0] == "person"


@pytest.mark.parametrize("v", ["real_surge", "customer_question", "customer_risk", "customer_update"])
def test_nothing_reaches_a_customer_without_approval(v):
    p = pick("a1", 9)
    assert route(p, answer(v, note="Hello"))[0] == "hold"
    assert route(p, answer(v))[0] == "person"


def test_one_platform_change_is_one_ticket():
    todays = [p for p in PACKS if p["day"] == season.MORNINGS[4]]
    items = [dict(pack=p, answer=answer("internal_fault", "social", [], TICKET), route="file") for p in todays]
    merged = merge_tickets(items)
    assert len(merged) == 1 and len(merged[0]["accounts"]) == 8


def test_two_accounts_with_their_own_edits_are_two_tickets():
    a, b = copy.deepcopy(pick("a3", 9)), copy.deepcopy(pick("a4", 11))
    b["day"] = a["day"]
    items = [dict(pack=p, answer=answer("internal_fault", "web", [], TICKET), route="file") for p in (a, b)]
    assert len(merge_tickets(items)) == 2


def test_healthy_world_has_no_broken_collector_lines():
    supply = load_supply()
    rows = simulate(supply, [])
    for day in season.MORNINGS:
        for a in supply["accounts"]:
            un = evidence(rows, [], a["id"], day)["unusual"]
            assert not [k for k in un if k.split(".")[1] in ("runs_ok", "scanned", "parse_errors", "confirmed", "dismissed")]


def test_rules_read_a_plain_outage():
    rows = simulate(load_supply(), [Fault("collector_down", "a1", *season._run(3))])
    assert rules(evidence(rows, [], "a1", season.MORNINGS[3])) == "internal_fault"


def test_unexplained_low_catch_share_goes_to_a_person():
    p = pick("a6", 10)
    assert p["unusual"] == ["web.supply", "web.caught"] and not p["changes_last_5_days"]
    assert route(p, answer("internal_fault", "web", ["web.caught"], TICKET))[0] == "person"
    assert route(pick("a4", 5), answer("internal_fault", "web", ["web.caught"], TICKET))[0] == "file"


def test_second_problem_is_not_lost_behind_the_first():
    assert "customer.waiting" in also(pick("a6", 13), answer("internal_fault", "ads", ["ads.parse_errors"], TICKET))
