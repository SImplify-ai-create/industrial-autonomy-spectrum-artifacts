# 论文实验：计划与交接提示词

> 用途：EAAI 论文（队友一作挂北科大单位，2027 年 4-5 月投稿）补实验的派发中心。每个任务开一个新对话，贴入对应提示词。提示词自包含，无需回看原对话。

## 状态总览

| 任务 | 状态 | 产出位置 |
|---|---|---|
| P1 环境准备（harness 副本+冒烟） | ✅ 完成 | `论文实验\harness`、`DRIVER-NOTES.md` |
| P2 数据装载器（三数据集标准协议） | ✅ 完成 | `论文实验\loaders`、`e1_outputs\data_check.md` |
| E1 标准基准评测 | ✅ 完成 | `e1_outputs\`（results.csv、table1_ours.csv、table2_literature.csv、summary.md） |
| E2 四臂对照（static/periodic/rule/llm-agent） | ✅ 完成 | `e2_outputs\`（results.csv、table3_four_arm.csv、summary.md） |
| E3 提示词版本演进曲线 | ✅ 完成 | `e3_outputs\`（version_curves.csv、replay_A/B/C.json、discipline_table.json、summary.md） |
| **E2a 约束阶梯补臂（agent-tight）** | ✅ 完成（关键负结果：紧闸门全线低于 periodic/rule，机制账本见 summary.md） | `e2a_outputs\`（results.csv、table3_autonomy_ladder.csv、figure2_data.csv、summary.md） |
| **E6 能力×约束交互（2×2 因子）** | ✅ 完成（交互不成立；紧闸门掩蔽能力差异，三档 tight 逐位一致；能力以停止元决策表达） | `e6_outputs\`（results.csv、table4_capability_constraint.csv、figure4_data.csv、interaction.md、summary.md） |
| **E7 外循环产品化试点** | 🟢 已批准，与 P6 并行派发 | 见提示词 C |
| **P6 论文初稿骨架** | 🟢 可派发（四主实验数据齐） | 见提示词 D |

**派发顺序：E2a → E6 →（E7、P6 视数据决定）**。E2a 与 E6 都需要 `PYTRIO_API_KEY`，失效先停下向用户要。

## 通用硬红线（每个任务都遵守）

- 不改 `比赛工程目录` 下任何文件（含 `026-11-24\submission-package`、`v7-run5pp`）、`agent\纯agent\harness` 原目录、远端与 Release 既有文件；一切实验在 `论文实验` 副本内做
- 沟通用中文；论文为英文
- 负结果如实记录，不修饰
- 假平台十轮协议口径：每轮一产物、只回公开片单标量、第 10 轮后评隐藏代理一次、决策不可撤销

---

## 提示词 A：E2a 约束阶梯补臂（agent-tight）

```text
【任务：E2a 约束阶梯补臂——agent-tight】工作目录 论文实验。前置完成：E2 四臂对照（e2_outputs\results.csv，其中 llm-agent 臂用的是终版 harness=松绑口径，即 agent-loosened，27B，3 线×3 种子）。

目标：把 E2 四臂升级成"自主权谱系"五臂——补 agent-tight（紧闸门 agent）臂，量化"闸门松紧"这根轴。动机：①我方系统演进史（规则→紧闸门 agent→松绑终版）；②Freehand（arXiv 2612.02442，微软亚研院+西安交大等）在通用 harness 域发现"模型能力×约束水平"交互效应——前沿模型配极简约束占优、低档模型配重约束占优。E2a 补紧闸门臂，E6 补能力轴，两实验拼成完整交互面。

agent-tight 臂定义：早期 harness 一代——含 min_delta 采纳闸门、代理 guard、自动回退等确定性自动闸门，LLM 提案被死闸门包住。代码来源（只读+复制到论文实验目录再改，不改原处）：
- agent\20261125-harnessv2 下早期 harness 版本与 backup
- agent\纯agent\harness\backup 早期备份
- 参考 GATEWAY-A-10ROUND-20261126.md、GATEWAY-BC-10ROUND-20261126.md、RAW-AGENT-20261126.md（agent\20261125-harnessv2 与 纯agent\20261125-harnessv2 下）
判定标准：该版本存在"候选不优于父时代码自动保父"的确定性闸门（auto_decided），且自动闸门对逐轮决策生效（不是只管提示词版本的门禁）——这是它与终版（松绑：自动闸门已移除，仅剩格式校验+参数白名单+提示词版本门禁）的本质区别。

