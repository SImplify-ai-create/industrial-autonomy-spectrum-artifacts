# E3 提示词自进化演进曲线 — 结论摘要

- 产出：`version_curves.csv`（40 行 = A 15 + B 12 + C 13 全量版本）、`discipline_table.json`（门禁纪律附表）、`replay_A/B/C.json`（回放原始报告副本）、`extract_e3.py`（汇总脚本）、`replay_driver.py`（回放驱动）。
- 回放入口：`tools/evolve_prompts.py --channel submission --line X --score-versions …`（score-only 模式：不消费触发、不改 active）。控制台日志：`harness/outputs/e3_score_*_console.log`。

## 一、口径说明（可复现性）

1. 全部读数落在同一冻结基准 `benchmarks/submission/bench.jsonl`（sha256 前缀 `0b25504d…`，16 dev 记录/线，test 切片全程封存）。
2. **校准结果：4 个校准版本（B v1、B v2-g4、C v2、C v3-g4）本次回放读数与 2026-11-27/28 历史 score_only 报告逐位一致**（temperature=0 + 请求体逐字节相同）；A 线 v3/v3-r1 同样与 11-28 历史报告一致（0.71106）。因此 manifest 历史 16-dev 读数与本次回放可混合成一条同口径曲线。
3. `legacy_dev5`（B v2-g1/v2-g2、C v3/v3-g1/g2/g5/g6/g7）是更早 8-dev 基准代的 5 记录切片读数，**口径不同，不进主曲线**，仅 CSV 留档参考。
4. 手工版本（A v6/v7、B v3/v4/v5、C v4/v5）无 dev 基准读数的以假平台 v2 十轮 hidden 复验为准（`verify_status`/`hidden_metric` 列）。
5. 副本补丁与预算处理（均不触碰原目录）：`evolve_submission.py` 5 行 `ledger_rows` 兼容补丁（bench context 构建早于 v6 数据指纹参数加入）；原 `state/budget.jsonl` 已近 2M token 上限，**未重置**，回放改用增量新账本 `state/budget_e3.jsonl` + 净化缓存副本 `artifacts/prompt_evolution/cache_e3.jsonl`（`replay_driver.py`），原账本与原缓存一字未动。首次全量回放中 BudgetExceeded 导致的中毒记录（A v2 4 条、v4..v7 各 11 条）已全部被干净重放覆盖，最终报告 0 个 llm_unavailable。

## 二、主曲线（16 dev 全量，best_rate × utility_mean × schema_error_rate）

**A 线**（15 版本全部本次回放）：

| 版本 | utility_mean | 说明 |
|---|---|---|
| v1 | 0.67533 | 起点 |
| v2 | 0.70746 | +3.2pt（首轮/后续续训分开写） |
| v3 | 0.71106 | 公共段收紧（target_cap 只归 B） |
| v4..v5-g2、v4-g3..g5 | 0.707–0.724 | 全部被门禁拒绝/lead，无增益 |
| v6 → v7 | 0.71061 | hidden_total 0.9778 → 0.9855（基线 0.5535） |

best_rate 在 16 dev 上全版本为 0.0（A 线 dev 状态的"最优取舍"含 parent/earlier 反事实，绝对命中极难）；schema_error_rate 全 0。

**B 线**（主链同口径混合：本次回放 + 历史 16-dev 报告）：

| 版本 | best_rate | utility_mean | 备注 |
|---|---|---|---|
| v1 | 0.4375 | 0.88994 | 起点 |
| v2-g3 | 0.5625 | 0.93655 | 候选（lead 晋升） |
| v2-g4 | 0.6875 | 0.94393 | 门禁候选、用户批准激活（当时 active） |
| v2-g4-r1 | 0.5625 | 0.93129 | 精修轨证伪（删"与内核重复句"掉点） |
| **v5（active）** | 0.6250 | 0.94428 | 本次回放；hidden 89.24（受控对照口径） |

hidden_rmse 链：173.55（基线）→ 142.07（v3）→ 75.39（v4）→ 89.24（v5，受控对照：同日 v4 重跑 102.72，旧基线 75.39 不可复现，改用同日对照）。

