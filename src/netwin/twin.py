"""The network model and what happens to service when something in it fails.

A hydraulic model becomes useful for operations when it can answer "what if":
what if this main breaks, this pump station loses power, demand jumps by half
during a heat wave. This module runs those questions on any EPANET model.

Pressure-driven analysis
    A conventional (demand-driven) simulation delivers every customer's full
    demand no matter what, and reports impossible negative pressures when the
    network cannot supply it. Failure analysis needs the opposite: demand that
    falls off as pressure falls. A junction receives its full demand at or
    above the required pressure, nothing at or below the minimum, and a
    fraction in between.

Why WNTR's own solver
    The EPANET engine is faster, but when a failure cuts part of the network
    off from every source it keeps delivering water there that has nowhere to
    come from. With both reservoirs of the Net3 example isolated it reports 99.8
    percent service for a week on tanks that are empty after twelve hours.
    WNTR's pressure-dependent solver conserves mass in that situation, so it
    is the one used here. Where both solvers are valid they agree.

Service
    The fraction of requested water volume actually delivered over the
    simulated period, for the whole network or junction by junction. A person
    counts as affected when the junction serving them receives less than
    ``AFFECTED_BELOW`` of its demand.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
import wntr
from wntr.library import model_library

REQUIRED_PRESSURE_M = 21.1      # 30 psi: full service at or above this
MINIMUM_PRESSURE_M = 0.0        # no water at or below this
AFFECTED_BELOW = 0.95


def load(network: str = "Net3", hours: float = 48.0,
         required_pressure_m: float = REQUIRED_PRESSURE_M) -> wntr.network.WaterNetworkModel:
    """Open a WNTR library model or an EPANET INP file, set up for pressure-driven analysis."""
    path = model_library.get_filepath(network) if network in model_library.model_name_list else network
    wn = wntr.network.WaterNetworkModel(path)
    wn.options.time.duration = int(hours * 3600)
    wn.options.hydraulic.demand_model = "PDD"
    wn.options.hydraulic.required_pressure = required_pressure_m
    wn.options.hydraulic.minimum_pressure = MINIMUM_PRESSURE_M
    return wn


@dataclass
class Outcome:
    """What one simulated scenario did to service."""
    service: float                  # share of requested volume delivered, whole network
    service_by_time: pd.Series      # the same, hour by hour
    service_by_node: pd.Series      # the same, junction by junction over the period
    people_affected: float
    population: float
    min_pressure_m: float           # lowest pressure at any junction with demand
    solved: bool = True

    @property
    def lost(self) -> float:
        return 1.0 - self.service


def simulate(wn: wntr.network.WaterNetworkModel, population: pd.Series | None = None) -> Outcome:
    """Run the model and measure service. An unsolvable scenario counts as total loss.

    ``population`` is the number of people at each junction. WNTR estimates it
    from demand, so a scenario that changes demand must pass in the estimate
    made beforehand: a heat wave raises water use, not the number of residents.
    """
    if population is None:
        population = wntr.metrics.population(wn)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            results = wntr.sim.WNTRSimulator(wn).run_sim()
    except Exception:
        nodes = wn.junction_name_list
        return Outcome(0.0, pd.Series(dtype=float), pd.Series(0.0, index=nodes),
                       float(population.sum()), float(population.sum()), float("nan"), solved=False)

    junctions = wn.junction_name_list
    expected = wntr.metrics.expected_demand(wn)[junctions]
    delivered = results.node["demand"][junctions].clip(lower=0.0)
    delivered = delivered.reindex(expected.index).fillna(0.0).clip(upper=expected)
    demanded = expected.columns[expected.sum() > 0]
    by_node = (delivered[demanded].sum() / expected[demanded].sum()).clip(upper=1.0)
    total = expected[demanded].sum(axis=1)
    by_time = (delivered[demanded].sum(axis=1) / total.where(total > 0)).fillna(1.0)
    by_time.index = by_time.index / 3600.0
    affected = float(population.reindex(by_node.index[by_node < AFFECTED_BELOW]).fillna(0).sum())
    pressure = results.node["pressure"][demanded]
    return Outcome(
        service=float(delivered[demanded].sum().sum() / expected[demanded].sum().sum()),
        service_by_time=by_time, service_by_node=by_node, people_affected=affected,
        population=float(population.sum()), min_pressure_m=float(pressure.min().min()))


# ----------------------------------------------------------------------------- scenarios
def close_pipe(wn, pipe: str) -> None:
    """Take a pipe out of service for the whole period (a break isolated for repair)."""
    wn.get_link(pipe).initial_status = wntr.network.LinkStatus.Closed


def link_out(wn, link: str) -> None:
    """Take any link out of service for the whole period.

    Controls that would reopen it (a pump started on a timer or by a tank
    level) are removed first, otherwise the model quietly undoes the outage.
    """
    pattern = re.compile(rf"\b(PUMP|PIPE|VALVE|LINK)\s+{re.escape(link.upper())}\b")
    for name in list(wn.control_name_list):
        if pattern.search(str(wn.get_control(name)).upper()):
            wn.remove_control(name)
    wn.get_link(link).initial_status = wntr.network.LinkStatus.Closed


def pump_out(wn, pump: str) -> None:
    """Take a pump out of service for the whole period.

    This is a loss of pumping, not necessarily a loss of supply: where a
    bypass pipe runs around the pump, water can still arrive by gravity.
    """
    link_out(wn, pump)


def source_out(wn, source: str) -> None:
    """Cut a reservoir off entirely by closing every link attached to it or to its pump station.

    Links are followed outward from the reservoir through pumps, so a bypass
    pipe that shares the pump's inlet node is closed along with the pump.
    """
    frontier, seen = [source], set()
    while frontier:
        node = frontier.pop()
        if node in seen:
            continue
        seen.add(node)
        for link_name in wn.get_links_for_node(node):
            link = wn.get_link(link_name)
            other = link.end_node_name if link.start_node_name == node else link.start_node_name
            # keep walking only along the short stub between the reservoir and its pumps
            if node == source and wn.get_node(other).node_type == "Junction" \
                    and len(wn.get_links_for_node(other)) <= 3:
                frontier.append(other)
            link_out(wn, link_name)


def scale_demand(wn, factor: float) -> None:
    """Multiply every customer demand by ``factor`` (a heat wave, a fire season, growth)."""
    if factor <= 0:
        raise ValueError("demand factor must be positive")
    for _, junction in wn.junctions():
        for demand in junction.demand_timeseries_list:
            demand.base_value *= factor


def run(network: str = "Net3", hours: float = 48.0, *, closed_pipes=(), pumps_out=(),
        sources_out=(), demand_factor: float = 1.0) -> Outcome:
    """Build a fresh model, apply a scenario, and simulate it."""
    wn = load(network, hours)
    population = wntr.metrics.population(wn)
    for pipe in closed_pipes:
        close_pipe(wn, pipe)
    for pump in pumps_out:
        pump_out(wn, pump)
    for source in sources_out:
        source_out(wn, source)
    if demand_factor != 1.0:
        scale_demand(wn, demand_factor)
    return simulate(wn, population)