实验矩阵：agent-tight × 3 线（A/B/C）× 3 种子（42/43/44）× 10 轮，同 max_epoch_cost 预算，模型档位 Qwen/Qwen3.8-27B（与 E2 llm-agent 臂同档，公平）。运行入口与 E2 相同：论文实验\harness 副本内 tools/local_platform/run_all.py + host.py。需 PYTRIO_API_KEY。

产出：
1. 论文实验\e2a_outputs\results.csv（agent-tight 全量行，字段与 e2_outputs\results.csv 对齐）
2. 合并表 table3_autonomy_ladder.csv：五臂（static/periodic/rule/agent-tight/agent-loosened）× 3 线终局隐藏指标 mean±std + 臂间配对显著性（Wilcoxon 符号秩，样本量小报 t/p 并注明局限）
3. figure2_data.csv：五臂逐轮轨迹 × 3 种子均值±置信区间（从 e2_outputs runs 账本 + 本次新跑数据汇总）——证明 agent 涨得更快/阶段边界恢复更早（恢复速度与稳定性满分是核心卖点）
4. summary.md：结论如实。预期 static < rule ≈ periodic < agent-tight < agent-loosened；任何不符预期如实写进负结果

硬红线：见通用红线。完成后输出交接摘要（含 agent-tight 臂各线指标一行表）。
```

---

## 提示词 B：E6 能力×约束交互（2×2 因子）

```text
【任务：E6 能力×约束交互实验】工作目录 论文实验。前置完成：E2a 已交付（e2a_outputs，含 27B×{agent-tight, agent-loosened} 在 A 线的 3 种子数据，直接提取复用，不重跑；详情见 e2a_outputs\summary.md）。

背景（E2a 已证的一半）：27B 档紧闸门全线溃败——agent-tight 三线均低于 periodic/rule（A 0.4113 / B 377.5 / C 54.57），机制账本：90/90 次提案合法 JSON（提案质量不是瓶颈），但放行率仅 4/90 轮（min_delta 采纳闸门+代理守卫全数否决，5/9 链零采纳锁死，temperature=0 确定性使锁死不可逆），且紧闸门花了最多 epoch（A 线 238 vs 松绑 80）换来最差终局。即"能力达标后，约束是边际瓶颈"这半边已证。

目标：补齐交互面的另一半，检验 Freehand（arXiv 2612.02442，微软亚研院+西安交大等）在通用 harness 域发现的"模型能力×约束水平交互效应"在工业持续学习域是否成立，同时把我方 SFT 负结果并入同一张图。预注册假设（不符预期也如实报）：4B 档 agent-tight > agent-loosened（弱模型提案质量不足，死闸门代码保父反而兜底）、27B 档已证松绑>紧闸门——能力升约束最优点左移。

网关模型档位（PyTRIO）：
- Qwen/Qwen3.5-4B（弱档基础版）
- Qwen/Qwen3.5-4B:peft:256k（弱档 SFT 版，即我方 SFT 负结果所用模型）
- Qwen/Qwen3.8-27B（当前主力）

实验矩阵：A 线，10 轮假平台协议（同 E2 口径），3 种子（42/43/44），同 max_epoch_cost 预算。新增 4 格：
1. 4B × agent-tight（臂代码已由 E2a 装配在论文实验目录，换模型档位即可）
2. 4B × agent-loosened（终版 harness，换模型档位）
3. 4B:peft × agent-tight
4. 4B:peft × agent-loosened
复用 2 格（提取 A 线现有 27B 两臂数据）：5. 27B×agent-tight；6. 27B×agent-loosened。

要点：换模型档位只改网关调用参数（模型名按网关注册名传），两臂 harness 代码不动；4B:peft vs 4B 同格对比并入"SFT 不敌基础版"负结果；各格顺手统计提案合法率（模型回复通过 JSON 校验的比例）——27B 基线为 90/90，若 4B 档合法率显著下降则直接支持"弱模型提案不足、死闸门兜底"的机制解释。需 PYTRIO_API_KEY。

