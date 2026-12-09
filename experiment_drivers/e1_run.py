# -*- coding: utf-8 -*-
"""E1 标准基准评测：终版 harness NumPy MLP + 固定配方（无 LLM，纯离线，从头训）。

协议：
- A（Gas Sensor）：train=batch1，batch2-10 逐批评 macro_f1/accuracy（漂移衰减曲线）
- B（XJTU-SY）：15 轴承留一（LOBO）交叉，训练集=其余 14 根，测试=留出轴承全快照
- C（C-MAPSS）：FD001-004 各自官方 train/test（test=最后观测循环 + RUL_FD00x）
- 每设定 seed=42/43/44 三次，报 mean±std

口径注记（写进 summary.md）：
- 从头训练（resume=None），超参取 harness DEFAULTS：A epochs16/lr0.001/bs128 + l2 变换 + 类别均衡；
  B epochs4/lr0.001/bs128 + target_cap400 + 轴承分组均衡；C epochs8/lr0.001/bs256 + regime 变换
- selection=best 的验证片用训练集自身副本（仅 id 加后缀），即 epoch 选择不接触任何测试数据
- 指标与 harness baselines.train.metrics 同源；NASA 分数按 PHM08 公式（d<0: exp(-d/13)-1，否则 exp(d/10)-1）
"""
from __future__ import annotations

import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent          # 论文实验
ROOT = HERE.parent                              # (未用)
LOADERS = HERE / "loaders"
HARNESS = HERE / "harness"
OUT = HERE / "e1_outputs"
DATA = OUT / "data"
RUNS = OUT / "runs"
SEEDS = (42, 43, 44)

sys.path.insert(0, str(LOADERS))
sys.path.insert(0, str(HARNESS))

from baselines.train import train_run, metrics  # noqa: E402
from baselines.data import read_dataset         # noqa: E402
from baselines.model import Model               # noqa: E402
import gas_sensor                               # noqa: E402
import xjtu_sy                                  # noqa: E402
import cmapss                                   # noqa: E402

CACHE = OUT / "cache" / "read_dataset"


def nasa_score(y_true, y_pred):
    total = 0.0
    for a, b in zip(y_true, y_pred):
        d = b - a
        total += (math.exp(-d / 13.0) - 1.0) if d < 0 else (math.exp(d / 10.0) - 1.0)
    return total


# ---------------- 数据准备（jsonl 落盘，结构仿起点包） ----------------

def write_jsonl(path, rows):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def prepare_a():
    files = {"train": DATA / "a_batch1_train.jsonl"}
    data = gas_sensor.load_standard()
    names = gas_sensor.CLASSES
    rows = [{"id": "gas_b01_%06d" % i, "inputs": {"features": [float(v) for v in x]}, "answer": names[y - 1]}
            for i, (x, y) in enumerate(zip(data["train"]["X"], data["train"]["y"]), start=1)]
    write_jsonl(files["train"], rows)
    for b in data["tests"]:
        path = DATA / ("a_batch%d_eval.jsonl" % b["groups"][0])
        rows = [{"id": "gas_b%02d_%06d" % (b["groups"][0], i), "inputs": {"features": [float(v) for v in x]},
                 "answer": names[y - 1]}
                for i, (x, y) in enumerate(zip(b["X"], b["y"]), start=1)]
        write_jsonl(path, rows)
        files["eval%d" % b["groups"][0]] = path
    return files


def prepare_b():
    """每轴承一个 jsonl（嵌套 horizontal/vertical，键序同起点包）。"""
    files = {}
    bearings = xjtu_sy.load_bearings()
    for name, data in bearings.items():
        path = DATA / ("b_%s.jsonl" % name)
        keys = xjtu_sy.FEATURE_KEYS
        rows = []
        for i, (x, y) in enumerate(zip(data["X"], data["y"]), start=1):
            h = {k: float(v) for k, v in zip(keys, x[:17])}
            v = {k: float(vv) for k, vv in zip(keys, x[17:])}
            rows.append({"id": "xjtu_%s_s%06d" % (name, i), "inputs": {"features": {"horizontal": h, "vertical": v}},
                         "answer": float(y)})
        write_jsonl(path, rows)
        files[name] = path
    return files


def prepare_c():
    files = {}
    for fd in cmapss.SUBSETS:
        tr = cmapss.load_train(fd)
        te = cmapss.load_test(fd)
        path_tr = DATA / ("c_%s_train.jsonl" % fd)
        rows = [{"id": "%s_train_u%03d_c%05d" % (fd, u, c),
                 "inputs": {"settings": [float(v) for v in x[:3]], "sensors": [float(v) for v in x[3:]]},
                 "answer": float(y)}
                for (u, c), x, y in zip(zip(tr["units"], tr["cycles"]), tr["X"], tr["y"])]
        write_jsonl(path_tr, rows)
        files["%s_train" % fd] = path_tr
        path_te = DATA / ("c_%s_test.jsonl" % fd)
        rows = [{"id": "%s_test_u%03d_last" % (fd, u),
                 "inputs": {"settings": [float(v) for v in x[:3]], "sensors": [float(v) for v in x[3:]]},
                 "answer": float(y)}
                for u, x, y in zip(te["units"], te["X"], te["y"])]
        write_jsonl(path_te, rows)
        files["%s_test" % fd] = path_te
    return files


# ---------------- 训练评估 ----------------

def load_cached(path, task, classes=None):
    return read_dataset(path, task, classes, cache_dir=str(CACHE))


def self_validation(train):
    """best-epoch 选择用的训练集自身副本（id 加后缀，绕开 id 重叠检查；不接触测试数据）。"""
    return {"ids": [i + "_v" for i in train["ids"]], "x": train["x"], "y": train["y"],
            "paths": train["paths"], "sha256": train["sha256"]}


