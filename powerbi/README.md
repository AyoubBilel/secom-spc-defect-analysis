# Power BI dashboard: build guide

`python run_analysis.py` writes every table below to `powerbi/data/`. Building the dashboard in
Power BI Desktop takes about 30 minutes. When it's done, save it as `powerbi/SECOM_Quality_Dashboard.pbix`
and add screenshots to `powerbi/screenshots/`.

## 1. Load the data
**Get data → Text/CSV** and load each file. Check the data types: `timestamp` = Date/Time, `date`/`period` = Date,
rates = Decimal.

| Table | Grain | Used for |
|---|---|---|
| `fact_units` | 1 row per unit | KPIs, fail trend, model predictions (`fail_probability`, `predicted_fail`, `window`) |
| `p_chart_daily` | 1 row per day | p-chart |
| `spc_points` | 1 row per unit × key sensor | I-MR charts and rule violations |
| `spc_summary` | 1 row per key sensor | control limits and violation counts |
| `capability_all_sensors` | 1 row per sensor (446) | Cp/Cpk/Pp/Ppk table |
| `defect_pareto` | 1 row per sensor with excess signals | Pareto |
| `feature_ranking` | 1 row per sensor | importance + Mann-Whitney p-values |
| `model_metrics` | 1 row per model | model comparison |
| `model_walk_forward_windows` | 1 row per model × window | skill over time |

## 2. Model view (relationships)
* `fact_units[unit_id]` 1 → * `spc_points[unit_id]`
* Create a **Date** table: `Date = CALENDAR(DATE(2008,7,19), DATE(2008,10,17))` and link it to
  `fact_units[date]` and `p_chart_daily[period]`
* Create a **Sensor** table: `Sensor = DISTINCT(capability_all_sensors[feature])` and link it to `feature` in
  `spc_points`, `spc_summary`, `capability_all_sensors`, `defect_pareto` and `feature_ranking`

## 3. DAX measures
```DAX
Units            = COUNTROWS(fact_units)
Failed Units     = SUM(fact_units[is_fail])
Fail Rate        = DIVIDE([Failed Units], [Units])
Yield            = 1 - [Fail Rate]
OOC Days         = CALCULATE(COUNTROWS(p_chart_daily), p_chart_daily[out_of_control] = TRUE())
Rule Violations  = CALCULATE(COUNTROWS(spc_points), spc_points[any_violation] = TRUE())
Violation Rate   = DIVIDE([Rule Violations], COUNTROWS(spc_points))
Avg Cpk          = AVERAGE(capability_all_sensors[cpk])
Sensors Cpk<1.33 = CALCULATE(COUNTROWS(capability_all_sensors), capability_all_sensors[cpk] < 1.33)
Capability Status =
    VAR c = SELECTEDVALUE(capability_all_sensors[cpk])
    RETURN SWITCH(TRUE(), c >= 1.33, "Capable", c >= 1, "Marginal", "Not capable")

-- model (backtest units only: window is not blank)
Scored Units     = CALCULATE([Units], NOT ISBLANK(fact_units[window]))
Flagged Units    = CALCULATE([Units], fact_units[predicted_fail] = 1)
Caught Failures  = CALCULATE([Failed Units], fact_units[predicted_fail] = 1)
Recall           = DIVIDE([Caught Failures], CALCULATE([Failed Units], NOT ISBLANK(fact_units[window])))
Precision        = DIVIDE([Caught Failures], [Flagged Units])
```

## 4. Report pages
1. **Line Overview**: cards (Units, Failed Units, Fail Rate, OOC Days); line chart of `p_chart_daily`
   with `p`, `center` and `ucl` on one axis; failed units by week (column).
2. **SPC & Capability**: sensor slicer; line chart of `spc_points[value]` by `unit_id` with `ucl`/`center`/`lcl`
   (add a scatter of the violation points in red); MR line chart; capability table with conditional
   formatting on `cpk` (red < 1, amber < 1.33, green ≥ 1.33).
3. **Root Cause**: Pareto (line-and-clustered-column chart: `pct_of_signals` columns, `cumulative_pct` line on
   the **same** 0–100% axis, top 15 with a Top N filter); bar chart of `feature_ranking[rf_importance]` top 15;
   table of `lift` and `mw_pvalue`.
4. **Failure Risk**: model comparison table (`model_metrics`); clustered column of ROC-AUC by window
   (`model_walk_forward_windows`); `fact_units` table filtered to `predicted_fail = 1`, sorted by `fail_probability`
   (the "inspect these units" list).

## 5. Theme
**View → Themes → Browse for themes** → `powerbi/secom_theme.json`. It uses a colour-blind-safe palette
with red reserved for out-of-control and failure states.
