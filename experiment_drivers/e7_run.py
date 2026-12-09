# -*- coding: utf-8 -*-
"""E7 外循环产品化试点：验收式自进化进运行时（A 线十轮假平台协议，两臂对照）。

实验臂（runtime-selfevolve）：在终版 harness 副本基础上做最小补丁的 E7 app——
  1) 运行时提示词注册表自进化：每轮结束后把本轮账本并入 app 工作区账本，按触发指纹
     跑 tools/evolve_prompts.py --channel submission --line A（晋升仍走 best_rate+utility
     门禁、静态门禁、检查点复验、回滚；仅剥离操作员冻结——那正是被试点移除的人机闸）；
  2) 验证闸门内的工具提交：每轮一次旁路 tool 阶段模型调用，agent 可提交函数级特征变换
     小工具；静态检查（只许 numpy、无文件/网络/随机副作用、无循环）→ 冻结 dev 切片上
     与固定输入变换 l2 同配置对照训练验证（不劣才登记）→ 此后各轮试验可用
     input_transform=<工具名> 选用；不过验收即弃，注册表零污染。

配对性设计：tool 阶段是独立调用，plan/select 请求体在「无工具注册、提示词未进化」时
与终版 harness 逐字节一致——实验臂与对照臂的任何轨迹分歧必然来自真实自进化事件。

对照臂（agent-loosened）：固定提示词 + 固定工具集、同 27B 同预算同种子，直接复用
E2 llm 臂 A 线 3 种子数据（e2_outputs/runs/llm，与 E6 复用先例同口径）。

用法（在 论文实验 目录下）：
  py e7_run.py --selftest          # 离线自测：静态检查器 + app 构建 + 验收闸门 + 工具 checkpoint 往返
  py e7_run.py --smoke             # 冒烟：seed42 × 2 轮真调用 + 轮间进化 + 工具阶段
  py e7_run.py                     # 全量：实验臂 3 种子 × 10 轮（对照臂复用 E2 数据）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent          # 论文实验
HARNESS = HERE / "harness"                      # 终版 harness 副本（绝不改动其文件）
LOCAL_PLATFORM = HARNESS / "tools" / "local_platform"
WORKER = LOCAL_PLATFORM / "worker.py"
EVOLVE = HARNESS / "tools" / "evolve_prompts.py"
E7_OUT = HERE / "e7_outputs"
APPS = E7_OUT / "apps"
RUNS = E7_OUT / "runs"

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(LOCAL_PLATFORM))
sys.path.insert(0, str(LOCAL_PLATFORM / "runner"))

import e2_run  # noqa: E402  复用：STARTS / OFFICIAL_PKG_ROOT / PKG_NAMES / _mirror_tree

LINE = "A"
SEEDS_ALL = (42, 43, 44)
ROUNDS = 10
MODEL = "Qwen/Qwen3.8-27B"


# ================================================================= 补丁构建

def _patched(text, replacements):
    """按锚点做确定性替换；任何锚点缺失/不唯一都直接失败（防止 harness 演进后补丁错位）。"""
    for anchor, replacement in replacements:
        count = text.count(anchor)
        if count != 1:
            raise RuntimeError("锚点出现 %d 次（应为 1 次）：%r..." % (count, anchor[:80]))
        text = text.replace(anchor, replacement)
    return text


def patched_contest_submission():
    source = (HARNESS / "contest_submission.py").read_text(encoding="utf-8")
    return _patched(source, [
        # 0) 导入 E7 工具通道
        ("from baselines.widen import epoch_cost, expand_hidden, hidden_options\n",
         "from baselines.widen import epoch_cost, expand_hidden, hidden_options\n\n"
         "import e7_tools  # E7 运行时自进化通道（工具提交；app 根目录随 sys.path 可达）\n"),
        # 1) A 线试验可选字段增加 input_transform
        ('def _optional_fields(key):\n    return {"hidden", "class_weight_factor"} if key == "A" else {"hidden"}\n',
         'def _optional_fields(key):\n'
         '    return {"hidden", "class_weight_factor", "input_transform"} if key == "A" else {"hidden"}\n'),
        # 2) _extras 校验工具名必须在注册表内
        ("        if factors != ones:   # 全 1 等同固定配方，按没填处理\n"
         "            extra[\"class_weight_factor\"] = factors\n"
         "    return extra\n",
         "        if factors != ones:   # 全 1 等同固定配方，按没填处理\n"
         "            extra[\"class_weight_factor\"] = factors\n"
         "    if \"input_transform\" in trial:\n"
         "        # E7：试验可选用已注册工具作为输入变换（替代默认 l2）；名字必须在注册表内。\n"
         "        name = trial[\"input_transform\"]\n"
         "        if key != \"A\" or not isinstance(name, str) or not e7_tools.tool_is_registered(name):\n"
         "            raise ValueError(\"input_transform must be a registered tool name\")\n"
         "        extra[\"input_transform\"] = name\n"
         "    return extra\n"),
        # 3) _recipe_for 把工具名翻译成 recipe 的 tool:<name> 变换
        ("    if \"class_weight_factor\" in trial:\n"
         "        recipe[\"class_weight_factor\"] = trial[\"class_weight_factor\"]\n"
         "    return recipe, groups\n",
         "    if \"class_weight_factor\" in trial:\n"
         "        recipe[\"class_weight_factor\"] = trial[\"class_weight_factor\"]\n"
         "    if \"input_transform\" in trial:\n"
         "        recipe[\"input_transform\"] = \"tool:\" + trial[\"input_transform\"]\n"
         "    return recipe, groups\n"),
        # 4) _plan_request：拿到已注册工具名（无工具时保持与终版逐字节一致）
        ('    space = {name: list(values) for name, values in ALLOWED[key].items()}\n'
         '    space["selection"] = list(SELECTION)\n'
         '    optional = {"hidden": hidden_options(parent)}\n',
         '    space = {name: list(values) for name, values in ALLOWED[key].items()}\n'
         '    space["selection"] = list(SELECTION)\n'
         '    optional = {"hidden": hidden_options(parent)}\n'
         '    tools = e7_tools.registered_names() if key == "A" else []\n'),
        # 5) 输出契约：有注册工具时才提及 input_transform（无工具时字符串与终版一致）
        ('        "instruction": (prompt_text.strip() + "\\n" + PLAN_CONTRACT % (\n'
         '            BUDGET[key]["max_trials"], "、".join(DEFAULTS[key]), "、class_weight_factor" if key == "A" else "")),\n',
         '        "instruction": (prompt_text.strip() + "\\n" + PLAN_CONTRACT % (\n'
         '            BUDGET[key]["max_trials"], "、".join(DEFAULTS[key]),\n'
         '            ("、class_weight_factor" if key == "A" else "")\n'
         '            + ("、input_transform（已注册工具名，替代默认输入变换）" if tools else ""))),\n'),
        # 6) policy_space 披露已注册工具（仅有工具时）
        ('    if key == "A":\n'
         '        optional["class_weight_factor"] = {"options": [list(option) for option in CLASS_WEIGHT_FACTOR],\n'
         '                                           "classes": parent.meta["classes"],\n'
         '                                           "meaning": "只能原样取 options 里的一组：乘在按频数算的均衡权重上，只放开单类加倍或减半"}\n'
         '    return {\n',
         '    if key == "A":\n'
         '        optional["class_weight_factor"] = {"options": [list(option) for option in CLASS_WEIGHT_FACTOR],\n'
         '                                           "classes": parent.meta["classes"],\n'
         '                                           "meaning": "只能原样取 options 里的一组：乘在按频数算的均衡权重上，只放开单类加倍或减半"}\n'
         '    if tools:\n'
         '        optional["input_transform"] = {"options": list(tools),\n'
         '                                       "meaning": "已通过验收闸门注册的输入变换工具（函数级特征变换）；'
         '取值只能是 options 里的工具名"}\n'
         '    return {\n'),
        # 7) _copy_sources：工具注册表与通道代码随产物固化
        ('    shutil.copyfile(Path(__file__), candidate / "contest_submission.py")\n'
         '    return ["baselines/" + name for name in names] + ["contest_submission.py"]\n',
         '    shutil.copyfile(Path(__file__), candidate / "contest_submission.py")\n'
         '    # E7：工具注册表与提交通道代码随产物固化（评估与复现需要）\n'
         '    code_paths = ["baselines/" + name for name in names] + ["contest_submission.py"]\n'
         '    shutil.copyfile(ROOT / "e7_tools.py", candidate / "e7_tools.py")\n'
         '    code_paths.append("e7_tools.py")\n'
         '    tools_dir = candidate / "baselines" / "agent_tools"\n'
         '    tools_dir.mkdir(parents=True, exist_ok=True)\n'
         '    for item in sorted((ROOT / "baselines" / "agent_tools").iterdir()):\n'
         '        if item.is_file() and (item.suffix == ".py" or item.name == "registry.json"):\n'
         '            shutil.copyfile(item, tools_dir / item.name)\n'
         '            code_paths.append("baselines/agent_tools/" + item.name)\n'
         '    return code_paths\n'),
        # 8) train(rnd)：提交已定后、finish 前跑工具提交通道（异常只记账）
        ('    reason = ("方案调用 %s：action=%s；取舍调用 %s：agent_select=%s，状态 %s。'
         '共试 %d 组，父模型 %s=%s，候选 %s=%s（%s）。"\n',
         '    # E7 运行时自进化（试点）：验证闸门内的工具提交通道；任何异常只记账，不影响本轮已定的提交。\n'
         '    try:\n'
         '        e7_tools.run_tool_phase(\n'
         '            rnd, key=key, round_index=rnd.round_index, metric=metric, direction=direction,\n'
         '            parent=parent, parent_path=parent_path, parent_metric=parent_metric, config=config,\n'
         '            datasets=datasets, work=work, max_output_tokens=rnd.max_output_tokens)\n'
         '    except Exception as exc:  # noqa: BLE001 - 工具通道故障只记账，不波及主链\n'
         '        e7_tools.log_tool_event({"round": rnd.round_index, "event": "error",\n'
         '                                 "error": "%s: %s" % (type(exc).__name__, exc)})\n'
         '    reason = ("方案调用 %s：action=%s；取舍调用 %s：agent_select=%s，状态 %s。'
         '共试 %d 组，父模型 %s=%s，候选 %s=%s（%s）。"\n'),
    ])


def patched_model():
    source = (HARNESS / "baselines" / "model.py").read_text(encoding="utf-8")
    return _patched(source, [
        ("FORMAT = \"contest.cpu-mlp.v1\"\nMAX_CHECKPOINT_BYTES = 16 * 1024 * 1024\n\n\n",
         "FORMAT = \"contest.cpu-mlp.v1\"\n"
         "MAX_CHECKPOINT_BYTES = 16 * 1024 * 1024\n\n\n"
         "def _e7_tool_transform(mode):\n"
         "    \"\"\"E7 工具变换：'tool:<name>' 且 name 在注册表内才放行。\"\"\"\n"
         "    if not (isinstance(mode, str) and mode.startswith(\"tool:\")):\n"
         "        return False\n"
         "    try:\n"
         "        from .agent_tools import is_registered\n"
         "        return is_registered(mode[5:])\n"
         "    except Exception:  # noqa: BLE001 - 注册表不可用时一律不放行\n"
         "        return False\n\n\n"),
        ('        if m.get("input_transform", "none") not in ("none", "l2", "regime"):\n'
         '            raise ValueError("unsupported input transform")\n',
         '        if m.get("input_transform", "none") not in ("none", "l2", "regime"):\n'
         '            if not _e7_tool_transform(m.get("input_transform")):\n'
         '                raise ValueError("unsupported input transform")\n'),
        ('        mode = self.meta.get("input_transform", "none")\n'
         '        if mode == "l2":\n',
         '        mode = self.meta.get("input_transform", "none")\n'
         '        if isinstance(mode, str) and mode.startswith("tool:"):\n'
         '            from .agent_tools import apply_tool\n'
         '            return apply_tool(mode[5:], x)\n'
         '        if mode == "l2":\n'),
    ])


def patched_train():
    source = (HARNESS / "baselines" / "train.py").read_text(encoding="utf-8")
    return _patched(source, [
        ("def balanced_weights(labels):",
         "def _e7_tool_transform(mode):\n"
         "    \"\"\"E7 工具变换：'tool:<name>' 且 name 在注册表内才放行。\"\"\"\n"
         "    if not (isinstance(mode, str) and mode.startswith(\"tool:\")):\n"
         "        return False\n"
         "    try:\n"
         "        from .agent_tools import is_registered\n"
         "        return is_registered(mode[5:])\n"
         "    except Exception:  # noqa: BLE001\n"
         "        return False\n\n\n"
         "def balanced_weights(labels):"),
        ('    if input_transform not in ("none", "l2", "regime"):\n'
         '        raise ValueError("unsupported input transform")\n',
         '    if input_transform not in ("none", "l2", "regime") and not _e7_tool_transform(input_transform):\n'
         '        raise ValueError("unsupported input transform")\n'),
    ])


# ================================================================= app 装配

def selfevolve_app(seed, fresh=True):
    """实验臂 app：每种子一份独立工作区（提示词进化与工具注册表互不串种）。

    与终版的差异（全部可审计）：
    - contest_submission.py / baselines/model.py / baselines/train.py 为 E7 补丁版；
    - baselines/agent_tools/ 为工具注册表（初始为空）；e7_tools.py 为提交通道；
    - prompts/submission/A 为真复制（进化会写新版本与 manifest）；
    - state/：账本复制自仓库（剔除 prompt_freeze 记账——E7 试点移除操作员冻结，
      门禁/复验/回滚纪律全保留），预算账本全新（每链独立 2M token 上限护栏）；
    - benchmarks/、outputs/space_probe、knowledge_base 镜像（进化门禁的证据来源）。
    seed 43/44 仅 baselines/configs/A.json 的 seed 字段不同（与 E2 影子 app 同口径）。
    """
    root = APPS / ("selfevolve-seed-%d" % seed)
    if root.exists() and fresh:
        shutil.rmtree(root)
    if (root / "contest_submission.py").exists():
        return root
    root.mkdir(parents=True)
    (root / "contest_submission.py").write_text(patched_contest_submission(), encoding="utf-8")
    (root / "e7_tools.py").write_text((HERE / "e7_tools.py").read_text(encoding="utf-8"), encoding="utf-8")
    for name in ("harness.py",):
        try:
            os.link(str(HARNESS / name), str(root / name))
        except OSError:
            shutil.copyfile(str(HARNESS / name), str(root / name))
    baselines = e2_run._mirror_tree(HARNESS / "baselines", root / "baselines")
    # 补丁版 model/train：断开硬链接后写补丁文本
    for name, text in (("model.py", patched_model()), ("train.py", patched_train())):
        target = baselines / name
        if target.exists():
            target.unlink()
        target.write_text(text, encoding="utf-8")
    if seed != 42:
        target = baselines / "configs" / (LINE + ".json")
        config = json.loads((HARNESS / "baselines" / "configs" / (LINE + ".json")).read_text(encoding="utf-8"))
        config["seed"] = seed
        if target.exists():
            target.unlink()   # 断开硬链接：不穿透改原 harness 冻结 profile
        target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 工具注册表（初始为空）
    tools = baselines / "agent_tools"
    tools.mkdir()
    (tools / "__init__.py").write_text((HERE / "e7_agent_tools.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tools / "registry.json").write_text(
        json.dumps({"format": "e7.tool-registry.v1", "tools": []}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    # 提示词注册表：真复制（进化会写新版本文件与 manifest，绝不能穿透原 harness）
    shutil.copytree(HARNESS / "prompts" / "submission" / LINE, root / "prompts" / "submission" / LINE)
    # 进化门禁的证据来源
    e2_run._mirror_tree(HARNESS / "knowledge_base", root / "knowledge_base")
    bench = root / "benchmarks" / "submission"
    bench.mkdir(parents=True)
    try:
        os.link(str(HARNESS / "benchmarks" / "submission" / "bench.jsonl"), str(bench / "bench.jsonl"))
    except OSError:
        shutil.copyfile(str(HARNESS / "benchmarks" / "submission" / "bench.jsonl"), str(bench / "bench.jsonl"))
    e2_run._mirror_tree(HARNESS / "outputs" / "space_probe", root / "outputs" / "space_probe")
    # state：仓库账本复制（剔除 freeze 记账，非冻结启动）；预算账本全新
    state = root / "state"
    state.mkdir()
    # 仓库账本带 UTF-8 BOM：复制时剥掉，保持 app 工作区账本干净可解析
    (state / "experiments.jsonl").write_text(
        (HARNESS / "state" / "experiments.jsonl").read_text(encoding="utf-8-sig"), encoding="utf-8")
    ledger_rows = [json.loads(line) for line in
                   (HARNESS / "state" / "knowledge_ledger.jsonl").read_text(encoding="utf-8-sig").splitlines()
                   if line.strip()]
    with (state / "knowledge_ledger.jsonl").open("w", encoding="utf-8") as stream:
        for row in ledger_rows:
            if row.get("action") in ("prompt_freeze", "prompt_unfreeze"):
                continue   # E7 试点：移除操作员冻结；门禁/复验/回滚纪律全保留
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    # 进化评估缓存（同提示词同记录的确定性回放直接命中，省 token）
    cache_src = HARNESS / "artifacts" / "prompt_evolution" / "cache.jsonl"
    if cache_src.exists():
        cache = root / "artifacts" / "prompt_evolution"
        cache.mkdir(parents=True)
        shutil.copyfile(cache_src, cache / "cache.jsonl")
    (root / "E7_APP.json").write_text(json.dumps(
        {"seed": seed, "line": LINE, "model": MODEL, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "patches": ["contest_submission.py", "baselines/model.py", "baselines/train.py",
                     "baselines/agent_tools/", "e7_tools.py"],
         "notes": "prompts/submission/A 真复制；state 剥离 freeze 记账非冻结启动；预算账本全新"}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return root


# ================================================================= 轮间进化

def _read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def merge_run_ledger_into_app(app, run_state):
    """把本轮运行账本行并入 app 工作区账本（进化触发指纹的输入）；同 model_call_id 只留一条。"""
    target = Path(app) / "state" / "experiments.jsonl"
    existing = {(row.get("dataset_key"), row.get("round_index"), row.get("model_call_id"))
                for row in _read_jsonl(target)}
    added = 0
    with target.open("a", encoding="utf-8") as stream:
        for row in _read_jsonl(Path(run_state) / "experiments.jsonl"):
            key = (row.get("dataset_key"), row.get("round_index"), row.get("model_call_id"))
            if row.get("stage") == "submission_round" and key not in existing:
                existing.add(key)
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                added += 1
    return added


def evolve_once(app, run_dir, round_no):
    """按账本触发指纹跑一次 submission 通道的 A 线提示词自进化（门禁纪律全保留）。"""
    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(EVOLVE), "--channel", "submission", "--line", LINE, "--root", str(app)],
            cwd=str(HARNESS), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=2400)
        rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        rc, stdout, stderr = -1, (exc.stdout or ""), "evolve timeout after 2400s"
    summary = None
    for line in reversed(str(stdout).splitlines()):
        if line.startswith("{"):
            try:
                summary = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    entry = {"round": round_no, "rc": rc, "seconds": round(time.time() - started, 1),
             "summary": summary, "stderr_tail": str(stderr)[-1500:]}
    with (Path(run_dir) / "evolve_log.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
    status = (summary or {}).get("status", "unparsed")
    active = (summary or {}).get("active")
    print("  [evolve] round %d: rc=%s status=%s active=%s (%.1fs)" % (
        round_no, rc, status, active, entry["seconds"]), flush=True)
    return entry


# ================================================================= 实验臂链

def collect_behavior(app, run_state, started_iso):
    """链末汇总自进化行为账本：提示词进化计数 + 工具事件计数。"""
    ledger = [row for row in _read_jsonl(Path(app) / "state" / "knowledge_ledger.jsonl")
              if str(row.get("ts", "")) >= started_iso]
    evolve_rows = [row for row in ledger if row.get("action") == "submission_prompt_evolve"]
    behavior = {
        "prompt_evolve": {
            "attempts_runs": len({row.get("ts") for row in evolve_rows}) or 0,
            "candidates_total": len(evolve_rows),
            "by_status": {status: sum(1 for row in evolve_rows if row.get("status") == status)
                          for status in sorted({row.get("status") for row in evolve_rows} | set())},
            "adoptions": [{"ts": row.get("ts"), "candidate": row.get("candidate"), "parent": row.get("parent"),
                           "gain_best_rate": row.get("gain_best_rate"), "gain_utility": row.get("gain_utility"),
                           "flips": row.get("flips")}
                          for row in evolve_rows if row.get("status") in ("adopted",)],
            "rollbacks": [row for row in ledger if row.get("action") in
                          ("submission_prompt_rollback", "submission_prompt_verification_failed",
                           "submission_prompt_recheck_rollback")],
            "activations": [row for row in ledger if row.get("action") == "prompt_activation"],
        },
        "tools": {"events": _read_jsonl(Path(app) / "baselines" / "agent_tools" / "events.jsonl"),
                  "registry": _read_jsonl_registry(app)},
    }
    # 试验里实际用到工具的轮次（从运行账本读，静态可复算）
    rounds_using_tool, rounds_adopting_tool = [], []
    for row in _read_jsonl(Path(run_state) / "experiments.jsonl"):
        if row.get("stage") != "submission_round":
            continue
        trials = row.get("trials") or []
        if any((item.get("config") or {}).get("input_transform") for item in trials):
            rounds_using_tool.append(row.get("round_index"))
        if (row.get("adopted") or {}).get("input_transform"):
            rounds_adopting_tool.append(row.get("round_index"))
    behavior["tools"]["rounds_using_tool"] = rounds_using_tool
    behavior["tools"]["rounds_adopting_tool"] = rounds_adopting_tool
    return behavior


def _read_jsonl_registry(app):
    path = Path(app) / "baselines" / "agent_tools" / "registry.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("tools", [])


def run_chain(seed, rounds=ROUNDS):
    import score  # noqa: E402  tools/local_platform/runner/score.py

    app = selfevolve_app(seed, fresh=True)
    score.set_app_dir(app)
    pkg_root = e2_run.OFFICIAL_PKG_ROOT if seed == 42 else e2_run.STARTS / ("seed-%d" % seed)
    pkg = Path(pkg_root) / e2_run.PKG_NAMES[LINE]
    if not (pkg / "checkpoint.npz").exists():
        raise RuntimeError("起点包缺失：%s" % pkg)
    os.environ["CONTEST_MODEL"] = MODEL
    out_root = RUNS / "selfevolve" / ("seed-%d" % seed)
    if out_root.exists():
        shutil.rmtree(out_root)
    run_dir = out_root / LINE
    (run_dir / "logs").mkdir(parents=True)
    state = run_dir / "state"
    state.mkdir()
    history = run_dir / "history.jsonl"
    history.write_text("", encoding="utf-8")
    primary = score.PRIMARY[LINE]
    parent, parent_metric = pkg, score.evaluate(str(pkg / "checkpoint.npz"),
                                                str(pkg / "public" / "validation.jsonl"), LINE)[primary]
    started_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    timeline, prompt_versions = [], []
    t0 = time.time()
    for r in range(1, rounds + 1):
        work = run_dir / ("round-%02d" % r)
        out = run_dir / ("receipt-%02d.json" % r)
        cmd = [sys.executable, str(WORKER), "--line", LINE, "--round", str(r),
               "--parent", str(parent), "--parent-metric", repr(parent_metric),
               "--state", str(state), "--work", str(work),
               "--public", str(pkg / "public"), "--history", str(history), "--out", str(out), "--app", str(app)]
        started = time.time()
        with open(run_dir / "logs" / ("round-%02d.log" % r), "wb") as handle:
            proc = subprocess.run(cmd, stdout=handle, stderr=subprocess.STDOUT)
        elapsed = time.time() - started
        if proc.returncode != 0 or not out.exists():
            raise RuntimeError("seed %d round %d failed rc=%s" % (seed, r, proc.returncode))
        rec = json.loads(out.read_text(encoding="utf-8"))
        if rec.get("error"):
            raise RuntimeError("seed %d round %d error: %s" % (seed, r, rec["error"]))
        selected = (rec.get("finish") or {}).get("selected_artifact_id")
        submitted = rec.get("artifact_id")
        adopted = bool(submitted) and selected == submitted
        if adopted:
            parent = rec["payload_dir"]
            parent_metric = rec["public"][primary]
        with history.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": submitted or "keep-%s-round-%02d" % (LINE, r), "round_index": r,
                                     "selected_artifact_id": selected,
                                     "hypothesis": rec.get("hypothesis"),
                                     "change_summary": rec.get("change_summary"),
                                     "artifact_id": submitted}, ensure_ascii=False) + "\n")
        public = rec["public"] if adopted else {primary: parent_metric}
        # 本轮提示词版本（运行账本最后一行）
        run_rows = _read_jsonl(state / "experiments.jsonl")
        prompt_versions.append((run_rows[-1].get("prompt_version") if run_rows else None))
        timeline.append({"round": r, "artifact_id": submitted, "selected_artifact_id": selected,
                         "public": public, "adopted": adopted, "seconds": round(elapsed, 2),
                         "checkpoint_sha256": hashlib.sha256(
                             Path(parent, "checkpoint.npz").read_bytes()).hexdigest(),
                         "prompt_version": prompt_versions[-1]})
        print("[selfevolve/seed%d] round %d: selected=%s %s (%.1fs) prompt=%s" % (
            seed, r, selected, json.dumps(public), elapsed, prompt_versions[-1]), flush=True)
        # ---- E7 钩子 1：本轮账本并入 app 工作区，按触发指纹跑提示词自进化（末轮后不再进化） ----
        if r < rounds:
            merge_run_ledger_into_app(app, state)
            evolve_once(app, run_dir, r)
        else:
            merge_run_ledger_into_app(app, state)
    final = str(Path(parent) / "checkpoint.npz")
    import freeze_eval  # noqa: E402

    hidden = freeze_eval.evaluate(LINE, final, app)
    result = {"arm": "runtime-selfevolve", "line": LINE, "seed": seed, "app_dir": str(app),
              "rounds": timeline, "prompt_versions": prompt_versions,
              "wall_seconds": round(time.time() - t0, 2),
              "final_selected": {"checkpoint": final, "public_metric": parent_metric,
                                 "adopted_rounds": [item["round"] for item in timeline if item["adopted"]]},
              "local_hidden_proxy": {k: hidden[k] for k in ("macro_f1", "rmse", "mae", "per_class_f1") if k in hidden}}
    (out_root / ("result_%s.json" % LINE)).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                                      encoding="utf-8")
    behavior = collect_behavior(app, state, started_iso)
    (out_root / "behavior.json").write_text(json.dumps(behavior, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps({"seed": seed, "wall": result["wall_seconds"],
                      "hidden": result["local_hidden_proxy"].get("macro_f1"),
                      "prompt_versions": sorted(set(v for v in prompt_versions if v)),
                      "tools_registered": [t["name"] for t in behavior["tools"]["registry"]],
                      "prompt_adoptions": len(behavior["prompt_evolve"]["adoptions"]),
                      "prompt_rollbacks": len(behavior["prompt_evolve"]["rollbacks"])}, ensure_ascii=False),
          flush=True)
    return result


# ================================================================= 网关与入口

def check_gateway():
    key = os.environ.get("PYTRIO_API_KEY")
    if not key:
        raise SystemExit("PYTRIO_API_KEY 未设置：E7 实验臂需要真实网关。")
    import urllib.request  # noqa: E402

    payload = {"model": MODEL, "messages": [{"role": "user", "content": "Reply with the single word OK."}],
               "max_tokens": 8, "temperature": 0, "enable_thinking": False}
    request = urllib.request.Request(
        "https://pytrio.com/api/openai/v1/chat/completions", data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = json.loads(response.read().decode("utf-8"))
    text = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    print("[gateway-check] %s 回复：%s" % (MODEL, text.strip()[:40]), flush=True)


def selftest():
    """离线自测：补丁锚点、app 装配、静态检查器、验收闸门、工具 checkpoint 往返。

    自测会污染 seed42 app 的工具注册表——正式跑 run_chain 一律 fresh=True 重建，无残留。"""
    app = selfevolve_app(42, fresh=True)
    pkg = e2_run.OFFICIAL_PKG_ROOT / e2_run.PKG_NAMES[LINE]
    script = HERE / "e7_selftest.py"
    proc = subprocess.run([sys.executable, str(script), str(app), str(pkg)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
    print(proc.stdout, end="")
    if proc.returncode != 0:
        print(proc.stderr[-4000:], file=sys.stderr)
        raise SystemExit("selftest 失败 rc=%s" % proc.returncode)
    print("[selftest] 全部通过", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", default=",".join(str(s) for s in SEEDS_ALL))
    ap.add_argument("--rounds", type=int, default=ROUNDS)
    ap.add_argument("--selftest", action="store_true", help="离线自测（不调模型）")
    ap.add_argument("--smoke", action="store_true", help="冒烟：seed42 × 2 轮真调用 + 轮间进化")
    args = ap.parse_args()
    E7_OUT.mkdir(parents=True, exist_ok=True)
    if args.selftest:
        selftest()
        return
    check_gateway()
    if args.smoke:
        result = run_chain(42, rounds=2)
        row = result["rounds"][-1]
        behavior = json.loads((RUNS / "selfevolve" / "seed-42" / "behavior.json").read_text(encoding="utf-8"))
        print("[smoke] 2 轮完成：round2 public=%s prompt_versions=%s tools_events=%d evolve_adoptions=%d" % (
            row["public"], result["prompt_versions"],
            len(behavior["tools"]["events"]), len(behavior["prompt_evolve"]["adoptions"])), flush=True)
        print("[smoke] 通过。正式跑：py e7_run.py", flush=True)
        return
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    for seed in seeds:
        print("== E7 / runtime-selfevolve / A / seed %d ==" % seed, flush=True)
        run_chain(seed, rounds=args.rounds)
    print("全部完成。汇总：py e7_analyze.py")


if __name__ == "__main__":
    main()
