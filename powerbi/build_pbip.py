"""Generate the SECOM Power BI project (PBIP: TMDL semantic model + PBIR report) from code.

    python powerbi/build_pbip.py <output_dir> [data_folder]

Open <output_dir>/SECOM_Quality.pbip in Power BI Desktop and click Refresh.
`data_folder` defaults to this repo's powerbi/data folder (it becomes the DataFolder parameter).
"""
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pandas as pd



def long_path(p: Path) -> Path:
    """Windows extended-length path, so deep folders don't hit the 260-character limit."""
    p = Path(p).resolve()
    prefix = "\\\\?\\"
    return Path(prefix + str(p)) if os.name == "nt" and not str(p).startswith(prefix) else p


HERE = long_path(Path(__file__).parent)
NAME = "SECOM_Quality"
BASE_THEME = "Fluent2-CY26SU11"
RV = {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}
VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"

BLUE, ORANGE, AQUA, RED, GREY, INK = "#257de0", "#f47230", "#00b894", "#dc3c3d", "#666666", "#191919"

TABLES = ["fact_units", "p_chart_daily", "spc_points", "key_sensors", "capability_all_sensors",
          "defect_pareto", "feature_ranking", "model_metrics", "model_walk_forward_windows"]
DATETIME_COLS = {"timestamp", "start", "end"}
DATE_COLS = {"date", "period"}

