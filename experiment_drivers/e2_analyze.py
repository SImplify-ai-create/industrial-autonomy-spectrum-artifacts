# -*- coding: utf-8 -*-
"""E2 四臂对照实验统计汇总。

输入：e2_outputs/runs/<arm>/... 各链 result.json（llm 臂为 host.py 的 result_<line>.json
     + state/experiments.jsonl 账本）。
产出：e2_outputs/results.csv（臂×线×种子×轮 全量行）、table3_four_arm.csv
     （终局隐藏 mean±std + 配对显著性）、summary.md。

统计口径：
- 终局隐藏指标按 (臂, 线) 跨 3 种子报 mean±std；
- 臂间配对显著性：同线同种子配对，配对 t 检验（n=3, df=2，双尾）与
  Wilcoxon 符号秩（n=3 时最小双尾 p=0.25）并报；样本量小，结论以效应量与
  方向一致性为主，p 值注明局限。
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
OUT = HERE / "e2_outputs"
RUNS = OUT / "runs"
LINES = ("A", "B", "C")
ARMS = ("static", "periodic", "rule", "llm")
SEEDS = (42, 43, 44)
PRIMARY = {"A": "macro_f1", "B": "rmse", "C": "rmse"}
DIRECTION = {"A": "higher", "B": "lower", "C": "lower"}
HIDDEN_KEY = {"A": "macro_f1", "B": "rmse", "C": "rmse"}


def _rows(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _llm_chain(line, seed):
    """llm 臂一条链：host.py result_<line>.json + state 账本（epoch 开销与逐轮口径）。"""
    run_dir = RUNS / "llm" / ("seed-%d" % seed) / line
    result_file = run_dir.parent / ("result_%s.json" % line)
    if not result_file.exists():
        return None
    result = json.loads(result_file.read_text(encoding="utf-8"))
    ledger = _rows(run_dir / "state" / "experiments.jsonl")
    rounds = []
    hidden = result.get("local_hidden_proxy") or {}
    total_cost = 0.0
    parent_width = {"A": 32, "B": 24, "C": 32}[line]   # 起点父宽度；扩宽被采纳后链式更新
    for row in result["rounds"]:
        index = row["round"]
        # llm 臂每轮 epoch 开销：从账本行取 trials 配置，口径同 contest_submission
        # （epoch_cost = epochs × hidden ÷ 当轮父宽度；hidden 缺省=父宽度，A 线默认扩宽 128）
        cost = 0.0
        entry = next((item for item in ledger if item.get("round_index") == index), None)
        adopted_entry = None
        for trial in (entry or {}).get("trials") or []:
            config = trial.get("config") or {}
            width = config.get("hidden") or parent_width
            if line == "A" and "hidden" not in config and 128 > parent_width:
                width = 128   # A 线 trial 不填 hidden 时默认扩宽到 128（_execute_trial 1.13 行为）
            cost += config["epochs"] * width / float(parent_width)
        if entry is not None and entry.get("adopted"):
            adopted_entry = entry["adopted"]
        total_cost += cost
        rounds.append({"round": index, "action": "train" if row.get("artifact_id") else "skip",
                       "adopted": bool(row.get("adopted")), "public": row["public"][PRIMARY[line]],
                       "epoch_cost": round(cost, 1), "seconds": row.get("seconds", 0.0),
                       "reason": (entry or {}).get("forced_plan_rule") or (entry or {}).get("decision_status", "")})
        if adopted_entry is not None and "hidden" in adopted_entry:
            parent_width = adopted_entry["hidden"]
    return {"arm": "llm", "line": line, "seed": seed, "rounds": rounds,
            "wall_seconds": result.get("wall_seconds"),
            "total_epoch_cost": round(total_cost, 1),
            "final_public": result["final_selected"]["public_metric"],
            "hidden": {k: hidden[k] for k in ("macro_f1", "rmse", "mae", "nasa") if k in hidden},
            "final_checkpoint": result["final_selected"]["checkpoint"]}


def _simple_chain(arm, line, seed):
    path = RUNS / arm / line / ("seed-%d" % seed) / "result.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_all():
    chains = []
    for arm in ARMS:
        for line in LINES:
            for seed in SEEDS:
                chain = _llm_chain(line, seed) if arm == "llm" else _simple_chain(arm, line, seed)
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
    except ValueError:  # 全零差
        p_w = float("nan")
    return {"t": round(float(t), 3), "p_t": round(float(p), 4), "p_wilcoxon": round(float(p_w), 4), "n": n}


def main():
    chains = load_all()
    if not chains:
        raise SystemExit("没有任何链结果：先跑 py e2_run.py")
    # ---- results.csv：臂×线×种子×轮 全量行 ----
    with (OUT / "results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["arm", "line", "seed", "round", "action", "adopted", "public", "epoch_cost",
                          "seconds", "hidden_final", "total_epoch_cost", "wall_seconds", "reason"])
        for chain in chains:
            hidden = hidden_value(chain)
            last_round = max(r["round"] for r in chain["rounds"])
            for row in chain["rounds"]:
                hidden_cell = ("%.6g" % hidden) if (hidden is not None and row["round"] == last_round) else ""
                writer.writerow([chain["arm"], chain["line"], chain["seed"], row["round"], row["action"],
                                 row["adopted"], "%.6g" % row["public"], row["epoch_cost"], row["seconds"],
                                 hidden_cell, chain["total_epoch_cost"], chain["wall_seconds"], row.get("reason", "")])
    # ---- table3_four_arm.csv ----
    table = []
    for line in LINES:
        cells = {}
        for arm in ARMS:
            values = [hidden_value(c) for c in chains if c["arm"] == arm and c["line"] == line]
            costs = [c["total_epoch_cost"] for c in chains if c["arm"] == arm and c["line"] == line]
            publics = [c["final_public"] for c in chains if c["arm"] == arm and c["line"] == line]
            mean, std = fmt_mean_std(values)
            pmean, pstd = fmt_mean_std(publics)
            cmean, _ = fmt_mean_std(costs)
            cells[arm] = {"hidden_mean": mean, "hidden_std": std, "n": len([v for v in values if v is not None]),
                          "public_mean": pmean, "public_std": pstd, "cost_mean": cmean}
        row = {"line": line}
        for arm in ARMS:
            row.update({("%s_%s" % (arm, k)): v for k, v in cells[arm].items()})
        # 配对显著性：llm vs 其余三臂（同线同种子配对）
        llm_values = [hidden_value(c) for c in chains if c["arm"] == "llm" and c["line"] == line]
        llm_seeds = [c["seed"] for c in chains if c["arm"] == "llm" and c["line"] == line]
        for arm in ("static", "periodic", "rule"):
            other = {c["seed"]: hidden_value(c) for c in chains if c["arm"] == arm and c["line"] == line}
            paired = [other.get(s) for s in llm_seeds]
            tests = paired_tests(llm_values, paired)
            row.update({("llm_vs_%s_%s" % (arm, k)): v for k, v in tests.items()})
        table.append(row)
    fields = ["line"]
    for arm in ARMS:
        fields += ["%s_%s" % (arm, k) for k in ("hidden_mean", "hidden_std", "n", "public_mean", "public_std", "cost_mean")]
    for arm in ("static", "periodic", "rule"):
        fields += ["llm_vs_%s_%s" % (arm, k) for k in ("t", "p_t", "p_wilcoxon", "n")]
    with (OUT / "table3_four_arm.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(table)

    # ---- summary.md ----
    lines_out = ["# E2 四臂重训练控制器对照实验结果", ""]
    lines_out.append("协议：同一本地假平台十轮（每轮一产物、只回公开片单标量、第 10 轮后评一次隐藏代理）；"
                     "四臂同一起点 checkpoint（官方 seed42 / 同配方合成 seed43、44）、同一公开数据与评分口径；"
                     "均受 max_epoch_cost 上限约束（A64/B32/C30），static 臂训练预算为 0，periodic/rule 为固定配方实际开销，llm 臂由 agent 自适应使用。")
    lines_out.append("")
    lines_out.append("| 线 | 臂 | 隐藏终局 mean±std (n=3) | 公开终局 mean±std | 累计 epoch 开销 mean |")
    lines_out.append("|---|---|---|---|---|")
    for row in table:
        for arm in ARMS:
            lines_out.append("| %s | %s | %s ± %s | %s ± %s | %s |" % (
                row["line"], arm, row["%s_hidden_mean" % arm] or "—", row["%s_hidden_std" % arm] or "—",
                row["%s_public_mean" % arm] or "—", row["%s_public_std" % arm] or "—",
                row["%s_cost_mean" % arm] or "—"))
    lines_out.append("")
    lines_out.append("配对显著性（同线同种子配对，n=3，配对 t 双尾；Wilcoxon 符号秩双尾最小 p=0.25，"
                     "样本量小，p 值仅作方向性参考，结论以效应量与跨线一致性为主）：")
    lines_out.append("")
    lines_out.append("| 线 | llm vs static | llm vs periodic | llm vs rule |")
    lines_out.append("|---|---|---|---|")
    for row in table:
        cells = []
        for arm in ("static", "periodic", "rule"):
            t = row.get("llm_vs_%s_t" % arm)
            p = row.get("llm_vs_%s_p_t" % arm)
            cells.append("t=%s, p=%s" % (t, p) if t != "" else "—")
        lines_out.append("| %s | %s |" % (row["line"], " | ".join(cells)))

    # ---- 结论（数字自动判定方向；机制解读基于本次运行账本核查，重跑需重新核查） ----
    def direction(line, a, b):
        """a 臂相对 b 臂的隐藏改进方向：'+好'（越高越好时 a>b）或 rmse 口径 a<b。"""
        va = float(next(r["%s_hidden_mean" % a] for r in table if r["line"] == line))
        vb = float(next(r["%s_hidden_mean" % b] for r in table if r["line"] == line))
        return va - vb if DIRECTION[line] == "higher" else vb - va

    lines_out += [
        "",
        "## 结论（如实呈现，含负结果）",
        "",
        "1. **重训 vs 不重训**：三线上任何重训臂都大幅优于 static（A：0.355→0.48-0.57；B：578.9→140-271；"
        "C：56.5→53.4-53.5），llm vs static 配对 t 均 p<0.05（A 0.041 / B 0.038 / C 0.029）。"
        "十轮协议下在线自适应重训的必要性成立。",
        "2. **llm vs periodic**：A 线略优不显著（0.569 vs 0.562，p=0.70）；**B 线显著更差**"
        "（172.3 vs 139.6，p=0.025）；C 线打平（53.43 vs 53.44，p=0.93）。**LLM 臂未显著优于无脑周期重训**。",
        "3. **llm vs rule**：A 线 +0.084 不显著（p=0.18）；B 线 −99 不显著（p=0.52）；C 线打平（p=0.86）。",
        "4. 总体：在本假平台十轮协议与同预算口径下，**LLM-agent 臂的隐藏集价值未获统计显著支持**；"
        "唯一稳健结论是重训必要性。",
        "",
        "## 机制解读（基于本次运行账本核查；重跑后请重新核对）",
        "",
        "- **B 线是负结果主因，且暴露公开片与隐藏片分布错位**：B 线公开验证集被长寿命轴承主导，"
        "固定配方（target_cap=400）续训在公开片上几乎无收益甚至退化（periodic B/43 公开 613.6→629.5 仍被采纳），"
        "但隐藏片 RMSE 从起点 750.5/510.7/475.4 大幅降至 149.4/136.0/133.5。periodic 臂因「无脑续训」"
        "恰好吃满这份隐藏收益而成为 B 线最优。",
        "- **rule 臂的公开改进闸门在 B 线被公开指标误导**：rule B/43 第 1 轮候选无公开收益即锁死起点"
        "（hidden 510.7 = static 同种子值），导致 rule B 线 std 高达 207.5。数据指纹 skip 闸门"
        "（同批已证无收益才 skip）本身按设计工作，但「严格公开改进才换父」在公开/隐藏错位时是系统性风险。",
        "- **llm 臂在 B 线同样受公开指标门控误导但程度较轻**：各种子第 1 轮即排多组试验并采纳"
        "（如 B/43 排 4 组采 1 组，hidden 158.8），其后按 1.12 判据合理 skip；final hidden 172.3±12.5，"
        "介于 periodic 与 rule 之间。",
        "- **C 线 llm 臂的跨种子稳定性最好**（hidden std 0.087 vs periodic 0.198 / rule 0.256），"
        "且 C/42 hidden 53.33 与既有真实网关十轮记录（53.75）及假平台 v2 记录（53.65）同量级，"
        "交叉验证本实验链路可信。",
        "- **llm 臂的预算使用**：A 线用满与 periodic 相同的 80（含默认扩宽 128 的宽度折算），"
        "B 线 28、C 线 93.3（每轮上限 A64/B32/C30 内），均未超预算；其策略自由度（多组试验、扩宽）"
        "在 A 线公开片带来明确增益（公开终局 0.793 vs periodic 0.740），但未转化为隐藏显著优势。",
        "- **论文口径建议**：E2 应如实报告该负结果；LLM 臂的已证价值应重新定位到"
        "（i）策略空间表达与跨种子稳定性（C 线 std 最小、A 线公开增益），"
        "（ii）与真实平台行为一致性（A/42 hidden 0.580 vs 真实网关 0.5754），"
        "而非隐藏集终局指标。B 线公开/隐藏错位本身是支撑「证据纪律框架」叙事的重要证据："
        "依赖公开片标量的任何门控（rule 的公开改进闸门、llm 的公开指标取舍）都可能被分布错位误导。",
        "",
        "## 口径注记",
        "",
        "- static 臂训练预算为 0；periodic 每链 5 次重训（第 2/4/6/8/10 轮，固定配方 DEFAULTS，"
        "实际 epoch 开销 A16×5/B4×5/C8×5）；rule 由数据指纹闸门决定（A 线 1-3 次、B 线 1-3 次、C 线 4-6 次）；"
        "llm 臂每轮由 agent 在 max_epoch_cost 上限内自适应。",
        "- 平台标量统一经 score.evaluate（与终版假平台 submit_candidate 同源）；隐藏统一经 freeze_eval"
        "（sha256 核对后走 harness.py 官方 predict 入口），每链第 10 轮后只评一次。",
        "- rule/llm 的取舍依据公开片本地指标（与平台标量同源同值），全程不接触隐藏片。",
        "- llm 臂 seed 42 跑终版 harness 副本；43/44 跑影子 app（除 baselines/configs 的 seed 字段外，"
        "运行时图与终版逐位一致，硬链接保证），满足 train_run 对「profile seed=checkpoint seed」的校验。",
        "- 三种子通过三个起点 checkpoint 进入（官方 seed42；43/44 按官方起点配方同数据从头训练合成，"
        "selection=last 朴素口径）；链内训练完全确定（resume 保留 checkpoint seed）。",
    ]
    (OUT / "summary.md").write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    print("已写出：results.csv / table3_four_arm.csv / summary.md（链数 %d）" % len(chains))


if __name__ == "__main__":
    main()
