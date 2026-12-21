from __future__ import annotations

import pandas as pd
import pytest

from netwin import criticality, twin


@pytest.fixture(scope="module")
def baseline():
    return twin.run("Net1", hours=24)


def test_baseline_delivers_everything(baseline):
    assert baseline.solved
    assert baseline.service == pytest.approx(1.0, abs=1e-4)
    assert baseline.people_affected == 0
    assert baseline.population > 0
    assert baseline.service_by_node.between(0, 1).all()
    assert baseline.service_by_time.index[-1] == pytest.approx(24.0)


def test_losing_the_only_supply_main_cuts_service(baseline):
    # In Net1 pipe 10 carries everything from the pump station into the network.
    broken = twin.run("Net1", hours=24, closed_pipes=["10"])
    assert broken.service < baseline.service - 0.05
    assert broken.people_affected > 0
    assert broken.lost == pytest.approx(1 - broken.service)


def test_pump_outage_removes_the_controls_that_would_restart_it():
    wn = twin.load("Net1", hours=24)
    assert any("PUMP 9" in str(wn.get_control(c)).upper() for c in wn.control_name_list)
    twin.pump_out(wn, "9")
    assert not any("PUMP 9" in str(wn.get_control(c)).upper() for c in wn.control_name_list)
    outcome = twin.simulate(wn)
    assert outcome.service < 0.999          # the tank alone cannot carry a full day


def test_longer_pump_outage_is_never_better():
    short = twin.run("Net1", hours=6, pumps_out=["9"])
    long = twin.run("Net1", hours=48, pumps_out=["9"])
    assert long.service <= short.service + 1e-6


def test_demand_surge_scales_requested_volume():
    wn = twin.load("Net1", hours=24)
    before = sum(d.base_value for _, j in wn.junctions() for d in j.demand_timeseries_list)
    twin.scale_demand(wn, 1.5)
    after = sum(d.base_value for _, j in wn.junctions() for d in j.demand_timeseries_list)
    assert after == pytest.approx(1.5 * before)
    with pytest.raises(ValueError):
        twin.scale_demand(wn, 0)


def test_surge_never_improves_service(baseline):
    surged = twin.run("Net1", hours=24, demand_factor=3.0)
    assert surged.service <= baseline.service + 1e-9
    assert surged.population == pytest.approx(baseline.population)     # more water use, same residents
    assert surged.people_affected <= baseline.population


def test_pipe_attributes():
    table = criticality.pipe_attributes("Net1", hours=24).set_index("pipe")
    assert len(table) == 12
    assert (table["diameter_m"] > 0).all() and (table["mean_flow_m3s"] >= 0).all()
    assert table["is_bridge"].dtype == bool
    assert bool(table.loc["10", "is_bridge"])       # the single main out of the pump station


def test_single_failures_rank_the_supply_main_first():
    failures = criticality.single_failures("Net1", hours=24)
    assert len(failures) == 12
    assert failures["service_lost"].is_monotonic_decreasing
    assert failures.iloc[0]["pipe"] == "10"
    assert failures["service_lost"].between(0, 1).all()
    subset = criticality.single_failures("Net1", hours=24, pipes=["10", "11"])
    assert set(subset["pipe"]) == {"10", "11"}


def test_rule_scores():
    failures = pd.DataFrame({
        "pipe": list("abcdef"),
        "diameter_m": [0.9, 0.8, 0.3, 0.2, 0.2, 0.1],
        "mean_flow_m3s": [0.5, 0.01, 0.4, 0.3, 0.02, 0.01],
        "is_bridge": [True, False, True, False, False, False],
        "service_lost": [0.6, 0.0, 0.3, 0.1, 0.0, 0.0],
    })
    scores = criticality.rule_scores(failures, top=3).set_index("rule")
    assert scores.loc["highest normal flow", "found_in_top"] == 3      # a, c, d: all three damaging pipes
    assert scores.loc["largest diameter", "found_in_top"] == 2         # picks b, which loses nothing
    assert (scores["of"] == 3).all()
    assert scores.loc["highest normal flow", "spearman"] > scores.loc["largest diameter", "spearman"]


def test_cutting_every_source_empties_the_system():
    """Mass must be conserved: with no supply, service has to fall to zero once storage is gone."""
    outcome = twin.run("Net3", hours=48, sources_out=["River", "Lake"])
    assert outcome.service < 0.5
    assert outcome.service_by_time.iloc[-1] < 0.05
    assert outcome.people_affected == pytest.approx(outcome.population, rel=0.02)


def test_source_out_closes_the_bypass_around_the_pump():
    wn = twin.load("Net3", hours=24)
    twin.source_out(wn, "River")
    closed = {name for name in ("60", "330", "335") if str(wn.get_link(name).initial_status) == "Closed"}
    assert closed == {"60", "330", "335"}
    assert not any("335" in str(wn.get_control(c)) or "330" in str(wn.get_control(c))
                   for c in wn.control_name_list)