# --- measures: table -> [(name, DAX, format)] ---------------------------------
KEY = "VAR f = IF(HASONEVALUE(key_sensors[feature]), VALUES(key_sensors[feature]), \"F059\") RETURN "
MEASURES = {
    "fact_units": [
        ("Total Units", "COUNTROWS(fact_units)", "#,0"),
        ("Failed Units", "SUM(fact_units[is_fail])", "#,0"),
        ("Fail Rate", "DIVIDE([Failed Units], [Total Units])", "0.0%"),
        ("Yield", "1 - [Fail Rate]", "0.0%"),
        ("Scored Units", "CALCULATE([Total Units], NOT ISBLANK(fact_units[window]))", "#,0"),
        ("Flagged Units", "CALCULATE([Total Units], fact_units[predicted_fail] = 1)", "#,0"),
        ("Caught Failures", "CALCULATE([Failed Units], fact_units[predicted_fail] = 1)", "#,0"),
        ("Model Recall", "DIVIDE([Caught Failures], CALCULATE([Failed Units], NOT ISBLANK(fact_units[window])))", "0.0%"),
        ("Model Precision", "DIVIDE([Caught Failures], [Flagged Units])", "0.0%"),
        ("Backtest Fail Rate", "CALCULATE([Fail Rate], NOT ISBLANK(fact_units[window]))", "0.0%"),
        ("Precision Lift", "DIVIDE([Model Precision], [Backtest Fail Rate])", "0.0\"x\""),
        ("Risk Score", "CALCULATE(MAX(fact_units[fail_probability]), fact_units[predicted_fail] = 1)", "0.000"),
    ],
    "p_chart_daily": [
        ("Daily Fail Rate", "DIVIDE(SUM(p_chart_daily[fails]), SUM(p_chart_daily[units]))", "0.0%"),
        ("p-bar", "MAX(p_chart_daily[center])", "0.0%"),
        ("UCL (p)", "MAX(p_chart_daily[ucl])", "0.0%"),
        ("OOC Days", "CALCULATE(COUNTROWS(p_chart_daily), p_chart_daily[out_of_control] = TRUE())", "#,0"),
        ("Production Days", "COUNTROWS(p_chart_daily)", "#,0"),
    ],
    "spc_points": [
        ("Reading", KEY + "CALCULATE(AVERAGE(spc_points[value]), spc_points[feature] = f)", "0.000"),
        ("Upper Control Limit", KEY + "CALCULATE(MAX(spc_points[ucl]), spc_points[feature] = f)", "0.000"),
        ("Center Line", KEY + "CALCULATE(MAX(spc_points[center]), spc_points[feature] = f)", "0.000"),
        ("Lower Control Limit", KEY + "CALCULATE(MAX(spc_points[lcl]), spc_points[feature] = f)", "0.000"),
        ("Beyond 3 Sigma", KEY + "CALCULATE(AVERAGE(spc_points[value]), spc_points[feature] = f, spc_points[rule1_beyond_3sigma] = TRUE())", "0.000"),
        ("Moving Range", KEY + "CALCULATE(AVERAGE(spc_points[mr]), spc_points[feature] = f)", "0.000"),
        ("MR UCL", KEY + "CALCULATE(MAX(spc_points[mr_ucl]), spc_points[feature] = f)", "0.000"),
        ("MR-bar", KEY + "CALCULATE(MAX(spc_points[mr_bar]), spc_points[feature] = f)", "0.000"),
        ("Selected Sensor", KEY + "f", ""),
        ("Violation Rate (Phase II)", KEY + "CALCULATE(DIVIDE(COUNTROWS(FILTER(spc_points, spc_points[any_violation])), COUNTROWS(spc_points)), spc_points[feature] = f, spc_points[phase] = \"Phase II (monitoring)\")", "0.0%"),
    ],
    "key_sensors": [
        ("Cp Index", KEY + "CALCULATE(AVERAGE(key_sensors[cp]), key_sensors[feature] = f)", "0.00"),
        ("Cpk Index", KEY + "CALCULATE(AVERAGE(key_sensors[cpk]), key_sensors[feature] = f)", "0.00"),
        ("Pp Index", KEY + "CALCULATE(AVERAGE(key_sensors[pp]), key_sensors[feature] = f)", "0.00"),
        ("Ppk Index", KEY + "CALCULATE(AVERAGE(key_sensors[ppk]), key_sensors[feature] = f)", "0.00"),
        ("Observed PPM", "AVERAGE(key_sensors[ppm_observed])", "#,0"),
    ],
    "capability_all_sensors": [
        ("Sensors", "COUNTROWS(capability_all_sensors)", "#,0"),
        ("Sensors Not Capable", "CALCULATE([Sensors], capability_all_sensors[cpk] < 1.33)", "#,0"),
        ("Median Cpk", "MEDIAN(capability_all_sensors[cpk])", "0.00"),
    ],
    "defect_pareto": [
        ("Share of Excess Signals", "CALCULATE(SUM(defect_pareto[pct_of_signals]) / 100, defect_pareto[rank] <= 15)", "0.0%"),
        ("Cumulative %", "CALCULATE(MAX(defect_pareto[cumulative_pct]) / 100, defect_pareto[rank] <= 15)", "0%"),
        ("Excess Signals", "CALCULATE(SUM(defect_pareto[excess_signals]), defect_pareto[rank] <= 15)", "0.0"),
        ("Failed Units with Signal", "CALCULATE(SUM(defect_pareto[failed_units_with_signal]), defect_pareto[rank] <= 15)", "#,0"),
        ("Signal Lift", "CALCULATE(MAX(defect_pareto[lift]), defect_pareto[rank] <= 15)", "0.00\"x\""),
    ],
    "feature_ranking": [
        ("Importance", "CALCULATE(SUM(feature_ranking[rf_importance]), feature_ranking[importance_rank] <= 15)", "0.000"),
    ],
    "model_walk_forward_windows": [
        ("Window ROC-AUC", "AVERAGE(model_walk_forward_windows[roc_auc])", "0.00"),
        ("Window Fail Rate", "DIVIDE(SUM(model_walk_forward_windows[fails]), SUM(model_walk_forward_windows[units]))", "0.0%"),
    ],
    "model_metrics": [
        ("Shuffled CV ROC-AUC", "AVERAGE(model_metrics[cv_roc_auc])", "0.00"),
        ("Walk-forward ROC-AUC", "AVERAGE(model_metrics[wf_mean_roc_auc])", "0.00"),
        ("Walk-forward PR-AUC", "AVERAGE(model_metrics[wf_mean_pr_auc])", "0.000"),
        ("Recall Rate", "AVERAGE(model_metrics[recall])", "0.0%"),
        ("Precision Rate", "AVERAGE(model_metrics[precision])", "0.0%"),
        ("Units Flagged %", "AVERAGE(model_metrics[flagged_pct]) / 100", "0.0%"),
    ],
}


