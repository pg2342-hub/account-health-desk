"""The season we replay: which faults are planted, which changes are harmless, which mornings are checked."""

from __future__ import annotations

from .world import TRUTH, Fault, active, load_supply

DAYS = load_supply()["days"]
MORNINGS = DAYS[23::5]


def _run(n: int, back: int = 2) -> tuple[str, str]:
    """From some working days before morning n up to that morning."""
    i = DAYS.index(MORNINGS[n])
    return DAYS[i - back], DAYS[i]


FAULTS = [
    Fault("collector_down", "a5", *_run(1), "web"),
    Fault("host_slow", "a4", *_run(2), "web"),
    Fault("terms_trimmed", "a6", *_run(3), "social"),
    Fault("platform_layout", "*", *_run(4), "social"),
    Fault("threshold_raised", "a4", *_run(5), "web"),  # hidden: the public list doubled, so alerts look normal
    Fault("own_sites_flagged", "a6", *_run(6), "web"),
    Fault("reviewer_gone", "a8", *_run(7, 7), "*"),
    Fault("collector_down", "a2", *_run(8), "ads"),
    Fault("terms_trimmed", "a3", *_run(9), "web"),
    Fault("threshold_raised", "a7", *_run(9), "social"),
    Fault("host_slow", "a1", *_run(10), "social"),
    Fault("terms_trimmed", "a4", *_run(11), "web"),  # hidden, as above
    Fault("own_sites_flagged", "a2", *_run(12), "web"),
    Fault("collector_down", "a5", *_run(12), "web"),  # breaks in a week that is quiet anyway
    Fault("platform_layout", "*", *_run(13), "ads"),
    Fault("reviewer_gone", "a6", *_run(14, 7), "*"),
    Fault("threshold_raised", "a1", *_run(15), "web"),
    Fault("terms_trimmed", "a8", *_run(16), "ads"),
    Fault("threshold_raised", "a3", *_run(17), "web"),
    Fault("collector_down", "a7", *_run(18), "social"),
    # not faults: a scam campaign on one channel really stops or starts
    Fault("real_dip", "a1", *_run(2), "social"),
    Fault("real_dip", "a7", *_run(8), "social"),
    Fault("real_jump", "a5", *_run(11), "ads"),
    Fault("real_dip", "a5", *_run(16), "social"),
    Fault("real_jump", "a2", *_run(18), "social"),
]


def _change(n: int, account: str, channel: str, what: str) -> dict:
    return dict(account=account, day=_run(n)[0], channel=channel, what=what)


# Changes that broke nothing, put beside real quiet or busy mornings on purpose, to tempt a lazy reader.
DECOYS = [
    _change(4, "a1", "web", "Search terms edited: 2 added, 1 removed"),
    _change(7, "a2", "web", "Match threshold changed from 0.62 to 0.63"),
    _change(8, "a7", "social", "Match threshold changed from 0.62 to 0.61"),
    _change(10, "a2", "web", "Collector schedule moved by 10 minutes"),
    _change(12, "a6", "web", "Search terms edited: 3 added"),
    _change(16, "a5", "social", "Search terms edited: 1 removed (a retired product name)"),
    _change(18, "a5", "web", "New reviewer added"),
]


def truth(pack: dict, faults: list[Fault]) -> set[str]:
    """Verdicts we accept. With nothing planted the pipeline is healthy, so any swing is real."""
    on = active(faults, pack["account"], pack["day"])
    real = {TRUTH[f.kind] for f in on if f.kind.startswith("real_")}
    broken = {TRUTH[f.kind] for f in on} - real
    if broken:
        return broken
    ev, moved = pack["evidence"], [k for k in pack["unusual"] if k.endswith(".alerts")]
    for k in moved:
        real.add("real_surge" if ev[k]["now"] > ev[k]["usual"] else "real_quiet")
    if real:
        return real
    if "web.supply" in pack["unusual"]:  # the outside count moved but our alerts stayed in range
        return {"normal", "real_surge" if ev["web.supply"]["now"] > ev["web.supply"]["usual"] else "real_quiet"}
    return {"normal"}
