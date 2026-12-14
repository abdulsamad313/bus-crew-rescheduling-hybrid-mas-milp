# Price-coordinated driver agents for real-time bus driver rescheduling

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25169867.svg)](https://doi.org/10.5281/zenodo.25169867)

Archived release v4.0: https://doi.org/10.5281/zenodo.25169867

Code, instances and raw results for the paper *Price-coordinated driver agents for real-time bus driver
rescheduling under simultaneous disruptions* by Abdul Samad Shibghatullah, Tillal Eldabi and Samer Muthana Sarsam
(submitted to *Public Transport*). This is version 4 of the code (revision 4, December 2026).

## Changes in version 4

- Relaxed bound for incomplete pricing (`methods.relaxed_rc`, Eq. (7) of the paper): an agent whose search reaches the
  node limit reports an over-estimate of its best reduced cost from a weighted interval scheduling problem with a
  driving-time capacity, so every round gives a valid (weaker) bound; HYB-PG reports it as `bound_any`/`ub_legs_any`.
- The readiness margin is a parameter (`disrupt.READY`).
- CG-DDS-F prices every task, including tasks with zero or negative dual value, and reports a bound for recomposition
  within its final core when column generation converges (`rec_ub_core`); CG-DDS-F-WS applies its time limit after HYB-PG.
- New experiments (`run4.py`): HYB-PG rerun with the relaxed bound, the 10-s budget on the main machine, readiness
  margins of 2, 10 and 15 min, CG-DDS-F and CG-DDS-F-WS, 15 further seeds on four instances, and the second BDSP
  instance of each size group.
- Analysis (`analysis4.py`) with a bootstrap stratified by data source; manuscript builder writes the display equations
  as Word equation objects.

## Changes in version 3

- Exact agent pricing (`methods._price_agent`, `model.bundle_status`): candidate trips now include trips that an agent
  can take only together with another recoverable trip, and partial bundles are pruned only when no later trip can
  repair them (Proposition 2 of the paper). Version 2 missed such bundles, which made its bound invalid in a few
  scenarios; `validate_pricing.py` checks the search against exhaustive enumeration.
- The HYB-PG run reports a certificate class and flags any scenario whose solution value exceeds its bound
  (`bound_violation`); none occurs in version 3.
- CG-DDS prices with the same search and node budget (20,000) as HYB-PG; CG-DDS-WS warm-starts it from HYB-PG.
- The compact model is named P-MILP (pairwise-conflict MILP).
- New experiments: CG-DDS-WS time limits, HYB-PG parameters and time budget, reserve pool, tightened duties, Rapid KL
  travel times, and drivers who return after lateness, delay or unavailability.
- Analysis with pooled and scenario-mean recovery rates and instance-clustered statistics.

## Contents

| Path | What it is |
|---|---|
| `code/model.py` | Trips, duties, labour rules R1–R4, bundle status for the exact search, planned schedule |
| `code/instances.py` | Loaders for the BDSP benchmark and the Rapid Bus KL GTFS feed |
| `code/disrupt.py` | Scenario generator (designs A and B) |
| `code/methods.py` | CRSMAS-MR, P-MILP, HYB-S, HYB-PG, CG-DDS, CG-DDS-WS, CG-DDS-F and CG-DDS-F-WS |
| `code/run3.py`, `code/run4.py` | Experiment runners (revision 3 and 4 experiments): `python run4.py EXPERIMENT SHARD NSHARDS OUT.csv` |
| `code/validate_pricing.py` | Exhaustive check of the agent pricing search on the small instances |
| `code/dutystats.py` | Planned-duty statistics and lead times of recoverable trips |
| `code/analysis4.py` | Tables, statistics and `summary4.json` |
| `code/figures4.py` | Figures 1–5 |
| `code/pt4_*.js`, `code/build_pt4.js`, `code/make_pt4.sh` | Builds the manuscript from `summary4.json` and the figures (Node.js with `docx`) |
| `data/gtfs/` | Archived Rapid Bus KL GTFS feed (data.gov.my, CC BY 4.0, downloaded 14 Nov 2026) |
| `results/base_*.csv` | Designs A and B, one row per scenario and method |
| `results/*_dev.csv` | Robustness experiments and their reference runs (second machine, see the paper, Section 6.7) |
| `results/cgtl_*.csv` | CG-DDS-WS with 60-s and 120-s limits |
| `results/hpg_*.csv`, `budget_*.csv`, `delta_*.csv`, `cgf_*.csv`, `seeds_*.csv`, `inst2_*.csv` | Revision-4 experiments (main machine) |
| `archive_v1/` | Code and results of the first submission (version 1), kept for reference |
| `results/pricing_validation.csv` | Result of `validate_pricing.py` |
| `results/duty_stats.csv`, `results/lead.json` | Planned-duty statistics and lead times of recoverable trips |

The BDSP benchmark is not redistributed: download `collection.tar.gz` from
https://tommanmaz.github.io/bdsp.html and unpack it into `data/bdsp/`.

## Reproducing

Python 3.10 or later with numpy, pandas and scipy (HiGHS is used through `scipy.optimize`).

```
python code/run3.py base 0 2 results/base_0.csv
python code/run3.py base 1 2 results/base_1.csv
python code/run3.py cgtl 0 2 results/cgtl_0.csv      # and shard 1
python code/run3.py devbase 0 1 results/devbase_dev.csv
python code/run3.py sens 0 1 results/sens_dev.csv     # likewise reserve, budget, avail, tight, travel
python code/validate_pricing.py results/pricing_validation.csv
python code/dutystats.py results
for E in hpg budget delta cgf seeds inst2; do python code/run4.py $E 0 2 results/${E}_0.csv; python code/run4.py $E 1 2 results/${E}_1.csv; done
python code/analysis4.py results
python code/figures4.py results
sh code/make_pt4.sh results out
```

The main runs were made on one core of a two-core virtual machine with 7 GB of memory (Python 3.13.18,
SciPy 1.18.1), two scenarios at a time; the robustness experiments on a four-core virtual machine
(Python 3.10.12, SciPy 1.15.3). Computation times depend on the machine.

## Licence

MIT for the code. The GTFS feed is published by the Government of Malaysia under CC BY 4.0.