def tag():
    return str(uuid.uuid4())


def q(name):  # TMDL object name quoting
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


# --- semantic model -----------------------------------------------------------
def column_types(df):
    out = {}
    for c in df.columns:
        if c in DATETIME_COLS:
            out[c] = ("dateTime", "type datetime", "General Date")
        elif c in DATE_COLS:
            out[c] = ("dateTime", "type date", "Short Date")
        elif pd.api.types.is_bool_dtype(df[c]):
            out[c] = ("boolean", "type logical", None)
        elif pd.api.types.is_integer_dtype(df[c]):
            out[c] = ("int64", "Int64.Type", "0")
        elif pd.api.types.is_float_dtype(df[c]):
            out[c] = ("double", "type number", None)
        else:
            out[c] = ("string", "type text", None)
    return out


def table_tmdl(name, df):
    types = column_types(df)
    L = [f"table {name}", f"\tlineageTag: {tag()}", ""]
    for m, dax, fmt in MEASURES.get(name, []):
        L.append(f"\tmeasure {q(m)} = {dax}")
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tlineageTag: {tag()}", ""]
    for c, (dt, _, fmt) in types.items():
        L += [f"\tcolumn {q(c)}", f"\t\tdataType: {dt}"]
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tlineageTag: {tag()}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}",
              "", "\t\tannotation SummarizationSetBy = User", ""]
    typed = ", ".join(f'{{"{c}", {mt}}}' for c, (_, mt, _) in types.items())
    L += [f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource =",
          "\t\t\t\tlet",
          f'\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "{name}.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
          "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
          f'\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{typed}}}, "en-US")',
          "\t\t\t\tin",
          "\t\t\t\t    Typed", "", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(L)


def check_names(frames):
    cols = {c.lower() for df in frames.values() for c in df.columns}
    names = [m.lower() for ms in MEASURES.values() for m, _, _ in ms]
    clash = sorted(set(names) & cols) + sorted({n for n in names if names.count(n) > 1})
    assert not clash, f"measure names clash with columns or each other: {clash}"


def build_model(out, tpl_model, data_folder):
    sm = out / f"{NAME}.SemanticModel"
    d = sm / "definition"
    (d / "tables").mkdir(parents=True, exist_ok=True)
    shutil.copy(tpl_model / "definition.pbism", sm / "definition.pbism")
    shutil.copytree(tpl_model / "definition" / "cultures", d / "cultures", dirs_exist_ok=True)
    shutil.copy(tpl_model / "definition" / "database.tmdl", d / "database.tmdl")
    culture = next((d / "cultures").glob("*.tmdl")).stem
    (d / "model.tmdl").write_text("\n".join([
        "model Model", f"\tculture: {culture}", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        f"\tsourceQueryCulture: {culture}", "\tvalueFilterBehavior: independent", "\tdataAccessOptions",
        "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        'annotation PBI_QueryOrder = ["DataFolder",' + ",".join(f'"{t}"' for t in TABLES) + "]", "",
        'annotation PBI_ProTooling = ["DevMode"]', "",
        *[f"ref table {t}" for t in TABLES], "", f"ref cultureInfo {culture}", ""]), encoding="utf-8")
    folder = str(Path(data_folder).resolve()).replace("\\\\?\\", "").rstrip("\\/") + "\\"
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {tag()}\n\n\tannotation PBI_ResultType = Text\n", encoding="utf-8")
    frames = {t: pd.read_csv(long_path(data_folder) / f"{t}.csv", nrows=2000) for t in TABLES}
    check_names(frames)
    for t, df in frames.items():
        (d / "tables" / f"{t}.tmdl").write_text(table_tmdl(t, df), encoding="utf-8")
    (d / "relationships.tmdl").write_text(
        f"relationship {tag()}\n\tfromColumn: spc_points.feature\n\ttoColumn: key_sensors.feature\n", encoding="utf-8")
    shutil.copy(tpl_model / ".platform", sm / ".platform") if (tpl_model / ".platform").exists() else None


