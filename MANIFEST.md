# Artifact Archive — MANIFEST

- 归档时间：2026-12-09（2026-12-10 补充归档 E2b/E8 十种子产物）；对应稿件：`paper/draft.md`（Draft v0.4，E2b/E8 更新版）。
- 归档范围：终版 harness 代码副本、E1/E2/E2a/E2b/E3/E6/E7/E8 产出的全部 CSV/JSON/summary、loaders、实验驱动脚本、DRIVER-NOTES.md。
- 公开归档：已发布至 <https://github.com/SImplify-ai-create/industrial-autonomy-spectrum-artifacts>；发布前对本归档做了绝对路径安全清理（见 §3）。
- 校验方式：逐文件 sha256；清单见文末。校验命令（PowerShell）：
  `Get-FileHash -Algorithm SHA256 <file>` 与下表比对。

## 1. 稿件图表 ↔ 归档证据对应表

| 稿件位置 | 归档文件 |
|---|---|
| Table 1（静态参考协议）；Figure 5 | `outputs/e1_outputs/table1_ours.csv`；`outputs/e1_outputs/results.csv`；`outputs/e1_outputs/summary.md` |
| Table 2（文献参考值） | `outputs/e1_outputs/table2_literature.csv`（另含 `data_check.json` / `data_check.md` 数据核对辅助件） |
| §5.2 四臂前期对照（E2） | `outputs/e2_outputs/results.csv`；`outputs/e2_outputs/table3_four_arm.csv`；`outputs/e2_outputs/summary.md` |
| Table 3（五臂阶梯）；Figure 2 | `outputs/e2a_outputs/table3_autonomy_ladder.csv`；`outputs/e2a_outputs/figure2_data.csv`；`outputs/e2a_outputs/results.csv`；`outputs/e2a_outputs/summary.md` |
| Table 3 / §5.2 十种子扩展（E8） | `outputs/e8_outputs/table3_10seed.csv`；`outputs/e8_outputs/results.csv`；`outputs/e8_outputs/seed_diffs.csv`；`outputs/e8_outputs/statistics.md`；`outputs/e8_outputs/summary.md` |
| §5.2b 动作空间×质量门析因（E2b） | `outputs/e2b_outputs/table3b_factorial.csv`；`outputs/e2b_outputs/table3b_factorial_10seed.csv`；`outputs/e2b_outputs/figure2b_data.csv`；`outputs/e2b_outputs/results.csv`；`outputs/e2b_outputs/results_10seed.csv`；`outputs/e2b_outputs/summary.md` |
| Table 4（能力×约束）；Figure 4 | `outputs/e6_outputs/table4_capability_constraint.csv`；`outputs/e6_outputs/figure4_data.csv`；`outputs/e6_outputs/results.csv`；`outputs/e6_outputs/interaction.md`；`outputs/e6_outputs/summary.md` |
| Table 4 / §5.3 十种子扩展（E8） | `outputs/e8_outputs/table4_10seed.csv`（统计明细与种子配对差值见 `statistics.md`、`seed_diffs.csv`） |
| Figure 3（提示词版本曲线） | `outputs/e3_outputs/version_curves.csv`；`outputs/e3_outputs/discipline_table.json`；`outputs/e3_outputs/replay_A.json`；`outputs/e3_outputs/replay_B.json`；`outputs/e3_outputs/replay_C.json`；`outputs/e3_outputs/summary.md` |
| Table 5（运行时与训练成本） | `outputs/e2a_outputs/summary.md`；`outputs/e6_outputs/summary.md`（另引用 `agent/纯agent/20261125-harnessv2/CPU-OPT-20261126.md`，该文件在原工程目录，未纳入本归档，见 §3） |
| Table 6（鲁棒性与消融） | 依赖冻结的 dirty-data / c-kf 消融报告（位于原工程 `2026-11-19/` 目录，未纳入本归档，见 §3） |
| Table 7（E7 runtime 试点） | `outputs/e7_outputs/summary.md`；`outputs/e7_outputs/summary.json`；`outputs/e7_outputs/results.csv`；`outputs/e7_outputs/behavior_ledger.csv` |
| Figure 1（系统架构，矢量重绘） | `paper/figures/figure1_system_architecture.svg`（示意图无数值内容，位于归档外的 paper/figures/ 目录；旧 PNG 备份为同目录 `.png.bak`） |
| §3 系统实现 | `harness/`（终版 harness 代码副本，与原工作目录冻结点一致；与冻结点的差异仅为发布前的绝对路径相对化清理，见 §3 第 7 条） |
| 实验可复现入口 | `experiment_drivers/`（E1–E7 的 run/analyze 驱动脚本与 `make_tables.py`、`HANDOFF-PROMPTS.md`；E3 的 `extract_e3.py`/`replay_driver.py` 在 `experiment_drivers/e3_drivers/`） |
| 数据装载 | `loaders/`（cmapss / gas_sensor / xjtu_sy / verify_alignment） |
| 离线运行说明 | `DRIVER-NOTES.md` |

## 2. 目录结构

```
artifact_archive/
├── harness/            # 终版 harness 代码副本（排除运行时产物，见 §3）
├── experiment_drivers/  # E1–E7 驱动脚本
│   └── e3_drivers/
├── loaders/
├── outputs/
│   ├── e1_outputs/  ├── e2_outputs/  ├── e2a_outputs/
│   ├── e2b_outputs/  ├── e3_outputs/  ├── e6_outputs/
│   ├── e7_outputs/  └── e8_outputs/
├── DRIVER-NOTES.md
└── MANIFEST.md
```

## 3. 排除项与边界说明（如实声明）

以下内容**未收录**，属运行时产物或外部冻结报告，体积巨大或位于硬红线保护目录：

1. `harness\outputs`（7.25 GB：E 系列实验运行时的 runs/caches/apps）；
2. `harness\artifacts`（141.7 MB checkpoint/npz 模型产物）与 `harness\state`；
3. `__pycache__`、`.pytest_cache`、`.dvc`、`logs`（非代码）；
4. 各 `e*_outputs` 内的 `apps/`、`runs/`、`cache/`、`data/` 运行时子目录与 `.py` 探针脚本；
5. Table 5 引用的 `CPU-OPT-20261126.md` 与 Table 6 依赖的 dirty-data/c-kf 消融报告（位于原工程目录，受硬红线约束不复制；引用方式见稿注）；
6. `harness\.git`（本地版本历史，约 170 个对象）：**未随公开归档发布**。原因：① 其历史提交的压缩对象内保留清理前的本机绝对路径，无法安全公开；② GitHub 平台本身拒绝包含 `.git` 路径组件的文件。冻结点证据由本 MANIFEST 的全量 sha256 清单承担；
7. 发布前安全清理（2026-12-09）：对归档内全部文本/代码文件做了本机绝对路径清理——文档与数据文件中的绝对路径前缀已剥离为相对路径，功能性路径（loaders 的 `DEFAULT_ROOT`、驱动脚本的 `TIGHT_SOURCE`/`HARNESS` 等）改为文件位置锚定的相对路径；未发现任何 API key、token 或密钥泄露。除该清理外，内容与本地冻结点一致。

硬红线遵守情况：全程未改动比赛工程目录与原 harness 工程目录、远端与 Release；归档为单向只读复制。

