# -*- coding: utf-8 -*-
"""C 线 C-MAPSS（NASA 涡扇）标准协议 loader。

原始数据：train_FD001-004.txt（unit, cycle, 3 运行设置, 21 传感器，空格分隔，
记录到失效）、test_FD001-004.txt（失效前截断）、RUL_FD00x.txt（每台发动机在
最后观测循环的剩余寿命 r）。

标准口径：
- train：RUL = T - t（同一 unit 内最后循环为 0，不封顶）；
- test：每 unit 只取最后观测循环，目标 = RUL_FD00x 的 r（不能把截断序列末条标 0）；
- FD001-004 各自独立 train/test，指标 RMSE + NASA 分数。

比赛起点包口径（cpu-c-guide）：train/validation 均来自官方 train split，
按 unit 编号排序切分——前 70% units 为 train、70%-85% 为 validation、后 15% 隐藏。

输出：X=float64 [n,24]（settings 3 + sensors 21 拼接）、y、groups="FD00x_uNNN"。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SUBSETS = ("FD001", "FD002", "FD003", "FD004")
DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "data" / "cmapss"

# 起点包 unit 切分比例（按官方 train 文件内 unit 首次出现顺序）
PKG_TRAIN_SHARE = 0.70
PKG_VALID_SHARE = 0.85


def _read_rows(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append([float(value) for value in line.split()])
    return rows


def load_train(subset, root=None):
    """官方 train split（完整寿命序列）。返回 dict，含 row_of={(unit,cycle): 行号}。"""
    root = Path(root) if root else DEFAULT_ROOT
    rows = _read_rows(root / ("train_%s.txt" % subset))
    units = [int(r[0]) for r in rows]
    X = np.asarray([r[2:26] for r in rows], dtype=np.float64)
    cycles = [int(r[1]) for r in rows]
    last = {}
    for unit, cycle in zip(units, cycles):
        last[unit] = max(last.get(unit, 0), cycle)
    y = np.asarray([last[u] - c for u, c in zip(units, cycles)], dtype=np.float64)
    groups = np.asarray(["%s_u%03d" % (subset, u) for u in units])
    row_of = {(u, c): i for i, (u, c) in enumerate(zip(units, cycles))}
    return {"X": X, "y": y, "groups": groups, "units": units, "cycles": cycles, "row_of": row_of,
            "subset": subset, "split": "train"}


def load_test(subset, root=None):
    """官方 test 协议：每 unit 最后观测循环 + RUL_FD00x 的 r。"""
    root = Path(root) if root else DEFAULT_ROOT
    rows = _read_rows(root / ("test_%s.txt" % subset))
    rul = [float(line) for line in (root / ("RUL_%s.txt" % subset)).read_text(encoding="utf-8").splitlines() if line.strip()]
    last_row, order = {}, []
    for row in rows:
        unit = int(row[0])
        if unit not in last_row:
            order.append(unit)
        last_row[unit] = row
    if len(order) != len(rul):
        raise ValueError("%s: test units %d != RUL rows %d" % (subset, len(order), len(rul)))
    X = np.asarray([last_row[u][2:26] for u in order], dtype=np.float64)
    y = np.asarray(rul, dtype=np.float64)
    groups = np.asarray(["%s_u%03d" % (subset, u) for u in order])
    return {"X": X, "y": y, "groups": groups, "units": order, "subset": subset, "split": "test"}


def load_standard(root=None):
    """FD001-004 全部子集的官方 train/test。"""
    return {"train": {s: load_train(s, root) for s in SUBSETS},
            "test": {s: load_test(s, root) for s in SUBSETS}}


def competition_view(subset, root=None):
    """比赛起点包口径：官方 train split 按单位编号 70%/70-85% 切出 train/validation。"""
    data = load_train(subset, root)
    units = sorted(set(data["units"]))
    n = len(units)
    train_units = set(units[:int(n * PKG_TRAIN_SHARE)])
    valid_units = set(units[int(n * PKG_TRAIN_SHARE):int(n * PKG_VALID_SHARE)])
    mask_train = np.asarray([u in train_units for u in data["units"]])
    mask_valid = np.asarray([u in valid_units for u in data["units"]])

    def slice_of(mask):
        return {"X": data["X"][mask], "y": data["y"][mask], "groups": data["groups"][mask],
                "units": [u for u, m in zip(data["units"], mask) if m],
                "cycles": [c for c, m in zip(data["cycles"], mask) if m],
                "row_of": {k: data["row_of"][k] for k, m in zip(data["row_of"], mask) if m},
                "subset": subset, "split": "pkg"}

    return {"train": slice_of(mask_train), "validation": slice_of(mask_valid), "hidden_units":
            sorted(set(units) - train_units - valid_units)}
