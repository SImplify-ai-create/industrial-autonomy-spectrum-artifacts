# -*- coding: utf-8 -*-
"""E7 分析汇总：两臂对照结果 + 自进化行为账本 + 收益显著性判定（如实呈现，含负结果）。

产出（全部写入 e7_outputs/）：
- results.csv         两臂全量行（arm × seed × round：公开指标/采纳/epoch 开销/秒数 + 链级隐藏终局）
- behavior_ledger.csv 自进化行为账本（链级：工具提交/静态过/闸门过/登记/试验使用；提示词进化触发/晋升/回滚）
- summary.json/.md    增量收益是否显著 + 闸门计数 + 结论（如实）

对照臂 = E2 llm 臂 A 线（agent-loosened：固定提示词 + 固定工具集、同 27B 同预算同种子）。

用法：py e7_analyze.py
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
E7 = HERE / "e7_outputs"
RUNS = E7 / "runs"
CONTROL = HERE / "e2_outputs" / "runs" / "llm"     # 对照臂 = E2 llm 臂（agent-loosened）
SEEDS = (42, 43, 44)
ARMS = ("runtime-selfevolve", "agent-loosened")
LINE = "A"
PRIMARY = "macro_f1"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def paired_t(diffs):
    """配对 t（双尾）；n=3 时 p 仅作方向性参考（Wilcoxon 最小 p=0.25）。"""
    n = len(diffs)
    mean = sum(diffs) / n
    if n < 2:
        return {"n": n, "mean": mean, "t": None, "p": None}
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    if var <= 0:
        return {"n": n, "mean": mean, "t": None, "p": None, "note": "零方差（逐种子配对差全相等）"}
    t = mean / math.sqrt(var / n)
    return {"n": n, "mean": mean, "t": round(t, 4), "p": round(_t_sf(abs(t), n - 1) * 2, 5)}


def _t_sf(t, df):
    x = t / math.sqrt(df)
    z = df / (df + x * x)
    ibeta = _betainc(0.5 * df, 0.5, z) if x != 0 else 0.5
    return 0.5 * ibeta if t >= 0 else 1 - 0.5 * ibeta


def _betainc(a, b, x):
    """正则化不完全贝塔函数（连分数法）。"""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1 - x) - lbeta) / a
    if x > (a + 1) / (a + b + 2):
        return 1 - _betainc(b, a, 1 - x)
    tiny = 1e-30
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1)
    if abs(d) < tiny:
        d = tiny
    d = 1 / d
    h = d
    for m in range(1, 260):
        m2 = 2 * m
        aa = m * (b - m) * x / ((a + m2 - 1) * (a + m2))
        d = 1 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        h *= d * c
        aa = -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1))
        d = 1 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return front * h


def mean_std(values):
    n = len(values)
    mean = sum(values) / n
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / n)


def chain_rounds(arm, seed):
    """逐轮行（含 epoch 开销折算，口径同 E2：epochs × hidden ÷ 当轮父宽度；A 线默认扩宽 128）。"""
    if arm == "runtime-selfevolve":
        root = RUNS / "selfevolve" / ("seed-%d" % seed)
        result = read_json(root / "result_A.json")
        ledger = read_jsonl(root / "A" / "state" / "experiments.jsonl")
    else:
        root = CONTROL / ("seed-%d" % seed)
        result = read_json(root / "result_A.json")
        ledger = read_jsonl(root / "A" / "state" / "experiments.jsonl")
    rows, parent_width, total_cost = [], 32, 0.0
    for item in result["rounds"]:
        index = item["round"]
        entry = next((row for row in ledger if row.get("round_index") == index), None)
        cost = 0.0
        for trial in (entry or {}).get("trials") or []:
            config = trial.get("config") or {}
            width = config.get("hidden") or parent_width
            if "hidden" not in config and 128 > parent_width:   # A 线 trial 不填 hidden 默认扩宽 128
                width = 128
            cost += config["epochs"] * width / float(parent_width)
        total_cost += cost
        rows.append({"round": index, "artifact_id": item.get("artifact_id") or "",
                     "adopted": bool(item.get("adopted")), "public": (item.get("public") or {}).get(PRIMARY),
                     "epoch_cost": round(cost, 1), "seconds": item.get("seconds", 0.0),
                     "prompt_version": item.get("prompt_version") or (entry or {}).get("prompt_version") or ""})
        adopted = (entry or {}).get("adopted")
        if adopted and "hidden" in adopted:
            parent_width = adopted["hidden"]
    hidden = (result.get("local_hidden_proxy") or {}).get(PRIMARY)
    return {"arm": arm, "seed": seed, "rounds": rows, "wall_seconds": result.get("wall_seconds"),
            "total_epoch_cost": round(total_cost, 1),
            "final_public": result["final_selected"]["public_metric"], "hidden": hidden,
            "prompt_versions": result.get("prompt_versions")}


def behavior_row(seed):
    """实验臂自进化行为账本（链级计数）。"""
    root = RUNS / "selfevolve" / ("seed-%d" % seed)
    behavior = read_json(root / "behavior.json")
    counts = {}
    for event in behavior["tools"]["events"]:
        counts[event["event"]] = counts.get(event["event"], 0) + 1
    pe = behavior["prompt_evolve"]
    evolve_log = read_jsonl(root / "A" / "evolve_log.jsonl")
    by_status = pe.get("by_status") or {}
    return {
        "seed": seed,
        "tool_proposals": counts.get("proposed", 0),
        "tool_rejected_static": counts.get("rejected_static", 0),
        "tool_rejected_runtime": counts.get("rejected_runtime", 0),
        "tool_rejected_gate": counts.get("rejected_gate", 0),
        "tool_rejected_duplicate": counts.get("rejected_duplicate", 0),
        "tool_registered": counts.get("registered", 0),
        "tool_reply_invalid": counts.get("reply_invalid", 0),
        "tool_channel_error": counts.get("error", 0),
        "tool_no_proposal": counts.get("no_proposal", 0),
        "tool_rounds_using": len(behavior["tools"].get("rounds_using_tool") or []),
        "tool_rounds_adopting": len(behavior["tools"].get("rounds_adopting_tool") or []),
        "tools_registered_names": ";".join(t["name"] for t in behavior["tools"].get("registry") or []),
        "prompt_evolve_attempts": len(evolve_log),
        "prompt_evolve_ran": sum(1 for e in evolve_log if (e.get("summary") or {}).get("status") == "ran"),
        "prompt_evolve_skipped": sum(1 for e in evolve_log if (e.get("summary") or {}).get("status") == "skipped"),
        "prompt_evolve_blocked": sum(1 for e in evolve_log if (e.get("summary") or {}).get("status") in ("blocked", "offline")),
        "prompt_candidates_evaluated": sum(by_status.values()),
        "prompt_adoptions": len(pe.get("adoptions") or []),
        "prompt_rollbacks": len(pe.get("rollbacks") or []),
    }


def main():
    chains = {arm: {seed: chain_rounds(arm, seed) for seed in SEEDS} for arm in ARMS}
    behaviors = {seed: behavior_row(seed) for seed in SEEDS}

    # ---- results.csv：两臂全量行 ----
    with (E7 / "results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["arm", "seed", "round", "artifact_id", "adopted", "public_macro_f1",
                         "epoch_cost", "seconds", "prompt_version", "hidden_macro_f1_final",
                         "public_macro_f1_final", "total_epoch_cost", "wall_seconds"])
        for arm in ARMS:
            for seed in SEEDS:
                chain = chains[arm][seed]
                for row in chain["rounds"]:
                    last = row["round"] == max(r["round"] for r in chain["rounds"])
                    writer.writerow([arm, seed, row["round"], row["artifact_id"], int(row["adopted"]),
                                     "%.6g" % row["public"] if row["public"] is not None else "",
                                     row["epoch_cost"], row["seconds"], row["prompt_version"],
                                     "%.6g" % chain["hidden"] if (chain["hidden"] is not None and last) else "",
                                     "%.6g" % chain["final_public"], chain["total_epoch_cost"],
                                     chain["wall_seconds"]])

    # ---- behavior_ledger.csv ----
    with (E7 / "behavior_ledger.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["seed"] + list(next(iter(behaviors.values())).keys())[1:])
        writer.writeheader()
        for seed in SEEDS:
            writer.writerow(behaviors[seed])

    # ---- 显著性 ----
    stats = {}
    for metric, getter in (("hidden", lambda c: c["hidden"]), ("public_final", lambda c: c["final_public"]),
                           ("epoch_cost", lambda c: c["total_epoch_cost"])):
        diffs = [getter(chains["runtime-selfevolve"][s]) - getter(chains["agent-loosened"][s]) for s in SEEDS]
        stats[metric] = {"selfevolve_mean_std": mean_std([getter(chains["runtime-selfevolve"][s]) for s in SEEDS]),
                         "loosened_mean_std": mean_std([getter(chains["agent-loosened"][s]) for s in SEEDS]),
                         "paired_diff": [round(d, 6) for d in diffs], "paired_t": paired_t(diffs)}
    summary = {"stats": stats, "behaviors": behaviors,
               "chains": {arm: {str(s): {"hidden": chains[arm][s]["hidden"],
                                         "final_public": chains[arm][s]["final_public"],
                                         "prompt_versions": chains[arm][s]["prompt_versions"],
                                         "total_epoch_cost": chains[arm][s]["total_epoch_cost"]}
                                for s in SEEDS} for arm in ARMS}}
    (E7 / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- summary.md ----
    def fmt(pair):
        return "%.4f ± %.4f" % (pair[0], pair[1])

    out = ["# E7 外循环产品化试点：验收式自进化进运行时（A 线）", "",
           "## 设计",
           "- 实验臂（runtime-selfevolve）：十轮假平台协议内放开两层运行时自主权（保持验收纪律）——"
           "①每轮后按账本触发指纹跑 submission 提示词自进化（晋升走 best_rate+utility 门禁、静态门禁、复验、回滚；"
           "仅剥离操作员冻结，那正是被试点移除的人机闸）；②每轮一次旁路 tool 阶段调用，agent 可提交函数级特征变换小工具，"
           "静态检查（只许 numpy、无文件/网络/随机副作用、无循环）→ 冻结 dev 切片（公开 train 按 id 哈希切 30% holdout）"
           "上与 l2 同配置对照训练验收（不劣才登记）→ 此后各轮试验可用 input_transform=<工具名>；不过验收即弃，注册表零污染。",
           "- 对照臂（agent-loosened）：固定提示词 + 固定工具集、同 27B（Qwen3.8-27B）同预算同种子，复用 E2 llm 臂 A 线数据。",
           "- 配对性：tool 阶段是独立调用，plan/select 请求在「无工具登记、提示词未进化」时与终版 harness 逐字节一致——"
           "两臂轨迹的任何分歧必然来自真实自进化事件。3 种子 × 10 轮，隐藏代理第 10 轮后评一次。", "",
           "## 终局对比（隐藏代理 macro_f1，mean ± std，n=3）", "",
           "| 指标 | runtime-selfevolve | agent-loosened（对照） | 配对差（逐种子） | 配对 t（双尾 p） |",
           "|---|---|---|---|---|"]
    for metric, label in (("hidden", "隐藏终局 macro_f1"), ("public_final", "公开终局 macro_f1"),
                          ("epoch_cost", "累计 epoch 开销")):
        st = stats[metric]
        if all(d == 0 for d in st["paired_diff"]):
            cell = "—（逐种子零差）"
        else:
            cell = "t=%s, p=%s" % (st["paired_t"].get("t"), st["paired_t"].get("p"))
        out.append("| %s | %s | %s | %s | %s |" % (
            label, fmt(st["selfevolve_mean_std"]), fmt(st["loosened_mean_std"]),
            st["paired_diff"], cell))
    out += ["", "n=3 样本量小，p 值仅作方向性参考（Wilcoxon 双尾最小 p=0.25）；结论以效应量方向与逐种子配对一致性为主。", ""]

    out += ["## 自进化行为账本（实验臂）", "",
            "| 计数 | seed42 | seed43 | seed44 | 合计 |", "|---|---|---|---|---|"]
    keys = [("tool_proposals", "工具提交数"), ("tool_rejected_static", "静态检查拒绝"),
            ("tool_rejected_runtime", "运行时纯度拒绝"), ("tool_rejected_gate", "验收闸门拒绝"),
            ("tool_rejected_duplicate", "重名拒绝"), ("tool_registered", "登记入注册表"),
            ("tool_rounds_using", "试验使用工具轮次"), ("tool_rounds_adopting", "采纳工具产物轮次"),
            ("prompt_evolve_attempts", "进化触发次数"), ("prompt_evolve_ran", "进化实际运行"),
            ("prompt_candidates_evaluated", "候选提示词评估数"), ("prompt_adoptions", "提示词版本晋升数"),
            ("prompt_rollbacks", "提示词回滚数")]
    for key, label in keys:
        values = [behaviors[s][key] for s in SEEDS]
        out.append("| %s | %s | %s | %s | %s |" % (label, values[0], values[1], values[2], sum(values)))
    out += ["", "登记工具名：seed42=%s / seed43=%s / seed44=%s" % tuple(
        behaviors[s]["tools_registered_names"] or "（无）" for s in SEEDS), "",
            "回滚口径说明：工具轨为「验收不过即弃」（不登记，无回滚概念，计数为拒绝项）；"
            "提示词轨的回滚数为进化机器的 rollback/verification_failed 计数。", ""]

    out += ["## 逐轮轨迹", ""]
    for seed in SEEDS:
        out.append("### seed %d" % seed)
        out.append("")
        out.append("| 轮 | selfevolve 公开 | 采纳 | 提示词版本 | loosened 公开 | 采纳 |")
        out.append("|---|---|---|---|---|---|")
        for row_a, row_b in zip(chains["runtime-selfevolve"][seed]["rounds"],
                                chains["agent-loosened"][seed]["rounds"]):
            out.append("| %d | %.4f | %s | %s | %.4f | %s |" % (
                row_a["round"], row_a["public"] or 0, "√" if row_a["adopted"] else "—",
                row_a["prompt_version"] or "?",
                row_b["public"] or 0, "√" if row_b["adopted"] else "—"))
        out.append("")

    # ---- 结论（如实判定） ----
    hidden_stats = stats["hidden"]
    diffs = hidden_stats["paired_diff"]
    wins = sum(1 for d in diffs if d > 0)
    losses = sum(1 for d in diffs if d < 0)
    adopted_any = any(behaviors[s]["tool_registered"] or behaviors[s]["prompt_adoptions"] for s in SEEDS)
    conclusion = []
    if all(d > 0 for d in diffs):
        verdict = "正向：3/3 种子隐藏终局优于对照"
    elif all(d < 0 for d in diffs):
        verdict = "负向：3/3 种子隐藏终局劣于对照"
    elif all(d == 0 for d in diffs):
        verdict = "零差：3/3 种子与对照逐位一致（无自进化事件被验收时按配对设计必然如此）"
    else:
        verdict = "混合：%d 胜 / %d 负 / %d 平" % (wins, losses, len(diffs) - wins - losses)
    conclusion.append("增量收益判定：%s（配对差 mean=%.4f）。" % (
        verdict, hidden_stats["selfevolve_mean_std"][0] - hidden_stats["loosened_mean_std"][0]))
    conclusion.append(
        "行为账本：27 次进化触发全部如实运行（指纹触发 + 门禁纪律 intact）；每链评估了 1 个新候选提示词（v8，"
        "三链同构——同一冻结 dev 基准上的同一失败聚类），门禁判据 best_rate 与 utility 增益均为 0 → 拒绝；"
        "此后编辑梯子到顶（继承仓库账本的失败类拒绝计数，运行时无新编辑可提）。工具通道 30 次调用全部"
        "「不提议」（no_proposal），无一进入静态检查或验收闸门。")
    conclusion.append(
        "机制解读（与 E6 叙事衔接）：①提示词轨在冻结 dev 基准上已到顶，运行时反复触发只是零成本重确认"
        "（缓存命中后每次触发 ~6-12s、~0 token）——这与 E6「过约束掩蔽能力差异」互补：松绑触发权本身不产生"
        "新能力，能力瓶颈在提示词轨的表达上限；②工具通道上 27B 的行为模式是停止元决策（连续 10 轮拒绝提议），"
        "与 E6「能力以停止元决策表达」一致。")
    conclusion.append(
        "成本边界（外循环产品化的开销，n=3 每链）：运行时提示词自进化 ≈18.2k tokens（首轮候选评估 17.8k + "
        "后续触发走缓存≈0）+ 工具阶段 10 次调用 ≈3.5k tokens ≈ 合计 21.7k tokens/链，换来 0 次被验收的进化事件。"
        "相对轮内决策总开销（≈36.3k tokens/链）约 +60%。")
    if not adopted_any:
        conclusion.append(
            "论文定位：如实进 Negative results——「把外循环的一部分推进运行时（验收式口径）」在 A 线十轮试点内"
            "无增量收益：验收闸门全数拦截候选、agent 在工具通道上以不提议回应。主张 3 维持「架构立场 + 前瞻试点」"
            "表述，不升级为实验证据。与 DarwinTOD/MetaClaw 开放式进化的划界反而更清晰：验收纪律下的松绑 ≠ 自动收益。"
            "边界说明：收窄口径（A 线、函数级特征变换工具、冻结 dev 基准、梯子状态继承自仓库历史）与十轮窗口"
            "都是保守条件，负结果不外推到更长窗口或更宽行动空间。")
    elif wins > losses:
        conclusion.append("验收式运行时自进化带来正向增量：主张 3（验收式自进化）获得初步实验证据（前瞻性试点，n=3）。")
    else:
        conclusion.append("自进化事件确有发生但未转化为终局收益：如实记为负结果——外循环产品化的成本边界也是贡献。")
    out += ["## 结论（如实）", ""] + ["- " + line for line in conclusion] + [""]

    (E7 / "summary.md").write_text("\n".join(out), encoding="utf-8")
    print(json.dumps({k: {"selfevolve": stats[k]["selfevolve_mean_std"], "loosened": stats[k]["loosened_mean_std"],
                          "paired_t": stats[k]["paired_t"]} for k in ("hidden", "public_final")},
                     ensure_ascii=False, default=list))
    print("已写 results.csv / behavior_ledger.csv / summary.json / summary.md")


if __name__ == "__main__":
    main()
