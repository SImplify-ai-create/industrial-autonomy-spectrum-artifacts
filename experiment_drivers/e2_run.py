# -*- coding: utf-8 -*-
"""E2 四臂重训练控制器对照实验（同一假平台十轮协议，A/B/C × seed 42/43/44）。

四臂定义（每臂十轮：每轮一个产物、只回公开片单标量、第 10 轮后评一次隐藏代理）：
- static   永不重训，起点包 checkpoint 走完十轮（基线地板；训练预算 0）。
- periodic 第 2/4/6/8/10 轮各用 DEFAULTS 固定配方从父续训一次，无条件采纳（无脑重训）。
- rule     确定性规则控制器：数据指纹 skip 闸门（同批数据再现且上次排试验无收益才 skip，
           否则按 DEFAULTS 固定配方重训）+ 严格改进才换父；无 LLM。判据语义复刻
           contest_submission._forced_skip_reason（1.12 判据下沉）。
- llm      终版 harness（prompts/submission active 版本）走假平台 host.py 十轮驱动，
           经 PyTRIO 网关真实调用模型（需 PYTRIO_API_KEY）。

种子口径：train_run 在 resume 时强制保留 checkpoint 的 seed，链内训练完全确定；
3 种子通过 3 个起点 checkpoint 进入——seed 42 用官方起点包，43/44 按官方起点
配方（hidden/epochs/lr/batch 与官方 checkpoint meta 逐字段一致）从头训练合成。
四臂在相同 (线, 种子) 下从同一起点出发（配对设计）。

公平性：四臂同一起点、同一公开数据、同一评分口径（score.evaluate 平台标量 +
freeze_eval 隐藏代理），且都受同一 max_epoch_cost 上限口径约束（A64/B32/C30）；
static/periodic/rule 不搜索不调参，实际用量=固定配方 epoch 数；llm 臂由 agent
自适应使用预算（≤上限），实际用量逐轮记入 results.csv。

用法（在 论文实验 目录下）：
  py e2_run.py --arms static,periodic,rule --lines A,B,C --seeds 42,43,44
  py e2_run.py --arms llm --lines A --seeds 42           # LLM 臂单链
  py e2_run.py --smoke                                     # 冒烟（llm 臂 1 轮真调用验证 key）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # 论文实验
HARNESS = HERE / "harness"                      # 终版 harness 副本（不改动其既有文件）
LOCAL_PLATFORM = HARNESS / "tools" / "local_platform"
OUT = HERE / "e2_outputs"
STARTS = OUT / "starts"
RUNS = OUT / "runs"
CACHE = OUT / "cache" / "read_dataset"

sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(HARNESS / "tools"))
sys.path.insert(0, str(LOCAL_PLATFORM))
sys.path.insert(0, str(LOCAL_PLATFORM / "runner"))

from baselines.train import train_run, metrics  # noqa: E402
from baselines.data import read_dataset  # noqa: E402
from baselines.model import Model  # noqa: E402
import score  # noqa: E402
import freeze_eval  # noqa: E402

PKG_NAMES = {"A": "cpu-a-guide-20261110-v1", "B": "cpu-b-rul-20261110-v1", "C": "cpu-c-guide-20261110-v1"}
OFFICIAL_PKG_ROOT = HERE
SEEDS_ALL = (42, 43, 44)
LINES_ALL = ("A", "B", "C")
ARMS_ALL = ("static", "periodic", "rule", "llm")
ROUNDS = 10

# 官方起点包 checkpoint 的训练配方（从 checkpoint metadata 逐字段核对：
# A steps=4×20=80、B steps=55×15=825、C steps=442×15=6630，全部吻合）。
START_META = {"A": {"hidden": 32, "epochs": 20, "learning_rate": 0.003, "batch_size": 128},
              "B": {"hidden": 24, "epochs": 15, "learning_rate": 0.003, "batch_size": 128},
              "C": {"hidden": 32, "epochs": 15, "learning_rate": 0.002, "batch_size": 256}}
# 终版固定配方（contest_submission.DEFAULTS）与 RECIPE，按线冻结。
DEFAULTS = {"A": {"epochs": 16, "learning_rate": 0.001, "batch_size": 128, "selection": "best"},
            "B": {"epochs": 4, "learning_rate": 0.001, "batch_size": 128, "selection": "best",
                  "target_cap": 400, "group_balanced": True},
            "C": {"epochs": 8, "learning_rate": 0.001, "batch_size": 256, "selection": "best"}}
RECIPE = {"A": {"input_transform": "l2", "balanced": True},
          "B": {"input_transform": "none"},
          "C": {"input_transform": "regime"}}
BUDGET = {"A": {"max_trials": 4, "max_epoch_cost": 64}, "B": {"max_trials": 4, "max_epoch_cost": 32},
          "C": {"max_trials": 3, "max_epoch_cost": 30}}
PRIMARY = {"A": "macro_f1", "B": "rmse", "C": "rmse"}
DIRECTION = {"A": "higher", "B": "lower", "C": "lower"}


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _link_public(link_dir, target_dir):
    """把官方公开数据接入合成起点包：优先文件级硬链接（逐位一致、不占空间），
    环境不允许硬链接时回退为复制。两文件只读使用，不会被修改。"""
    link_dir = Path(link_dir)
    target_dir = Path(target_dir)
    link_dir.mkdir(parents=True, exist_ok=True)
    for name in ("train.jsonl", "validation.jsonl"):
        target = link_dir / name
        if target.exists():
            continue
        source = target_dir / name
        try:
            os.link(str(source), str(target))
        except OSError:
            shutil.copyfile(str(source), str(target))
    return link_dir


def _mirror_tree(source, target):
    """递归镜像目录：文件硬链接（逐位一致、不占空间），环境不允许时回退复制；跳过 __pycache__。"""
    source, target = Path(source), Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for item in sorted(source.iterdir()):
        dst = target / item.name
        if item.name == "__pycache__":
            continue
        if item.is_dir():
            _mirror_tree(item, dst)
        elif not dst.exists():
            try:
                os.link(str(item), str(dst))
            except OSError:
                shutil.copyfile(str(item), str(dst))
    return target


def seed_profile(line, seed):
    """(线, 种子) 的动态 profile：官方冻结 profile 复制后仅改 seed 字段。
    train_run 在 resume 时校验 profile seed == checkpoint seed（train.py:109），
    合成起点 seed=43/44 必须配 seed 对应的 profile；42 用官方原 profile。"""
    if seed == 42:
        return HARNESS / "baselines" / "configs" / (line + ".json")
    path = STARTS / ("seed-%d" % seed) / "profiles" / (line + ".json")
    if not path.exists():
        config = json.loads((HARNESS / "baselines" / "configs" / (line + ".json")).read_text(encoding="utf-8"))
        config["seed"] = seed
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def shadow_app(seed):
    """seed=42 直接用终版 harness 副本；43/44 建「影子 app」：运行时图与终版逐位一致
    （contest_submission.py/harness.py/baselines 全部硬链接、knowledge_base/prompts
    镜像硬链接），唯一差异 = baselines/configs/<key>.json 的 seed 字段——
    这是终版校验规则（profile seed 必须等于起点 checkpoint seed）对合成起点的必要适配。"""
    if seed == 42:
        return HARNESS
    root = STARTS / ("seed-%d" % seed) / "app"
    if not (root / "contest_submission.py").exists():
        root.mkdir(parents=True, exist_ok=True)
        for name in ("contest_submission.py", "harness.py"):
            target = root / name
            if not target.exists():
                try:
                    os.link(str(HARNESS / name), str(target))
                except OSError:
                    shutil.copyfile(str(HARNESS / name), str(target))
        baselines = _mirror_tree(HARNESS / "baselines", root / "baselines")
        for line in ("A", "B", "C"):
            target = baselines / "configs" / (line + ".json")
            config = json.loads((HARNESS / "baselines" / "configs" / (line + ".json")).read_text(encoding="utf-8"))
            config["seed"] = seed
            if target.exists():
                target.unlink()   # 断开硬链接：绝不能穿透改掉原 harness 的冻结 profile
            target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _mirror_tree(HARNESS / "knowledge_base", root / "knowledge_base")
        _mirror_tree(HARNESS / "prompts", root / "prompts")
    return root


def start_pkg(line, seed):
    """(线, 种子) 的起点包目录：42=直接用官方包（只读）；43/44=合成 checkpoint + 硬链接 public。"""
    if seed == 42:
        pkg = OFFICIAL_PKG_ROOT / PKG_NAMES[line]
        if not (pkg / "checkpoint.npz").exists():
            raise RuntimeError("官方起点包不完整：%s" % pkg)
        return pkg
    root = STARTS / ("seed-%d" % seed) / PKG_NAMES[line]
    if root.exists():
        return root
    root.parent.mkdir(parents=True, exist_ok=True)
    # 合成起点：官方配方 + 公开 train 数据从头训练（selection=last，朴素基线口径）。
    official = OFFICIAL_PKG_ROOT / PKG_NAMES[line]
    meta = START_META[line]
    train_run(line, str(official / "public" / "train.jsonl"), str(official / "public" / "validation.jsonl"),
              root, epochs=meta["epochs"], learning_rate=meta["learning_rate"], batch_size=meta["batch_size"],
              seed=seed, stage_id="e2-start-%s-seed-%d" % (line, seed), selection="last", recipe={})
    _link_public(root / "public", official / "public")
    return root


def _sample_groups(ids):
    return [name.rsplit("_", 1)[0] for name in ids]


def _fixed_trial(line, datasets):
    """固定配方的一条试验（DEFAULTS + RECIPE），返回 train_run 参数。"""
    defaults = DEFAULTS[line]
    recipe = dict(RECIPE[line])
    groups = None
    if "target_cap" in defaults:
        recipe["target_cap"] = defaults["target_cap"]
    if defaults.get("group_balanced"):
        recipe["balanced"] = True
        groups = _sample_groups(datasets[0]["ids"])
    return defaults, recipe, groups


def _improved(line, candidate, parent):
    """严格改进判据（方向化）：A macro_f1 越高越好，B/C rmse 越低越好。"""
    return candidate > parent if DIRECTION[line] == "higher" else candidate < parent


def _evaluate_public(checkpoint, line, pkg):
    return score.evaluate(str(checkpoint), str(pkg / "public" / "validation.jsonl"), line)


def _hidden(line, checkpoint):
    return freeze_eval.evaluate(line, str(checkpoint), HARNESS)


def _fingerprint(train, validation):
    return (train["sha256"], validation["sha256"])


def _forced_skip_rule(ledger_rows, line, fingerprint):
    """数据指纹 skip 闸门（判据语义复刻 contest_submission._forced_skip_reason，无 LLM）：
    允许 skip 的唯一条件=本轮数据此前出现过（同批），且同批最近一次排试验没有产出采纳。
    返回 None=允许 skip；否则返回必须重训的原因。"""
    batch_rows = [row for row in ledger_rows if row["line"] == line and row["fingerprint"] == fingerprint]
    last_train = next((row for row in reversed(batch_rows) if row["action"] == "train"), None)
    if batch_rows and last_train is not None and last_train.get("adopted") is None:
        return None
    return "new_data_must_train" if not batch_rows else "batch_still_improving"


def _run_simple_arm(arm, line, seed, rounds=ROUNDS):
    """static / periodic / rule 三臂的十轮链（协议口径与 host.py 一致：
    每轮一产物、平台标量只经 score.evaluate、隐藏只在链末评一次）。"""
    run_dir = RUNS / arm / line / ("seed-%d" % seed)
    if run_dir.exists():
        shutil.rmtree(run_dir)
    (run_dir / "logs").mkdir(parents=True)
    score.set_app_dir(HARNESS)
    pkg = start_pkg(line, seed)
    config_path = seed_profile(line, seed)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    train = read_dataset(str(pkg / "public" / "train.jsonl"), config["task"], config["classes"], cache_dir=str(CACHE))
    validation = read_dataset(str(pkg / "public" / "validation.jsonl"), config["task"], config["classes"],
                              train["paths"], cache_dir=str(CACHE))
    datasets = (train, validation)
    fingerprint = _fingerprint(train, validation)

    parent = Path(pkg) / "checkpoint.npz"
    parent_metric = _evaluate_public(parent, line, pkg)[PRIMARY[line]]      # 平台标量（score.evaluate 口径）
    parent_local = metrics(Model.load(str(parent)), validation)[PRIMARY[line]]  # 本地指标（train_run 同源口径）
    timeline, ledger = [], []
    total_cost = 0.0
    t0 = time.time()
    for r in range(1, rounds + 1):
        started = time.time()
        action, adopted, cost = "skip", False, 0.0
        if arm == "static":
            reason = "static_never_retrain"
        elif arm == "periodic":
            reason = "periodic_round_%d" % (r % 2)
            action = "train" if r % 2 == 0 else "skip"
        else:  # rule
            verdict = _forced_skip_rule(ledger, line, fingerprint)
            reason = verdict or "fingerprint_skip_allowed"
            action = "skip" if verdict is None else "train"
        if action == "train":
            defaults, recipe, groups = _fixed_trial(line, datasets)
            work = run_dir / ("round-%02d" % r) / "trial-1"
            report = train_run(str(config_path), str(pkg / "public" / "train.jsonl"),
                               str(pkg / "public" / "validation.jsonl"), work, resume=str(parent),
                               epochs=defaults["epochs"], learning_rate=defaults["learning_rate"],
                               batch_size=defaults["batch_size"], stage_id="e2-%s-%s-seed%d-r%02d" % (arm, line, seed, r),
                               selection=defaults["selection"], datasets=datasets, recipe=recipe,
                               sample_groups=groups)
            candidate_local = report["validation_after"][PRIMARY[line]]
            cost = float(defaults["epochs"])  # hidden 不变，epoch_cost = epochs × hidden / hidden
            total_cost += cost
            if arm == "periodic":
                adopted = True   # 无脑重训：训练即换父
            else:
                adopted = _improved(line, candidate_local, parent_local)  # 同一本地口径比较
            if adopted:
                parent = work / "checkpoint.npz"
                parent_local = candidate_local
                parent_metric = _evaluate_public(parent, line, pkg)[PRIMARY[line]]
        seconds = round(time.time() - started, 2)
        ledger.append({"line": line, "round": r, "action": action, "adopted": (DEFAULTS[line] if adopted else None),
                       "fingerprint": fingerprint, "local_metric": parent_local, "reason": reason,
                       "cost": cost, "seconds": seconds,
                       "checkpoint_sha256": _sha256(parent)[:16]})
        timeline.append({"round": r, "action": action, "adopted": adopted, "public": parent_metric,
                         "epoch_cost": cost, "seconds": seconds, "reason": reason})
        print("  [%s/%s/seed%d] round %d: %s adopted=%s public=%.6g (%.1fs)" % (
            arm, line, seed, r, action, adopted, parent_metric, seconds), flush=True)
    hidden = _hidden(line, parent)
    result = {"arm": arm, "line": line, "seed": seed, "rounds": timeline,
              "wall_seconds": round(time.time() - t0, 2), "total_epoch_cost": total_cost,
              "final_public": parent_metric, "hidden": {k: hidden[k] for k in
                                                        ("macro_f1", "rmse", "mae", "nasa") if k in hidden},
              "final_checkpoint": str(parent)}
    (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def _check_pytrio_key():
    """轻量验证 PYTRIO_API_KEY：1 次极小调用；失败则停下向用户要 key。"""
    key = os.environ.get("PYTRIO_API_KEY")
    if not key:
        raise SystemExit("PYTRIO_API_KEY 未设置：llm 臂需要真实网关。请设置环境变量后重试（stub 模式不符合实验定义）。")
    from worker import BASE_URL, MODEL  # noqa: E402 - 与真臂完全同源
    payload = {"model": MODEL, "messages": [{"role": "user", "content": "Reply with the single word OK."}],
               "max_tokens": 8, "temperature": 0, "enable_thinking": False}
    import urllib.request
    request = urllib.request.Request(BASE_URL + "/chat/completions",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = json.loads(response.read().decode("utf-8"))
        text = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        print("[key-check] 网关连通，模型 %s 回复：%s" % (MODEL, text.strip()[:40]), flush=True)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("PYTRIO_API_KEY 验证失败：%s: %s\n请提供有效 key 后再跑 llm 臂。" % (type(exc).__name__, exc))


def _run_llm_arm(line, seed, rounds=ROUNDS):
    """llm 臂：完全复用终版假平台 host.py 十轮驱动（FramedRnd → PyTRIO 网关）。
    seed=42 跑终版 harness 副本；43/44 跑影子 app（除 configs seed 字段外逐位一致）。"""
    import host  # noqa: E402
    pkg_root = OFFICIAL_PKG_ROOT if seed == 42 else STARTS / ("seed-%d" % seed)
    out_root = RUNS / "llm" / ("seed-%d" % seed)
    result = host.run(line, rounds, str(shadow_app(seed)), out_root, hidden=(rounds == ROUNDS), pkg_root=pkg_root)
    return result


def run_one(arm, line, seed, rounds=ROUNDS):
    if arm == "llm":
        return _run_llm_arm(line, seed, rounds)
    return _run_simple_arm(arm, line, seed, rounds)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arms", default=",".join(ARMS_ALL))
    ap.add_argument("--lines", default=",".join(LINES_ALL))
    ap.add_argument("--seeds", default=",".join(str(s) for s in SEEDS_ALL))
    ap.add_argument("--rounds", type=int, default=ROUNDS)
    ap.add_argument("--smoke", action="store_true", help="冒烟：三线合成起点 + static/periodic/rule 各 1 链(A,seed42 短轮) + llm 臂 1 轮真调用")
    args = ap.parse_args()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    lines = [l.strip().upper() for l in args.lines.split(",") if l.strip()]
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    OUT.mkdir(parents=True, exist_ok=True)

    if args.smoke:
        # 合成起点冒烟（43/44 各线各训一次，即真实起点生成全流程）
        for seed in (43, 44):
            for line in LINES_ALL:
                pkg = start_pkg(line, seed)
                assert (pkg / "checkpoint.npz").exists() and (pkg / "public" / "train.jsonl").exists()
                print("[smoke] start pkg ok: %s" % pkg, flush=True)
        # 非 LLM 臂短链冒烟（A/seed42，3 轮，不评隐藏）
        for arm in ("static", "periodic", "rule"):
            result = _run_simple_arm(arm, "A", 42, rounds=3)
            print("[smoke] %s rounds=%d wall=%.1fs final_public=%.6g" % (
                arm, 3, result["wall_seconds"], result["final_public"]), flush=True)
        # llm 臂 1 轮真调用验证 key 与网关链路
        _check_pytrio_key()
        result = _run_llm_arm("A", 42, rounds=1)
        print("[smoke] llm round1 selected=%s adopted=%s" % (
            result["rounds"][0]["selected_artifact_id"], result["rounds"][0]["adopted"]), flush=True)
        print("[smoke] 全部通过。正式跑：py e2_run.py --arms static,periodic,rule ... 与 --arms llm ...")
        return

    if "llm" in arms:
        _check_pytrio_key()
    for arm in arms:
        for line in lines:
            for seed in seeds:
                print("== %s / %s / seed %d ==" % (arm, line, seed), flush=True)
                run_one(arm, line, seed, rounds=args.rounds)
    print("全部完成。汇总：py e2_analyze.py")


if __name__ == "__main__":
    main()
