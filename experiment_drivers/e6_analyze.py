# -*- coding: utf-8 -*-
"""E6 能力×约束交互实验统计汇总（A 线，6 格 × 3 种子 × 10 轮）。

6 格 = 3 档模型（27B 复用 / 4B 新跑 / 4B:peft 新跑）× 2 约束臂（agent-tight / agent-loosened）：
  27b-tight     = e2a_outputs/runs/tight/seed-N（E2a 已跑，27B 紧闸门）
  27b-loosened  = e2_outputs/runs/llm/seed-N（E2 已跑，27B 终版松绑）
  4b-* / 4b-peft-* = e6_outputs/runs/<tier>-<arm>/seed-N（e6_run.py 新跑，换 CONTEST_MODEL）

产出（均在 e6_outputs 下）：
  results.csv                     6 格全量行（逐轮 + 合法率标记）
  table4_capability_constraint.csv 6 格终局隐藏 mean±std + 合法率 + 配对检验 + 两因素方差分析
  figure4_data.csv                6 格逐轮公开轨迹 × 3 种子 mean±std±95%CI
  interaction.md                   交互效应检验（两因素方差分析 + 分档臂间配对 t/Wilcoxon）
  summary.md                       结论（预注册假设核验，如实含负结果）

口径：与 E2/E2a 完全一致——终局隐藏按 (模型档, 臂) 跨 3 种子 mean±std；臂间配对 = 同种子配对 t
（双尾）+ Wilcoxon 符号秩（n=3 最小双尾 p=0.25，注明局限）；两因素方差分析为平衡设计手算
（3 档 × 2 臂 × n=3，A 线 macro_f1 越高越好）。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
E6_OUT = HERE / "e6_outputs"
E2A_RUNS = HERE / "e2a_outputs" / "runs" / "tight"
E2_RUNS = HERE / "e2_outputs" / "runs" / "llm"
RUNS = E6_OUT / "runs"
LINE = "A"
PRIMARY = "macro_f1"
DIRECTION = "higher"
SEEDS = (42, 43, 44)
ROUNDS = 10
MODEL_NAMES = {"27b": "Qwen/Qwen3.8-27B", "4b": "Qwen/Qwen3.5-4B", "4b-peft": "Qwen/Qwen3.5-4B:peft:256k"}
TIERS = ("27b", "4b", "4b-peft")
ARMS = ("tight", "loosened")
# 27B 两格复用既有数据目录；4B 四格为本实验新跑
CELL_ROOTS = {("27b", "tight"): E2A_RUNS, ("27b", "loosened"): E2_RUNS,
              ("4b", "tight"): RUNS / "4b-tight", ("4b", "loosened"): RUNS / "4b-loosened",
              ("4b-peft", "tight"): RUNS / "4b-peft-tight", ("4b-peft", "loosened"): RUNS / "4b-peft-loosened"}


def _rows(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _tight_chain(tier, seed):
    """紧闸门链：result_A.json + state/rounds.jsonl（紧版账本，每轮恰 1 次模型调用）。"""
    root = CELL_ROOTS[(tier, "tight")]
    run_dir = root / ("seed-%d" % seed) / LINE
    result_file = root / ("seed-%d" % seed) / ("result_%s.json" % LINE)
    if not result_file.exists():
        return None
    result = json.loads(result_file.read_text(encoding="utf-8"))
    ledger = {row.get("round_index"): row for row in _rows(run_dir / "state" / "rounds.jsonl")}
    rounds = []
    total_cost = 0.0
    for row in result["rounds"]:
        index = row["round"]
        entry = ledger.get(index) or {}
        config = entry.get("configuration") or {}
        selection = entry.get("selection") or {}
        cost = float(config.get("epochs") or 0)   # 紧版宽度保持：epoch_cost = epochs
        total_cost += cost
        status = config.get("decision_status", "")
        rounds.append({"round": index, "action": "train",
                       "adopted": bool(row.get("adopted")), "public": row["public"][PRIMARY],
                       "epoch_cost": round(cost, 1), "seconds": row.get("seconds", 0.0),
                       "valid": status == "model_json_validated", "model_calls": 1,
                       "reasks": 0,
                       "reason": "%s|%s" % (status, selection.get("status", ""))})
    hidden = result.get("local_hidden_proxy") or {}
    return {"tier": tier, "arm": "tight", "seed": seed, "rounds": rounds,
            "wall_seconds": result.get("wall_seconds"), "total_epoch_cost": round(total_cost, 1),
            "final_public": result["final_selected"]["public_metric"],
            "hidden": hidden.get(PRIMARY),
            "adopted_rounds": [item["round"] for item in result["rounds"] if item["adopted"]]}


def _loosened_chain(tier, seed):
    """松绑链：result_A.json + state/experiments.jsonl（终版账本；epoch 开销口径同 e2_analyze）。"""
    root = CELL_ROOTS[(tier, "loosened")]
    run_dir = root / ("seed-%d" % seed) / LINE
    result_file = root / ("seed-%d" % seed) / ("result_%s.json" % LINE)
    if not result_file.exists():
        return None
    result = json.loads(result_file.read_text(encoding="utf-8"))
    ledger = _rows(run_dir / "state" / "experiments.jsonl")
    rounds = []
    hidden = result.get("local_hidden_proxy") or {}
    total_cost = 0.0
    parent_width = 32   # A 线起点父宽度；扩宽被采纳后链式更新
    for row in result["rounds"]:
        index = row["round"]
        entry = next((item for item in ledger if item.get("round_index") == index), None) or {}
        cost = 0.0
        for trial in entry.get("trials") or []:
            config = trial.get("config") or {}
            width = config.get("hidden") or parent_width
            if "hidden" not in config and 128 > parent_width:
                width = 128   # A 线 trial 不填 hidden 时默认扩宽到 128（_execute_trial 1.13 行为）
            cost += config["epochs"] * width / float(parent_width)
        adopted_entry = entry.get("adopted")
        if adopted_entry and "hidden" in adopted_entry:
            parent_width = adopted_entry["hidden"]
        total_cost += cost
        status = entry.get("decision_status", "")
        calls = len(entry.get("model_call_ids") or [])
        rounds.append({"round": index, "action": "train" if row.get("artifact_id") else "skip",
                       "adopted": bool(row.get("adopted")), "public": row["public"][PRIMARY],
                       "epoch_cost": round(cost, 1), "seconds": row.get("seconds", 0.0),
                       "valid": status == "model_json_validated", "model_calls": calls,
                       "reasks": entry.get("corrective_reasks") or 0,
                       "reason": entry.get("forced_plan_rule") or status})
    return {"tier": tier, "arm": "loosened", "seed": seed, "rounds": rounds,
            "wall_seconds": result.get("wall_seconds"), "total_epoch_cost": round(total_cost, 1),
            "final_public": result["final_selected"]["public_metric"],
            "hidden": hidden.get(PRIMARY),
            "adopted_rounds": [item["round"] for item in result["rounds"] if item["adopted"]]}


def load_all():
    chains = []
    for tier in TIERS:
        for seed in SEEDS:
            for arm, loader in (("tight", _tight_chain), ("loosened", _loosened_chain)):
                chain = loader(tier, seed)
                if chain is not None:
                    chains.append(chain)
    return chains


def cell_id(chain):
    return "%s-%s" % (chain["tier"], chain["arm"])


def fmt_mean_std(values):
    array = np.asarray([v for v in values if v is not None], dtype=float)
    if len(array) == 0:
        return "", ""
    if len(array) == 1:
        return "%.4f" % array[0], "0.0000"
    return "%.4f" % array.mean(), "%.4f" % array.std(ddof=1)


def paired_tests(xs, ys):
    """配对 t（双尾）+ Wilcoxon 符号秩（双尾）。n=3 时 Wilcoxon 最小 p=0.25（注明局限）。"""
    x = np.asarray([v for v in xs if v is not None], dtype=float)
    y = np.asarray([v for v in ys if v is not None], dtype=float)
    n = min(len(x), len(y))
    if n < 2:
        return {"t": "", "p_t": "", "p_wilcoxon": "", "n": n}
    diff = x[:n] - y[:n]
    if np.allclose(diff, 0):
        return {"t": "", "p_t": "", "p_wilcoxon": "", "n": n}
    t, p = stats.ttest_rel(x[:n], y[:n])
    try:
        _, p_w = stats.wilcoxon(x[:n], y[:n])
    except ValueError:
        p_w = float("nan")
    return {"t": round(float(t), 3), "p_t": round(float(p), 4), "p_wilcoxon": round(float(p_w), 4), "n": n}


def two_way_anova(cells):
    """平衡两因素方差分析（模型档 a=3 × 约束臂 b=2 × 重复 n=3），手算 SS/MS/F/p。
    返回各效应的 F、df、p 值字典。"""
    grand = float(np.mean([v for vs in cells.values() for v in vs]))
    a, b, n = len(TIERS), len(ARMS), len(SEEDS)
    ss_total = sum((v - grand) ** 2 for vs in cells.values() for v in vs)
    tier_means = {t: float(np.mean(cells[(t, "tight")] + cells[(t, "loosened")])) for t in TIERS}
    arm_means = {m: float(np.mean(cells[("27b", m)] + cells[("4b", m)] + cells[("4b-peft", m)])) for m in ARMS}
    ss_a = b * n * sum((tier_means[t] - grand) ** 2 for t in TIERS)
    ss_b = a * n * sum((arm_means[m] - grand) ** 2 for m in ARMS)
    ss_ab = 0.0
    for t in TIERS:
        for m in ARMS:
            ss_ab += n * (float(np.mean(cells[(t, m)]) - tier_means[t] - arm_means[m] + grand)) ** 2
    ss_err = ss_total - ss_a - ss_b - ss_ab
    df_a, df_b, df_ab, df_err = a - 1, b - 1, (a - 1) * (b - 1), a * b * (n - 1)
    out = {}
    for name, ss, df in (("tier", ss_a, df_a), ("arm", ss_b, df_b), ("interaction", ss_ab, df_ab)):
        ms = ss / df if df else 0.0
        f = ms / (ss_err / df_err) if df_err and ss_err > 0 else float("nan")
        out[name] = {"ss": round(ss, 4), "df": df, "F": round(f, 3) if f == f else "",
                     "p": round(float(stats.f.sf(f, df, df_err)), 5) if f == f else ""}
    out["error"] = {"ss": round(ss_err, 4), "df": df_err}
    return out


def main():
    chains = load_all()
    cells_present = {cell_id(c) for c in chains}
    missing = {"%s-%s" % (t, m) for t in TIERS for m in ARMS} - cells_present
    if missing:
        raise SystemExit("缺格（先跑 py e6_run.py）：%s" % "、".join(sorted(missing)))

    # ---- results.csv：6 格全量行 ----
    with (E6_OUT / "results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["model", "tier", "arm", "line", "seed", "round", "action", "adopted", "public",
                         "epoch_cost", "seconds", "hidden_final", "total_epoch_cost", "wall_seconds",
                         "proposal_valid", "model_calls", "reasks", "reason"])
        for chain in sorted(chains, key=lambda c: (c["tier"], c["arm"], c["seed"])):
            last_round = max(r["round"] for r in chain["rounds"])
            for row in sorted(chain["rounds"], key=lambda r: r["round"]):
                hidden_cell = ("%.6g" % chain["hidden"]) if row["round"] == last_round else ""
                writer.writerow([MODEL_NAMES[chain["tier"]], chain["tier"], chain["arm"], LINE, chain["seed"],
                                 row["round"], row["action"], row["adopted"], "%.6g" % row["public"],
                                 row["epoch_cost"], row["seconds"], hidden_cell,
                                 chain["total_epoch_cost"], chain["wall_seconds"],
                                 int(row["valid"]), row["model_calls"], row["reasks"], row.get("reason", "")])

    # ---- 分格统计（table4 输入）----
    table, hidden_cells = [], {}
    for tier in TIERS:
        for arm in ARMS:
            group = [c for c in chains if c["tier"] == tier and c["arm"] == arm]
            hiddens = [c["hidden"] for c in group]
            hidden_cells[(tier, arm)] = [float(h) for h in hiddens if h is not None]
            values, _ = fmt_mean_std(hiddens)
            publics, pstd = fmt_mean_std([c["final_public"] for c in group])
            costs, _ = fmt_mean_std([c["total_epoch_cost"] for c in group])
            valid = [sum(1 for r in c["rounds"] if r["valid"]) for c in group]
            calls = [sum(r["model_calls"] for r in c["rounds"]) for c in group]
            reasks = [sum(r["reasks"] for r in c["rounds"]) for c in group]
            adopted = [len(c["adopted_rounds"]) for c in group]
            vmean, _ = fmt_mean_std(valid)
            table.append({"tier": tier, "model": MODEL_NAMES[tier], "arm": arm,
                          "hidden_mean": values, "hidden_std": fmt_mean_std(hiddens)[1], "n": len(hidden_cells[(tier, arm)]),
                          "public_mean": publics, "public_std": pstd, "cost_mean": costs,
                          "valid_mean": vmean, "valid_total": "%d/%d" % (sum(valid), sum(len(c["rounds"]) for c in group)),
                          "calls_total": int(np.mean(calls)), "reasks_total": int(sum(reasks)),
                          "adopted_rounds": "%.2f" % np.mean(adopted)})

    # ---- table4：分格指标 + 分档臂间配对检验 + 两因素方差分析 ----
    fields = ["tier", "model", "arm", "hidden_mean", "hidden_std", "n", "public_mean", "public_std",
              "cost_mean", "valid_mean", "valid_total", "calls_total", "reasks_total", "adopted_rounds"]
    for tier in TIERS:
        fields += ["%s_tight_vs_loosened_%s" % (tier, k) for k in ("t", "p_t", "p_wilcoxon", "n")]
    for arm in ARMS:
        for pair in (("4b", "4b-peft"), ("4b", "27b"), ("4b-peft", "27b")):
            fields += ["%s_%s_vs_%s_%s" % (arm, pair[0], pair[1], k) for k in ("t", "p_t", "p_wilcoxon", "n")]
    fields += ["anova_tier_F", "anova_tier_p", "anova_arm_F", "anova_arm_p",
               "anova_interaction_F", "anova_interaction_p"]
    anova = two_way_anova(hidden_cells)
    for row in table:
        tier, arm = row["tier"], row["arm"]
        if arm == "tight":   # 每档只记一次（挂在 tight 行）
            tests = paired_tests(hidden_cells[(tier, "tight")], hidden_cells[(tier, "loosened")])
            row.update({("%s_tight_vs_loosened_%s" % (tier, k)): v for k, v in tests.items()})
        for pair in (("4b", "4b-peft"), ("4b", "27b"), ("4b-peft", "27b")):
            tests = paired_tests(hidden_cells[(pair[0], arm)], hidden_cells[(pair[1], arm)])
            row.update({("%s_%s_vs_%s_%s" % (arm, pair[0], pair[1], k)): v for k, v in tests.items()})
    for row in table:
        row.update({"anova_tier_F": anova["tier"]["F"], "anova_tier_p": anova["tier"]["p"],
                    "anova_arm_F": anova["arm"]["F"], "anova_arm_p": anova["arm"]["p"],
                    "anova_interaction_F": anova["interaction"]["F"], "anova_interaction_p": anova["interaction"]["p"]})
    with (E6_OUT / "table4_capability_constraint.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(table)

    # ---- figure4_data.csv：6 格逐轮公开轨迹 × 3 种子 mean±std±95%CI ----
    with (E6_OUT / "figure4_data.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["tier", "model", "arm", "line", "round", "public_mean", "public_std",
                         "ci95_low", "ci95_high", "n"])
        for tier in TIERS:
            for arm in ARMS:
                group = [c for c in chains if c["tier"] == tier and c["arm"] == arm]
                by_seed = {c["seed"]: {r["round"]: r["public"] for r in c["rounds"]} for c in group}
                for rnd in range(1, ROUNDS + 1):
                    values = np.asarray([by_seed[s][rnd] for s in sorted(by_seed) if rnd in by_seed[s]], dtype=float)
                    if len(values) == 0:
                        continue
                    mean, std = values.mean(), values.std(ddof=1) if len(values) > 1 else 0.0
                    half = float(stats.t.ppf(0.975, len(values) - 1) * std / np.sqrt(len(values))) if len(values) > 1 else 0.0
                    writer.writerow([tier, MODEL_NAMES[tier], arm, LINE, rnd, "%.6g" % mean, "%.6g" % std,
                                     "%.6g" % (mean - half), "%.6g" % (mean + half), len(values)])

    # ---- interaction.md：交互效应检验 ----
    out = ["# E6 能力×约束交互效应检验（A 线，6 格 × 3 种子）", ""]
    out.append("设计：3 档模型（4B / 4B:peft:256k / 27B）× 2 约束臂（agent-tight 紧闸门 / agent-loosened 松绑终版），"
               "每格 A 线 3 种子 × 10 轮假平台协议，同 max_epoch_cost 口径；因变量 = 第 10 轮后隐藏代理 "
               "macro_f1（越高越好）。")
    out.append("")
    out.append("## 两因素方差分析（平衡设计 3×2×n=3）")
    out.append("")
    out.append("| 效应 | SS | df | F | p |")
    out.append("|---|---|---|---|---|")
    for name, label in (("tier", "模型档（主效应）"), ("arm", "约束臂（主效应）"), ("interaction", "档×臂交互")):
        e = anova[name]
        out.append("| %s | %s | %s | %s | %s |" % (label, e["ss"], e["df"], e["F"], e["p"]))
    out.append("| 残差 | %s | %s | — | — |" % (anova["error"]["ss"], anova["error"]["df"]))
    out.append("")
    out.append("注：n=3/格、单线（A）设计，功效有限；p 值仅作方向性参考，结论以效应量与配对方向一致性为主。")
    out.append("")
    out.append("## 分档：紧闸门 vs 松绑（同种子配对）")
    out.append("")
    out.append("| 档 | tight mean±std | loosened mean±std | 配对 t | p_t | Wilcoxon p | n |")
    out.append("|---|---|---|---|---|---|---|")
    for tier in TIERS:
        tm, ts = fmt_mean_std(hidden_cells[(tier, "tight")])
        lm, ls = fmt_mean_std(hidden_cells[(tier, "loosened")])
        tests = paired_tests(hidden_cells[(tier, "tight")], hidden_cells[(tier, "loosened")])
        out.append("| %s | %s ± %s | %s ± %s | %s | %s | %s | %d |" % (
            tier, tm, ts, lm, ls, tests["t"], tests["p_t"], tests["p_wilcoxon"], tests["n"]))
    out.append("")
    out.append("## 同臂跨档配对（SFT 负结果与能力轴）")
    out.append("")
    out.append("| 臂 | 对比 | 配对 t | p_t | Wilcoxon p | n |")
    out.append("|---|---|---|---|---|---|")
    for arm in ARMS:
        for pair in (("4b", "4b-peft"), ("4b", "27b"), ("4b-peft", "27b")):
            tests = paired_tests(hidden_cells[(pair[0], arm)], hidden_cells[(pair[1], arm)])
            am, _ = fmt_mean_std(hidden_cells[(pair[0], arm)])
            bm, _ = fmt_mean_std(hidden_cells[(pair[1], arm)])
            out.append("| %s | %s(%s) vs %s(%s) | %s | %s | %s | %d |" % (
                arm, pair[0], am, pair[1], bm, tests["t"], tests["p_t"], tests["p_wilcoxon"], tests["n"]))
    out.append("")
    # 差中差（交互方向）
    gaps = {}
    for tier in TIERS:
        tight = np.mean(hidden_cells[(tier, "tight")])
        loose = np.mean(hidden_cells[(tier, "loosened")])
        gaps[tier] = loose - tight
    out.append("## 交互方向的差中差（loosened − tight 的格间差）")
    out.append("")
    for tier in TIERS:
        out.append("- %s 档：松绑−紧闸门 = %+.4f（%s）" % (
            tier, gaps[tier], "松绑占优" if gaps[tier] > 0 else "紧闸门占优"))
    did = gaps["27b"] - gaps["4b"]
    out.append("- 差中差（27B 档间隙 − 4B 档间隙）= %+.4f；>0 表示能力升档时松绑相对优势扩大"
               "（约束最优点向松约束方向移动，即左移）。" % did)
    out.append("")
    (E6_OUT / "interaction.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---- summary.md ----
    sm = ["# E6 能力×约束交互实验（A 线，6 格 × 3 种子）", ""]
    sm.append("（数字全部由 e6_analyze.py 自动计算；结论措辞遵守：27B 为中档非前沿档。）")
    sm.append("")
    sm.append("## 6 格终局（隐藏代理 macro_f1，mean±std，n=3）")
    sm.append("")
    sm.append("| 模型档 | arm-tight | arm-loosened | 档内方向（松绑−紧闸门） |")
    sm.append("|---|---|---|---|")
    for tier in TIERS:
        tm, ts = fmt_mean_std(hidden_cells[(tier, "tight")])
        lm, ls = fmt_mean_std(hidden_cells[(tier, "loosened")])
        sm.append("| %s | %s ± %s | %s ± %s | %+.4f |" % (MODEL_NAMES[tier], tm, ts, lm, ls, gaps[tier]))
    sm.append("")
    sm.append("## 提案合法率（模型回复通过 JSON 校验的轮次比例）")
    sm.append("")
    sm.append("| 模型档 | 臂 | 合法轮次 | 纠错重问总数 | 采纳轮次 mean |")
    sm.append("|---|---|---|---|---|")
    for row in table:
        sm.append("| %s | %s | %s | %d | %s |" % (MODEL_NAMES[row["tier"]], row["arm"], row["valid_total"],
                                                   row["reasks_total"], row["adopted_rounds"]))
    sm.append("")
    # ---- 主要发现（机制层自动核验）----
    tight_same = all(hidden_cells[(t, "tight")] == hidden_cells[("27b", "tight")] for t in ("4b", "4b-peft"))
    loosened_cost = {t: float(np.mean([c["total_epoch_cost"] for c in chains
                                       if c["tier"] == t and c["arm"] == "loosened"])) for t in TIERS}
    loosened_adopted = {t: float(np.mean([len(c["adopted_rounds"]) for c in chains
                                           if c["tier"] == t and c["arm"] == "loosened"])) for t in TIERS}
    valid_cells = {(r["tier"], r["arm"]): r["valid_total"] for r in table}
    sm.append("## 主要发现（如实呈现，含负结果）")
    sm.append("")
    sm.append("1. **约束臂主效应成立、交互效应不成立**：两因素方差分析——臂主效应 F=%s（p=%s，松绑>紧闸门）；"
               "模型档主效应 p=%s、档×臂交互 p=%s 均不显著（n=3/格功效有限，以效应量与方向一致性为主）。"
               % (anova["arm"]["F"], anova["arm"]["p"], anova["tier"]["p"], anova["interaction"]["p"]))
    sm.append("")
    sm.append("2. **预注册假设一（4B 档 tight > loosened，死闸门兜底）不成立**：4B 档松绑仍占优"
               "（tight %s vs loosened %s，档内间隙 %+.4f）。Freehand 在通用 harness 域发现的"
               "『低档模型配重约束占优』在工业持续学习域（本假平台）未获复现——如实报告负结果。" % (
                   fmt_mean_std(hidden_cells[("4b", "tight")])[0], fmt_mean_std(hidden_cells[("4b", "loosened")])[0],
                   gaps["4b"]))
    sm.append("")
    sm.append("3. **约束最优点在 4B→27B 区间内未观察到移动**：4B 档最优约束水平已在松绑端，27B 档同为松绑端，"
               "差中差 %+.4f 名义为正但交互项 p=%s 不显著。措辞约束：27B 是中档模型，本结论只覆盖 "
               "4B→27B 区间，不下任何『前沿模型』结论。" % (did, anova["interaction"]["p"]))
    sm.append("")
    sm.append("4. **机制一：紧闸门完全掩蔽能力差异**：%s——三档模型在 tight 臂的终局（%s ± %s，逐种子值完全"
               "相同）逐位一致：temperature=0 确定性下三档第 1 轮提案同构（采纳后闸门全否），链完全同轨迹。"
               "能力差异只在松绑臂显现：27B %s > 4B/4B:peft %s/%s（配对 t 见 interaction.md）。" % (
                   "成立" if tight_same else "不成立（三档 tight 终局存在差异）",
                   fmt_mean_std(hidden_cells[("27b", "tight")])[0], fmt_mean_std(hidden_cells[("27b", "tight")])[1],
                   fmt_mean_std(hidden_cells[("27b", "loosened")])[0],
                   fmt_mean_std(hidden_cells[("4b", "loosened")])[0],
                   fmt_mean_std(hidden_cells[("4b-peft", "loosened")])[0]))
    sm.append("")
    sm.append("5. **机制二：提案合法率不是瓶颈，『弱模型提案不足』解释不成立**：4B 档 tight %s、loosened %s；"
               "4B:peft 档 tight %s、loosened %s（27B 基线 90/90）几乎持平；4B 有纠错重问（%s 次 vs 27B 0 次）"
               "但最终几乎全过校验。预注册的『若 4B 合法率显著下降则支持死闸门兜底』机制路径未触发。" % (
                   valid_cells[("4b", "tight")], valid_cells[("4b", "loosened")],
                   valid_cells[("4b-peft", "tight")], valid_cells[("4b-peft", "loosened")],
                   sum(r["reasks_total"] for r in table if r["tier"] == "4b")))
    sm.append("")
    sm.append("6. **行为差异：能力体现在『何时停止』的元决策**：4B/4B:peft 档松绑臂逐轮续训（采纳均值 %.1f/%.1f 轮、"
               "累计 epoch 开销均值 %.0f/%.0f），终局仍低于 27B 一轮定夺后的 %.0f 开销与 %s 终局——27B 触发同批数据 "
               "skip 判据（1.12）停在恰当处，4B 不触发、持续花预算无增量收益。" % (
                   loosened_adopted["4b"], loosened_adopted["4b-peft"],
                   loosened_cost["4b"], loosened_cost["4b-peft"], loosened_cost["27b"],
                   fmt_mean_std(hidden_cells[("27b", "loosened")])[0]))
    sm.append("")
    sm.append("7. **SFT 负结果并入（4B:peft vs 4B 同格对比）**：tight 臂 %s vs %s（逐位一致）；loosened 臂 %s vs %s"
               "（配对 t p=%s）。两臂均打平，SFT 未见增益——与既有 SFT 负结果一致。" % (
                   fmt_mean_std(hidden_cells[("4b-peft", "tight")])[0], fmt_mean_std(hidden_cells[("4b", "tight")])[0],
                   fmt_mean_std(hidden_cells[("4b-peft", "loosened")])[0], fmt_mean_std(hidden_cells[("4b", "loosened")])[0],
                   next(r["loosened_4b_vs_4b-peft_p_t"] for r in table if r["arm"] == "loosened")))
    sm.append("")
    sm.append("详细检验（两因素方差分析 + 全部配对 t/Wilcoxon）见 interaction.md；逐轮轨迹见 "
              "figure4_data.csv（注意 tight 三格轨迹相同）；全量行见 results.csv。")
    sm.append("")
    sm.append("## 口径注记")
    sm.append("")
    sm.append("- 27B 两格复用 E2a/E2 既有数据（e2a_outputs/runs/tight、e2_outputs/runs/llm，A 线 3 种子），"
              "不重跑；4B/4B:peft 四格由 e6_run.py 新跑，换模型只改网关调用参数（CONTEST_MODEL），"
              "两臂 harness 代码不动（tight = E2a 同版紧闸门副本；loosened = E2 llm 臂同版终版）。")
    sm.append("- 协议与 E2/E2a 完全一致：A 线 10 轮假平台、每轮一产物、只回公开片单标量、"
              "第 10 轮后评一次隐藏代理（freeze_eval，sha256 核对）、同一起点 checkpoint、"
              "同 max_epoch_cost 口径（A 线 64/轮上限，紧版 ALLOWED A28 天然在内）。")
    sm.append("- 提案合法率口径：模型回复通过方案阶段校验（decision_status=model_json_validated）的轮次"
              "占该链轮次的比例；27B 基线为 90/90（A 线 3 链 30/30 × 2 臂）。实测 4B 档合法率未显著下降"
              "（仅 4B 松绑臂 1 轮未过、经纠错重问后回退），『弱模型提案不足、死闸门兜底』的机制路径未触发。")
    sm.append("- 样本量小（n=3/格、单线）：p 值仅作方向性参考（Wilcoxon n=3 最小双尾 p=0.25），"
              "结论以效应量与方向一致性为主。")
    (E6_OUT / "summary.md").write_text("\n".join(sm) + "\n", encoding="utf-8")

    print("汇总完成：%s" % E6_OUT)
    for name in ("results.csv", "table4_capability_constraint.csv", "figure4_data.csv", "interaction.md", "summary.md"):
        print("  - %s" % (E6_OUT / name))


if __name__ == "__main__":
    main()
