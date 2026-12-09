# -*- coding: utf-8 -*-
"""从 results.csv 生成 Table 1（我方结果 mean±std）与 summary.md 的我方部分。"""
import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parent / "e1_outputs"
rows = list(csv.DictReader(open(OUT / "results.csv", encoding="utf-8")))

table1 = []  # (dataset, setting, eval_split, metric, mean, std, n_seeds)


def agg(values):
    return st.mean(values), (st.stdev(values) if len(values) > 1 else 0.0)


# ---- A：逐批漂移曲线 ----
a_by = defaultdict(list)
for r in rows:
    if r["dataset"] == "A_gas_sensor":
        a_by[(r["eval_split"], r["metric"])].append(float(r["value"]))
for (split, metric), values in sorted(a_by.items()):
    mean, std = agg(values)
    table1.append(("A_gas_sensor", "train_batch1", split, metric, mean, std, len(values)))
all_f1 = [v for (s, m), vs in a_by.items() if m == "macro_f1" and s != "avg" for v in vs]
per_seed_avg = defaultdict(list)
for r in rows:
    if r["dataset"] == "A_gas_sensor" and r["metric"] == "macro_f1":
        per_seed_avg[r["seed"]].append(float(r["value"]))
seed_avgs = [st.mean(v) for v in per_seed_avg.values()]
mean, std = agg(seed_avgs)
table1.append(("A_gas_sensor", "train_batch1", "batch2-10_avg", "macro_f1", mean, std, len(seed_avgs)))

# ---- B：LOBO 汇总（每轴承 3 seed 平均；再分工况与总平均）----
b_by = defaultdict(list)
for r in rows:
    if r["dataset"] == "B_xjtu_sy":
        b_by[(r["setting"], r["metric"])].append(float(r["value"]))
for (setting, metric), values in sorted(b_by.items()):
    mean, std = agg(values)
    table1.append(("B_xjtu_sy", setting, setting.replace("lobo_", ""), metric, mean, std, len(values)))
for condition, prefix in (("35Hz12kN", "Bearing1"), ("37.5Hz11kN", "Bearing2"), ("40Hz10kN", "Bearing3")):
    for metric in ("rmse", "mae"):
        seed_avgs = []
        for (setting, m), values in b_by.items():
            if m == metric and setting.replace("lobo_", "").startswith(prefix):
                seed_avgs.append(st.mean(values))
        mean, std = agg(seed_avgs)
        table1.append(("B_xjtu_sy", "lobo_%s_x5" % prefix, condition, metric, mean, std, len(seed_avgs)))
for metric in ("rmse", "mae"):
    seed_avgs = [st.mean(v) for (s, m), v in b_by.items() if m == metric]
    mean, std = agg(seed_avgs)
    table1.append(("B_xjtu_sy", "lobo_all15", "all_15_bearings", metric, mean, std, len(seed_avgs)))

# ---- C：FD001-004 ----
c_by = defaultdict(list)
for r in rows:
    if r["dataset"] == "C_cmapss":
        c_by[(r["setting"], r["metric"])].append(float(r["value"]))
for (setting, metric), values in sorted(c_by.items()):
    mean, std = agg(values)
    table1.append(("C_cmapss", setting, "%s_test" % setting, metric, mean, std, len(values)))

with open(OUT / "table1_ours.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["dataset", "setting", "eval_split", "metric", "mean", "std", "n_seeds"])
    for row in table1:
        w.writerow(["%s" % v if not isinstance(v, float) else "%.4f" % v for v in row])

print("table1_ours.csv: %d 行" % len(table1))
for row in table1:
    if row[3] == "rmse" or "avg" in row[2] or row[0] == "A_gas_sensor" and row[3] == "macro_f1" and "avg" in row[2]:
        print("  %-14s %-18s %-16s %-10s %10.4f ± %.4f" % row[:7] if False else
              "  %-14s %-18s %-16s %-10s %12.4f ± %9.4f" % (row[0], row[1], row[2], row[3], row[4], row[5]))