## 4. 公开链接

稿件 Data and code availability 对应的公开归档仓库：
<https://github.com/SImplify-ai-create/industrial-autonomy-spectrum-artifacts>
（本 MANIFEST 的 sha256 清单即远端逐文件核对基准。）

## 5. 全量文件清单（sha256）

共 282 个文件（不含 `harness\.git` 本地历史与 MANIFEST.md 自身；README.md 与 LICENSE 为发布时新增；2026-12-10 补充 e2b_outputs 与 e8_outputs 各 6 个分析文件）。路径相对本归档根目录；大小单位字节。

| 文件 | 字节 | sha256 |
|---|---|---|
| `DRIVER-NOTES.md` | 4784 | `e1103791a8a258342d8463ec2d0c3417535e9dc4e5c7524fd194a11a9d6634b3` |
| `experiment_drivers/e1_run.py` | 11210 | `0578b33191ae29d20ec939dc5874b59e3741709f6b47c8aaa505854622f4a485` |
| `experiment_drivers/e2_analyze.py` | 16130 | `dad741f26109df9a26ee69f0e8286908c6622ea016da093a03eeebed405c49a3` |
| `experiment_drivers/e2_run.py` | 20214 | `8cf49bf41744b81fc2cd59b50a77f5ebd93b45c24782b171b604a5503c4ffe85` |
| `experiment_drivers/e2a_analyze.py` | 25905 | `5e8ff57fe3ca052ffeb230245a1cdb5641186121bef5bec3660300990d663ebc` |
| `experiment_drivers/e2a_run.py` | 7235 | `1a9f26c8b042819ab6393b75e3587a87a6f9d1bdb786ef4fb32bd7efb4fb3085` |
| `experiment_drivers/e3_drivers/extract_e3.py` | 7299 | `5830e6ed81d79c9a1077eda2b590018fbc83d609360ab361db88a668f9707a91` |
| `experiment_drivers/e3_drivers/replay_driver.py` | 2261 | `1755ed9d5ea73d17010e8201177864c6d9c3c2567cd8d59626fb660f9a445563` |
| `experiment_drivers/e6_analyze.py` | 27266 | `62e1033d084d946a6fb54b62c8e840cd52911b6e64d8b62b5519d47d0e9b92cd` |
| `experiment_drivers/e6_run.py` | 8482 | `70c0741073caeb890fc928441d9c98bc87d223950b60d6dd290f7ba8a228a898` |
| `experiment_drivers/e7_agent_tools.py` | 8866 | `584dd36fa4f4e03049ccdab5a9892e924c9d7c4011953595621340dc40f99939` |
| `experiment_drivers/e7_analyze.py` | 19075 | `611faf47d5e8286aa0118210c9b653c57b10481252c342a46ca0a1c1deee6dd8` |
| `experiment_drivers/e7_run.py` | 32830 | `906b984656957c97eb905c5021df1aa73c016dbf089af75a583fc0e3c514bede` |
| `experiment_drivers/e7_selftest.py` | 5042 | `9914b38d06a4abd5becc4c4d44f774d3316527158f40bf5d6736f35e5daf32cf` |
| `experiment_drivers/e7_tools.py` | 10732 | `cb2b4050ebf4e5c6aea71a2d775c07a2f53e3c0fa22a3efde86d370895c9bc2c` |
| `experiment_drivers/HANDOFF-PROMPTS.md` | 15620 | `785013a8a42cf7a9f3b566d254a4b8e0ae07dc0223bcc7ef54a38260089f1693` |
| `experiment_drivers/make_tables.py` | 3484 | `4f42ddb1f4917949f39d14b0133876f4189d5ed68767ffa2cdc61a0874faf087` |
| `harness/.dvcignore` | 142 | `caf35ffe00329e1ac4bcec1947f19d1cd85955d7f4327e942cd647fb7a5a7bc6` |
| `harness/.gitignore` | 352 | `134f263cf3bdbba354662e129e015e876e616cad1146d93454f15e688b7fd79a` |
| `harness/backup/20261126-pre-prompt-link/contest_submission.py` | 18550 | `1c9d13409f1388fd34df4ad93fb77fbcc1cdd9008dfabdd1d3251493f2ab5747` |
| `harness/backup/20261126-pre-prompt-link/Dockerfile` | 791 | `249c9e4a69f7ea9a0d4878a4429d7f0475fc92f7fbf965d6aa2ea76757cc4e3b` |
| `harness/backup/20261126-pre-raw-agent/contest_submission.py` | 24000 | `7e9ecccaf38d8368b60636cdd4ae601b56292783bf3d2fed6b87804ddbbc3de6` |
| `harness/backup/20261126-pre-raw-agent/gate.py` | 5202 | `ff2991f93ace993ae31fbd8ec4dea3023fa4e88a4ff378f39b7e091e0974f850` |
| `harness/backup/20261126-pre-raw-agent/policy.py` | 7213 | `2f5ef3c62e997bc451a3acea77f3992d58c7d757a699ecbe9e7bbcb457c9b6c0` |
| `harness/baselines/__init__.py` | 78 | `3363d6112a78e5b4de3508da13e543708fc6a9019c65f3c8bcecb5178a321d7a` |
| `harness/baselines/configs/A.json` | 229 | `a358949911cfcb38b5d483acad41843243fe264b26f0470e1c64c495da4ab202` |
| `harness/baselines/configs/B.json` | 183 | `ecbee0f2dd0a6ec9b262f1fd830f8031b79b202cebfd56c12e47f10b19c87b06` |
| `harness/baselines/configs/C.json` | 155 | `bbdfc7cac9cea81fe578db9ab1e1b398140723bb1c70353d9a9de4544187f4d3` |
| `harness/baselines/data.py` | 12806 | `523f7f1a657dba6352d6db4cffcd724ffef1b90d04d5696eb2fe62d74d757bdf` |
| `harness/baselines/model.py` | 15009 | `cb68331f3764a090a44d95522f4c407940e962da0cc7ae6a59a35ae21a025a05` |
| `harness/baselines/predict.py` | 2063 | `f2171948acadc62bd6bb2ad52d531f3087849af87cd92ac6c3ebc97545b88625` |
| `harness/baselines/proxy.py` | 7254 | `6996800262fd8fbf493118218392bd560db282069498320194e48a25ae24a3d1` |
| `harness/baselines/regime.py` | 2506 | `31488c1a5ac4ec88a0aecd5fe35df807d7199e80a01693ed017ed274ce88701d` |
| `harness/baselines/train.py` | 15181 | `62b419d6163b079dc71fe1cee9a9ef6a0d1dfd7361b25dc14f50a36395e15e09` |
| `harness/baselines/widen.py` | 3282 | `b26424b1103c2c8fa09ed98746a1fd2bc494263890a2bfcc4f9d8a65e966635e` |
| `harness/benchmarks/A_bal.json` | 12258 | `d9dc7f97316bf4870bd94d611618adb0943c8df8f40fe1fc75bf10a88f4907a1` |
| `harness/benchmarks/B_lobo.json` | 2284 | `011ab522f80b38cf054856d3422dfbab86b050fef946f4121e80caa98502deef` |
| `harness/benchmarks/C_group.json` | 838 | `ee9b3f2398d27c00d2d8de333b4a6e9a36c8f75daa96c3ea8ab49debd2d4f5e2` |
| `harness/benchmarks/decision/bench.jsonl` | 386254 | `820d4cd9820e6e7cdc90b0571ff7d46819d687f3b28937ac83a5509de6b632dc` |
| `harness/benchmarks/decision/counterfactual.jsonl` | 613933 | `ba9169af6fe773f8b1f18136afe89c4e72b055b99120f532a56405a7075ad9a7` |
| `harness/benchmarks/decision/eval_slice.json` | 904 | `f4e777b424c450d27be4fe92f25ebb01e7f93768dcc67948e2366ce287a80c6e` |
| `harness/benchmarks/decision/manifest.json` | 2497 | `c21918e081c35474a1bbaed22b7f981ba6502c53f3c3c9a046c2fdf214ebb1e9` |
| `harness/benchmarks/manifest.json` | 2561 | `b11c5c704a575ff47b12397c1fddca24f8b6a09c66d8448096e3693e4cdd5184` |
| `harness/benchmarks/submission/bench.jsonl` | 2609902 | `0b25504d31647d02bdb4809cef2a07484218e8d24ba4c04909eb87a2cef60c1f` |
| `harness/benchmarks/submission/manifest.json` | 6005 | `46493fd17be2917208f81be982f76e854223c29c83b136311690a7cad54afda5` |
| `harness/benchmarks/submission/records_A.jsonl` | 897132 | `ee5e54378503f1e67dcc125cd4ef759095dc2b9ee82cbf884a11fcd745499c73` |
| `harness/benchmarks/submission/records_A_c2.jsonl` | 918568 | `9f90f61a75ce0a5fe71f27ad0c3922e8f7a6e523515ee2012f904994afb6b328` |
| `harness/benchmarks/submission/records_B.jsonl` | 292797 | `69126c479d17b0c904b43a850019cd9eab228ace94769a0a90145f07d39ff99a` |
| `harness/benchmarks/submission/records_B_c2.jsonl` | 326690 | `f39ff2dba8ec5f06432b6a89191a64ce844c18805e6747777248a99be60da6ef` |
| `harness/benchmarks/submission/records_C.jsonl` | 81991 | `20eb6f078a9acca4030f170d0abee22237fc6d5dcb1487d3683d2918e3f525ec` |
| `harness/benchmarks/submission/records_C_c2.jsonl` | 92784 | `a4677869dd0a2e644b8e12554a8b270c0927f44befebfc3bbd801497b1c78edf` |
| `harness/config/default.yaml` | 7007 | `f6d419f08c1a6f5a0c6d50833e3288412796c36b8c239395344db87327adc2bd` |
| `harness/config/pytrio.yaml` | 366 | `375b4dd0ec6fcf782d9f71af2bdd473fcceb6f801cf2aeb241543ea6012aa2c2` |
| `harness/contest_submission.py` | 49884 | `30eb884bca6f1bdfcc417e6e877d673dc078ba684d6e617972ac4a2f841da0ce` |
| `harness/contest-harness-sdk-1.0.5.tar.gz` | 28459 | `bb5c616081de975d8f932a20cc00fd489e701e7585b69fdb52982bd669a305e6` |
| `harness/CORE_MANIFEST.json` | 1445 | `23aebd93ef84c51ae7bd05b75736100c184ca535d1b01ef81b79b85b5da49d9a` |
| `harness/data/reference.csv` | 215481 | `2d9d090d3c176ea34d82262e1122a04ed825611201eba13a7a6fa9b0e19fbab1` |
| `harness/data/stream_01.csv` | 215419 | `10b24405618adb0b7c4966147b17576ba5f043114d8f97498462873106d2cea1` |
| `harness/data/stream_02.csv` | 214608 | `90b6ffc4d2bd7185f7c98ebe3db3de61d9839f4d0a019b10b7cfe478416f4ad0` |
| `harness/data/stream_03.csv` | 214455 | `5d251e1395000fe5d69ff021145697ba2622e421ada550e44392c9240b2d74b6` |
| `harness/data/stream_04.csv` | 214479 | `ae06a4ddd627ec824a963bb07205506c9edd7d8bbbae00b70b89643a8e31ed86` |
| `harness/data/stream_05.csv` | 214624 | `ca8b202ea2d90df4d00d0242729c6dcaa25f058dbf8662cde4babf541b514f17` |
| `harness/Dockerfile` | 1131 | `7f40849691108008513fdf4f8c7b401c863f7a020fe151070061810613a7fa63` |
| `harness/dvc.lock` | 891 | `5f1b511c9b8f5714ef79ae6dbb8ad1100ec1e126bb96dc7abd8ac3012024d23e` |
| `harness/dvc.yaml` | 276 | `1fd654349064d1a1723aa9c6608fcd777c2916fe5d10d6880947d30fd4d26504` |
| `harness/harness.py` | 2128 | `5620c4eddecdad203b774a9df4370878a534c7858c7c9423b1215f5db46207e3` |
| `harness/harness/__init__.py` | 244 | `54c718421528f54d8dd47b6bd3aac197328e68405ac678016123acbc62e7ef90` |
| `harness/harness/__main__.py` | 79 | `307299fda7b77d22c64cb51430ec75e5f59d78e9c948786afb3b2544fe45e4b7` |
| `harness/harness/agent/__init__.py` | 287 | `6eb21fc0eccf46aa312b4828ec920b113723e2fe853898e6d5bac51774ff8032` |
| `harness/harness/agent/coder.py` | 14324 | `2ce634cc032981398fa0befb66c1e558e7a75f376748a04cea0914e93546de23` |
| `harness/harness/agent/tools.py` | 12033 | `f3f00391f8505e973415ab64aa287dd30c380412c860e3d6fbd4920cbe009ea2` |
| `harness/harness/budget.py` | 3979 | `3e0262fa5c8fb8594716827f5703f236397ec54156831ea1197c0038d7200024` |
| `harness/harness/candidates/candidates.index.json` | 15213 | `e87a7217044190f76c54173fb4f179fc9d8874920d3cbac0278398c79879b325` |
| `harness/harness/cli.py` | 28200 | `58a815c875bbe441b7911878a0ced2f55f66add31fbfd2a2c7bdd772338c281a` |
| `harness/harness/config.py` | 11727 | `ce44b2d89fc66faddeb7ebd35e4a9de531e89f86c2417372696be2c9d90d0549` |
| `harness/harness/data.py` | 2491 | `b610997b21dbb30c6b70eb453fea39d18c3928f1b2ebcbb91554833abacae576` |
| `harness/harness/detectors/__init__.py` | 15385 | `ee8ae8b937d4c8a65aac40820880a8bce1240168bffb85513b261923feff05e6` |
| `harness/harness/detectors/kernels.py` | 13685 | `926a02cd6a0ab40b04dbe591427ccfbdc2421f260503c492e268c8d16098e4b9` |
| `harness/harness/detectors/registry.py` | 7067 | `ab7101cfdffc3895b71671a5961d00d7cb139a145803844f5535b9d39b6721a1` |
| `harness/harness/diagnose.py` | 4352 | `2b884053ebde751e26344f6108fc30a8b3f8d2eb619939cbddc35d92f470d3bc` |
| `harness/harness/drift.py` | 4530 | `54159ebd55658d8afed739ad0fb01648c82e9049d1c5239e56d963bf7d9aed0b` |
| `harness/harness/evolve.py` | 17288 | `a9bd2be16a0e91f659cf7c8b78ed3d20e4688acb457321f677874a19b65ac785` |
| `harness/harness/g4/__init__.py` | 738 | `fc38080bb1e96ce63cfbcb4b65967f2234a40baf5e67795c300599b82b562d22` |
| `harness/harness/g4/actions.py` | 7354 | `a6852e1e860b04883a837f6de17e9ec5f15a032ee549a00ab8965aed0f5c7e00` |
| `harness/harness/g4/detectors.py` | 5902 | `cb617e266e32b62c5468f581c052041e6d6d2e6c66800313642dafd43f7d4bc8` |
| `harness/harness/gate.py` | 5202 | `ff2991f93ace993ae31fbd8ec4dea3023fa4e88a4ff378f39b7e091e0974f850` |
| `harness/harness/integrations/__init__.py` | 1556 | `51744a44bfdc92eb3b7a7734327d8eaa4b150317ad7f95c3f2a0fca1acd81cbb` |
| `harness/harness/integrations/bench.py` | 8715 | `ef3dd95bcc34d4ac882d03534837409c6fbf336cc9906c01ffead28c6a0d6ffe` |
| `harness/harness/integrations/drift_backends.py` | 11464 | `dfb20ca2d9a48fa5cb40bcbb06a64efc3257b76ad8fee3bf43ebc93a447e0c2b` |
| `harness/harness/integrations/finetune.py` | 3970 | `3cc0949eafa9839e34b5f2fa476fe7dab956dbc7a5519a44b57127678a52ebd0` |
| `harness/harness/integrations/pytrio_decision.py` | 19147 | `bbe4c131e539d717cdf9e54d6d24bd0c84990099d5e6b8815c507b8dec0c6fc3` |
| `harness/harness/integrations/pytrio_sft.py` | 20975 | `ad8dd769b37722ab091df94eea36b96e62fe5eb4681354038aba7efecb34a0df` |
| `harness/harness/integrations/repro.py` | 3705 | `56ca6b25c40ad5eed1d36adeaf66e63c90cbaf7538a84f2b54aea4cfc663e955` |
| `harness/harness/integrations/tracking.py` | 6556 | `da1c50576e96bf0aad47e1cc300dc213164b0ff63368036ad2f9f98db0f54fac` |
| `harness/harness/knowledge/__init__.py` | 323 | `f37d9720a7c14f75660d1abf2b102e830dde2895d5e2e6fc6326c8c0fcd70298` |
| `harness/harness/knowledge/ledger.py` | 2067 | `c9a6d2417b6bc3600cdca5c939fccecf96207dd23822b1754cb97fcbda878474` |
| `harness/harness/knowledge/pipeline.py` | 11333 | `864cffbe7aa80da40ab9469fc59212cdc9c5600db00f36f347d4832cfb6e4d33` |
| `harness/harness/lab/__init__.py` | 202 | `97de57b50f4be4006df91c91f62959fb914c93ec4fbd5071f2a04c886934c0c2` |
| `harness/harness/lab/agent_platform.py` | 11145 | `a1ef590980271686f06aca6fa9bb413cf1ae40c610df707cdad4f4f668957857` |
| `harness/harness/lab/scoring.py` | 4283 | `6cd8a90b3c853c2ea12cb36c2c771b541c55e2ec37807b2f2dfacfc1432f5ca1` |
| `harness/harness/lab/workspace/solution.py` | 3649 | `4a813b88604ce4b3d9de75eeeba8fd3923a6ddf78b9951ad0fa0c14a07f74cd6` |
| `harness/harness/lesson_bank.py` | 27510 | `4b90b65eba9e1a96cd08f0e2ba540d677007462901eaf96a9f8b02b26fabc8b7` |
| `harness/harness/llm.py` | 8392 | `28f1d68c4c79b1d5a92c4a4bc13cc7f8757ede82a6963e73a0353b87e3bc4475` |
| `harness/harness/loop.py` | 26964 | `8f19faa69fbe79703439cd1d54c7f50ebb6d312bc083f182c3dbb634f0df96ca` |
| `harness/harness/manifest.py` | 4538 | `2b386645673cdf299ea201de2306f006e53a1b5ebdbd7dfa360c06d14305a1ef` |
| `harness/harness/policy.py` | 7213 | `2f5ef3c62e997bc451a3acea77f3992d58c7d757a699ecbe9e7bbcb457c9b6c0` |
| `harness/harness/records.py` | 3621 | `9d2cdfbae361a7e1450dd2b807ed7c7459f0ea2e82c02283f9a97e0374c84936` |
| `harness/harness/registry.py` | 6556 | `c70930ee0f6580b35f6050026bdc804e51c891efca99432dc5b49b411890b5e1` |
| `harness/harness/sandbox.py` | 12907 | `599048634c9b21328b86962761ac6ae8a71fbfa8fcfe95de3c91aa9f71842be3` |
| `harness/harness/search.py` | 6877 | `ad043b66302c0c2c63b5209eeff2c3853247e846e03e13302b39988076cf3604` |
| `harness/harness/solution_tree.py` | 7605 | `09e9699043e6c7cb77636c08aed731a95ed153e890a9dfc0ee69d25f014464d4` |
| `harness/harness/trainer.py` | 7507 | `2f105191eee8e3519b0af61ad504430c0ae9346e7495912a8027e68a172f052b` |
| `harness/knowledge_base/__init__.py` | 305 | `28ff8aa7275860939802507e8915079933546641abda684ed24a7e4d3d51e987` |
| `harness/knowledge_base/corpus/a-arxiv-gas-batch.txt` | 3768 | `c3fe00a94bf8f912be30300ca31dbdb064703641507525ec8b45dc18cb58e27d` |
| `harness/knowledge_base/corpus/a-arxiv-sensor-drift.txt` | 6094 | `32506ce145ec4034a37df8d5da07fbb342d6c1c2b0cc7d9ffb29fc058a4e9cd1` |
| `harness/knowledge_base/corpus/a-uci-gas-drift.txt` | 9017 | `1bad7410cc500602038c8d6934f1aba8db8ae43f942bf62c426754e6a9a686e5` |
| `harness/knowledge_base/corpus/b-arxiv-bearing-rul.txt` | 6227 | `8828525509fd1b92f7010662c1352085c1b01f20ed1e0681013778e9244e06cf` |
| `harness/knowledge_base/corpus/b-xjtu-sy-bearing.txt` | 3807 | `1435aac0ab975fae453d738ce4b94a39c8fd22997721610894ea946f0d83c20e` |
| `harness/knowledge_base/corpus/c-arxiv-cmapss.txt` | 9095 | `91a6e8c51f7334b6c30499acb696f2d6a63ffb9fc0dfe5e57a3b055d224921a1` |
| `harness/knowledge_base/corpus/c-cmapss-nasa.txt` | 20154 | `fda5322fd28627cea59d3220aab15a26dfc5daf9880a48266b166859e09faaa7` |
| `harness/knowledge_base/corpus/m-arxiv-batch-generalization.txt` | 6187 | `91e959e918a480812f745403af1e02988a3706d34c0c33f30ab14bbe79282ff4` |
| `harness/knowledge_base/corpus/m-arxiv-class-balanced-loss.txt` | 3238 | `4a5708d4ddbfe56b0c66e65febb5c52641d45c5a5209d789adec75d38330941c` |
| `harness/knowledge_base/corpus/m-arxiv-concept-drift-survey.txt` | 4176 | `d637a7bc919061a4aec9a6668e558f4580d6dc3265e25b28eb39e4f92ac07ad2` |
| `harness/knowledge_base/corpus/m-arxiv-drift-adaptation.txt` | 4779 | `e38df2ce68553f098f20546446d9275f8ec9d6af4a331e0b0d2305f037f3c98e` |
| `harness/knowledge_base/corpus/m-arxiv-ewc.txt` | 2515 | `6016a88af406aa45b0820670d4a4df7e68ade100febecc13b0d217fa5a106a5a` |
| `harness/knowledge_base/corpus/m-arxiv-finetune-stability.txt` | 5054 | `e3dddba3f7e49a238ac24bcfd446b42ef8c9b879919ca8d893fe5b02e21cf6ba` |
| `harness/knowledge_base/corpus/m-arxiv-focal-loss.txt` | 4219 | `83298582d06c7bbe642ea77d939016890767721c9469f1da7aa8589d5fe05716` |
| `harness/knowledge_base/corpus/m-arxiv-wide-resnet.txt` | 3673 | `0f091d0e079643051a5b86eea40f199db948f27f0a24b0be53d2e66121370f3d` |
| `harness/knowledge_base/corpus/m-github-class-balanced-loss.txt` | 4906 | `b7c2ff43d27c0c948eb37f30b7f93fd6c1fd23684c4ba40fc49d11503716550e` |
| `harness/knowledge_base/corpus/m-textbook-dl-optimization.txt` | 20162 | `45c60a4764e326548d127c1a98f7fb0726f9df5f71a6a9a1612210506be3982a` |
| `harness/knowledge_base/manifest.json` | 8779 | `e899517917321cc86ae4cdf470c0cca4961e30496203c4dec6db69aa8e50f9d1` |
| `harness/knowledge_base/retriever.py` | 9559 | `ee7cb13e4094e83cfc190d305a9b04492bacf04862924b64315f8517caeb08ac` |
| `harness/knowledge_base/sources.json` | 4611 | `683a8498a24f6b4545cb340e58529c95c2b086943761b0c86b91702260236e17` |
| `harness/prompts/decision/manifest.json` | 23359 | `faa18709bcdd9a6571851c59ca5d40cd1282328f7b1d86fdbdb4090e3ef8b14e` |
| `harness/prompts/decision/rules.json` | 3697 | `f9a4425ea53e58f72d66d1beae8628516298f299e41e68d4485e540f2cf08267` |
| `harness/prompts/decision/sources.json` | 3505 | `faebf291135a11e2bcde1dd98de7023e02af03af92e5f26ffc55df767337a15d` |
| `harness/prompts/decision/v1.md` | 1253 | `976a681bdc15e12da3e9ce283d8cc7a95fc6cda95db8b92567156def86d7acd7` |
| `harness/prompts/decision/v2.md` | 1365 | `25209bb37244a3b3c5c1d87eacc2a3ba98a09b0a2c82109f1ba7f11782b1fe8b` |
| `harness/prompts/decision/v2-g1.md` | 1451 | `a523cc6438db199a7548d59c2c89f222804a4630cb3c898033d710e0d2d82da6` |
| `harness/prompts/decision/v2-g2.md` | 1365 | `25209bb37244a3b3c5c1d87eacc2a3ba98a09b0a2c82109f1ba7f11782b1fe8b` |
| `harness/prompts/decision/v2-g3.md` | 1433 | `6874268c30fa1a8d5c687820d094e7f2a28fd8b81babc56cbba76a6a8d2ada8a` |
| `harness/prompts/decision/v2-g4.md` | 1489 | `3296a7135b47c0d5ebd1c36e7d4ad9e1329c9279aa02f7fd82083792274347fb` |
| `harness/prompts/decision/v2-g5.md` | 1468 | `e474a6c589add12bd1a67b848dd9985200ae32558766bb46c669c914ba366b28` |
| `harness/prompts/decision/v2-g6.md` | 1464 | `4928ae58ce38b60703154ae6596bab412c2cc8f2e6df790591d5bc9b94b4dd56` |
| `harness/prompts/decision/v3.md` | 1604 | `6cbe55d922fcb6bf49aca43c709f08b9eb76595b3d3b920b845670f7b2e72891` |
| `harness/prompts/decision/v3-g1.md` | 1653 | `2ba5ceaca6eea28d8722a6e35ae1dc89f204cb459c3a1978ad0eede60ecbd468` |
| `harness/prompts/decision/v3-g2.md` | 1592 | `70479d09bd77e6acd75c7c7c762ff0c77875deb90c82d2a585248d18673c0db3` |
| `harness/prompts/single_round/manifest.json` | 731 | `a99f1e5dc3d1fca814013dcb1dbd2c362fad3e8197a4a418fa3e336143947050` |
| `harness/prompts/single_round/v1.md` | 523 | `f182a939e4c9d36bd41ea56812b061ef18edf0fe221882831ed5164666c97ded` |
| `harness/prompts/submission/A/manifest.json` | 51181 | `d98d63f6b242fde513064c182fc1cc1d865e2367c20045df8fc8dbcb5aef4b10` |
| `harness/prompts/submission/A/sources.json` | 3190 | `9bd66d9defa34c171a2f222de4db215869845a06632fc9f17c6584e80d857818` |
| `harness/prompts/submission/A/v1.md` | 1986 | `c6726f59784452380495e9e70bee8d5fcc101b69815a6f3c6dff0d096f50e2bd` |
| `harness/prompts/submission/A/v2.md` | 2318 | `faf0f79ea07ee8cf8746bf18193b6fde24fbb8245fa24a4d5b848ef78b89a616` |
| `harness/prompts/submission/A/v3.md` | 2274 | `826e6c46bcf0097eee959a2c60dd6471ab730b029efb2ac53adc7adbbfb27699` |
| `harness/prompts/submission/A/v3-r1.md` | 1917 | `9fc502888a003af6d52d8d3dd27e02972726b8c4197209694c0bfb4c339cdbe3` |
| `harness/prompts/submission/A/v4.md` | 2465 | `6a802107f199a1f106669f94f14c934e8d41f04461897d4a92a843b73bcc1601` |
| `harness/prompts/submission/A/v4-g1.md` | 2401 | `252fc53878c167851ad10f8256e325ddf6d013915a5e6e4933b44992cc3aa021` |
| `harness/prompts/submission/A/v4-g2.md` | 2700 | `0becc8e490988bdf4b9b941b4e40f071bddea75e0184fc6ef5971af29fcdd3c3` |
| `harness/prompts/submission/A/v4-g3.md` | 2420 | `8eebc205859295607aaa0e7af8d3f1e17196ef817befcaafce4ad4b7f881866b` |
| `harness/prompts/submission/A/v4-g4.md` | 2547 | `cf96493f25c4b2c53300adfbc81a9c71eef388205b6a98d0f852427051f9bf22` |
| `harness/prompts/submission/A/v4-g5.md` | 2584 | `ad5fea316ce22737c2d6622271bb30d1219ab1ade6348b71029c75e1f2155471` |
| `harness/prompts/submission/A/v5.md` | 2837 | `5b20e47afa8ec130141e671e2bc17e11fadd7f88c315c0b7708258edc0db8819` |
| `harness/prompts/submission/A/v5-g1.md` | 2905 | `23e62e61280584ec2170fbc59b53cac58d5dd62b24966ff21ce8ad343baa52e9` |
| `harness/prompts/submission/A/v5-g2.md` | 2857 | `5132105881181847a9991b02c0b9d60a19c65042a4883435a22419b66c8ee2d7` |
| `harness/prompts/submission/A/v6.md` | 3038 | `dd4c10c95ffd33a7453f6753202b70433a64abae8909d9d73caabf3de2220f54` |
| `harness/prompts/submission/A/v7.md` | 2940 | `24d84a13830be81ab7330daaaee1b26a0a3673e0d1df7d81dbd86becf8cb52f2` |
| `harness/prompts/submission/B/manifest.json` | 41793 | `761ac206579d01533d7f79866b9b5b3187ba5c6899c6edd6830f81fc58738384` |
| `harness/prompts/submission/B/sources.json` | 3190 | `9bd66d9defa34c171a2f222de4db215869845a06632fc9f17c6584e80d857818` |
| `harness/prompts/submission/B/v1.md` | 1367 | `f37df5e9f1139085436ed8b1f030a5831636635c1461f962d626606e216acb49` |
| `harness/prompts/submission/B/v2.md` | 1524 | `a051c55a6785c4dc0d2aeecbfb4bb1b322e42df7fb3cb45a8279d376606adc3f` |
| `harness/prompts/submission/B/v2-g1.md` | 1494 | `374997b4f6e4b2a3ffd2650a64bd9b664e843d02a82aeb26f863eb357241faa2` |
| `harness/prompts/submission/B/v2-g2.md` | 1544 | `6a27f4a1bc68b676c88d4247d4f17491b5f460c97d3b13d939363bcc070269a9` |
| `harness/prompts/submission/B/v2-g3.md` | 1504 | `f552156eb1038846d701245bf6880a4abfb078be4df9cfab5f74ea6929a55ce1` |
| `harness/prompts/submission/B/v2-g4.md` | 1534 | `d781a412aa2a5a7cce4b2aa1f9cc1685fd7c1c42a7015b7191a90e7f870a62ed` |
| `harness/prompts/submission/B/v2-g4-r1.md` | 1177 | `d40340507e9f92d14d3de03a47005f0454a21d91e43c81be435d81a2b349b327` |
| `harness/prompts/submission/B/v2-g5.md` | 1504 | `2bad3acac4c3f1f5e8a501844ad2beb943a5b97ccd36761e35584fe1a38596a0` |
| `harness/prompts/submission/B/v2-g6.md` | 1558 | `8955d710580732f6c58fb1cd83c8dd2b266e111eac298ccca9a8c6f390a9514b` |
| `harness/prompts/submission/B/v3.md` | 2298 | `1ac5be2e7b67d2c2b0c01bb53bb82094b6f574bff815ddecf37e2ac9f1674e49` |
| `harness/prompts/submission/B/v4.md` | 2201 | `72ea87aa30b2b22bb7658de9d62ded65cf33cf7de2516e3f27fa9d5d56a7829d` |
| `harness/prompts/submission/B/v5.md` | 2422 | `ee44532aa7d628c2b37fb8922b031fbe4b588c570cb2f4fbfd46356d3d1a6e6f` |
| `harness/prompts/submission/C/manifest.json` | 50943 | `029abc22a2078555479ca43a9aaf625421375d0c4293761ac07dcf4a5f52f7dc` |
| `harness/prompts/submission/C/sources.json` | 3190 | `9bd66d9defa34c171a2f222de4db215869845a06632fc9f17c6584e80d857818` |
| `harness/prompts/submission/C/v1.md` | 1274 | `b5ff7fc292d3821aae298bcc105252f53ed16e610148e28fffc985175f2fb087` |
| `harness/prompts/submission/C/v2.md` | 1230 | `59e220466778d3cdf32e33f2d6942e3d1af6f841143e0aa2c0b3ec13d1e01178` |
| `harness/prompts/submission/C/v2-r1.md` | 1118 | `3b4d4a528eed679caabc3691fdeebe727e176d802d60b168afa5e1238a4f1e7e` |
| `harness/prompts/submission/C/v3.md` | 1410 | `16ac0b4fcf4b10e0b08027c638dc9fa74f00d4ac20bd660e1cdfdde7b20afd46` |
| `harness/prompts/submission/C/v3-g1.md` | 1357 | `ac821c01cf8894b85f718af02c7f5bba074ab3720138cedf93aff1004016520b` |
| `harness/prompts/submission/C/v3-g2.md` | 1478 | `84f201419a443eaefb939ff50e962c1a76b9575a484a10968c72224138700ca6` |
| `harness/prompts/submission/C/v3-g3.md` | 1404 | `47d2cff31b08ddfc30c0d73997d72ddc9f0992f7595d48e934f4fc1642407963` |
| `harness/prompts/submission/C/v3-g4.md` | 1552 | `bb7fd3e20ad793aa81163f60319867cb9837dd544f4393a40849a1333ef73d7c` |
| `harness/prompts/submission/C/v3-g5.md` | 1414 | `f378e68f9bcdabb67e0068f986329a0bc67f2303d37e2933192efa5396339d52` |
| `harness/prompts/submission/C/v3-g6.md` | 1387 | `6c58801b40eaeaed99abab65c686d557cde85755c8cb0046f09ce747b41cb1e8` |
| `harness/prompts/submission/C/v3-g7.md` | 1387 | `0c0d9a44eea053852bf8507e913f152bf14eb9f7c0ded2da8ebd07058ec1493e` |
| `harness/prompts/submission/C/v4.md` | 1994 | `b8f6d5a77a7570b20b3ba6b30739fbfa7f7b05ab17fadf41b9bd064f90258d66` |
| `harness/prompts/submission/C/v5.md` | 1132 | `1ceee699d283242a7c573cb9bb3ea627d1ef011e44304b3df9421b867a1c3d3e` |
| `harness/PROMPTS_CATALOG.md` | 16000 | `5e93794570328136982467c9a0670afa6714efc5c366afca8210c2454ba42b8a` |
| `harness/README.md` | 23007 | `6dc496cf5bafdef651ff6ed01bbe44cb741b76cc1d674c5817f896eb59c90cb3` |
| `harness/requirements.docker.txt` | 401 | `b20c2dd5ab4a659c3a9c5c5ef4c0dd68611b00a0bbbf136cbd09262a3eb52638` |
| `harness/requirements.txt` | 770 | `87f86b3e9b2f069d7ef17e7da6e83f69afe0f5cb5ec417ce97e6af9f16913e1a` |
| `harness/scripts/build_image.ps1` | 793 | `4c537802a0d11f5dfc94f575a36e4c80192a562562fe8bf19587d972494dbe00` |
| `harness/single_round_agent.py` | 11423 | `66f932ef23a31e4f66ec0aa082284289e5b7aca0f28bc053756629b2b281ce76` |
| `harness/tests/test_agent.py` | 3494 | `b4cd3b24d070defaae5ef3accdd6243e11fad5f02b54ae71eb14edcbbf423c27` |
| `harness/tests/test_closed_loop.py` | 3591 | `c3fd2df9e74c3865ed90568985679ded401b6a09b29cbe31010b7937c4474aaa` |
| `harness/tests/test_data_parser.py` | 5365 | `9ef0e24b30a6d194f23443784fdc155f356a6c1c8e0a573b0c3ec236dde9bae2` |
| `harness/tests/test_decision_bench.py` | 3043 | `c753cb70ba656074af45376c16ffb8cc2b33c8705ff38655f34aade7a01fd69d` |
| `harness/tests/test_detectors.py` | 1657 | `2aceb7ec79760ebc81b21bb08473cb946f449b2f2df69fcaf382b1ea178a46f3` |
| `harness/tests/test_knowledge.py` | 2005 | `712d55003e6f18621617477ffc2f890e2f2050e151033181e7b72a25aa2a9f61` |
| `harness/tests/test_lab.py` | 654 | `8c22b0346e7c073350840b7783fcc7cba8bcb21f1c243dcb08be5f3e37514523` |
| `harness/tests/test_official_submission.py` | 34000 | `38827013372e80a68bff42507ab87b83a517ea4671e61dfea18c8750bb45f4ab` |
| `harness/tests/test_prompt_gate.py` | 18069 | `3145e735cb20ad8d16784682b70c3e03e7ec6141a29a021ab50aec488961608a` |
| `harness/tests/test_prompt_registry.py` | 3570 | `26ec23e51837a5a0e58c9bdd3a52e4807d9eee7abea9da8d6d5304b66c919cb0` |
| `harness/tests/test_pytrio_decision.py` | 10279 | `de0c6f41a2d740538cc3c48f438cc4a73f1c77173bd81aaf8204e384fff852ba` |
| `harness/tests/test_pytrio_sft.py` | 3261 | `ba06a79d28cc43a8de030d718f4d837e534d8c62fea6338e589f40a37ba06613` |
| `harness/tests/test_recipe.py` | 11657 | `c0e45c82e690c20a13187c2d00565826a923bd74a5630d65a971a8d008549d90` |
| `harness/tests/test_self_evolve.py` | 17091 | `8b5b689fd55fddbeecdaf5461ad4b6a0bffcc51f23dfffcf61c5643c52825306` |
| `harness/tests/test_single_round_agent.py` | 7880 | `39042d37b431bbb544fc5fa7381e3eeda9668cad5c0424c936ea113bfef14416` |
| `harness/tests/test_submission_evolve.py` | 56397 | `6223f43dcffbdf47ce8fe30caf2010a7745db5d541bed406bc808efff4f6fc4e` |
| `harness/tools/build_decision_bench.py` | 10836 | `b80549ffd0da6927e286db805b594f476cec53a43fa538a6b5ea6d4a4f2b41e3` |
| `harness/tools/build_proxies.py` | 4423 | `a4bd5d3589d814ffc885c1e18ce004209081e08b8194c831f5c0cf11833373ac` |
| `harness/tools/build_submission_bench.py` | 23350 | `577e65b6317c5695cd5399e2eec6a938a3c987728e57234fc3d1aa3728ce1f94` |
| `harness/tools/counterfactual_bench.py` | 13549 | `75e4ce4f0fb2c2b3761f2271e23c8da3cb158693d51d65058746fa26908ab1b9` |
| `harness/tools/crawl_knowledge.py` | 7925 | `930adaabe67ec3d77d80131e93b0221eb916f708ae5a506571c67f07dd5b65c2` |
| `harness/tools/eval_candidate.py` | 2724 | `ae178194ecd599317d03a4e817bf57ad39945fd25bd159604321b2d432cb3702` |
| `harness/tools/evolve_prompts.py` | 52050 | `655bbd38fc2f9d859deeb006628eb883fe7e8d3520529ca148959abed211e386` |
| `harness/tools/evolve_submission.py` | 65442 | `82bbff76aa509443d914b0f971c5473c949857494c38bcc7b9130452cc2a5518` |
| `harness/tools/freeze_eval.py` | 7074 | `e8a599451274140efdd849f81c5e205b4fecc73c004b8e434dd4a8272883a0b4` |
| `harness/tools/local_platform/data_before_w52.py` | 3994 | `6099e312829ac3aaf48209ec1f618532c4a8552fedf73f09cf31c8876261db65` |
| `harness/tools/local_platform/host.py` | 6111 | `bc603911540390c327175e26e01898120d6bdc85b3d5b139397320ad57aee07c` |
| `harness/tools/local_platform/run_all.py` | 5413 | `f3a7a65a694635acb1424924aeae5ae68f2f117667f6b119cba6ec7e9dc1e976` |
| `harness/tools/local_platform/runner/round_worker.py` | 6791 | `0abb53f2ed62ad85ea1bcbc078e0cae12a80fec7fa5bec00b52c6bbb1f245942` |
| `harness/tools/local_platform/runner/score.py` | 5100 | `ea605fa75707585bc6fbe8721a5b174c44f061db797d8562f71aaf51ba19f1ad` |
| `harness/tools/local_platform/worker.py` | 7027 | `6a62eaa88a9bbafe4acd954501a340f5e4b1a3891b00d058e58ddadbada603f9` |
| `harness/tools/prompt_gate.py` | 39423 | `e6f8a4cbeaddc24a5374c259aa741178c2f6158f5e260e764bcf97fdbdeefa9f` |
| `harness/tools/prompt_registry.py` | 16864 | `668a985d210b713fb1b3a1dc4197064c9798bc3224eea399454357eec1b7ea31` |
| `harness/tools/verify_prompt_sources.py` | 5593 | `357e4f7ce78bea6ef41572ba239b46f54ed97cba40ef6fc5317acdb5f8b00697` |
| `LICENSE` | 1092 | `1499074813be8d27be9b9f3e379e1d0729ed5b1fa9f052f4f9f52e9406942ac0` |
| `loaders/__init__.py` | 232 | `37a9f50f3c3c93451e250f80d2c32c3304a6c78be222a6815fea4f01cc176ed6` |
| `loaders/cmapss.py` | 4521 | `ecc7b6cbd814817b14dafabdab0c17eb916117e7674126f757df9a82b025d787` |
| `loaders/gas_sensor.py` | 2907 | `11f81cff2d8d29cab1d11b91a1be8bd9b1450dd7be0570e6ad10086aa72f40b2` |
| `loaders/verify_alignment.py` | 6204 | `05c845ec2a13b92cdd2302ed5b4440e878339ffb3f595946f9a4864452da9490` |
| `loaders/xjtu_sy.py` | 7393 | `8786e3cdfd1a769603d3e6b2a14c6c47cd3192810703f7fbd164bdac992dc040` |
| `outputs/e1_outputs/data_check.json` | 3818 | `3131e25af8ab5e595d4a7bdf5353800dedb693a13f25150ff4733f653a18ac5a` |
| `outputs/e1_outputs/data_check.md` | 3852 | `42656b57beb029b5d930164e3b5783cd6cd4ab7d9add576e003b293f1530ab60` |
| `outputs/e1_outputs/results.csv` | 11226 | `da2b8fceacc26c96d9296a2eb192a3e219057bcb2c3e0989bab44ae770e00e31` |
| `outputs/e1_outputs/summary.md` | 6067 | `fd6ff93f49fc51b7008f53c9758d60d0a4e8224ebf9374c4cafd7eed088e29c6` |
| `outputs/e1_outputs/table1_ours.csv` | 4139 | `45ba398d41c4fc9ddc8a4f2b0c25ce5a7605584a6447b7d6bf0de6ba6b0614c2` |
| `outputs/e1_outputs/table2_literature.csv` | 4644 | `23bc4277dd64e47c20440e4e9a8f79377b2ed73dbc37276ff3bb2896831ae664` |
| `outputs/e2_outputs/results.csv` | 27264 | `13e9a4fcd3dc2dd26a688b30bcd68eddb4eef739a8dc0cd6c87506bdf1a726f5` |
| `outputs/e2_outputs/summary.md` | 6068 | `bc1d5f6b01276271dcce6ffc4faed8d88bc61bc8777e31728e2aeeec7cf8c71d` |
| `outputs/e2_outputs/table3_four_arm.csv` | 1290 | `11e4dc78eea26281b1f787206ce8964e81de3932688dec0be8bc46cee6cef34a` |
| `outputs/e2a_outputs/figure2_data.csv` | 7620 | `a6fe47930fd64b9832e125d81788ec5c6baa6e7d0df157a69d5834a6d4233b48` |
| `outputs/e2a_outputs/results.csv` | 10802 | `8ab62302935e2ec60d2c75eb47b51b9f3840b10f8257e8aba2182e92308c2eb6` |
| `outputs/e2a_outputs/summary.md` | 10255 | `2d19f8c8c84b877cd3b5f652f96eba9d957b00a30f120ecae30214e4bd2975fa` |
| `outputs/e2a_outputs/table3_autonomy_ladder.csv` | 1801 | `8ffe0ba11d20c88780ea35dce9a54e625444db9af2742147907929d774211c52` |
| `outputs/e2b_outputs/figure2b_data.csv` | 2694 | `886912957b850fe3f7be5b5057a71f4ef3c759adc3e1a5f4e3e3cb5300c8cf5a` |
| `outputs/e2b_outputs/results.csv` | 13452 | `b385f9cbfcab34a37dd3dd9b5c4878c3978f465a08f58d983cd10d5691f9b0d4` |
| `outputs/e2b_outputs/results_10seed.csv` | 48364 | `3d80c1c6fc557410e856d45b9b8c34c832cc1f86ba8827dafed958afd7ebc5e1` |
| `outputs/e2b_outputs/summary.md` | 10236 | `c9fe4c00eb7077f90d24d55a1fff0d975586bab3a887d206210a6312b473b587` |
| `outputs/e2b_outputs/table3b_factorial.csv` | 1590 | `c93fe5c486b03a18a14d05b5ca3dcce405b59bb4a6bb2453c98141c239033ef1` |
| `outputs/e2b_outputs/table3b_factorial_10seed.csv` | 2399 | `b2b3a83bf0cf6c05a4becd9793bea0ded530cfc1a853c4451578a0faa30aa623` |
| `outputs/e3_outputs/discipline_table.json` | 672 | `ae1ed8885e89d73a7dda037f516c59753ec50da706e4bc7ae1567ae6313d037b` |
| `outputs/e3_outputs/replay_A.json` | 243275 | `05a1c00cdb54dfa9554c99ca8c92181fb3d3531041bd44cd439b50c044a077be` |
| `outputs/e3_outputs/replay_B.json` | 83134 | `a332b69bd87f5213693d883094c116a301784759847613b5db64483253bca08f` |
| `outputs/e3_outputs/replay_C.json` | 54485 | `e26e821fc8fe6f082636b94cfdeb5989311aea27825b614bb21d75f950c36463` |
| `outputs/e3_outputs/summary.md` | 6815 | `0c60222d5b43e73009eafbc485dc5ce7241a17abdf04b5a16a559c5afadde7f8` |
| `outputs/e3_outputs/version_curves.csv` | 13065 | `60878283d4a619a13b6d8025c37e68638ce6a1a22b04d19a9fb1aba7051d3b93` |
| `outputs/e6_outputs/figure4_data.csv` | 4643 | `59a05939f730a4c025ff60330fd72db796690aefd1358edb5036ef28ea9c2e57` |
| `outputs/e6_outputs/interaction.md` | 2143 | `be27e1ec651d29cf2905fff04769dfc15acb3d7fd90a4706792545c750dd7510` |
| `outputs/e6_outputs/results.csv` | 23438 | `326a91903d9d5dcc9386ea3349154ae3b4ef4d56cd5c9b1cfafa1fa2c65de1cd` |
| `outputs/e6_outputs/summary.md` | 4727 | `1ea508ffaf78c6900ae6eaab866a2e776915171658ed63ea1f7f0c874412d697` |
| `outputs/e6_outputs/table4_capability_constraint.csv` | 2417 | `18000fd7f0c2050998985419aff015de2b690bafa66e17f41b62f35694df0657` |
| `outputs/e7_outputs/behavior_ledger.csv` | 516 | `24c21f5f8ffcf3e229c0fa9f3012d098fcca5675dbeb940e8a988486b1b12542` |
| `outputs/e7_outputs/results.csv` | 4436 | `d7f992dc8274c864872322b8d23419b2a7a7654ee3b2e0225a25c94026de74d0` |
| `outputs/e7_outputs/summary.json` | 5094 | `cd6cf33da2e7802ce22bf7f0bcac7efa204c020c0548802c2dde97c3d640718c` |
| `outputs/e7_outputs/summary.md` | 6649 | `af6b5eb73968b8191975b9f1258f753473daafdb1407efc625d7c916d73abe2f` |
| `outputs/e8_outputs/results.csv` | 242061 | `391cd72d1353d59f154833674be03b23da508855a260889f173d710d52e6dc4b` |
| `outputs/e8_outputs/seed_diffs.csv` | 2147 | `72b5939d1b2debad50e5a28b6f67d7affc5f0ca862bd6d659f875662b09977d2` |
| `outputs/e8_outputs/statistics.md` | 7899 | `e238129f62d664cdd88db480f7b3781f9e1a7d284d0f0d6f5a921787f6d9d973` |
| `outputs/e8_outputs/summary.md` | 2587 | `7801d68989a5521b79f450e2ff312d8d30c98804e6b90913133121e07fbf3db5` |
| `outputs/e8_outputs/table3_10seed.csv` | 4199 | `7c6480822a327feb8d192f5c8cba880f6692e590ad779ef22f45c0b5f0135229` |
| `outputs/e8_outputs/table4_10seed.csv` | 2229 | `37e65e37f64840acc01b6c230f5c936f2a0971acf7d51c5c84dfc8fab621eda2` |
| `README.md` | 1839 | `c0a3f3406ead4f627f66763c520abacf4fd7a4dac875edb38fa7878a23a82667` |
