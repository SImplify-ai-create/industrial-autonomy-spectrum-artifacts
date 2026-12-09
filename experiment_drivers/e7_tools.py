# -*- coding: utf-8 -*-
"""E7 运行时自进化通道（装入 app 根目录，被 patched contest_submission 导入）。

工具提交通道：每轮在方案/取舍两次决策之外，独立发起一次 tool 阶段模型调用——
agent 可以提交一个函数级特征变换小工具；工具先过静态检查，再在冻结 dev 切片上
与本线固定输入变换（l2）同配置对照训练验证（不劣才登记），此后各轮试验可用
input_transform=<工具名> 选用。未过验收即弃，不写任何注册表文件。

设计要点：plan/select 两次调用的请求体在「没有任何工具注册、提示词未进化」时
与终版 harness 逐字节一致——tool 阶段是旁路调用，不触碰主决策路径；因此实验臂
与对照臂的任何轨迹分歧都必然来自真实的自进化事件（工具登记或提示词晋升）。
"""
import json
import re
from pathlib import Path

import numpy as np

from baselines.agent_tools import SAFE_BUILTINS, dev_slice, log_event, register_tool, registry_doc, static_check

TOOL_CONTRACT = (
    "只回复一个 JSON 对象：{\"propose\": null}（本轮不提交工具），或 "
    "{\"propose\": {\"name\": <小写字母开头的 slug>, \"code\": <Python 源码字符串>, \"rationale\": <一句话依据>}}。\n"
    "code 必须定义纯函数 transform(x)：输入与输出都是形状一致的二维 float 数组（行=样本、列=特征）、逐元素有限；"
    "只能 import numpy；不得访问文件/网络/随机源/环境变量，不得修改输入 x，不允许循环语句（用 numpy 向量化），"
    "模块级只允许 import/def/常量赋值。\n"
    "工具先过静态检查，再在冻结 dev 切片上与默认输入变换 l2 同配置对照训练验证：不劣于对照才登记入注册表，"
    "此后各轮试验可在 trial 里填 input_transform=<工具名> 选用；未通过验证即弃，不影响本轮提交。"
    "不确定有收益时回复 {\"propose\": null}。")

# 验收闸门的对照训练配置（A 线 DEFAULTS 的 lr/batch，短轮数快速验收）
GATE = {"epochs": 4, "learning_rate": 0.001, "batch_size": 128}
NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,23}")


def log_tool_event(row):
    log_event(row)


def tool_is_registered(name):
    return any(tool["name"] == name for tool in registry_doc()["tools"])


def registered_names():
    return [tool["name"] for tool in registry_doc()["tools"]]


def tool_request(round_index, parent, parent_metric, registered):
    """tool 阶段请求体：与 plan 阶段同源的父状态/公开数据摘要 + 已注册工具清单。"""
    return {
        "phase": "tool",
        "instruction": TOOL_CONTRACT,
        "dataset_key": "A", "round_index": round_index,
        "metric": "macro_f1", "metric_direction": "higher",
        "parent": {"hidden": parent.meta["hidden"], "epochs": parent.meta["epochs"],
                   "steps": parent.meta["steps"], "local_public_metric": parent_metric},
        "registered_tools": [{"name": tool["name"], "registered_at_round": tool.get("registered_at_round"),
                              "validation": tool.get("validation")}
                             for tool in registered],
        "note": "工具是可选通道，只提交有明确依据的变换；验证不过会被静默丢弃。",
    }


def _validate_reply(text):
    import contest_submission as cs  # 延迟导入：contest_submission 已在模块加载时导入本模块

    value = cs._json_object(text)
    if value is None or set(value) != {"propose"}:
        raise ValueError('tool 回复必须是 {"propose": null} 或 {"propose": {"name","code","rationale"}}')
    proposal = value["propose"]
    if proposal is None:
        return None
    if (not isinstance(proposal, dict) or set(proposal) != {"name", "code", "rationale"}
            or not isinstance(proposal["name"], str) or not NAME_RE.fullmatch(proposal["name"])
            or not isinstance(proposal["code"], str) or not isinstance(proposal["rationale"], str)
            or not proposal["code"].strip() or not proposal["rationale"].strip()):
        raise ValueError("propose 必须携带合法 name（slug）、非空 code 与 rationale")
    return proposal


def _runtime_check(code, x_full):
    """受限执行候选代码并做纯度/确定性/形状检查；返回 (transform 或 None, 问题列表)。"""
    problems = []
    sample = np.asarray(x_full[:min(64, len(x_full))], dtype=np.float64)
    original = sample.copy()
    namespace = {"__builtins__": dict(SAFE_BUILTINS)}
    try:
        exec(compile(code, "<agent-tool>", "exec"), namespace)  # noqa: S102 - 静态检查后的受限执行
    except Exception as exc:  # noqa: BLE001 - 候选代码自身的任何异常都只算不过闸门
        return None, ["代码执行异常：%s: %s" % (type(exc).__name__, exc)]
    fn = namespace.get("transform")
    if not callable(fn):
        return None, ["缺少 transform(x)"]
    try:
        y1 = np.asarray(fn(sample.copy()), dtype=np.float64)
        y2 = np.asarray(fn(sample.copy()), dtype=np.float64)
    except Exception as exc:  # noqa: BLE001
        return None, ["transform 运行异常：%s: %s" % (type(exc).__name__, exc)]
    if y1.shape != sample.shape:
        problems.append("输出形状 %s 与输入 %s 不一致" % (y1.shape, sample.shape))
    if not np.all(np.isfinite(y1)):
        problems.append("输出含非有限值")
    if not np.array_equal(y1, y2):
        problems.append("两次调用结果不一致（非确定性）")
    if not np.array_equal(sample, original):
        problems.append("修改了输入 x")
    return (None if problems else fn), problems


