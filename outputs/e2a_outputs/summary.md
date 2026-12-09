# E2a 约束阶梯：五臂自主权谱系（E2 四臂 + agent-tight 补臂）

协议：同一本地假平台十轮（每轮一产物、只回公开片单标量、第 10 轮后评一次隐藏代理）；五臂同一起点 checkpoint（官方 seed42 / 同配方合成 seed43、44）、同一公开数据与评分口径；每轮 max_epoch_cost 上限 A64/B32/C30（static 预算 0；periodic/rule 为固定配方实际开销；两个 agent 臂各自在口径内自适应，实际用量见下表）。

五臂谱系（自主权从无到全放）：static 永不重训 → periodic 无脑周期重训 → rule 数据指纹闸门+严格改进（无 LLM）→ **agent-tight 紧闸门 agent**（窄参数空间、每轮 1 次模型调用、min_delta 采纳闸门+代理守卫+非法回复确定性回退，候选不优代码自动保父）→ agent-loosened 松绑终版（闸门移除、多试验搜索、宽参数空间、取舍交 agent）。

| 线 | 臂 | 隐藏终局 mean±std (n=3) | 公开终局 mean±std | 累计 epoch 开销 mean |
|---|---|---|---|---|
| A | static | 0.3547 ± 0.0563 | 0.7173 ± 0.0028 | 0.0000 |
| A | periodic | 0.5624 ± 0.0088 | 0.7401 ± 0.0479 | 80.0000 |
| A | rule | 0.4854 ± 0.1049 | 0.7641 ± 0.0408 | 37.3333 |
| A | agent-tight | 0.4113 ± 0.1464 | 0.7350 ± 0.0280 | 238.0000 |
| A | agent-loosened | 0.5693 ± 0.0349 | 0.7932 ± 0.0553 | 80.0000 |
| B | static | 578.8773 ± 149.6540 | 624.4997 ± 52.0698 | 0.0000 |
| B | periodic | 139.6203 ± 8.5454 | 611.6750 ± 26.9728 | 20.0000 |
| B | rule | 271.2423 ± 207.5113 | 592.4193 ± 37.1243 | 8.0000 |
| B | agent-tight | 377.4536 ± 201.0413 | 604.9817 ± 23.1608 | 65.0000 |
| B | agent-loosened | 172.2503 ± 12.5174 | 576.8740 ± 37.4918 | 28.0000 |
| C | static | 56.5342 ± 0.9908 | 52.4267 ± 0.3906 | 0.0000 |
| C | periodic | 53.4422 ± 0.1982 | 47.7335 ± 0.1961 | 40.0000 |
| C | rule | 53.4633 ± 0.2555 | 47.6540 ± 0.2141 | 45.3333 |
| C | agent-tight | 54.5707 ± 1.6785 | 49.4898 ± 2.2856 | 70.0000 |
| C | agent-loosened | 53.4276 ± 0.0867 | 47.6866 ± 0.2929 | 93.3333 |

配对显著性（agent-tight vs 其余四臂；同线同种子配对，n=3，配对 t 双尾；Wilcoxon 符号秩双尾最小 p=0.25，样本量小，p 值仅作方向性参考，结论以效应量与跨线一致性为主）：

| 线 | tight vs static | tight vs periodic | tight vs rule | tight vs loosened |
|---|---|---|---|---|
| A | t=1.0, p=0.4226 | t=-1.809, p=0.2121 | t=-0.87, p=0.4761 | t=-1.824, p=0.2096 |
| B | t=-1.0, p=0.4226 | t=1.968, p=0.188 | t=0.945, p=0.4445 | t=1.679, p=0.2351 |
| C | t=-1.664, p=0.238 | t=1.209, p=0.3502 | t=0.992, p=0.4256 | t=1.221, p=0.3465 |

## 谱系次序核验（预期 static < rule ≈ periodic < agent-tight < agent-loosened）