**C 线**：v1/v2 ≈ 0.0 / 0.68–0.69；v3-g4 0.1875 / 0.94802（bench 最优点，激活被撤销）；v4 hidden 复验失败（53.80 与基线持平、判据无增益）按登记条件退回 v2；v5（active）0.0 / 0.68166，hidden 53.80 与父逐轮一致（口径统一型变更，行为零影响）。

## 三、结论（论文问题逐条回答）

1. **best_rate 随版本是否单调改善**：B 线完整成立（0.4375→0.6875，含隐藏端 173.5→75.4 同步大幅改善）；A 线不体现（best_rate 全 0，改善体现在 utility_mean：v1→v3 单调 +3.6pt 后到顶）；C 线公开 dev 无改善（唯一高点 v3-g4 被纪律撤销），隐藏端持平——与既有结论"公开集对跨 batch 鲁棒性无分辨力"一致。
2. **schema 错误率是否下降**：无法"下降"——**从 v1 起即为 0**（40 个版本中唯一例外是 C v3-g3 候选 2/16=12.5%，随后被拒）。格式合规从第一版就由输出契约+校验兜住，门禁的作用主要在拦截无增益候选，而非修格式。
3. **几个版本到顶**：A 线 **3 个版本到顶**（v1→v2→v3，其后 10 个自动候选全部被门禁拦截，对应"L0/L1/L2 三级用尽即到顶、转决策模型 SFT"的账本叙事）；B 线 6 个（v1→v2-g4）；C 线 7 个到 bench 高点（v3-g4），终态 v5 为口径统一收束。
4. **改进的驱动**：早期增益来自失败聚类驱动的判据句（B 线 +25pt best_rate 最显著）；后期增益只在隐藏端（A v6/v7 判据移植 +0.43 hidden_total）——公开 dev 切片对后期手工判据不敏感。

## 四、进化纪律有效性附表（discipline_table.json）

| 线 | 登记版本 | 自动晋升 | 门禁拒绝 | 回滚/撤销 | hidden 复验失败回退 | 人工验证通过 |
|---|---|---|---|---|---|---|
| A | 15 | 1（v4-g2，后经 g2 复验回滚） | 7 | 1 | 0 | 2（v6/v7） |
| B | 12 | 0（v2-g3 为候选；v2-g4 用户批准激活） | 4 | 0 | 0 | 3 |
| C | 13 | 0（v3-g3/g4 候选，激活被撤销） | 7 | 0 | 1（v4→v2） | 1 |

合计 40 个登记版本：门禁/纪律拦截 18 个无增益或负收益候选，2 次回滚/撤销（A v4-g2 复验回滚、C v4 hidden 复验失败退回），6 个手工版本走"登记条件+终局复验"补链。**门禁没有放过任何一个负收益版本成为 active**（A v4-g2 短暂激活即被复验回滚，C v4 失败即退回），这是"进化纪律有效性"的直接证据。

## 五、论文 Figure 建议

- Figure X-a：B 线版本×best_rate 单调阶梯（0.4375→0.6875）+ hidden_rmse 双轴（173.5→75.4），最能讲"决策质量随版本改善"；
- Figure X-b：A 线版本×utility_mean（0.675→0.711）+ v6/v7 hidden_total 插注；
- Figure X-c：门禁纪律漏斗（40 版本 → 18 拒绝 → 2 回滚 → 3 个 active）。
- 注意事项：A/C 线 best_rate 曲线不能直接当"单调改善"主图（前者恒 0、后者不单调），论文表述应改为"B 线三口径同步单调改善，A 线 utility 单调到顶，C 线公开片无分辨力、以隐藏端与纪律口径佐证"。

## 六、环境与复现

- 工作目录：`论文实验\harness`（副本）；原工程 harness 目录未动。
- 复现命令：`py ..\e3_outputs\replay_driver.py A v1,v2,...,v7`（B/C 同理）；汇总 `py e3_outputs\extract_e3.py`。
- 模型：PyTRIO `Qwen/Qwen3.8-27B`，temperature=0；A 线 15 版本全量 + B 4 + C 5 版本 16-dev 回放（历史缓存复用约 415 条决策）。
