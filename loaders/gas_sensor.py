# -*- coding: utf-8 -*-
"""A 线 Gas Sensor Array Drift（UCI #224）标准协议 loader。

原始数据：LibSVM 稀疏格式 batch1.dat .. batch10.dat，每行首整数为类别（1-6），
后接 128 项 "编号:数值"。特征按编号 1-128 升序排列；行内缺失的编号按 0 补齐
（与比赛起点包 cpu-a-guide-20261110-v1 的转换口径一致，见 verify_alignment.py 校验）。

标准漂移协议：train = batch1，test = batch2-10 逐批评测。
输出：(X float64 [n,128], y 类名字符串数组, groups batch 编号数组)。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

CLASSES = ["Ethanol", "Ethylene", "Ammonia", "Acetaldehyde", "Acetone", "Toluene"]
CLASS_INDEX = {name: index for index, name in enumerate(CLASSES)}
FEATURES = 128

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "data" / "gas_sensor" / "Dataset"


def load_batch(path, batch_id=None):
    """解析单个 batch 文件。

    返回 dict(X=float64 [n,128], y=int64 类别序号 [n], y_names, groups=batch_id 或逐行 1..n,
    line_index=数据文件内 1 起的行号)。缺失特征编号按 0 补齐。
    """
    path = Path(path)
    rows, labels, line_no = [], [], []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            labels.append(int(parts[0]))
            features = np.zeros(FEATURES)
            for item in parts[1:]:
                colon = item.rfind(":")
                index = int(item[:colon]) - 1
                features[index] = float(item[colon + 1:])
            rows.append(features)
            line_no.append(number)
    batch = batch_id if batch_id is not None else path.stem.replace("batch", "")
    return {
        "X": np.asarray(rows, dtype=np.float64),
        "y": np.asarray(labels, dtype=np.int64),
        "y_names": np.asarray([CLASSES[value - 1] for value in labels]),
        "groups": np.asarray([batch] * len(rows)),
        "line_index": np.asarray(line_no, dtype=np.int64),
    }


def load_standard(root=None):
    """标准漂移协议：train=batch1，test=batch2..10 逐批。

    返回 dict(train=load_batch(batch1), tests=[load_batch(batch2..10)...])。
    """
    root = Path(root) if root else DEFAULT_ROOT
    return {
        "train": load_batch(root / "batch1.dat", batch_id=1),
        "tests": [load_batch(root / ("batch%d.dat" % b), batch_id=b) for b in range(2, 11)],
    }


def competition_view(root=None):
    """比赛起点包口径：train=batch1 全量、validation=batch2 全量（类别为类名）。"""
    root = Path(root) if root else DEFAULT_ROOT
    return {
        "train": load_batch(root / "batch1.dat", batch_id=1),
        "validation": load_batch(root / "batch2.dat", batch_id=2),
    }
