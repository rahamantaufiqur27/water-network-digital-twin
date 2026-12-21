"""Which pipes matter, and whether a simple rule would have found them.

``single_failures`` closes every pipe in turn and measures the loss of
service. That is the answer. The second half of this module asks whether the
answer could have been had without simulation, from attributes a utility
already has in its asset register: diameter, the flow a pipe normally
carries, or whether it is the only route to part of the network. Each rule's
ranking is scored against the simulated one.
"""

from __future__ import annotations

import warnings

import networkx as nx
import numpy as np
import pandas as pd
import wntr
from scipy import stats

from . import twin


def pipe_attributes(network: str = "Net3", hours: float = 48.0) -> pd.DataFrame:
    """Static and baseline attributes of every pipe."""
    wn = twin.load(network, hours)
    graph = nx.Graph(wn.to_graph().to_undirected())
    bridges = {frozenset(edge) for edge in nx.bridges(graph)}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        baseline = wntr.sim.WNTRSimulator(wn).run_sim()
    flow = baseline.link["flowrate"].abs().mean()
    rows = []
    for name, pipe in wn.pipes():
        rows.append({
            "pipe": name, "diameter_m": pipe.diameter, "length_m": pipe.length,
            "mean_flow_m3s": float(flow[name]),
            "is_bridge": frozenset((pipe.start_node_name, pipe.end_node_name)) in bridges,
        })
    return pd.DataFrame(rows)


def single_failures(network: str = "Net3", hours: float = 48.0, pipes=None) -> pd.DataFrame:
    """Close each pipe in turn; one row per pipe with the resulting loss of service."""
    attributes = pipe_attributes(network, hours)
    if pipes is not None:
        attributes = attributes[attributes["pipe"].isin(list(pipes))]
    rows = []
    for name in attributes["pipe"]:
        outcome = twin.run(network, hours, closed_pipes=[name])
        rows.append({"pipe": name, "service": outcome.service, "service_lost": outcome.lost,
                     "people_affected": outcome.people_affected,
                     "min_pressure_m": outcome.min_pressure_m, "solved": outcome.solved})
    return attributes.merge(pd.DataFrame(rows), on="pipe").sort_values(
        "service_lost", ascending=False).reset_index(drop=True)


def rule_scores(failures: pd.DataFrame, top: int = 10, material: float = 0.001) -> pd.DataFrame:
    """How well each asset-register rule reproduces the simulated ranking.

    ``found_in_top`` counts how many of the ``top`` most damaging pipes the rule
    also puts in its own top ``top``. ``spearman`` is the rank correlation with
    simulated loss over all pipes. Only pipes whose loss exceeds ``material``
    count as damaging.
    """
    damaging = failures[failures["service_lost"] > material]
    worst = set(damaging.nlargest(top, "service_lost")["pipe"])
    rules = {
        "largest diameter": failures["diameter_m"],
        "highest normal flow": failures["mean_flow_m3s"],
        "bridge, then flow": failures["is_bridge"].astype(float) * 1e6 + failures["mean_flow_m3s"],
        "bridge, then diameter": failures["is_bridge"].astype(float) * 1e6 + failures["diameter_m"],
    }
    rows = []
    for label, score in rules.items():
        picked = set(failures.loc[score.nlargest(top).index, "pipe"])
        rho = stats.spearmanr(score, failures["service_lost"]).statistic
        rows.append({"rule": label, "found_in_top": len(picked & worst), "of": len(worst),
                     "spearman": float(rho) if np.isfinite(rho) else 0.0})
    return pd.DataFrame(rows)
