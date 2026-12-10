# Semiconductor Process Control & Defect Analysis (UCI SECOM)

**Quality engineering on real factory data:** statistical process control (SPC), process capability (Cp/Cpk),
root-cause analysis with a defect Pareto, and a machine-learning model that flags units likely to fail,
plus a 4-page Power BI dashboard.

`Python` · `pandas` · `scikit-learn` · `SciPy` · `matplotlib` · `Power BI` · `DAX` · `SPC` · `Six Sigma`

---

## The business problem

A semiconductor fab records **590 sensor signals** for every unit it produces. Each unit then passes or fails
an in-house functional test. Quality engineering needs to answer four questions:

1. **Is the line stable?** Is the failure rate in statistical control from day to day?
2. **Are key process variables in control and capable?** Do they stay within limits and within spec?
3. **What drives failures?** Which sensors show abnormal readings on failed units?
4. **Can we catch failures earlier?** Can the sensor data predict a unit will fail *before* final test?

## Dataset

[UCI SECOM](https://archive.ics.uci.edu/dataset/179/secom) (McCann & Johnston, 2008, CC BY 4.0).
Real data from a semiconductor manufacturing line, **1,567 units** made from **19 Jul to 17 Oct 2008**,
**590 anonymised sensors**, **104 failures (6.6%)**. The raw files are included in [`data/raw/`](data/raw/).

| Data-quality step | Result |
|---|---|
| Sensors with more than 50% missing values | 28 dropped |
| Sensors that never vary (constant) | 116 dropped |
| Sensors kept for analysis | **446** |
| Missing values overall | 4.5% (median-imputed for modelling) |

## Approach

| Step | Method |
|---|---|
| Baseline | The first 50% of production (chronological) is **Phase I**. Control limits come from its *passing* units only. The rest is **Phase II** (monitoring). |
| Line stability | **p-chart** of the daily fail rate with variable 3σ limits |
| Variable control | **I-MR charts** (σ = MR̄ / d₂) with the 4 **Western Electric rules** |
| Capability | **Cp / Cpk** (within σ) and **Pp / Ppk** (overall σ) on Phase II |
| Root cause | Random-forest importance + Mann-Whitney U tests + **defect Pareto** of out-of-control signals |
| Prediction | Logistic regression, random forest and gradient boosting, all class-balanced. Tested with a **walk-forward backtest** (retrain on all past data, predict the next production window). |

## Key results

### 1. The line is mostly in control, with 5 special-cause days
Average fail rate **p̄ = 6.6%**. **5 of 86 production days** fall above the upper control limit. All of them
are in July and August, which points to early-period special causes worth investigating.

![p-chart](reports/figures/01_p_chart_fail_rate.png)

### 2. Root-cause shortlist and control charts
A class-balanced random forest ranks the sensors that best separate failed units.
The top 6 are **F059, F519, F247, F341, F205, F033**.

![importance](reports/figures/02_root_cause_importance.png)

The I-MR chart for the top sensor, **F059**, shows a **clear process shift** about a third of the way into
production. The process becomes much tighter and its mean moves down. Against the Phase I limits, 77% of
Phase II points break a Western Electric rule, mostly *8 points in a row on one side of the center line*.
This is the classic signature of a sustained shift. The control limits should be recalculated after an
engineering review confirms the new level.

![I-MR](reports/figures/03_imr_chart_top_sensor.png)
![I-MR grid](reports/figures/04_imr_charts_key_sensors.png)

### 3. Capability: good within-process spread, but drift costs it
SECOM publishes no engineering specifications because it is anonymised. So **proxy spec limits** are set at the
Phase I mean ± 4σ (see *Assumptions*). Against them:

| Sensor | Cp | Cpk | Pp | Ppk |
|---|---|---|---|---|
| F059 | 3.06 | 2.44 | 2.72 | 2.17 |
| F519 | 2.38 | 2.05 | 1.02 | **0.88** |
| F247 | 2.76 | 2.35 | 1.52 | 1.29 |
| F341 | 2.21 | 1.94 | 1.00 | **0.88** |
| F205 | 2.21 | 1.94 | 1.00 | **0.88** |
| F033 | 1.73 | 1.59 | 0.97 | **0.82** |

**Cpk is far above Ppk** for 5 of the 6 key sensors. Short-term variation is capable, but occasional excursions
and drift make the long-term process *not* capable (Ppk < 1.33). The fix is process **stability**, through SPC
reaction plans, rather than a redesign. Across all 446 sensors, **234 have Cpk < 1.33** and 92 have Cpk < 1.

![capability](reports/figures/05_capability_key_sensors.png)

### 4. Defect Pareto: failures are multi-causal
For each sensor, I counted the failed units with an out-of-control reading **beyond what passing units would
produce** (excess signals). Noisy sensors that flag every unit therefore don't dominate the ranking.
**237 sensors** show excess signals. The top 15 explain only 24%, and 80% needs about 106 sensors.
**There is no single "vital few" root cause.** Failures come from many small excursions. This is why a
**multivariate model** is a better next step than single-sensor alarms. The sharpest single signals are
**F038, F065 and F431**: failed units trip them **3–5× more often** than passing units.

![pareto](reports/figures/06_defect_pareto.png)

### 5. Failure prediction: an honest backtest
| Model | Shuffled CV ROC-AUC | **Walk-forward ROC-AUC** | Walk-forward PR-AUC (base rate 4.7%) |
|---|---|---|---|
| **Random forest** | 0.76 | **0.64** | **0.14 (3.1× random)** |
| Logistic regression | 0.61 | 0.63 | 0.12 |
| Gradient boosting | 0.72 | 0.58 | 0.12 |

* **Shuffled cross-validation is over-optimistic by about 0.12 AUC.** It lets the model "see the future". The
  walk-forward backtest retrains on past production and predicts the next window, the way the model would run on a real line.
* On the second half of production, the random forest **flags 9% of units and catches 27% of failures**.
  Its precision is **14%, three times the 4.7% base rate**. That is useful for targeted extra inspection, but not
  enough to replace final test.
* Performance changes by window. When the fail rate **jumped to 10% (29 Sep–6 Oct)**, the models fell to near
  chance. That new failure mode had not been seen in training. **Process drift is the main limit on prediction**,
  which matches the SPC findings. In production, the model needs regular retraining and drift monitoring.

![ROC/PR](reports/figures/07_roc_pr_curves.png)
![windows](reports/figures/08_walk_forward_windows.png)
![confusion](reports/figures/09_confusion_matrix.png)

## Recommendations
1. **Investigate the 5 out-of-control days** in the p-chart (July–August) for assignable causes: tool, lot, or shift.
2. **Re-baseline F059** after confirming its process shift is intended, then monitor it with I-MR and Western Electric rules.
3. **Prioritise stability over capability.** Cpk ≫ Ppk means excursions, not spread, drive non-conformance.
4. **Use the model for risk-based extra inspection** of the top ~10% riskiest units. Retrain it weekly and add
   drift alarms, because failure modes change over time.

## Power BI dashboard
A 4-page dashboard: **[`powerbi/SECOM_Quality_Dashboard.pbix`](powerbi/SECOM_Quality_Dashboard.pbix)**.
It is built **as code**: [`powerbi/build_pbip.py`](powerbi/build_pbip.py) generates the semantic model (TMDL + DAX
measures) and the report pages (PBIR). Details are in [`powerbi/README.md`](powerbi/README.md).

![Power BI: line overview](powerbi/screenshots/1_line_overview.jpg)
![Power BI: SPC & capability](powerbi/screenshots/2_spc_capability.jpg)
![Power BI: root cause](powerbi/screenshots/3_root_cause.jpg)
![Power BI: failure risk](powerbi/screenshots/4_failure_risk.jpg)

## Project structure
```
├── data/raw/                 UCI SECOM files (secom.data, secom_labels.data, secom.names)
├── src/
│   ├── data.py               loading, time-ordering, cleaning, Phase I/II split
│   ├── spc.py                I-MR, Western Electric rules, p-chart, Cp/Cpk/Pp/Ppk
│   ├── rootcause.py          OOC signals, defect Pareto, univariate tests, RF importance
│   ├── model.py              models, CV, walk-forward backtest, threshold tuning
│   ├── figures.py            report charts
│   └── powerbi_export.py     dashboard-ready tables
├── notebooks/secom_quality_analysis.ipynb   guided walkthrough
├── run_analysis.py           runs the whole pipeline
├── reports/                  figures/ + summary.json
└── powerbi/
    ├── SECOM_Quality_Dashboard.pbix   finished dashboard
    ├── build_pbip.py          generates the dashboard (TMDL model + PBIR report) from code
    ├── pbip/                  generated Power BI Project source
    ├── data/                  tables the dashboard loads
    └── screenshots/
```

## How to run
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python run_analysis.py           # about 3 minutes; regenerates figures, summary and Power BI tables
```

## Assumptions & limitations
* **Proxy specifications.** Sensor names, units and specs are anonymised. LSL/USL = Phase I passing-unit mean ± 4σ
  (within). The capability indices therefore measure performance *relative to the line's own good baseline*,
  not to real engineering specs.
* **Normality.** Cp/Cpk assume roughly normal data. Several sensors are skewed, so read Pp/Ppk and observed PPM alongside them.
* **Small failure count.** Only 104 failures exist, and about 37 fall in the backtest period, so the model metrics carry wide uncertainty.
* **Data cleaning** (missing or constant sensors) uses no labels, so it is applied to the full dataset.

## Data citation
McCann, M. & Johnston, A. (2008). *SECOM* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C54305
