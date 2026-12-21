# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `examples/quickstart.py`: a runnable example that needs no downloads.
- `tests/test_examples.py`: runs the example as part of the test suite.
- `docs/METHODS.md`: methods note with formulas, constants and assumptions.
- This changelog.

## [0.1.0] - 2026-12-20

Initial release.

### Added

- Pressure-driven scenario engine for EPANET models: pipe closures, pump outages, source isolation and demand scaling (`twin.py`).
- Service, people-affected and minimum-pressure measures for each scenario.
- Single-pipe-failure sweep and scoring of asset-register rules against it (`criticality.py`).
- Command line interface (`netwin scenario`, `netwin critical`).
- Net3 benchmark study with figure and result files (`experiments/run_all.py`).
- Test suite and continuous integration on Python 3.10 and 3.12.