- **A 线**：static=0.3547，periodic=0.5624，rule=0.4854，agent-tight=0.4113，agent-loosened=0.5693；方向核验：rule≥static:成立；periodic≥static:成立；agent-tight≥periodic:不成立；agent-tight≥rule:不成立；agent-loosened≥agent-tight:成立
- **B 线**：static=578.8773，periodic=139.6203，rule=271.2423，agent-tight=377.4536，agent-loosened=172.2503；方向核验：rule≥static:成立；periodic≥static:成立；agent-tight≥periodic:不成立；agent-tight≥rule:不成立；agent-loosened≥agent-tight:成立
- **C 线**：static=56.5342，periodic=53.4422，rule=53.4633，agent-tight=54.5707，agent-loosened=53.4276；方向核验：rule≥static:成立；periodic≥static:成立；agent-tight≥periodic:不成立；agent-tight≥rule:不成立；agent-loosened≥agent-tight:成立

## 逐轮轨迹：恢复速度与跨种子稳定性（figure2_data.csv）

恢复速度 = 首次把起点→终局进度闭合到 90% 的轮次（越小越快）；轨迹稳定性 = 同轮公开值跨 3 种子 std 对 10 轮的均值（越小越稳）。

**退化值警示**：对终局≈起点的锁死链（static 全部、agent-tight 的 5/9 链），进度闭合恒为 1，“恢复轮次=1”是“从未离开起点”的退化值而非快速恢复；轨迹 std 大（如 agent-tight C 线 2.29）恰是跨种子发散（部分种子第 1 轮即降、部分锁死）的稳定性差的证据。

| 线 | 指标 | static | periodic | rule | agent-tight | agent-loosened |
|---|---|---|---|---|---|---|
| A | 恢复轮次(90%) | 1.0 | 2.0 | 1.7 | 1.0 | 1.0 |
| A | 轨迹std均值 | 0.0028 | 0.0452 | 0.0407 | 0.0280 | 0.0553 |
| B | 恢复轮次(90%) | 1.0 | 7.3 | 1.3 | 1.0 | 1.0 |
| B | 轨迹std均值 | 52.0698 | 33.7834 | 37.1865 | 23.1608 | 37.4918 |
| C | 恢复轮次(90%) | 1.0 | 4.7 | 4.0 | 1.0 | 5.3 |
| C | 轨迹std均值 | 0.3906 | 0.1743 | 0.1817 | 2.2856 | 0.2275 |

## agent-tight 机制证据（紧闸门是否真的在咬合）

| 线 | 决策状态 × 选择状态 | 轮数 |
|---|---|---|
| A | model_json_validated / hold_no_strict_platform_improvement | 29 |
| A | model_json_validated / accept_strict_platform_improvement | 1 |
| B | model_json_validated / hold_no_strict_platform_improvement | 29 |
| B | model_json_validated / accept_strict_platform_improvement | 1 |
| C | model_json_validated / hold_no_strict_platform_improvement | 18 |
| C | model_json_validated / hold_proxy_degraded | 10 |
| C | model_json_validated / accept_strict_platform_improvement | 2 |

- A 线各链采纳轮数：[1, 0, 0]
- B 线各链采纳轮数：[1, 0, 0]
- C 线各链采纳轮数：[1, 1, 0]

## 结论（如实呈现，含负结果）

（依上表数字自动判定方向；机制解读基于本次运行账本核查，重跑后需重新核对。）

- **A 线**（macro_f1 越高越好）：排序 agent-loosened(0.5693)、periodic(0.5624)、rule(0.4854)、agent-tight(0.4113)、static(0.3547)。最优臂=agent-loosened。
- **B 线**（rmse 越低越好）：排序 periodic(139.6203)、agent-loosened(172.2503)、rule(271.2423)、agent-tight(377.4536)、static(578.8773)。最优臂=periodic。
- **C 线**（rmse 越低越好）：排序 agent-loosened(53.4276)、periodic(53.4422)、rule(53.4633)、agent-tight(54.5707)、static(56.5342)。最优臂=agent-loosened。

### 预期不成立：紧闸门 agent 没有落在 rule ≈ periodic 与 loosened 之间

任务预期谱系 static < rule ≈ periodic < agent-tight < agent-loosened。**实测三线 agent-tight 均低于 periodic/rule/agent-loosened**（仅高于 static）：A 0.4113、B 377.5、C 54.57。这是明确的负结果，如实报告。