产出：
- 论文实验\e6_outputs\results.csv（6 格×3 种子全量行）
- table4_capability_constraint.csv + interaction.md：6 格终局隐藏指标 mean±std、交互效应检验（两因素方差分析或按臂间配对 Wilcoxon 报 t/p，样本量小注明局限）
- figure4_data.csv：6 格逐轮轨迹×3 种子均值±CI
- summary.md 如实写：能力升约束最优点是否左移；4B:peft vs 4B 基础版同格对比；任何不符预期如实记录。措辞注意：27B 是中档不是前沿档，结论写"约束最优点在 4B→27B 区间内即发生移动"，不下"前沿模型"结论。

硬红线：见通用红线。完成后输出交接摘要。
```

---

## 提示词 C：E7 外循环产品化试点（已批准，与 P6 并行派发）

```text
【任务：E7 外循环产品化试点——验收式自进化进运行时】工作目录 论文实验。前置完成：E2a、E6（e2a_outputs、e6_outputs）。用户已批准启动（与论文初稿并行，互不依赖）。

补充背景（E6 结论，避免叙事冲突）：E6 已证"过约束掩蔽能力差异"（三档模型紧闸门臂逐位一致）与"能力以停止元决策表达"。E7 的论证位置是主张 3（验收式自进化）的前瞻证据，不改主线结论；正结果→主张 3 升级为初步实验证据，负结果→如实进 Negative results。

背景与动机：我方两层自进化架构现状——内循环（运行时，受控行动空间）只做提示词注册表自进化，策略/工具/harness 级自进化在开发侧事件循环（人机协同）。论文立场：真实工业部署需要外循环辅助自进化（Freehand arXiv 2612.02442 佐证松绑方向）。E7 用受控实验验证"把外循环的一部分推进运行时"的收益，口径是"验收式进化"（与 DarwinTOD/MetaClaw 的开放式进化划界）。

试点范围（收窄版，不做完整 Freehand 式放权）：
在 A 线十轮假平台协议内，放开两层运行时自主权（保持验收纪律）：
1. 运行时提示词注册表自进化触发：十轮进行中允许按账本触发指纹执行 evolve_prompts 门禁流程（晋升仍走 best_rate+utility 门禁、复验、回滚、冻结期规则——"验收了才继续用"）
2. agent 可在验证闸门内提交小工具脚本（特征/配方变换函数级）：agent 产出候选工具代码 → 静态检查（白名单 import、无网络/文件副作用）→ 在冻结 dev 切片上通过验证才登记入注册表可用；不过验证即弃，不留痕污染
对照臂：固定提示词+固定工具集的 agent-loosened（同 27B 同预算同种子）。3 种子 × 10 轮。

产出：
- 论文实验\e7_outputs\results.csv（两臂全量行）+ summary.md（运行时自进化的增量收益是否显著、验收闸门触发/通过/回滚计数）
- 自进化行为账本：十轮内工具提交数/通过数/回滚数、提示词版本晋升数
- 结论如实：无显著收益即如实写为负结果（外循环产品化的成本边界也是贡献）

硬红线：见通用红线。完成后输出交接摘要。
```

---

## 提示词 D：P6 论文初稿骨架（暂缓，骨架已备）

```text
【任务：汇总实验产出+写 EAAI 论文英文初稿】工作目录 论文实验。前置完成：E1（e1_outputs）、E2/E2a（e2_outputs、e2a_outputs）、E3（e3_outputs）、E6（e6_outputs）、视情况 E7（e7_outputs）。启动前先向用户确认。

论文定位：投 EAAI（Engineering Applications of Artificial Intelligence，Elsevier，中科院1区Top）。主题："工业持续学习 agent 的自主权谱系：过约束掩蔽能力，松绑兑现能力"。四条主张：
1. 自主权谱系：在工业持续学习闭环上量化"给 agent 多少自主权"——static→periodic→rule→紧闸门 agent→松绑 agent 五档受控对照（E2/E2a）。紧闸门全线溃败（低于 periodic/rule）且高成本低自主（A 线 238 epoch vs 松绑 80，换来更差终局）
2. 过约束掩蔽能力差异（E6 最强发现）：三档模型（4B/4B:peft/27B）在紧闸门臂终局逐位一致（0.4113±0.1464）——过约束使系统对模型投资"能力不变"；能力差异只在松绑臂显现（27B 0.5693 > 4B 0.5372）。能力×约束交互不成立（p=0.954，Freehand 通用域交互效应在工业域未复现，域边界发现如实报告）；能力的价值路径=停止元决策（27B 触发 skip 停在恰当处 80 epoch，4B 不触发烧 411 epoch 无增量）；SFT 两臂全打平，负结果并入同一图
3. 验收式自进化两层架构：内循环提示词注册表自进化（版本化+证据绑定+门禁晋升+回滚，E3 曲线）+ 外循环事件循环（dev 侧工程证据；E7 若有数据则补运行时试点证据）；与 DarwinTOD/MetaClaw 开放式进化划界
4. 工业可实践性：成本表、脏数据鲁棒性、确定性复现、如实负结果（SFT 不敌基础版、公开片口径失真、B 线 periodic 小幅优于 loosened 不显著、E2a C/44 代理守卫反向咬死公开改进）

