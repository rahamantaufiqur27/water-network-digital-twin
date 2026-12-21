# Methods note

This note records what the code computes, with the constants it uses and
where they live. Results are in the README.

## 1. Hydraulic model

`twin.load` opens an EPANET model through WNTR and sets it up for
pressure-dependent demand:

| Setting | Value | Where |
|---|---|---|
| Demand model | `PDD` (pressure-dependent) | `twin.load` |
| Required pressure, P_req | 21.1 m (30 psi) | `twin.REQUIRED_PRESSURE_M` |
| Minimum pressure, P_min | 0.0 m | `twin.MINIMUM_PRESSURE_M` |
| Simulated period | 48 h by default | `hours` argument |

Under pressure-dependent demand a junction with requested demand D receives

    d = D                                      if P >= P_req
    d = D * sqrt((P - P_min) / (P_req - P_min))  if P_min < P < P_req
    d = 0                                      if P <= P_min

where P is the pressure at the junction. This is WNTR's standard
pressure-demand relation; the exponent of one half is its default.

### Choice of solver

`twin.simulate` uses `wntr.sim.WNTRSimulator`. The EPANET engine was tried
first and rejected: with both reservoirs of Net3 isolated it reported 99.8%
of demand delivered for 168 hours while every tank sat at its minimum level
from hour twelve. The WNTR solver delivers nothing once storage is exhausted.
`tests/test_netwin.py::test_cutting_every_source_empties_the_system` checks
this.

## 2. Measures

For junctions with non-zero demand, over all reporting steps t:

- **Service**: S = sum(d) / sum(D), delivered volume over requested volume
  (`Outcome.service`). Delivered demand is clipped to the range [0, D].
- **Service by time**: the same ratio at each step (`Outcome.service_by_time`).
- **Service by node**: the same ratio per junction over the period.
- **People affected**: population at junctions whose service is below
  `twin.AFFECTED_BELOW` = 0.95.
- **Minimum pressure**: the lowest pressure at any demand junction at any step.

Population comes from `wntr.metrics.population`, which divides each
junction's average demand by 200 gallons per person per day. Because it is
derived from demand, `twin.run` computes it before any demand scaling and
passes it to `simulate`; otherwise doubling demand would double the
population.

An unsolvable scenario is returned with service 0 and `solved=False`.

## 3. Scenarios

All are applied to a fresh model (`twin.run`):

- `close_pipe`: sets the pipe's initial status to closed for the period.
- `link_out` / `pump_out`: first removes every control whose text names the
  link (matched as `PUMP|PIPE|VALVE|LINK <name>`), then closes it. Without
  this a timer or tank-level control reopens the link during the run.
- `source_out`: closes every link attached to a reservoir. From the
  reservoir it also steps to a neighbouring junction with at most three
  links and closes those, so that a bypass pipe sharing the pump's inlet node
  is closed with the pump.
- `scale_demand`: multiplies every base demand by a factor.

## 4. Criticality

`criticality.single_failures` closes each pipe in turn and records the
service lost, 1 - S. `criticality.pipe_attributes` supplies, for each pipe:

- diameter and length from the model;
- mean absolute flow over the baseline run;
- whether it is a **bridge**: an edge whose removal disconnects the
  undirected graph of the network (`networkx.bridges`).

`criticality.rule_scores` compares four rankings with the simulated one:
diameter, mean flow, and each of these with bridges placed first. A pipe
counts as damaging when its loss exceeds `material` = 0.001. For each rule it
reports how many of the `top` most damaging pipes are in the rule's own top
`top`, and the Spearman rank correlation with simulated loss over all pipes.

## 5. Assumptions and failure modes

- A failure lasts the whole period. There is no repair, no isolation by
  valves, and no water lost through a break.
- Controls other than those naming a failed link stay active. A rule written
  for normal operation can make an outage worse, as the Net3 bypass rule
  does.
- `source_out` identifies the pump station by a degree threshold. A
  reservoir connected through a longer chain of junctions would need its
  links listed explicitly with `closed_pipes` and `pumps_out`.
- The bridge test treats the network as undirected and ignores pipe
  capacity: a looped pipe whose alternative route is too small is not a
  bridge but can still be critical.
- Rule scores with many tied values (for example several pipes of the same
  diameter) depend on the order in which ties are broken.
- Water quality (age, chlorine residual) is not simulated.
