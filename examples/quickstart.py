"""Quick start: three what-if questions on the small EPANET example network Net1.

    python examples/quickstart.py

Net1 ships with WNTR, so nothing is downloaded. It has one source, one pump,
one tank and 12 pipes: small enough to run in a few seconds.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from netwin import criticality, twin


def main() -> None:
    baseline = twin.run("Net1", hours=24)
    print(f"Baseline: {baseline.service:.1%} of demand delivered to {baseline.population:,.0f} people")

    # 1. A main breaks: pipe 10 is the only route from the pump station into the network.
    broken = twin.run("Net1", hours=24, closed_pipes=["10"])
    print(f"Pipe 10 closed for a day: {broken.service:.1%} delivered, "
          f"{broken.people_affected:,.0f} people below {twin.AFFECTED_BELOW:.0%} service")

    # 2. The pump fails: how long does the tank carry the system?
    outage = twin.run("Net1", hours=48, pumps_out=["9"])
    below = outage.service_by_time[outage.service_by_time < 0.99]
    lasted = f"{below.index[0]:.0f} hours" if len(below) else "the whole period"
    print(f"Pump 9 out for two days: full service lasts {lasted}, {outage.service:.1%} delivered overall")

    # 3. Demand doubles.
    surge = twin.run("Net1", hours=24, demand_factor=2.0)
    print(f"Demand doubled: {surge.service:.1%} delivered, lowest pressure {surge.min_pressure_m:.1f} m")

    # Which pipes matter? Close each in turn and rank by the service lost.
    failures = criticality.single_failures("Net1", hours=24)
    print("\nPipes ranked by service lost when closed:")
    print(failures.head(4)[["pipe", "diameter_m", "is_bridge", "service_lost"]]
          .to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\nHow well simple rules reproduce that ranking:")
    print(criticality.rule_scores(failures, top=3).to_string(index=False, float_format=lambda v: f"{v:.2f}"))


if __name__ == "__main__":
    main()