# --- report visuals -----------------------------------------------------------
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def s(text):
    return lit("'" + text.replace("'", "''") + "'")


def color(hex_):
    return {"solid": {"color": lit(f"'{hex_}'")}}


def C(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def M(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field):
    k = "Column" if "Column" in field else "Measure"
    e, p = field[k]["Expression"]["SourceRef"]["Entity"], field[k]["Property"]
    return {"field": field, "queryRef": f"{e}.{p}", "nativeQueryRef": p}


def qref(field):
    return proj(field)["queryRef"]


class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vtype, x, y, w, h, roles=None, title=None, objects=None, sort=None, extra=None):
        v = {"visualType": vtype}
        if vtype == "tableEx":
            objects = {**(objects or {}), "total": [{"properties": {"totals": lit("false")}}]}
        if roles is not None:
            v["query"] = {"queryState": {r: {"projections": [proj(f) for f in fs]} for r, fs in roles.items()}}
            if sort:
                field, direction = sort
                v["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": direction}],
                                                "isDefaultSort": False}
        if objects:
            v["objects"] = objects
        vco = {"title": [{"properties": {"show": lit("true" if title else "false"),
                                         **({"text": s(title)} if title else {})}}],
               "subTitle": [{"properties": {"show": lit("false")}}]}
        if extra:
            vco.update(extra)
        v["visualContainerObjects"] = vco
        v["drillFilterOtherVisuals"] = True
        self.visuals.append({"$schema": VC_SCHEMA, "name": f"{self.name}v{len(self.visuals):02d}",
                             "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "height": h,
                                          "width": w, "tabOrder": len(self.visuals) * 1000},
                             "visual": v})

    def text(self, x, y, w, h, title, subtitle=None):
        paras = [{"textRuns": [{"value": title, "textStyle": {"fontWeight": "bold", "fontSize": "20pt",
                                                              "color": INK}}]}]
        if subtitle:
            paras.append({"textRuns": [{"value": subtitle, "textStyle": {"fontSize": "11pt", "color": GREY}}]})
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]})

    def card(self, x, y, w, h, measure, label):
        self.add("card", x, y, w, h, {"Values": [measure]}, title=None, objects={
            "labels": [{"properties": {"fontSize": lit("20D"), "color": color(INK)}}],
            "categoryLabels": [{"properties": {"show": lit("false")}}]},
            extra={"title": [{"properties": {"show": lit("true"), "text": s(label), "fontSize": lit("10D")}}]})


def series_styles(styles):
    """styles: list of (field, color, line_style, width, show_marker)."""
    dp, ls = [], []
    for f, col, style, width, marker in styles:
        sel = {"metadata": qref(f)}
        dp.append({"properties": {"fill": color(col)}, "selector": sel})
        ls.append({"properties": {"lineStyle": s(style), "strokeWidth": lit(f"{width}L"),
                                  "showMarker": lit("true" if marker else "false"),
                                  **({"markerSize": lit("5D")} if marker else {})}, "selector": sel})
    return {"dataPoint": dp, "lineStyles": ls}


