# -*- coding: utf-8 -*-
"""E2a 约束阶梯补臂：agent-tight（早期紧闸门 harness 一代）× A/B/C × seed 42/43/44 × 10 轮。

紧闸门版 = 松绑改造（raw-agent，2026-11-26）前的 active 提交，取自只读备份：
  agent\\纯agent\\harness\\backup\\20261126-pre-raw-agent\\contest_submission.py
判定标准（任务定义）：存在"候选不优于父时代码自动保父"的确定性闸门且对逐轮决策生效——
  - min_delta 换父最小增益闸门（A 绝对 0.005；B/C 相对父指标 0.5%）；
  - 代理守卫 _guard（PROXY_MAX_DROP，B 线另有 LOBO 折内复核）；
  - LLM 回复非法/越白名单时确定性回退 DEFAULTS（deterministic_fallback_*）；
  - 窄参数空间（网络宽度/种子不可改），每轮恰 1 次模型调用 + 1 个候选；
  - _select：候选不严格改进 / 低于 min_delta / 代理退化 → 代码自动保父（hold_*）。
与终版（松绑 = agent-loosened，闸门移除、多试验搜索、宽参数空间）的本质区别即在此。

对历史的唯一适配（不动训练与闸门逻辑）：尾部补 predict_batch——本地 harness.py 的
predict 批量入口，逐样本复用官方 predict；紧版时代的平台入口是单样本 predict。

公平性：与 E2 同一起点 checkpoint、同一公开数据、同一评分口径（score.evaluate 平台标量 +
freeze_eval 隐藏代理）；每轮 max_epoch_cost 上限口径 A64/B32/C30——紧版宽度不可改，
epoch_cost = epochs × hidden / 父宽 = epochs，ALLOWED 上限 A28/B15/C20 天然落在上限内。
seed 43/44 影子 app 与 E2 同机制：仅 baselines/configs 的 seed 字段不同（断链防穿透）。

用法（在 论文实验 目录下）：
  py e2a_run.py --smoke                     # 冒烟：key 验证 + A/seed42 紧臂 1 轮真调用
  py e2a_run.py --lines A,B,C --seeds 42,43,44   # 全量 9 链
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # 论文实验
HARNESS = HERE / "harness"                      # 终版 harness 副本（不改动其既有文件）
LOCAL_PLATFORM = HARNESS / "tools" / "local_platform"
E2A_OUT = HERE / "e2a_outputs"
APPS = E2A_OUT / "apps"
RUNS = E2A_OUT / "runs"

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(HARNESS / "tools"))
sys.path.insert(0, str(LOCAL_PLATFORM))
sys.path.insert(0, str(LOCAL_PLATFORM / "runner"))

import e2_run  # noqa: E402  复用：STARTS/PKG_NAMES/OFFICIAL_PKG_ROOT/_mirror_tree/_check_pytrio_key

# 紧闸门源（归档内只读备份，绝不改动）
TIGHT_SOURCE = HARNESS / "backup" / "20261126-pre-raw-agent" / "contest_submission.py"
LINES_ALL = ("A", "B", "C")
SEEDS_ALL = (42, 43, 44)
ROUNDS = 10

PREDICT_SHIM = '''

# ---- E2a 本地评测入口适配（唯一改动，不触碰上方训练/闸门逻辑）----
def predict_batch(samples, model_dir):
    """本地 harness.py 的 predict 批量入口：逐样本复用官方单样本 predict。"""
    return [predict(sample, model_dir) for sample in samples]
'''


def tight_app(seed):
    """紧闸门 app：seed=42 与终版同源（除 contest_submission.py 为紧版外逐位一致）；
    43/44 影子 app，仅 baselines/configs 的 seed 字段不同。"""
    root = APPS / ("tight-seed-%d" % seed)
    if (root / "contest_submission.py").exists():
        return root
    root.mkdir(parents=True, exist_ok=True)
    target = root / "harness.py"
    if not target.exists():
        try:
            os.link(str(HARNESS / "harness.py"), str(target))
        except OSError:
            shutil.copyfile(str(HARNESS / "harness.py"), str(target))
    # 紧闸门 contest_submission.py：源只读，此处为本地副本 + predict_batch 适配尾段
    code = TIGHT_SOURCE.read_text(encoding="utf-8") + PREDICT_SHIM
    (root / "contest_submission.py").write_text(code, encoding="utf-8")
    baselines = e2_run._mirror_tree(HARNESS / "baselines", root / "baselines")
    if seed != 42:
        for line in LINES_ALL:
            target = baselines / "configs" / (line + ".json")
            config = json.loads((HARNESS / "baselines" / "configs" / (line + ".json")).read_text(encoding="utf-8"))
            config["seed"] = seed
            if target.exists():
                target.unlink()   # 断开硬链接：不穿透改原 harness 冻结 profile
            target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    e2_run._mirror_tree(HARNESS / "knowledge_base", root / "knowledge_base")
    e2_run._mirror_tree(HARNESS / "prompts", root / "prompts")
    return root


def _run_tight_arm(line, seed, rounds=ROUNDS, out_root=None):
    """agent-tight 臂：复用终版假平台 host.py 十轮驱动（FramedRnd → PyTRIO 网关）。
    起点包与 E2 完全同源：seed42 官方包；43/44 用 E2 已合成的起点（不重训）。"""
    import host  # noqa: E402
    pkg_root = e2_run.OFFICIAL_PKG_ROOT if seed == 42 else e2_run.STARTS / ("seed-%d" % seed)
    start = Path(pkg_root) / e2_run.PKG_NAMES[line]
    if not (start / "checkpoint.npz").exists():
        raise RuntimeError("起点包缺失（应已由 E2 生成）：%s" % start)
    if out_root is None:
        out_root = RUNS / "tight" / ("seed-%d" % seed)
    return host.run(line, rounds, str(tight_app(seed)), out_root, hidden=(rounds == ROUNDS), pkg_root=pkg_root)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lines", default=",".join(LINES_ALL))
    ap.add_argument("--seeds", default=",".join(str(s) for s in SEEDS_ALL))
    ap.add_argument("--rounds", type=int, default=ROUNDS)
    ap.add_argument("--smoke", action="store_true", help="冒烟：key 验证 + A/seed42 紧臂 1 轮真调用")
    args = ap.parse_args()
    lines = [l.strip().upper() for l in args.lines.split(",") if l.strip()]
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    E2A_OUT.mkdir(parents=True, exist_ok=True)
    if not TIGHT_SOURCE.exists():
        raise SystemExit("紧闸门源备份缺失：%s" % TIGHT_SOURCE)

    if args.smoke:
        e2_run._check_pytrio_key()
        result = _run_tight_arm("A", 42, rounds=1, out_root=E2A_OUT / "smoke")
        row = result["rounds"][0]
        receipt = Path(E2A_OUT / "smoke" / "A" / "round-01" / "candidate" / "decision.json")
        status = "n/a"
        if receipt.exists():
            status = json.loads(receipt.read_text(encoding="utf-8")).get("decision_status")
        print("[smoke] tight round1 selected=%s adopted=%s decision_status=%s public=%s" % (
            row["selected_artifact_id"], row["adopted"], status, row["public"]), flush=True)
        print("[smoke] 通过。正式跑：py e2a_run.py", flush=True)
        return

    e2_run._check_pytrio_key()
    for line in lines:
        for seed in seeds:
            print("== agent-tight / %s / seed %d ==" % (line, seed), flush=True)
            _run_tight_arm(line, seed, rounds=args.rounds)
    print("全部完成。汇总：py e2a_analyze.py")


if __name__ == "__main__":
    main()