机制（本次 9 链 × 10 轮账本核查）：

1. **死闸门锁链，锁死即无恢复**：5/9 链采纳数为 0（A/43、A/44、B/43、B/44、C/44），另有 4 链仅第 1 轮采纳后连守（A/42、B/42、C/42、C/43）。LLM 全部 90 次调用回复合法 JSON（确定性回退触发 0 次），提案不是瓶颈——瓶颈在闸门：候选不严格改进公开指标、或低于 min_delta、或代理守卫否决，代码一律自动保父。
2. **temperature=0 的确定性提案使锁死不可逆**：锁定链每轮收到几乎相同的请求、重复同一提案（如 C/44 连续 10 轮 platform_delta 逐位相同），无探索机制，永无翻盘机会。这与松绑臂的多试验搜索形成“恢复能力”的对照。
3. **三种锁法**：A/43、A/44、B/43、B/44 是公开口径不改进（hold_no_strict_platform_improvement）；**C/44 独特**——公开严格改进且过 min_delta（delta≈3.74 vs 阈值 0.26）连续 10 轮，但代理守卫（worst-group/tail RMSE 口径）十轮全否决（hold_proxy_degraded 共 10 轮）：代理口径与平台口径冲突时代理守卫反而挡住了公开可见的改进，是“守卫设计目标（防稳健性换改进）反向咬合”的直接证据。
4. **高成本低自主的悖论**：紧闸门每轮必训（无 skip），累计 epoch 开销 A238/B65/C70，A、B 两线反而高于松绑臂（80/28），即 agent-tight 花了更多预算换来更差终局——闸门约束吞掉了全部自主性。
5. **闸门通过时两臂同量级**：被采纳的 4 链（A/42、B/42、C/42、C/43）终局与 agent-loosened 同档（如 A/42 hidden 0.5754 vs loosened A/42 0.5796），说明差异不在模型提案质量，而在“放行率”。

### 对 Freehand 交互效应叙事的含义（与 E6 拼面）

Freehand（arXiv 2612.02442）在通用 harness 域发现“模型能力 × 约束水平”交互：前沿模型配极简约束占优、低档模型配重约束占优。本假平台上，27B 档模型的提案质量本身没有问题（合法率 90/90、采纳链与松绑同量级），但紧约束把提案的放行率压到 4/90 轮，收益被闸门窒息——方向上支持“能力达标后，约束是边际瓶颈”的半边结论；E6（能力轴：更强/更弱模型跨五臂）将补齐另一半交互面。

### 口径注记

- 紧闸门源 = agent\纯agent\harness\backup\20261126-pre-raw-agent\contest_submission.py（松绑改造前 active 版，只读复制）；对历史的唯一适配 = 文件尾部补 predict_batch（本地 harness.py 批量 predict 入口，逐样本复用官方单样本 predict），训练与闸门逻辑零改动。
- agent-tight 每轮恰 1 次模型调用（Qwen/Qwen3.8-27B，与 E2 llm 臂同档同网关），共 90 次真调用；宽度不可改，epoch_cost = epochs，每轮上限 A64/B32/C30 天然满足（ALLOWED 上限 A28/B15/C20）。但该版本无轮间预算账本、无 skip（每轮必训），累计开销口径见表格并在正文如实讨论。
- B 线 LOBO 代理每轮另训折内诊断模型（从零、不作为产物提交），产生额外算力但不占平台预算口径；C 线代理为分组 worst/tail 评估（不训模型）。
- seed 43/44 影子 app 与 E2 同机制：运行时图与终版逐位一致（硬链接），仅 baselines/configs 的 seed 字段不同；起点 checkpoint 与 E2 四臂完全同源（官方 seed42 / 同配方合成 43、44）。
- 公开标量统一经 score.evaluate、隐藏统一经 freeze_eval（sha256 核对后走 harness.py 官方 predict 入口），每链第 10 轮后只评一次；tight 臂的取舍依据公开片平台标量 + 公开数据代理口径，全程不接触隐藏片。

