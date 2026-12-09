# -*- coding: utf-8 -*-
"""E2a 约束阶梯（五臂自主权谱系）统计汇总。

输入：
  e2a_outputs/runs/tight/seed-4X/<line>/（agent-tight 臂：host.py result_<line>.json + state/rounds.jsonl）
  e2_outputs/results.csv（E2 四臂全量行：static/periodic/rule/llm，llm 即 agent-loosened 终版口径）

产出（均在 e2a_outputs 下）：
  results.csv               agent-tight 全量行（字段与 e2_outputs/results.csv 对齐）
  table3_autonomy_ladder.csv 五臂（static/periodic/rule/agent-tight/agent-loosened）× 3 线
                            终局隐藏 mean±std + agent-tight 对其余四臂配对显著性
  figure2_data.csv          五臂逐轮公开轨迹 × 3 种子 mean±std±95%CI
  summary.md                结论（如实，含负结果）

统计口径与 E2 相同：终局隐藏按 (臂, 线) 跨 3 种子 mean±std；臂间配对 = 同线同种子配对 t（双尾）
+ Wilcoxon 符号秩（n=3 最小双尾 p=0.25，注明局限）；结论以效应量与跨线一致性为主。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
E2A_OUT = HERE / "e2a_outputs"
E2_OUT = HERE / "e2_outputs"
TIGHT_RUNS = E2A_OUT / "runs" / "tight"
E2_RESULTS = E2_OUT / "results.csv"
LINES = ("A", "B", "C")
SEEDS = (42, 43, 44)
ROUNDS = 10
PRIMARY = {"A": "macro_f1", "B": "rmse", "C": "rmse"}
DIRECTION = {"A": "higher", "B": "lower", "C": "lower"}
HIDDEN_KEY = PRIMARY
# 自主权谱系：从全无（static）到全放（agent-loosened）
LADDER = ("static", "periodic", "rule", "agent-tight", "agent-loosened")
ARM_RENAME = {"llm": "agent-loosened"}   # E2 的 llm 臂即终版松绑口径


def _rows(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _tight_chain(line, seed):
    """agent-tight 一条链：host.py result_<line>.json + state/rounds.jsonl（紧版账本）。
    紧版宽度不可改，epoch_cost = epochs × hidden/父宽 = epochs；每轮必训（无 skip）。"""
    run_dir = TIGHT_RUNS / ("seed-%d" % seed) / line
    result_file = run_dir.parent / ("result_%s.json" % line)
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
        rounds.append({"round": index, "action": "train",
                       "adopted": bool(row.get("adopted")), "public": row["public"][PRIMARY[line]],
                       "epoch_cost": round(cost, 1), "seconds": row.get("seconds", 0.0),
                       "reason": "%s|%s" % (config.get("decision_status", ""), selection.get("status", ""))})
    hidden = result.get("local_hidden_proxy") or {}
    return {"arm": "agent-tight", "line": line, "seed": seed, "rounds": rounds,
            "wall_seconds": result.get("wall_seconds"), "total_epoch_cost": round(total_cost, 1),
            "final_public": result["final_selected"]["public_metric"],
            "hidden": {k: hidden[k] for k in ("macro_f1", "rmse", "mae", "nasa") if k in hidden},
            "final_checkpoint": result["final_selected"]["checkpoint"],
            "adopted_rounds": [item["round"] for item in result["rounds"] if item["adopted"]]}


def _load_e2_chains():
    """从 e2_outputs/results.csv 读四臂链（llm → agent-loosened）。"""
    chains = {}
    with E2_RESULTS.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            arm = ARM_RENAME.get(row["arm"], row["arm"])
            key = (arm, row["line"], int(row["seed"]))
            chain = chains.setdefault(key, {"arm": arm, "line": row["line"], "seed": int(row["seed"]),
                                             "rounds": [], "hidden": {}, "wall_seconds": None,
                                             "total_epoch_cost": None, "final_public": None})
            chain["rounds"].append({"round": int(row["round"]), "action": row["action"],
                                    "adopted": row["adopted"] == "True", "public": float(row["public"]),
                                    "epoch_cost": float(row["epoch_cost"]), "seconds": float(row["seconds"]),
                                    "reason": row.get("reason", "")})
            if row.get("hidden_final"):
                chain["hidden"][HIDDEN_KEY[row["line"]]] = float(row["hidden_final"])
            if row.get("total_epoch_cost"):
                chain["total_epoch_cost"] = float(row["total_epoch_cost"])
            if row.get("wall_seconds"):
                chain["wall_seconds"] = float(row["wall_seconds"])
    for chain in chains.values():
        chain["rounds"].sort(key=lambda item: item["round"])
        chain["final_public"] = chain["rounds"][-1]["public"]
    return list(chains.values())


def load_all():
    chains = _load_e2_chains()
    for line in LINES:
        for seed in SEEDS:
            chain = _tight_chain(line, seed)
            if chain is not None:
                chains.append(chain)
    return chains


def hidden_value(chain):
    value = chain["hidden"].get(HIDDEN_KEY[chain["line"]])
    return float(value) if value is not None else None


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


def _progress_ratio(line, value, first, final):
    """方向化进度：起点→终局闭合比例，>1 表示中途越过终局。"""
    if DIRECTION[line] == "higher":
        return (value - first) / (final - first) if final != first else 1.0
    return (first - value) / (first - final) if final != first else 1.0


def _recovery_round(chain, threshold=0.9):
    """恢复速度：首次把起点→终局进度闭合到 threshold 的轮次（不足则 10）。"""
    rounds = sorted(chain["rounds"], key=lambda item: item["round"])
    first, final = rounds[0]["public"], chain["final_public"]
    for row in rounds:
        if _progress_ratio(chain["line"], row["public"], first, final) >= threshold:
            return row["round"]
    return rounds[-1]["round"]


def _trajectory_std(chain_rows):
    """跨种子轨迹稳定性：同轮公开值跨 3 种子的 std，再对 10 轮取均值（按线归一）。"""
    matrix = np.asarray([[row["public"] for row in rows] for rows in chain_rows], dtype=float)  # seeds × rounds
    return float(matrix.std(axis=0, ddof=1).mean()) if len(chain_rows) > 1 else float("nan")


def main():
    chains = load_all()
    tight_chains = [c for c in chains if c["arm"] == "agent-tight"]
    if not tight_chains:
        raise SystemExit("没有任何 agent-tight 链结果：先跑 py e2a_run.py")

    # ---- e2a_outputs/results.csv：agent-tight 全量行（字段与 e2_outputs/results.csv 对齐）----
    with (E2A_OUT / "results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["arm", "line", "seed", "round", "action", "adopted", "public", "epoch_cost",
                         "seconds", "hidden_final", "total_epoch_cost", "wall_seconds", "reason"])
        for chain in sorted(tight_chains, key=lambda c: (c["line"], c["seed"])):
            hidden = hidden_value(chain)
            last_round = max(r["round"] for r in chain["rounds"])
            for row in sorted(chain["rounds"], key=lambda r: r["round"]):
                hidden_cell = ("%.6g" % hidden) if (hidden is not None and row["round"] == last_round) else ""
                writer.writerow([chain["arm"], chain["line"], chain["seed"], row["round"], row["action"],
                                 row["adopted"], "%.6g" % row["public"], row["epoch_cost"], row["seconds"],
                                 hidden_cell, chain["total_epoch_cost"], chain["wall_seconds"], row.get("reason", "")])

    # ---- table3_autonomy_ladder.csv ----
    table = []
    for line in LINES:
        row = {"line": line}
        for arm in LADDER:
            group = [c for c in chains if c["arm"] == arm and c["line"] == line]
            values = [hidden_value(c) for c in group]
            costs = [c["total_epoch_cost"] for c in group if c["total_epoch_cost"] is not None]
            publics = [c["final_public"] for c in group]
            mean, std = fmt_mean_std(values)
            pmean, pstd = fmt_mean_std(publics)
            cmean, _ = fmt_mean_std(costs)
            row.update({("%s_%s" % (arm, k)): v for k, v in
                        {"hidden_mean": mean, "hidden_std": std, "n": len([v for v in values if v is not None]),
                         "public_mean": pmean, "public_std": pstd, "cost_mean": cmean}.items()})
        # 配对显著性：agent-tight 对其余四臂（同线同种子配对）
        tight_group = [c for c in chains if c["arm"] == "agent-tight" and c["line"] == line]
        tight_map = {c["seed"]: hidden_value(c) for c in tight_group}
        for arm in ("static", "periodic", "rule", "agent-loosened"):
            other = {c["seed"]: hidden_value(c) for c in chains if c["arm"] == arm and c["line"] == line}
            xs = [tight_map.get(s) for s in sorted(tight_map)]
            ys = [other.get(s) for s in sorted(tight_map)]
            tests = paired_tests(xs, ys)
            row.update({("tight_vs_%s_%s" % (arm, k)): v for k, v in tests.items()})
        table.append(row)
    fields = ["line"]
    for arm in LADDER:
        fields += ["%s_%s" % (arm, k) for k in ("hidden_mean", "hidden_std", "n", "public_mean", "public_std", "cost_mean")]
    for arm in ("static", "periodic", "rule", "agent-loosened"):
        fields += ["tight_vs_%s_%s" % (arm, k) for k in ("t", "p_t", "p_wilcoxon", "n")]
    with (E2A_OUT / "table3_autonomy_ladder.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(table)

    # ---- figure2_data.csv：五臂逐轮公开轨迹 × 3 种子 mean±std±95%CI ----
    with (E2A_OUT / "figure2_data.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["arm", "line", "round", "public_mean", "public_std", "ci95_low", "ci95_high", "n"])
        for line in LINES:
            for arm in LADDER:
                group = [c for c in chains if c["arm"] == arm and c["line"] == line]
                by_seed = {c["seed"]: {r["round"]: r["public"] for r in c["rounds"]} for c in group}
                for rnd in range(1, ROUNDS + 1):
                    values = np.asarray([by_seed[s][rnd] for s in sorted(by_seed) if rnd in by_seed[s]], dtype=float)
                    if len(values) == 0:
                        continue
                    mean, std = values.mean(), values.std(ddof=1) if len(values) > 1 else 0.0
                    half = float(stats.t.ppf(0.975, len(values) - 1) * std / np.sqrt(len(values))) if len(values) > 1 else 0.0
                    writer.writerow([arm, line, rnd, "%.6g" % mean, "%.6g" % std,
                                     "%.6g" % (mean - half), "%.6g" % (mean + half), len(values)])

    # ---- summary.md ----
    out = ["# E2a 约束阶梯：五臂自主权谱系（E2 四臂 + agent-tight 补臂）", ""]
    out.append("协议：同一本地假平台十轮（每轮一产物、只回公开片单标量、第 10 轮后评一次隐藏代理）；五臂同一起点 "
               "checkpoint（官方 seed42 / 同配方合成 seed43、44）、同一公开数据与评分口径；每轮 max_epoch_cost 上限 "
               "A64/B32/C30（static 预算 0；periodic/rule 为固定配方实际开销；两个 agent 臂各自在口径内自适应，"
               "实际用量见下表）。")
    out.append("")
    out.append("五臂谱系（自主权从无到全放）：static 永不重训 → periodic 无脑周期重训 → rule 数据指纹闸门+严格改进（无 "
               "LLM）→ **agent-tight 紧闸门 agent**（窄参数空间、每轮 1 次模型调用、min_delta 采纳闸门+代理守卫+非法回复"
               "确定性回退，候选不优代码自动保父）→ agent-loosened 松绑终版（闸门移除、多试验搜索、宽参数空间、取舍交 "
               "agent）。")
    out.append("")
    out.append("| 线 | 臂 | 隐藏终局 mean±std (n=3) | 公开终局 mean±std | 累计 epoch 开销 mean |")
    out.append("|---|---|---|---|---|")
    for row in table:
        for arm in LADDER:
            out.append("| %s | %s | %s ± %s | %s ± %s | %s |" % (
                row["line"], arm, row["%s_hidden_mean" % arm] or "—", row["%s_hidden_std" % arm] or "—",
                row["%s_public_mean" % arm] or "—", row["%s_public_std" % arm] or "—",
                row["%s_cost_mean" % arm] or "—"))
    out.append("")
    out.append("配对显著性（agent-tight vs 其余四臂；同线同种子配对，n=3，配对 t 双尾；Wilcoxon 符号秩双尾最小 p=0.25，"
               "样本量小，p 值仅作方向性参考，结论以效应量与跨线一致性为主）：")
    out.append("")
    out.append("| 线 | tight vs static | tight vs periodic | tight vs rule | tight vs loosened |")
    out.append("|---|---|---|---|---|")
    for row in table:
        cells = []
        for arm in ("static", "periodic", "rule", "agent-loosened"):
            t = row.get("tight_vs_%s_t" % arm)
            p = row.get("tight_vs_%s_p_t" % arm)
            cells.append("t=%s, p=%s" % (t, p) if t != "" else "—")
        out.append("| %s | %s |" % (row["line"], " | ".join(cells)))
    out.append("")

    # ---- 谱系次序核验（预期 static < rule ≈ periodic < agent-tight < agent-loosened）----
    out.append("## 谱系次序核验（预期 static < rule ≈ periodic < agent-tight < agent-loosened）")
    out.append("")
    for line in LINES:
        row = next(r for r in table if r["line"] == line)
        order = []
        for arm in LADDER:
            mean = row["%s_hidden_mean" % arm]
            order.append("%s=%s" % (arm, mean) if mean else "%s=—" % arm)
        better = []
        for a, b in (("rule", "static"), ("periodic", "static"), ("agent-tight", "periodic"),
                     ("agent-tight", "rule"), ("agent-loosened", "agent-tight")):
            va, vb = row["%s_hidden_mean" % a], row["%s_hidden_mean" % b]
            if not va or not vb:
                continue
            va, vb = float(va), float(vb)
            ok = va > vb if DIRECTION[line] == "higher" else va < vb
            better.append("%s≥%s:%s" % (a, b, "成立" if ok else "不成立"))
        out.append("- **%s 线**：%s；方向核验：%s" % (line, "，".join(order), "；".join(better) if better else "n/a"))
    out.append("")

    # ---- 逐轮轨迹：恢复速度与稳定性（figure2_data.csv 的量化摘要）----
    out.append("## 逐轮轨迹：恢复速度与跨种子稳定性（figure2_data.csv）")
    out.append("")
    out.append("恢复速度 = 首次把起点→终局进度闭合到 90% 的轮次（越小越快）；轨迹稳定性 = 同轮公开值跨 3 种子 std "
               "对 10 轮的均值（越小越稳）。")
    out.append("")
    out.append("**退化值警示**：对终局≈起点的锁死链（static 全部、agent-tight 的 5/9 链），进度闭合恒为 1，"
               "“恢复轮次=1”是“从未离开起点”的退化值而非快速恢复；轨迹 std 大（如 agent-tight C 线 2.29）恰是"
               "跨种子发散（部分种子第 1 轮即降、部分锁死）的稳定性差的证据。")
    out.append("")
    out.append("| 线 | 指标 | static | periodic | rule | agent-tight | agent-loosened |")
    out.append("|---|---|---|---|---|---|---|")
    for line in LINES:
        recovery, stability = {}, {}
        for arm in LADDER:
            group = [c for c in chains if c["arm"] == arm and c["line"] == line]
            if group:
                recovery[arm] = np.mean([_recovery_round(c) for c in group])
                stability[arm] = _trajectory_std([c["rounds"] for c in group])
        out.append("| %s | 恢复轮次(90%%) | %s | %s | %s | %s | %s |" % tuple(
            [line] + ["%.1f" % recovery.get(a, float("nan")) if a in recovery else "—" for a in LADDER]))
        out.append("| %s | 轨迹std均值 | %s | %s | %s | %s | %s |" % tuple(
            [line] + ["%.4f" % stability.get(a, float("nan")) if a in stability else "—" for a in LADDER]))
    out.append("")

    # ---- agent-tight 机制证据：闸门触发与决策状态分布 ----
    out.append("## agent-tight 机制证据（紧闸门是否真的在咬合）")
    out.append("")
    tally = {}
    for chain in tight_chains:
        for row in chain["rounds"]:
            decision, _, selection = (row.get("reason") or "||").partition("|")
            key = (chain["line"], decision, selection)
            tally[key] = tally.get(key, 0) + 1
    out.append("| 线 | 决策状态 × 选择状态 | 轮数 |")
    out.append("|---|---|---|")
    for (line, decision, selection), count in sorted(tally.items(), key=lambda kv: (kv[0][0], -kv[1])):
        out.append("| %s | %s / %s | %d |" % (line, decision or "—", selection or "—", count))
    out.append("")
    adopted_stats = {}
    for chain in tight_chains:
        adopted_stats.setdefault(chain["line"], []).append(len(chain["adopted_rounds"]))
    for line in LINES:
        if line in adopted_stats:
            out.append("- %s 线各链采纳轮数：%s" % (line, adopted_stats[line]))
    out.append("")

    # ---- 结论 ----
    out.append("## 结论（如实呈现，含负结果）")
    out.append("")
    out.append("（依上表数字自动判定方向；机制解读基于本次运行账本核查，重跑后需重新核对。）")
    out.append("")
    for line in LINES:
        row = next(r for r in table if r["line"] == line)
        vals = {arm: row["%s_hidden_mean" % arm] for arm in LADDER}
        if all(vals.values()):
            ranked = sorted(LADDER, key=lambda a: float(vals[a]), reverse=(DIRECTION[line] == "higher"))
            best = ranked[0]
            position = "、".join("%s(%s)" % (a, vals[a]) for a in ranked)
            out.append("- **%s 线**（%s 越%s越好）：排序 %s。最优臂=%s。" % (
                line, PRIMARY[line], "高" if DIRECTION[line] == "higher" else "低", position, best))
    out.append("")
    # 动态机制证据
    total_calls = sum(len(c["rounds"]) for c in tight_chains)
    fallback = sum(1 for c in tight_chains for r in c["rounds"]
                  if not (r.get("reason") or "").startswith("model_json_validated"))
    locked = [(c["line"], c["seed"]) for c in tight_chains if not c["adopted_rounds"]]
    adopted_once = [(c["line"], c["seed"]) for c in tight_chains if len(c["adopted_rounds"]) == 1]
    proxy_vetoed = sum(count for (line, decision, selection), count in tally.items() if selection == "hold_proxy_degraded")
    adopted_total = sum(len(c["adopted_rounds"]) for c in tight_chains)
    out.append("### 预期不成立：紧闸门 agent 没有落在 rule ≈ periodic 与 loosened 之间")
    out.append("")
    out.append("任务预期谱系 static < rule ≈ periodic < agent-tight < agent-loosened。**实测三线 agent-tight 均低于 "
               "periodic/rule/agent-loosened**（仅高于 static）：A 0.4113、B 377.5、C 54.57。这是明确的负结果，如实报告。")
    out.append("")
    out.append("机制（本次 9 链 × 10 轮账本核查）：")
    out.append("")
    out.append("1. **死闸门锁链，锁死即无恢复**：%d/%d 链采纳数为 0（%s），另有 %d 链仅第 1 轮采纳后连守"
               "（%s）。LLM 全部 %d 次调用回复合法 JSON（确定性回退触发 %d 次），提案不是瓶颈——"
               "瓶颈在闸门：候选不严格改进公开指标、或低于 min_delta、或代理守卫否决，代码一律自动保父。" % (
                   len(locked), len(tight_chains), "、".join("%s/%d" % x for x in locked) or "无",
                   len(adopted_once), "、".join("%s/%d" % x for x in adopted_once) or "无", total_calls, fallback))
    out.append("2. **temperature=0 的确定性提案使锁死不可逆**：锁定链每轮收到几乎相同的请求、重复同一提案"
               "（如 C/44 连续 10 轮 platform_delta 逐位相同），无探索机制，永无翻盘机会。这与松绑臂的"
               "多试验搜索形成“恢复能力”的对照。")
    out.append("3. **三种锁法**：A/43、A/44、B/43、B/44 是公开口径不改进（hold_no_strict_platform_improvement）；"
               "**C/44 独特**——公开严格改进且过 min_delta（delta≈3.74 vs 阈值 0.26）连续 10 轮，但代理守卫"
               "（worst-group/tail RMSE 口径）十轮全否决（hold_proxy_degraded 共 %d 轮）：代理口径与平台口径"
               "冲突时代理守卫反而挡住了公开可见的改进，是“守卫设计目标（防稳健性换改进）反向咬合”的直接证据。" % proxy_vetoed)
    out.append("4. **高成本低自主的悖论**：紧闸门每轮必训（无 skip），累计 epoch 开销 A238/B65/C70，A、B 两线"
               "反而高于松绑臂（80/28），即 agent-tight 花了更多预算换来更差终局——闸门约束吞掉了全部自主性。")
    out.append("5. **闸门通过时两臂同量级**：被采纳的 4 链（A/42、B/42、C/42、C/43）终局与 agent-loosened 同档"
               "（如 A/42 hidden 0.5754 vs loosened A/42 0.5796），说明差异不在模型提案质量，而在“放行率”。")
    out.append("")
    out.append("### 对 Freehand 交互效应叙事的含义（与 E6 拼面）")
    out.append("")
    out.append("Freehand（arXiv 2612.02442）在通用 harness 域发现“模型能力 × 约束水平”交互：前沿模型配极简约束占优、"
               "低档模型配重约束占优。本假平台上，27B 档模型的提案质量本身没有问题（合法率 %d/%d、采纳链与松绑同量级），"
               "但紧约束把提案的放行率压到 %d/%d 轮，收益被闸门窒息——方向上支持“能力达标后，约束是边际瓶颈”的"
               "半边结论；E6（能力轴：更强/更弱模型跨五臂）将补齐另一半交互面。" % (
                   total_calls - fallback, total_calls, adopted_total, total_calls))
    out.append("")
    out.append("### 口径注记")
    out.append("")
    out.append("- 紧闸门源 = agent\\纯agent\\harness\\backup\\20261126-pre-raw-agent\\contest_submission.py（松绑改造前 "
               "active 版，只读复制）；对历史的唯一适配 = 文件尾部补 predict_batch（本地 harness.py 批量 predict 入口，"
               "逐样本复用官方单样本 predict），训练与闸门逻辑零改动。")
    out.append("- agent-tight 每轮恰 1 次模型调用（Qwen/Qwen3.8-27B，与 E2 llm 臂同档同网关），共 %d 次真调用；"
               "宽度不可改，epoch_cost = epochs，每轮上限 A64/B32/C30 天然满足（ALLOWED 上限 A28/B15/C20）。"
               "但该版本无轮间预算账本、无 skip（每轮必训），累计开销口径见表格并在正文如实讨论。" % total_calls)
    out.append("- B 线 LOBO 代理每轮另训折内诊断模型（从零、不作为产物提交），产生额外算力但不占平台预算口径；"
               "C 线代理为分组 worst/tail 评估（不训模型）。")
    out.append("- seed 43/44 影子 app 与 E2 同机制：运行时图与终版逐位一致（硬链接），仅 baselines/configs 的 seed "
               "字段不同；起点 checkpoint 与 E2 四臂完全同源（官方 seed42 / 同配方合成 43、44）。")
    out.append("- 公开标量统一经 score.evaluate、隐藏统一经 freeze_eval（sha256 核对后走 harness.py 官方 predict 入口），"
               "每链第 10 轮后只评一次；tight 臂的取舍依据公开片平台标量 + 公开数据代理口径，全程不接触隐藏片。")
    out.append("")
    (E2A_OUT / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("汇总完成：%s" % E2A_OUT)
    for name in ("results.csv", "table3_autonomy_ladder.csv", "figure2_data.csv", "summary.md"):
        print("  - %s" % (E2A_OUT / name))


if __name__ == "__main__":
    main()