def build_pages():
    fu, pc, sp, ks = "fact_units", "p_chart_daily", "spc_points", "key_sensors"
    cap, par, fr, mm, wf = ("capability_all_sensors", "defect_pareto", "feature_ranking", "model_metrics",
                            "model_walk_forward_windows")
    pages = []

    p = Page("p1", "Line Overview")
    p.text(24, 12, 1232, 70, "SECOM semiconductor line: quality overview",
           "1,567 units · 590 sensors · 19 Jul – 17 Oct 2008 · UCI SECOM dataset")
    for i, (m, lab) in enumerate([("Total Units", "Units produced"), ("Failed Units", "Failed units"),
                                  ("Fail Rate", "Fail rate"), ("Yield", "First-pass yield")]):
        p.card(24 + i * 214, 96, 200, 100, M(fu, m), lab)
    p.card(24 + 4 * 214, 96, 200, 100, M(pc, "OOC Days"), "Out-of-control days")
    p.card(24 + 5 * 214, 96, 162, 100, M(cap, "Sensors Not Capable"), "Sensors Cpk < 1.33")
    p.add("lineChart", 24, 212, 820, 490, {"Category": [C(pc, "period")],
                                          "Y": [M(pc, "Daily Fail Rate"), M(pc, "UCL (p)"), M(pc, "p-bar")]},
          title="p-chart: daily fail rate vs 3-sigma control limit",
          objects={**series_styles([(M(pc, "Daily Fail Rate"), BLUE, "solid", 2, True),
                                    (M(pc, "UCL (p)"), GREY, "dashed", 1, False),
                                    (M(pc, "p-bar"), INK, "solid", 1, False)]),
                   "legend": [{"properties": {"show": lit("true"), "position": s("Top")}}]},
          sort=(C(pc, "period"), "Ascending"))
    p.add("clusteredColumnChart", 860, 212, 396, 240, {"Category": [C(fu, "phase")], "Y": [M(fu, "Fail Rate")]},
          title="Fail rate: baseline vs monitoring phase",
          objects={"dataPoint": [{"properties": {"fill": color(BLUE)}}],
                   "labels": [{"properties": {"show": lit("true")}}]})
    p.add("clusteredBarChart", 860, 464, 396, 238, {"Category": [C(cap, "cpk_status")], "Y": [M(cap, "Sensors")]},
          title="Capability of all 446 sensors (Phase II Cpk)",
          objects={"dataPoint": [{"properties": {"fill": color(BLUE)}}],
                   "labels": [{"properties": {"show": lit("true")}}]})
    pages.append(p)

    p = Page("p2", "SPC & Capability")
    p.text(24, 12, 900, 70, "Statistical process control: key sensors",
           "I-MR chart with limits from Phase I passing units; red points fall beyond 3 sigma (Western Electric rule 1)")
    p.add("slicer", 940, 16, 316, 70, {"Values": [C(ks, "feature")]}, title="Sensor",
          objects={"data": [{"properties": {"mode": s("Dropdown")}}],
                   "selection": [{"properties": {"singleSelect": lit("true")}}],
                   "header": [{"properties": {"show": lit("false")}}]})
    p.card(24, 96, 200, 90, M(sp, "Selected Sensor"), "Sensor shown")
    p.card(238, 96, 160, 90, M(ks, "Cpk Index"), "Cpk (short-term)")
    p.card(412, 96, 160, 90, M(ks, "Ppk Index"), "Ppk (long-term)")
    p.card(586, 96, 220, 90, M(sp, "Violation Rate (Phase II)"), "Phase II points flagged")
    p.add("lineChart", 24, 198, 1232, 268,
          {"Category": [C(sp, "unit_id")],
           "Y": [M(sp, "Reading"), M(sp, "Upper Control Limit"), M(sp, "Center Line"), M(sp, "Lower Control Limit"), M(sp, "Beyond 3 Sigma")]},
          title="Individuals (I) chart by unit sequence",
          objects={**series_styles([(M(sp, "Reading"), BLUE, "solid", 1, False),
                                    (M(sp, "Upper Control Limit"), GREY, "dashed", 1, False),
                                    (M(sp, "Center Line"), INK, "solid", 1, False),
                                    (M(sp, "Lower Control Limit"), GREY, "dashed", 1, False),
                                    (M(sp, "Beyond 3 Sigma"), RED, "solid", 0, True)]),
                   "legend": [{"properties": {"show": lit("true"), "position": s("Top")}}]},
          sort=(C(sp, "unit_id"), "Ascending"))
    p.add("lineChart", 24, 476, 700, 228,
          {"Category": [C(sp, "unit_id")], "Y": [M(sp, "Moving Range"), M(sp, "MR UCL"), M(sp, "MR-bar")]},
          title="Moving range (MR) chart",
          objects={**series_styles([(M(sp, "Moving Range"), BLUE, "solid", 1, False),
                                    (M(sp, "MR UCL"), GREY, "dashed", 1, False),
                                    (M(sp, "MR-bar"), INK, "solid", 1, False)]),
                   "legend": [{"properties": {"show": lit("false")}}]},
          sort=(C(sp, "unit_id"), "Ascending"))
    p.add("tableEx", 736, 476, 520, 228,
          {"Values": [C(ks, "feature"), M(ks, "Cp Index"), M(ks, "Cpk Index"), M(ks, "Ppk Index"),
                      C(ks, "cpk_status")]},
          title="Capability of the 6 key sensors (proxy specs: baseline ± 4σ)",
          sort=(C(ks, "feature"), "Ascending"))
    pages.append(p)

    p = Page("p3", "Root Cause")
    p.text(24, 12, 1232, 70, "Root cause: which sensors are linked to failures?",
           "Pareto of excess out-of-control signals on failed units (signals beyond what passing units produce)")
    p.add("lineClusteredColumnComboChart", 24, 96, 760, 300,
          {"Category": [C(par, "feature")], "Y": [M(par, "Share of Excess Signals")], "Y2": [M(par, "Cumulative %")]},
          title="Defect Pareto: top 15 sensors (they explain 24% of excess signals)",
          objects={"dataPoint": [{"properties": {"fill": color(BLUE)}, "selector": {"metadata": qref(M(par, "Share of Excess Signals"))}},
                                 {"properties": {"fill": color(ORANGE)}, "selector": {"metadata": qref(M(par, "Cumulative %"))}}],
                   "valueAxis": [{"properties": {"secShow": lit("false"), "start": lit("0D"), "end": lit("0.3D")}}],
                   "legend": [{"properties": {"show": lit("true"), "position": s("Top")}}]},
          sort=(M(par, "Share of Excess Signals"), "Descending"))
    p.add("clusteredBarChart", 800, 96, 456, 600, {"Category": [C(fr, "feature")], "Y": [M(fr, "Importance")]},
          title="Random-forest importance: top 15 sensors",
          objects={"dataPoint": [{"properties": {"fill": color(BLUE)}}]},
          sort=(M(fr, "Importance"), "Descending"))
    p.add("tableEx", 24, 408, 760, 288,
          {"Values": [C(par, "rank"), C(par, "feature"), M(par, "Failed Units with Signal"),
                      M(par, "Excess Signals"), M(par, "Signal Lift")]},
          title="Top 15 defect-associated sensors (lift = fail signal rate / pass signal rate)",
          sort=(C(par, "rank"), "Ascending"))
    pages.append(p)

    p = Page("p4", "Failure Risk")
    p.text(24, 12, 1232, 70, "Failure prediction: walk-forward backtest",
           "Random forest retrained on past production and scored on the next window (second half of production)")
    for i, (m, lab) in enumerate([("Scored Units", "Units scored"), ("Flagged Units", "Units flagged"),
                                  ("Caught Failures", "Failures caught"), ("Model Recall", "Recall Rate"),
                                  ("Model Precision", "Precision Rate"), ("Precision Lift", "Precision vs base rate")]):
        p.card(24 + i * 207, 96, 195, 100, M(fu, m), lab)
    p.add("clusteredColumnChart", 24, 212, 760, 270,
          {"Category": [C(wf, "window_label")], "Series": [C(wf, "model")], "Y": [M(wf, "Window ROC-AUC")]},
          title="ROC-AUC per production window (0.5 = random guess)",
          objects={"legend": [{"properties": {"show": lit("true"), "position": s("Top")}}],
                   "valueAxis": [{"properties": {"start": lit("0D"), "end": lit("1D")}}]},
          sort=(C(wf, "window_label"), "Ascending"))
    p.add("tableEx", 24, 494, 760, 202,
          {"Values": [C(mm, "model"), M(mm, "Shuffled CV ROC-AUC"), M(mm, "Walk-forward ROC-AUC"),
                      M(mm, "Walk-forward PR-AUC"), M(mm, "Recall Rate"), M(mm, "Precision Rate")]},
          title="Model comparison: shuffled CV is optimistic, walk-forward is realistic",
          sort=(M(mm, "Walk-forward ROC-AUC"), "Descending"))
    p.add("tableEx", 800, 212, 456, 484,
          {"Values": [C(fu, "unit_id"), C(fu, "timestamp"), C(fu, "result"), M(fu, "Risk Score")]},
          title="Units flagged for extra inspection (highest risk first)",
          sort=(M(fu, "Risk Score"), "Descending"))
    pages.append(p)
    return pages