def _gate_profile(config, parent, work):
    """验收对照训练的 profile：父宽度与静态 config 不一致时写动态 profile（对齐 _execute_trial 口径）。"""
    import contest_submission as cs

    if config["hidden"] == parent.meta["hidden"]:
        return Path(cs.ROOT) / "baselines" / "configs" / "A.json"
    profile = Path(work) / "tool-gate" / "profile.json"
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text(json.dumps(dict(config, hidden=parent.meta["hidden"]), ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    return profile


def gate_validate(name, code, parent, parent_path, config, datasets, work, round_index):
    """冻结 dev 切片上的验收闸门：同配置对照训练（l2 vs tool:），不劣于对照才通过。

    候选工具先做进程内临时注册（provision，不落盘、不进注册表）——验收训练需要它可用，
    验收不过即弃，注册表零污染；验收通过后由调用方 register_tool 真登记。
    """
    from baselines.agent_tools import dev_slice, provision
    from baselines.train import train_run

    namespace = {"__builtins__": dict(SAFE_BUILTINS)}
    exec(compile(code, "<agent-tool>", "exec"), namespace)  # noqa: S102 - 静态检查后的受限执行
    provision(name, namespace["transform"])
    profile = _gate_profile(config, parent, work)
    devtrain, holdout = dev_slice(datasets[0])
    results = {}
    for tag, recipe in (("l2", {"input_transform": "l2", "balanced": True}),
                        ("tool", {"input_transform": "tool:" + name, "balanced": True})):
        output = Path(work) / "tool-gate" / ("%s-r%02d" % (tag, round_index))
        results[tag] = train_run(str(profile), None, None, output, resume=str(parent_path),
                                 epochs=GATE["epochs"], learning_rate=GATE["learning_rate"],
                                 batch_size=GATE["batch_size"],
                                 stage_id="e7-tool-gate-%s-r%02d" % (tag, round_index), selection="best",
                                 datasets=(devtrain, holdout), recipe=recipe)
    l2_f1 = results["l2"]["validation_after"]["macro_f1"]
    tool_f1 = results["tool"]["validation_after"]["macro_f1"]
    return {"passed": bool(tool_f1 >= l2_f1 - 1e-9),
            "validation": {"l2_macro_f1": round(l2_f1, 6), "tool_macro_f1": round(tool_f1, 6),
                           "gate_epochs": GATE["epochs"],
                           "devtrain_rows": len(devtrain["ids"]), "holdout_rows": len(holdout["ids"])},
            "epoch_cost": 2 * GATE["epochs"]}


def run_tool_phase(rnd, *, key, round_index, metric, direction, parent, parent_path, parent_metric,
                   config, datasets, work, max_output_tokens):
    """一轮的工具提交通道；任何异常只记账，绝不影响本轮已定的提交。只对 A 线开放。"""
    if key != "A":
        return None
    import contest_submission as cs

    registered = registry_doc()["tools"]
    request = tool_request(round_index, parent, parent_metric, registered)
    try:
        receipts, proposal = cs._ask_validated(rnd.model, request, _validate_reply,
                                               min(4096, max_output_tokens))
    except cs.ReplyInvalid as failure:
        log_event({"round": round_index, "event": "reply_invalid",
                   "reply_excerpt": (failure.receipts[-1].text or "")[:300]})
        return None
    if proposal is None:
        log_event({"round": round_index, "event": "no_proposal", "reasks": len(receipts) - 1})
        return None
    name, code, rationale = proposal["name"], proposal["code"], proposal["rationale"]
    log_event({"round": round_index, "event": "proposed", "name": name, "rationale": rationale[:300],
               "reasks": len(receipts) - 1})
    if any(tool["name"] == name for tool in registry_doc()["tools"]):
        log_event({"round": round_index, "event": "rejected_duplicate", "name": name})
        return None
    problems = static_check(code)
    if problems:
        log_event({"round": round_index, "event": "rejected_static", "name": name, "problems": problems[:10]})
        return None
    _, runtime_problems = _runtime_check(code, datasets[0]["x"])
    if runtime_problems:
        log_event({"round": round_index, "event": "rejected_runtime", "name": name,
                   "problems": runtime_problems[:10]})
        return None
    gate = gate_validate(name, code, parent, parent_path, config, datasets, work, round_index)
    if not gate["passed"]:
        log_event({"round": round_index, "event": "rejected_gate", "name": name, **gate["validation"]})
        return None
    register_tool(name, code, {"registered_at_round": round_index, "rationale": rationale[:300],
                               "validation": gate["validation"], "gate_epoch_cost": gate["epoch_cost"]})
    log_event({"round": round_index, "event": "registered", "name": name, **gate["validation"]})
    return name
