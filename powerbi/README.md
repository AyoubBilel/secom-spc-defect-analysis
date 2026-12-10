# Power BI dashboard

**[`SECOM_Quality_Dashboard.pbix`](SECOM_Quality_Dashboard.pbix)** is the finished 4-page dashboard, with the
data already loaded. Open it in Power BI Desktop.

The dashboard is also kept **as code**. [`build_pbip.py`](build_pbip.py) generates the whole report from Python:
the TMDL semantic model, the DAX measures and the PBIR report pages. The generated project is in [`pbip/`](pbip/),
which is the git-friendly Power BI Project (PBIP) format.

## Pages
| Page | What it shows |
|---|---|
| **1. Line Overview** | KPI cards (units, failures, fail rate, yield, out-of-control days, sensors with Cpk < 1.33), the daily **p-chart** with its 3σ limit, fail rate by phase, and the capability status of all 446 sensors |
| **2. SPC & Capability** | Sensor selector; **I-chart** with UCL/CL/LCL and points beyond 3σ in red; **MR chart**; Cp/Cpk/Ppk of the 6 key sensors |
| **3. Root Cause** | **Defect Pareto** of excess out-of-control signals (bars and cumulative % on one axis), random-forest importance, and a lift table |
| **4. Failure Risk** | Walk-forward backtest KPIs (recall, precision, 3.0× lift), ROC-AUC per production window, model comparison, and the list of units flagged for inspection |

![Line overview](screenshots/1_line_overview.jpg)
![SPC & capability](screenshots/2_spc_capability.jpg)
![Root cause](screenshots/3_root_cause.jpg)
![Failure risk](screenshots/4_failure_risk.jpg)

## Data model
Nine tables are loaded from the CSV files in [`data/`](data/), which `python run_analysis.py` writes.
They are read through one Power Query parameter, **`DataFolder`**.

| Table | Grain |
|---|---|
| `fact_units` | 1 row per unit, with the walk-forward prediction (`fail_probability`, `predicted_fail`) |
| `p_chart_daily` | 1 row per production day |
| `spc_points` | 1 row per unit × key sensor (I-MR values, limits, Western Electric rule flags) |
| `key_sensors` | 1 row per key sensor (limits, rule counts, Cp/Cpk/Pp/Ppk). Filters `spc_points` |
| `capability_all_sensors` | 1 row per sensor (446), with `cpk_status` |
| `defect_pareto`, `feature_ranking` | 1 row per sensor |
| `model_metrics`, `model_walk_forward_windows` | 1 row per model / model × window |

Key DAX measures: `Fail Rate`, `Yield`, `OOC Days`, `Daily Fail Rate`, `UCL (p)`, `Reading`, `Upper Control Limit`,
`Beyond 3 Sigma`, `Cpk Index`, `Ppk Index`, `Share of Excess Signals`, `Cumulative %`, `Model Recall`,
`Model Precision` and `Precision Lift`. The SPC measures follow the sensor slicer and default to F059 when no
sensor is selected. All measures are defined in [`build_pbip.py`](build_pbip.py).

## Refresh with new data
1. Run `python run_analysis.py` from the repo root.
2. In Power BI Desktop: **Transform data → Edit parameters**. Set `DataFolder` to the full path of this repo's
   `powerbi\data\` folder, ending with `\`, then click **Refresh**.

## Rebuild the report from code
```bash
python powerbi/build_pbip.py powerbi/pbip
```
Then open `powerbi/pbip/SECOM_Quality.pbip` in Power BI Desktop and click **Refresh**. Power BI Desktop needs
the PBIP and TMDL preview features enabled: **Options → Preview features**. Recent versions enable them by default.

> **Windows tip:** keep the repo in a short path such as `C:\Users\<you>\Documents\secom-spc-defect-analysis`.
> PBIP projects have deep folder trees and can exceed Windows' 260-character path limit.

## Theme
[`secom_theme.json`](secom_theme.json) is a colour-blind-safe palette with red reserved for out-of-control and failure states.
It is already applied to the dashboard.