def build_report(out, tpl_report):
    rp = out / f"{NAME}.Report"
    d = rp / "definition"
    d.mkdir(parents=True, exist_ok=True)
    (rp / "definition.pbir").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2), encoding="utf-8")
    shutil.copy(tpl_report / "definition" / "version.json", d / "version.json")
    shutil.copytree(tpl_report / "StaticResources" / "SharedResources",
                    rp / "StaticResources" / "SharedResources", dirs_exist_ok=True)
    reg = rp / "StaticResources" / "RegisteredResources"
    reg.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "secom_theme.json", reg / "secom_theme.json")
    report = json.loads((tpl_report / "definition" / "report.json").read_text(encoding="utf-8"))
    report["themeCollection"]["customTheme"] = {"name": "secom_theme.json", "reportVersionAtImport": RV,
                                                "type": "RegisteredResources"}
    report["resourcePackages"].append({"name": "RegisteredResources", "type": "RegisteredResources",
                                       "items": [{"name": "secom_theme.json", "path": "secom_theme.json",
                                                  "type": "CustomTheme"}]})
    (d / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    pages = build_pages()
    pd_ = d / "pages"
    pd_.mkdir(exist_ok=True)
    (pd_ / "pages.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}, indent=2), encoding="utf-8")
    for p in pages:
        pdir = pd_ / p.name
        (pdir / "visuals").mkdir(parents=True, exist_ok=True)
        (pdir / "page.json").write_text(json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage",
            "height": 720, "width": 1280}, indent=2), encoding="utf-8")
        for v in p.visuals:
            vd = pdir / "visuals" / v["name"]
            vd.mkdir(exist_ok=True)
            (vd / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
    if (tpl_report / ".platform").exists():
        shutil.copy(tpl_report / ".platform", rp / ".platform")


def main():
    out = long_path(Path(sys.argv[1]))
    data_folder = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent / "data"
    tpl = HERE / "pbip_template"
    for sub in (f"{NAME}.Report", f"{NAME}.SemanticModel"):
        shutil.rmtree(out / sub, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    build_model(out, tpl / "tpl.SemanticModel", data_folder)
    build_report(out, tpl / "tpl.Report")
    (out / f"{NAME}.pbip").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    print("Wrote", out / f"{NAME}.pbip")


if __name__ == "__main__":
    main()