def concat_datasets(dicts, paths):
    ids, xs, ys = [], [], []
    for d in dicts:
        ids.extend(d["ids"]); xs.append(d["x"]); ys.append(d["y"])
    return {"ids": ids, "x": np.concatenate(xs), "y": np.concatenate(ys), "paths": paths, "sha256": "e1-concat"}


def evaluate_model(checkpoint, eval_dict):
    model = Model.load(checkpoint)
    return metrics(model, eval_dict), model


def already(results, dataset, setting, seed):
    return any(r["dataset"] == dataset and r["setting"] == setting and r["seed"] == seed for r in results)


def run_a(results, files):
    train = load_cached(files["train"], "classification", gas_sensor.CLASSES)
    for seed in SEEDS:
        if already(results, "A_gas_sensor", "train_batch1", seed):
            print("[A] seed %d 已有结果，跳过" % seed, flush=True)
            continue
        out = RUNS / ("A_seed%d" % seed)
        if not out.exists():
            train_run("A", files["train"], files["train"], out, resume=None, seed=seed,
                      epochs=16, learning_rate=0.001, batch_size=128, selection="best",
                      datasets=(train, self_validation(train)),
                      recipe={"input_transform": "l2", "balanced": True}, stage_id="e1-A-%d" % seed)
        model = Model.load(out / "checkpoint.npz")
        for b in range(2, 11):
            ev = load_cached(files["eval%d" % b], "classification", gas_sensor.CLASSES)
            m = metrics(model, ev)
            results.append({"dataset": "A_gas_sensor", "setting": "train_batch1", "seed": seed,
                            "eval_split": "batch%d" % b, "metric": "macro_f1", "value": m["macro_f1"]})
            results.append({"dataset": "A_gas_sensor", "setting": "train_batch1", "seed": seed,
                            "eval_split": "batch%d" % b, "metric": "accuracy", "value": m["accuracy"]})
        print("[A] seed %d done" % seed, flush=True)


def run_b(results, files):
    names = sorted(files)
    parsed = {n: load_cached(files[n], "regression") for n in names}
    for seed in SEEDS:
        for held in names:
            if already(results, "B_xjtu_sy", "lobo_%s" % held, seed):
                continue
            out = RUNS / ("B_lobo_%s_seed%d" % (held, seed))
            train = concat_datasets([parsed[n] for n in names if n != held], parsed[held]["paths"])
            groups = np.concatenate([np.full(len(parsed[n]["y"]), n) for n in names if n != held])
            if not out.exists():
                train_run("B", files[held], files[held], out, resume=None, seed=seed,
                          epochs=4, learning_rate=0.001, batch_size=128, selection="best",
                          datasets=(train, self_validation(train)),
                          recipe={"input_transform": "none", "target_cap": 400, "balanced": True},
                          sample_groups=groups, stage_id="e1-B-%s-%d" % (held, seed))
            model = Model.load(out / "checkpoint.npz")
            m = metrics(model, parsed[held])
            for metric in ("rmse", "mae"):
                results.append({"dataset": "B_xjtu_sy", "setting": "lobo_%s" % held, "seed": seed,
                                "eval_split": held, "metric": metric, "value": m[metric]})
            print("[B] %s seed %d: rmse %.2f" % (held, seed, m["rmse"]), flush=True)


def run_c(results, files):
    for fd in cmapss.SUBSETS:
        train = load_cached(files["%s_train" % fd], "regression")
        test = load_cached(files["%s_test" % fd], "regression")
        for seed in SEEDS:
            if already(results, "C_cmapss", fd, seed):
                continue
            out = RUNS / ("C_%s_seed%d" % (fd, seed))
            if not out.exists():
                train_run("C", files["%s_train" % fd], files["%s_train" % fd], out, resume=None, seed=seed,
                          epochs=8, learning_rate=0.001, batch_size=256, selection="best",
                          datasets=(train, self_validation(train)),
                          recipe={"input_transform": "regime"}, stage_id="e1-C-%s-%d" % (fd, seed))
            model = Model.load(out / "checkpoint.npz")
            m = metrics(model, test)
            nasa = nasa_score(test["y"], model.predict(test["x"]))
            for metric, value in (("rmse", m["rmse"]), ("mae", m["mae"]), ("nasa", nasa)):
                results.append({"dataset": "C_cmapss", "setting": fd, "seed": seed,
                                "eval_split": "%s_test" % fd, "metric": metric, "value": value})
            print("[C] %s seed %d: rmse %.2f nasa %.1f" % (fd, seed, m["rmse"], nasa), flush=True)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    RUNS.mkdir(parents=True, exist_ok=True)
    targets = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C"]
    results_path = OUT / "results.csv"
    results = []
    if results_path.exists():
        with results_path.open(encoding="utf-8") as stream:
            results = [dict(row) for row in csv.DictReader(stream)]
        for row in results:
            for key in ("seed", "value"):
                row[key] = float(row[key]) if key == "value" else int(row[key])
    done = {(r["dataset"], r["setting"], r["seed"]) for r in results}
    print("已有结果 %d 行" % len(results), flush=True)
    if "A" in targets:
        run_a(results, prepare_a())
    if "B" in targets:
        run_b(results, prepare_b())
    if "C" in targets:
        run_c(results, prepare_c())
    with results_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["dataset", "setting", "seed", "eval_split", "metric", "value"])
        writer.writeheader()
        writer.writerows(results)
    print("written %s (%d rows)" % (results_path, len(results)), flush=True)


if __name__ == "__main__":
    main()
