"""Command line interface.

    netwin scenario --network Net3 --close-pipe 233
    netwin scenario --network Net3 --pump-out 10 335 --hours 168
    netwin scenario --network Net3 --demand 1.5
    netwin critical --network Net3 --top 10
"""

from __future__ import annotations

import argparse

from . import criticality, twin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="netwin", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("scenario", "critical"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--network", default="Net3", help="WNTR model name or EPANET INP path")
        cmd.add_argument("--hours", type=float, default=48.0)
        if name == "scenario":
            cmd.add_argument("--close-pipe", nargs="*", default=[])
            cmd.add_argument("--pump-out", nargs="*", default=[])
            cmd.add_argument("--demand", type=float, default=1.0, help="demand multiplier")
        else:
            cmd.add_argument("--top", type=int, default=10)

    args = parser.parse_args(argv)
    if args.command == "scenario":
        outcome = twin.run(args.network, args.hours, closed_pipes=args.close_pipe,
                           pumps_out=args.pump_out, demand_factor=args.demand)
        if not outcome.solved:
            print("The hydraulic model could not be solved for this scenario (counted as total loss).")
            return 0
        print(f"Service delivered: {outcome.service:.1%} of requested volume over {args.hours:g} hours")
        print(f"People below {twin.AFFECTED_BELOW:.0%} service: {outcome.people_affected:,.0f} "
              f"of {outcome.population:,.0f}")
        print(f"Lowest pressure at a demand junction: {outcome.min_pressure_m:.1f} m")
        worst = outcome.service_by_time.idxmin()
        print(f"Worst hour: {worst:g} h, {outcome.service_by_time.min():.1%} delivered")
        return 0
    failures = criticality.single_failures(args.network, args.hours)
    columns = ["pipe", "diameter_m", "mean_flow_m3s", "is_bridge", "service_lost", "people_affected"]
    print(failures.head(args.top)[columns].to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print()
    print(criticality.rule_scores(failures, top=args.top).to_string(index=False,
                                                                    float_format=lambda v: f"{v:.2f}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