关键素材：
- 系统架构与实测：agent\纯agent\作品文档说明.md（假平台 v2 十轮 A 0.98183/B 128.35/C 53.65，官方口径估分 32.7/35，恢复速度与稳定性满分；真实网关十轮 A hidden 0.4053→0.5754、B 750.48→146.21、C 55.56→53.75；CPU 单轮 4.11/10.47/33.70 秒；脏数据 19 类注入×3 数据集 13680 行修到 PASS；c-kf 消融 Shapley KF +1.53/PAVA -2.03）
- E2a 机制账本：e2a_outputs\summary.md（90/90 提案合法、4/90 放行率、5/9 链零采纳锁死、temperature=0 锁死不可逆、C/44 代理守卫否决公开真改进连续 10 轮）
- E6 机制数据：e6_outputs\summary.md（三档 tight 逐位一致、提案合法率持平、停止元决策差异、SFT 打平）
- Related work 对标：agent\玻尔顶刊意见\bohrium\LLM角色定位_文献对标版.md（五层角色总谱）
- 新颖性划界（已扫描核实）：Freehand（arXiv 2612.02442，引为对照：其通用域交互效应在工业域未复现，为域边界讨论）；Rocket（Nature Communications 2026，划界：单任务离线 HPO 无漂移流）；OptiMAS（arXiv 2608.21918，划界：离线 MAS 结构进化）；AutoML-Agent（划界：一次性管线非持续学习）；DarwinTOD/MetaClaw（划界：开放式进化无验收纪律）

表格/图规划：Table1 标准基准（E1）、Table2 文献参考值、Table3 自主权谱系五臂（E2/E2a）、Table4 能力×约束 6 格（E6）、Table5 成本、Table6 鲁棒性；Figure1 系统架构、Figure2 五臂逐轮轨迹（E2a figure2_data.csv）、Figure3 提示词版本演进曲线（E3 version_curves.csv）、Figure4 能力×约束 6 格（E6 figure4_data.csv，叙事重点=三档 tight 行逐位相同 vs 松绑行分层）、Figure5 逐批漂移衰减（E1）

初稿写到 论文实验\paper\draft.md，结构：Abstract→1 Intro→2 Related work→3 System→4 Methodology（自主权谱系与验收式进化形式化）→5 Experiments（谱系/交互/演进/消融/鲁棒/成本）→6 Negative results（独立成节）→7 Conclusion。Intro/Abstract 写到可改稿水平；数字只引用实验产出，不编造未测数字；文末加 Elsevier AI 辅助写作披露声明草稿。队友一作+北科大单位。中文沟通，论文英文。完成后输出交接摘要+字数统计。
```

---

## 附：关键背景速查（各任务通用）

- 论文实验目录：`论文实验`（harness 副本、loaders、e1/e2/e3_outputs、DRIVER-NOTES.md）
- 起点包：`论文实验\cpu-{a,b,c}-guide|b-rul|-20261110-v1`（A: batch1 train/batch2 val；B: XJTU-SY 34 特征 RUL 分钟；C: FD001-004 24 特征 RUL 循环）
- 网关模型：Qwen/Qwen3.5-4B、Qwen/Qwen3.5-4B:peft:256k、Qwen/Qwen3.8-27B（当前主力）
- 假平台 runner：`论文实验\harness\tools\local_platform\run_all.py + host.py`
- Freehand：arXiv 2612.02442（The Bitter Lesson Comes to Agent Harnesses，MSRA+西安交大+浙大+复旦）：极简 harness（shell+记忆+仪表盘），前沿模型+松约束占优、低档模型+重约束占优——E6 的外部印证
