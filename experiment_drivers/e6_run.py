# -*- coding: utf-8 -*-
"""E6 能力×约束交互实验：模型档位（4B / 4B:peft）× 约束臂（agent-tight / agent-loosened）。

检验 Freehand（arXiv 2612.02442，通用 harness 域）的"模型能力×约束水平交互效应"在工业持续学习域
（本地假平台十轮协议）是否成立；27B 两格复用 E2a/E2 已有数据（e2a_outputs/runs/tight、
e2_outputs/runs/llm，A 线 3 种子），本脚本只跑新增 4 格：
  4B × agent-tight、4B × agent-loosened、4B:peft × agent-tight、4B:peft × agent-loosened
（A 线 × seed 42/43/44 × 10 轮，同 max_epoch_cost 口径，第 10 轮后评一次隐藏代理）。

换模型档位只改网关调用参数：worker.py 子进程逐轮读取 CONTEST_MODEL 环境变量（继承自本进程），
两臂 harness 代码不动（tight = E2a 装配的紧闸门版副本；loosened = 终版 harness/影子 app，
即 E2 的 llm 臂口径）。

预注册假设（不符预期也如实报）：
  4B 档 agent-tight > agent-loosened（弱模型提案质量不足，死闸门代码保父反而兜底）；
  27B 档已证松绑>紧闸门（E2a）——若 4B 档方向反转，则"能力升约束最优点左移"在 4B→27B 区间内成立。

用法（在 论文实验 目录下）：
  py e6_run.py --smoke                 # 冒烟：4B × tight × A/seed42 × 1 轮真调用
  py e6_run.py                         # 全量：2 档 × 2 臂 × 3 种子（A 线 10 轮）
  py e6_run.py --tiers 4b --arms tight --seeds 42   # 指定格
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
E6_OUT = HERE / "e6_outputs"
APPS = E6_OUT / "apps"
RUNS = E6_OUT / "runs"

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(HARNESS / "tools"))
sys.path.insert(0, str(LOCAL_PLATFORM))
sys.path.insert(0, str(LOCAL_PLATFORM / "runner"))

import e2_run  # noqa: E402  复用：STARTS/OFFICIAL_PKG_ROOT/_mirror_tree/_check_pytrio_key

# 紧闸门源（归档内只读备份，绝不改动）——与 e2a_run.py 同源同版本
TIGHT_SOURCE = HARNESS / "backup" / "20261126-pre-raw-agent" / "contest_submission.py"
PREDICT_SHIM = '''

# ---- E2a/E6 本地评测入口适配（唯一改动，不触碰上方训练/闸门逻辑）----
def predict_batch(samples, model_dir):
    """本地 harness.py 的 predict 批量入口：逐样本复用官方单样本 predict。"""
    return [predict(sample, model_dir) for sample in samples]
'''

# 网关模型档位（PyTRIO 注册名）；27B 复用既有数据，不在本脚本重跑
TIERS = {"4b": "Qwen/Qwen3.5-4B", "4b-peft": "Qwen/Qwen3.5-4B:peft:256k"}
ARMS = ("tight", "loosened")
LINE = "A"
SEEDS_ALL = (42, 43, 44)
ROUNDS = 10


def tight_app(seed):
    """E6 紧闸门 app（与 e2a_run.tight_app 同机制，落在 e6_outputs 下，不碰 e2a 产物）：
    seed=42 与终版同源（除 contest_submission.py 为紧版外逐位一致）；43/44 影子 app，
    仅 baselines/configs 的 seed 字段不同。"""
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
    code = TIGHT_SOURCE.read_text(encoding="utf-8") + PREDICT_SHIM
    (root / "contest_submission.py").write_text(code, encoding="utf-8")
    baselines = e2_run._mirror_tree(HARNESS / "baselines", root / "baselines")
    if seed != 42:
        target = baselines / "configs" / (LINE + ".json")
        config = json.loads((HARNESS / "baselines" / "configs" / (LINE + ".json")).read_text(encoding="utf-8"))
        config["seed"] = seed
        if target.exists():
            target.unlink()   # 断开硬链接：不穿透改原 harness 冻结 profile
        target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    e2_run._mirror_tree(HARNESS / "knowledge_base", root / "knowledge_base")
    e2_run._mirror_tree(HARNESS / "prompts", root / "prompts")
    return root


def run_cell(tier, arm, seed, rounds=ROUNDS):
    """跑一格一链：换模型档位只设 CONTEST_MODEL（worker.py 子进程逐轮读取）。
    tight 用 E6 自己的紧闸门 app；loosened 复用 E2 影子 app（运行时不写 app 目录，
    逐轮 state/history 都落在本格 out_root 下）。"""
    import host  # noqa: E402  tools/local_platform/host.py
    os.environ["CONTEST_MODEL"] = TIERS[tier]
    pkg_root = e2_run.OFFICIAL_PKG_ROOT if seed == 42 else e2_run.STARTS / ("seed-%d" % seed)
    start = Path(pkg_root) / e2_run.PKG_NAMES[LINE]
    if not (start / "checkpoint.npz").exists():
        raise RuntimeError("起点包缺失（应已由 E2 生成）：%s" % start)
    app = tight_app(seed) if arm == "tight" else e2_run.shadow_app(seed)
    out_root = RUNS / ("%s-%s" % (tier, arm)) / ("seed-%d" % seed)
    return host.run(LINE, rounds, str(app), str(out_root), hidden=(rounds == ROUNDS), pkg_root=pkg_root)


def check_tier(tier):
    """轻量验证该档位模型名在网关可用（1 次极小调用），失败则停下。"""
    key = os.environ.get("PYTRIO_API_KEY")
    if not key:
        raise SystemExit("PYTRIO_API_KEY 未设置：E6 需要真实网关。")
    import urllib.request  # noqa: E402
    payload = {"model": TIERS[tier], "messages": [{"role": "user", "content": "Reply with the single word OK."}],
               "max_tokens": 8, "temperature": 0, "enable_thinking": False}
    request = urllib.request.Request(
        "https://pytrio.com/api/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = json.loads(response.read().decode("utf-8"))
        text = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        print("[tier-check] 网关连通，%s 回复：%s" % (TIERS[tier], text.strip()[:40]), flush=True)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("档位 %s 验证失败：%s: %s" % (tier, type(exc).__name__, exc))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tiers", default=",".join(TIERS))
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--seeds", default=",".join(str(s) for s in SEEDS_ALL))
    ap.add_argument("--rounds", type=int, default=ROUNDS)
    ap.add_argument("--smoke", action="store_true", help="冒烟：4B × tight × A/seed42 × 1 轮真调用")
    args = ap.parse_args()
    tiers = [t.strip() for t in args.tiers.split(",") if t.strip()]
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    E6_OUT.mkdir(parents=True, exist_ok=True)
    if not TIGHT_SOURCE.exists():
        raise SystemExit("紧闸门源备份缺失：%s" % TIGHT_SOURCE)

    if args.smoke:
        check_tier("4b")
        result = run_cell("4b", "tight", 42, rounds=1)
        row = result["rounds"][0]
        receipt = RUNS / "4b-tight" / "seed-42" / LINE / "round-01" / "candidate" / "decision.json"
        status = "n/a"
        if receipt.exists():
            status = json.loads(receipt.read_text(encoding="utf-8")).get("decision_status")
        print("[smoke] 4B-tight round1 selected=%s adopted=%s decision_status=%s public=%s" % (
            row["selected_artifact_id"], row["adopted"], status, row["public"]), flush=True)
        print("[smoke] 通过。正式跑：py e6_run.py", flush=True)
        return

    for tier in tiers:
        check_tier(tier)
        for arm in arms:
            for seed in seeds:
                print("== E6 / %s / %s / A / seed %d ==" % (tier, arm, seed), flush=True)
                run_cell(tier, arm, seed, rounds=args.rounds)
    print("全部完成。汇总：py e6_analyze.py")


if __name__ == "__main__":
    main()
