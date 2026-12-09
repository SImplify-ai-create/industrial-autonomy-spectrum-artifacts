# 论文实验 驱动说明（EAAI 补实验环境）

副本来源：原工程终版 harness（SDK 1.0.5 体系，未改动原目录）。
本目录布局：`harness\`（代码副本）+ `cpu-a-guide-20261110-v1` / `cpu-b-rul-20261110-v1` / `cpu-c-guide-20261110-v1`（起点包，host.py 默认 `--pkg ..` 即可找到）。

## 依赖（已确认本机可用）

- Python 3.12（`py`）、numpy 2.5.5、contest_harness 1.0.5 均已安装。
- 如需重装：`cd 论文实验\harness` 后 `py -m pip install -r requirements.txt`；SDK 本地装 `py -m pip install .\contest-harness-sdk-1.0.5.tar.gz`（或 README 里的解包版路径）。

## 离线运行（本地假平台，全部在 harness 目录下执行）

```powershell
cd 论文实验\harness
# 三线各 1 轮（不带隐藏评测）
py tools\local_platform\run_all.py --app . --out outputs\<目录名> --rounds 1 --pkg ..
# 单线单轮（不向仓库账本并入行，最干净的冒烟方式）
py tools\local_platform\host.py --line A --rounds 1 --app . --out outputs\<目录名> --pkg ..
# 三线十轮 + 第 10 轮后评一次本地隐藏代理
py tools\local_platform\run_all.py --app . --out outputs\<目录名> --rounds 10 --pkg .. --hidden
# 可选：结束后跑 submission 提示词自进化（加 --evolve）
```

- `--pkg` 必须显式给（或设 `CONTEST_PKG_ROOT`）：run_all.py 缺省为空串，会报 `cpu-a-guide...\public\validation.jsonl` 找不到。
- `--hidden` 只允许 `--rounds 10`；隐藏代理经 `tools/freeze_eval.py` 评：先核对归档 sha256，再走 harness.py 官方 predict 入口。
- 隐藏归档清单：`harness\outputs\hidden_manifest.json` 的 archive 指向原工程的 `frozen_hidden` 冻结目录（三份文件 sha256 已核对一致；只读，不修改；该目录未随本归档公开）。
- run_all.py 结束会把各线 state 的逐轮账本并入 `harness\state\experiments.jsonl`（供自进化触发指纹）；做对照实验前注意该文件基线（当前 169 行，与原 harness 完全一致；冒烟并入的 6 行已剔除）。

## PYTRIO_API_KEY（模型接入点）

- 模型调用在 `tools\local_platform\worker.py`（FramedRnd.model → PyTRIO OpenAI 兼容网关）。`PYTRIO_API_KEY` 从环境变量读取；网关地址 `PYTRIO_OPENAI_BASE_URL`（默认 `https://pytrio.com/api/openai/v1`），模型名 `CONTEST_MODEL`（默认 `Qwen/Qwen3.8-27B`）。
- **本机已全局设置 PYTRIO_API_KEY**：不清理就会真实调用模型（消耗额度）。离线跑请先 `$env:PYTRIO_API_KEY=$null`，或设 `CONTEST_MODEL=stub` 走本地空回复 stub。
- 无 key 时空回复 → 纠错重问一次 → 仍无效则退化回退：本轮保留父产物、不崩溃（账本记 `model_reply_invalid_fallback`）。

## 假平台十轮协议口径

1. **每轮一个产物**：每轮最多提交一个候选（仅被 agent 选中的那条试验会 `submit_candidate`；选 parent / skip / 既有产物的轮次不提交）。
2. **单标量返回**：平台每轮只回当轮公开片的一个主指标（A=macro_f1 越高越好，B/C=rmse 越低越好）。
3. **第 10 轮后评隐藏代理**：`--hidden` 时每条线只在第 10 轮结束后评一次（freeze_eval，sha256 先核对）；中途不评、不参与任何选择，数字只作事后诊断。
4. 两段式决策：第 1 次模型调用定方案（skip 或 1..max_trials 条试验，超参白名单校验、epoch 预算约束；1.12 判据下沉：仅"同批数据且上次排试验无收益"允许 skip）；第 2 次在训练后定取舍（parent / trial:N / 既有产物）。无自动闸门、无 min_delta。
5. 状态跨轮保留：账本 `state\experiments.jsonl`（数据指纹、决策、标量、prompt 版本）随 state 工作区每轮恢复/保存。

## 冒烟记录（2026-12-09，均在副本上跑）

- **有 key（真实调用了模型，本机全局变量未清理）**：三线各 1 轮全部通过，plan+select 均有效，候选被训练并采纳——A macro_f1 0.8190 / B rmse 604.88 / C rmse 48.15。日志：`harness\outputs\smoke_paper_1round\`（summary.json、各线 receipt/logs），控制台 `harness\outputs\smoke_paper_1round_console.log`。
- **无 key（清除 PYTRIO_API_KEY）**：三线各 1 轮全部通过，空回复→退化回退→保留父产物不崩溃——A 0.7140 / B 681.16 / C 52.87（父模型公开指标）。日志：`harness\outputs\smoke_paper_1round_nokey\`，控制台 `harness\outputs\smoke_paper_1round_nokey_console.log`。
- 结论：副本离线可驱动，两条路径（真实模型 / 无模型退化）均验证通过。

## 红线

- 原工程 harness 目录、比赛工程目录下一切、远端与 Release 均未改动；实验只在 `论文实验` 工作目录（即本归档来源目录）内做。
