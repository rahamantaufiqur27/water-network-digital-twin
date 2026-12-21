# Water network digital twin

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

A what-if engine for drinking water distribution networks. Give it a hydraulic
model and a scenario (a main breaks, a source is lost, demand jumps in a heat
wave) and it reports how much of the requested water still reaches customers,
how many people are affected, and for how long storage carries the system.

It also answers a planning question: which pipes actually matter, and could a
utility have found them from its asset register without running a simulation?

## Method

- **Pressure-driven simulation.** Customers receive their full demand at or
  above 21.1 m of pressure (30 psi), nothing at zero, and a fraction in
  between. A conventional demand-driven run delivers full demand whatever
  happens and is useless for failure analysis.
- **Service** is the share of requested volume actually delivered. A person is
  counted as affected when the junction serving them gets less than 95% of
  its demand over the simulated period.
- **Scenarios** are applied to a fresh copy of the model: close pipes, take
  pumps out, cut a source off completely, scale demand. Controls that would
  quietly reopen a failed link are removed first.
- **Criticality** closes every pipe in turn and ranks pipes by the service
  lost. Simple rules based on diameter, normal flow and whether a pipe is the
  only route to part of the network (a bridge) are then scored against that
  ranking.

### A note on the solver

Two hydraulic engines are available through WNTR. The EPANET engine is the
faster one, and the first version of this project used it. It was replaced
after a check failed: with both sources of the test network isolated, EPANET
reported 99.8% service for a week while the tanks sat empty from hour twelve.
When a failure disconnects part of a network from every source, that engine
keeps delivering water that has nowhere to come from. WNTR's own
pressure-dependent solver conserves mass in the same case, and is used
throughout. A test (`test_cutting_every_source_empties_the_system`) guards
against the problem returning.

## Results: EPANET Net3

Net3 is the standard EPANET example network: 117 pipes, 2 pumps, 3 tanks and
2 sources (a river and a lake), serving about 78,800 people at the WNTR
default of 200 gallons per person per day. Reproduce with
`python experiments/run_all.py` (about two minutes, no downloads).

![Scenario results](docs/figures/scenarios.png)

### Single pipe failures, 48 hours

| | |
|---|---|
| Pipes tested | 117 |
| Pipes whose loss reduces service by more than 0.1% | 30 |
| Pipes whose loss has no measurable effect | 87 |
| Worst pipes: 60 and 329, the river supply main | 61.4% of service lost, everyone affected |
| Pipe 125 | 50.7% lost, 70,200 people affected |
| Pipe 233 | 41.2% lost, 32,500 people affected |
| Bridges (only route to part of the network) | 30, of which 20 matter |

Most of the network is redundant: three quarters of its pipes can be closed
for two days with no loss of service. The damage is concentrated in a few
mains.

### Could a simple rule have found them?

Each rule picks its own top ten; the score is how many of the ten most
damaging pipes it found.

| Rule | Found | Rank correlation with simulated loss |
|---|---|---|
| Largest diameter | 6 of 10 | 0.40 |
| Highest normal flow | 6 of 10 | 0.26 |
| Bridges first, then by flow | 5 of 10 | 0.62 |
| Bridges first, then by diameter | 5 of 10 | 0.62 |

No rule finds more than six of the ten. Diameter and flow each find six but
track the simulated loss only weakly across the whole network. Bridge rules
track it better, yet they put every bridge ahead of every looped pipe and so
miss all five looped mains in the top ten (pipes 189 and 229, for example,
20% loss each), whose alternative route cannot carry the load. The simulation
is doing work the asset register cannot.

### Losing a source, 72 hours

| Scenario | Full service lasts | Delivered over 72 h |
|---|---|---|
| Lake cut off | no loss | 100% |
| River cut off | 11 hours | 34.6% |
| Both cut off | 7 hours | 10.6% |

The river is the primary source. The lake pump runs on a timer from 01:00 to
15:00, so with the river lost the system recovers to roughly half of demand
during those hours and falls to zero outside them (middle panel).

Taking both pumps out, with the sources themselves intact, gives the same
10.6% as losing both sources. The river has a gravity bypass around its pump,
but an operating rule closes that bypass when Tank 1 falls. The rule is
written for normal operation and makes the pump outage worse.

### Demand surge, 48 hours

| Demand | Delivered | People affected |
|---|---|---|
| ×1.4 | 100.0% | 0 |
| ×1.5 | 99.9% | 0 |
| ×1.75 | 95.2% | 12,000 |
| ×2.0 | 86.9% | 67,100 |

The network absorbs a 40% surge, then degrades quickly. Failures compound: the
river main out during a ×1.5 surge leaves 27.6% of demand met, against 38.6%
with the main out alone.

## Use

```bash
pip install -e ".[dev]"
pytest

netwin scenario --network Net3 --close-pipe 233
netwin scenario --network Net3 --demand 1.5 --hours 72
netwin critical --network Net3 --top 10
netwin scenario --network path/to/your_model.inp --pump-out P1
```

```python
from netwin import twin, criticality

outcome = twin.run("Net3", hours=72, sources_out=["River"])
outcome.service              # 0.346
outcome.service_by_time      # hour by hour
outcome.people_affected

failures = criticality.single_failures("Net3")
criticality.rule_scores(failures)
```

## Limitations

- **A benchmark network, not a real utility.** Net3 is a teaching model. The
  results show what the method reports; they are not findings about any
  actual system.
- **This is the simulation core of a digital twin, not a live one.** There is
  no connection to SCADA or sensor feeds; the model does not update itself
  from measurements.
- **Failures last the whole period.** Repairs, valve isolation of a break, and
  water lost through the break itself are not modelled.
- **Population is estimated** from demand at a fixed per-person rate.
- **Operator action is not modelled.** Real operators would override rules
  such as the bypass closure described above.
- **One failure at a time** in the criticality ranking. Combinations are
  supported by the scenario engine but not searched exhaustively.

## Software this builds on

- Klise, K. A., Bynum, M., Moriarty, D., & Murray, R. (2017). A software
  framework for assessing the resilience of drinking water systems to
  disasters with an example earthquake case study. *Environmental Modelling &
  Software*, 95, 420–431. (WNTR)
- Rossman, L. A., et al. (2020). *EPANET 2.2 User Manual*. U.S. Environmental
  Protection Agency, EPA/600/R-20/133.

This project is not affiliated with or endorsed by the U.S. EPA or Sandia
National Laboratories.

## Background

The scenario engine is the simulation layer of the digital-twin approach
described in:

> Rahaman, T. (2026). Explainable AI (XAI) Digital Twin Framework for
> Predictive Failure Detection and Lifecycle Management of U.S. Drinking Water
> Treatment Infrastructure. *American Journal of Data Science and Analytics*,
> 7(6), 156–181.

## More

- [Methods note](docs/METHODS.md)
- [Runnable example](examples/quickstart.py)
- [Changelog](CHANGELOG.md)

## License

MIT. See [LICENSE](LICENSE).
