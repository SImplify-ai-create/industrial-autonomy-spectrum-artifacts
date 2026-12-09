# E1 数据装载器对齐校验结果

日期：2026-12-09。校验脚本：`loaders/verify_alignment.py`；原始 JSON：`data_check.json`；控制台全量日志：`verify_full_console.log`。

## 结论

**三线六片共 146,538 行全部与比赛起点包逐位对齐**（容差 1e-9；A/C 两线 max_abs_diff=0.0，B 线 ≤2.0e-11），标签与分组信息完全一致。loader 可作为 E1"标准协议重打包评测"的数据入口。

| 线 | 起点包片 | 行数 | 特征维度 | max_abs_diff | 超容差行 | 标签 | 分组/ID |
|---|---|---|---|---|---|---|---|
| A | train (batch1) | 445 | 128 | 0.0 | 0 | 一致 | 一致 |
| A | validation (batch2) | 1,244 | 128 | 0.0 | 0 | 一致 | 一致 |
| B | train (9 轴承) | 7,032 | 34 | 1.64e-11 | 0 | 一致 | 一致 |
| B | validation (3 轴承) | 1,679 | 34 | 2.00e-11 | 0 | 一致 | 一致 |
| C | train (FD001-004 前 70% units) | 113,089 | 24 | 0.0 | 0 | 一致 | 一致 |
| C | validation (70%-85% units) | 23,049 | 24 | 0.0 | 0 | 一致 | 一致 |

## 各线口径（loader 实现与起点包反向校验确认）

### A 线 Gas Sensor（UCI #224）
- LibSVM 稀疏格式，类别 1-6 → Ethanol/Ethylene/Ammonia/Acetaldehyde/Acetone/Toluene；特征按编号 1-128 排序，缺失编号补 0（batch1/batch2 校验通过，未触发差异）。
- 起点包 = batch1 全量 train、batch2 全量 validation；标准漂移协议 = train=batch1、test=batch2-10 逐批（`load_standard()`，逐批行数/类分布与 UCI 官方一致：445/1244/1586/161/197/2300/3613/294/470/3600）。

### B 线 XJTU-SY 轴承
- 起点包划分：每工况第 4 根轴承（1_4/2_4/3_4）为 validation，第 5 根（1_5/2_5/3_5）为隐藏，其余 9 根为 train；快照全量、无抽样。
- 17 特征/通道公式全部反推确认（`loaders/xjtu_sy.py` docstring 有完整公式）：
  - 时域 10 个基于原始信号（峭度/偏度为有偏估计 m4/m2²、m3/m2^1.5，不减 3）；
  - 频域 7 个基于**去均值信号** xd 的 S=|rfft(xd)|：centroid=Σf·S²/ΣS²、spectral_rms=sqrt(mean((S/N)²))、spectral_kurtosis=kurt(S²)、dominant_freq=f[argmax S²]、band 能量=S²[0:2560]/N²、S²[2560:7680]/N²、S²[7680:16385]/N²（bin 整数切分，0.78125 Hz/bin，上界 min(12800, fs/2)）。
- RUL=(N−i) 分钟，首条=N−1、末条=0，与起点包逐行一致。
- 已知微小差异：max_abs_diff ≈ 2e-11（来自 spectral_centroid/band 等大数值求和的浮点运算顺序差），远小于 1e-9 容差，无系统性偏差。
- 缓存：15 根轴承全部特征已落盘 `e1_outputs/cache/xjtu_<轴承>.npz`（键=该轴承全部 CSV 的 文件名+大小+mtime_ns 指纹，源数据变动自动重提）；首次全量提取约 8 分钟，此后秒级回读。

### C 线 C-MAPSS
- 24 维 = 3 运行设置 + 21 传感器原值；train RUL=T−t（末循环为 0，不封顶）。
- 起点包切分：官方 train split 按 unit 编号排序，前 70% 为 train、70%-85% 为 validation、后 15% 为隐藏（四子集行数 14130/3210、38034/7581、17529/3555、43396/8703 与包内完全一致）。
- 官方 test 协议（`load_test()`）：每 unit 取最后观测循环，目标=RUL_FD00x 的 r；自检 FD001-004 train 行数 20631/53759/24720/61249、units 100/260/100/249，test units 100/259/100/248，与官方数据一致。

## 复现命令

```powershell
cd 论文实验  # 本归档根目录
py loaders\verify_alignment.py        # 三线全量（B 走缓存）
py loaders\verify_alignment.py A|B|C  # 单线
```

## 备注

- 起点包 TASK.md 提到的 `scripts/prepare_*.py` 转换脚本本机不存在，本 loader 按 TASK.md 口径新写、以上述逐位校验闭环确认，未依赖该脚本。
- 硬红线遵守：未改动原工程 harness 目录与比赛工程目录下任何文件；全部产物位于 `论文实验` 内。
