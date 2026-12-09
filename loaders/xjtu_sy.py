# -*- coding: utf-8 -*-
"""B 线 XJTU-SY 轴承数据集标准协议 loader。

原始数据：{工况}/Bearing{c}_{n}/{分钟序号}.csv，每分钟一个快照，双通道
（Horizontal/Vertical）各 32768 点、25.6 kHz。工况目录 35Hz12kN / 37.5Hz11kN / 40Hz10kN
对应 Bearing1_* / Bearing2_* / Bearing3_*，共 15 根轴承运行至失效。

特征（每通道 17 个，共 34 维；键序与比赛起点包 cpu-b-rul-20261110-v1 一致）：
  时域 10 个（基于原始信号 x）：rms、peak(绝对峰值)、peak_to_peak、mean_abs、
  kurtosis(有偏 m4/m2²)、skewness(有偏 m3/m2^1.5)、crest_factor、shape_factor、
  impulse_factor、margin_factor(peak/mean(√|x|)²)；
  频域 7 个（基于去均值信号 xd=x-mean 的 S=|rfft(xd)|，N=32768，bin 宽 0.78125 Hz）：
  spectral_centroid=Σf·S²/ΣS²、spectral_rms=sqrt(mean((S/N)²))、
  spectral_kurtosis=kurt(S²)、dominant_freq=f[argmax S²]、
  band1/2/3_energy=S²[0:2560]/N²、S²[2560:7680]/N²、S²[7680:16385]/N²
  （频带 0-2k / 2k-6k / 6k-12.8k，按 bin 整数切分，上界 min(12800, fs/2)）。

标签：第 i 个快照 RUL = (N - i) 分钟（最后一条为 0，零点为最后观测快照）。

比赛起点包口径：每工况第 4 根轴承（1_4/2_4/3_4）为 validation，第 5 根（1_5/2_5/3_5）
为隐藏，其余 9 根为 train；同一轴承的全部快照不跨集合。

缓存：特征提取结果按轴承落盘 npz（e1_outputs/cache/xjtu_<bearing>.npz），
键 = 该轴承全部 CSV 的 (文件名, 大小, mtime_ns) 指纹，指纹变化自动重提。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "data" / "XJTU-SY_Bearing_Datasets" / "Data" / "extracted" / "XJTU-SY_Bearing_Datasets"
CONDITIONS = {"35Hz12kN": 1, "37.5Hz11kN": 2, "40Hz10kN": 3}
FS = 25600.0
FEATURE_KEYS = ("rms", "peak", "peak_to_peak", "mean_abs", "kurtosis", "skewness",
                "crest_factor", "shape_factor", "impulse_factor", "margin_factor",
                "spectral_centroid", "spectral_rms", "spectral_kurtosis", "dominant_freq",
                "band1_energy_0_2k", "band2_energy_2k_6k", "band3_energy_6k_12k")

# 起点包划分（公开 12 根 + 隐藏 3 根）
PKG_VALIDATION = ("Bearing1_4", "Bearing2_4", "Bearing3_4")
PKG_HIDDEN = ("Bearing1_5", "Bearing2_5", "Bearing3_5")


def cache_dir():
    path = Path(__file__).resolve().parent.parent / "e1_outputs" / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_bearings(root=None):
    """返回 [(bearing, directory)]，按 Bearing1_1..3_5 顺序。"""
    root = Path(root) if root else DEFAULT_ROOT
    items = []
    for condition, index in CONDITIONS.items():
        for directory in sorted((root / condition).glob("Bearing%d_*" % index)):
            items.append((directory.name, directory))
    return items


def _fingerprint(directory):
    parts = []
    for file in sorted(Path(directory).glob("*.csv")):
        stat = file.stat()
        parts.append("%s:%d:%d" % (file.name, stat.st_size, stat.st_mtime_ns))
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _read_csv_fast(path):
    """读单快照 CSV（表头 + 32768 行两通道），返回 float64 [n,2]。"""
    try:
        import pandas as pd
        return pd.read_csv(path, engine="c").to_numpy(dtype=np.float64)
    except ImportError:
        data = np.loadtxt(path, delimiter=",", skiprows=1, dtype=np.float64)
        return data.reshape(-1, 2)


def channel_features(x):
    """单通道 17 维特征（见模块 docstring 公式）。"""
    n = len(x)
    rms = np.sqrt(np.mean(x ** 2))
    peak = float(np.max(np.abs(x)))
    mean_abs = np.mean(np.abs(x))
    centered = x - x.mean()
    m2 = np.mean(centered ** 2)
    m3 = np.mean(centered ** 3)
    m4 = np.mean(centered ** 4)
    spectrum = np.abs(np.fft.rfft(centered))
    power = spectrum ** 2
    freqs = np.fft.rfftfreq(n, d=1.0 / FS)
    bin1, bin2, bin3 = int(2000 * n // FS), int(6000 * n // FS), len(power)
    return np.asarray([
        rms, peak, float(x.max() - x.min()), mean_abs,
        m4 / m2 ** 2, m3 / m2 ** 1.5,
        peak / rms, rms / mean_abs, peak / mean_abs,
        peak / np.mean(np.sqrt(np.abs(x))) ** 2,
        np.sum(freqs * power) / np.sum(power),
        np.sqrt(np.mean((spectrum / n) ** 2)),
        np.mean((power - power.mean()) ** 4) / np.mean((power - power.mean()) ** 2) ** 2,
        freqs[int(np.argmax(power))],
        power[:bin1].sum() / n ** 2,
        power[bin1:bin2].sum() / n ** 2,
        power[bin2:bin3].sum() / n ** 2,
    ], dtype=np.float64)


def extract_bearing(directory):
    """提取一根轴承全部快照：X [N,34]（horizontal+vertical 拼接）、y=(N-i)、快照序号。"""
    directory = Path(directory)
    csvs = sorted(directory.glob("*.csv"), key=lambda p: int(p.stem))
    rows, snaps = [], []
    for csv in csvs:
        data = _read_csv_fast(csv)
        rows.append(np.concatenate([channel_features(data[:, 0]), channel_features(data[:, 1])]))
        snaps.append(int(csv.stem))
    X = np.asarray(rows, dtype=np.float64)
    total = len(rows)
    y = np.asarray([total - i for i in range(1, total + 1)], dtype=np.float64)
    return {"X": X, "y": y, "groups": np.asarray([directory.name] * total),
            "snapshots": np.asarray(snaps, dtype=np.int64), "bearing": directory.name}


def load_bearing(directory, use_cache=True):
    """带指纹缓存的单轴承提取。"""
    directory = Path(directory)
    cache = cache_dir() / ("xjtu_%s.npz" % directory.name)
    fingerprint = _fingerprint(directory)
    if use_cache and cache.exists():
        with np.load(cache, allow_pickle=False) as data:
            if str(data["fingerprint"]) == fingerprint:
                return {"X": data["X"], "y": data["y"], "groups": data["groups"],
                        "snapshots": data["snapshots"], "bearing": directory.name}
    result = extract_bearing(directory)
    np.savez_compressed(cache, fingerprint=np.asarray(fingerprint), X=result["X"], y=result["y"],
                        groups=result["groups"], snapshots=result["snapshots"])
    return result


def load_bearings(root=None, names=None, use_cache=True):
    """多轴承提取。names=None 时全部 15 根。返回 {bearing_name: dict}。"""
    out = {}
    for name, directory in list_bearings(root):
        if names is None or name in names:
            out[name] = load_bearing(directory, use_cache=use_cache)
    return out


def load_standard(root=None, use_cache=True):
    """标准协议（整轴承留出）：train=9 根（1_1..1_3, 2_1..2_3, 3_1..3_3）、
    validation=起点包的 1_4/2_4/3_4，隐藏代理候选=1_5/2_5/3_5。"""
    all_data = load_bearings(root, use_cache=use_cache)
    train_names = sorted(n for n in all_data if n not in PKG_VALIDATION and n not in PKG_HIDDEN)

    def merge(names):
        keys = [n for n in names if n in all_data]
        return {"X": np.concatenate([all_data[n]["X"] for n in keys]),
                "y": np.concatenate([all_data[n]["y"] for n in keys]),
                "groups": np.concatenate([all_data[n]["groups"] for n in keys])}

    return {"train": merge(train_names), "validation": merge(list(PKG_VALIDATION)),
            "hidden_candidates": merge(list(PKG_HIDDEN))}
