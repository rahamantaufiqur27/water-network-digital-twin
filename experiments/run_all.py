"""Reproduce every number and figure in the README.

    python experiments/run_all.py

Uses the EPANET example network Net3, which ships with WNTR. No downloads.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from netwin import criticality, twin

ROOT = Path(__file__).resolve().parents[1]
NETWORK = "Net3"
BLUE, GREY, MAROON = "#1565c0", "#9e9e9e", "#7a1f2b"


def main() -> dict:
    baseline = twin.run(NETWORK, 48)
    failures = criticality.single_failures(NETWORK, 48)
    rules = criticality.rule_scores(failures, top=10)
    material = failures[failures["service_lost"] > 0.001]

    model = twin.load(NETWORK)
    pumps, sources = model.pump_name_list, model.reservoir_name_list
    pumping = twin.run(NETWORK, 72, pumps_out=pumps)
    outage = {f"{name} cut off": twin.run(NETWORK, 72, sources_out=[name]) for name in sources}
    outage["all sources cut off"] = twin.run(NETWORK, 72, sources_out=sources)

    def hours_of_full_service(outcome):
        below = outcome.service_by_time[outcome.service_by_time < 0.99]
        return float(below.index[0]) if len(below) else None

    factors = [1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.75, 2.0]
    surge = [twin.run(NETWORK, 48, demand_factor=f) for f in factors]
    worst_pipe = failures.iloc[0]["pipe"]
    combined = twin.run(NETWORK, 48, closed_pipes=[worst_pipe], demand_factor=1.5)

    result = {
        "network": NETWORK, "pipes": int(len(failures)), "population": baseline.population,
        "baseline_service": baseline.service,
        "single_pipe_failures": {
            "pipes_with_material_loss": int(len(material)),
            "pipes_with_no_effect": int((failures["service_lost"] <= 0.001).sum()),
            "worst": failures.head(8)[["pipe", "diameter_m", "mean_flow_m3s", "is_bridge",
                                       "service_lost", "people_affected"]].round(4).to_dict("records"),
            "bridges": int(failures["is_bridge"].sum()),
            "bridges_with_material_loss": int(material["is_bridge"].sum()),
            "share_of_total_loss_from_top_3": float(failures["service_lost"].head(3).sum()
                                                    / failures["service_lost"].sum()),
        },
        "rules": rules.round(3).to_dict("records"),
        "all_pumps_out_72h": {"service": pumping.service, "people_affected": pumping.people_affected},
        "source_outage_72h": {label: {"service": o.service, "people_affected": o.people_affected,
                                      "hours_of_full_service": hours_of_full_service(o),
                                      "service_in_final_hour": float(o.service_by_time.iloc[-1])}
                              for label, o in outage.items()},
        "demand_surge": [{"factor": f, "service": o.service, "people_affected": o.people_affected,
                          "min_pressure_m": o.min_pressure_m} for f, o in zip(factors, surge)],
        "worst_pipe_with_surge": {"pipe": worst_pipe, "demand_factor": 1.5,
                                  "service": combined.service,
                                  "people_affected": combined.people_affected},
    }

    figures = ROOT / "docs" / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.3), constrained_layout=True)

    ax = axes[0]
    top = failures.head(15).iloc[::-1]
    colors = [MAROON if bridge else BLUE for bridge in top["is_bridge"]]
    ax.barh(top["pipe"], 100 * top["service_lost"], color=colors)
    ax.set_xlabel("service lost when this pipe is closed (%)")
    ax.set_ylabel("pipe")
    ax.set_title(f"Single failures: {len(material)} of {len(failures)} pipes matter")
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=MAROON), plt.Rectangle((0, 0), 1, 1, color=BLUE)],
              labels=["only route (bridge)", "has an alternative route"], frameon=False, loc="lower right")

    ax = axes[1]
    shades = [GREY, "#607d8b", MAROON]
    for (label, outcome), color in zip(outage.items(), shades):
        ax.plot(outcome.service_by_time.index, 100 * outcome.service_by_time, color=color, label=label,
                linewidth=2 if label.startswith("all") else 1.4)
    ax.set_xlabel("hours since the source was lost")
    ax.set_ylabel("demand being met (%)")
    ax.set_title("How long storage carries the system")
    ax.set_ylim(-3, 118)
    ax.legend(frameon=False, loc="upper right", ncol=1)

    ax = axes[2]
    ax.plot(factors, [100 * o.service for o in surge], marker="o", color=BLUE)
    ax.set_xlabel("demand multiplier")
    ax.set_ylabel("service delivered (%)")
    ax.set_title("Demand surge")
    for ax in axes:
        ax.grid(alpha=0.25)
    fig.savefig(figures / "scenarios.png", dpi=150)
    plt.close(fig)

    (ROOT / "results").mkdir(exist_ok=True)
    failures.round(5).to_csv(ROOT / "results" / "single_pipe_failures.csv", index=False)
    (ROOT / "results" / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
