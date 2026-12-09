"""Official workspace-v2 submission for the A/B/C CPU baseline tasks."""
import json
import math
import os
from pathlib import Path
import shutil

import numpy as np

from baselines.data import read_dataset
from baselines.model import Model
from baselines.predict import predict as baseline_predict
from baselines.train import metrics, train_run

TASKS = ("classification", "regression")
PREDICT_ARGV = ["python3", "/app/harness.py", "predict"]
ROOT = Path(__file__).resolve().parent
EXPECTED_METRICS = {"A": "macro_f1", "B": "rmse", "C": "rmse"}
ALLOWED = {
    "A": {"epochs": (14, 16, 18, 20, 24, 28), "learning_rate": (0.001,), "batch_size": (128,)},
    "B": {"epochs": (3, 4, 8, 15), "learning_rate": (0.003, 0.001), "batch_size": (128,), "target_cap": (300, 400, 500)},
    "C": {"epochs": (5, 10, 20), "learning_rate": (0.002, 0.001), "batch_size": (256,)},
}
DEFAULTS = {
    "A": {"epochs": 18, "learning_rate": 0.001, "batch_size": 128},
    "B": {"epochs": 4, "learning_rate": 0.003, "batch_size": 128, "target_cap": 400},
    "C": {"epochs": 10, "learning_rate": 0.002, "batch_size": 256},
}
# 换父产物的最小增益：A 用绝对 Macro-F1，B/C 用相对 RMSE。
# 目的：拒绝 +0.001 量级的公开抖动触发替换（A 的 R2 0.725695→0.72683 就是反例）。
MIN_DELTA_ABS = {"A": 0.005}
MIN_DELTA_REL = {"B": 0.005, "C": 0.005}
# A 的代理容忍度：clean 与漂移扰动口径允许的最大退化（只作为硬上限，不要求单项都涨）。
PROXY_MAX_DROP = {"macro_f1": 0.010, "balanced_accuracy": 0.020,
                  "worst_class_f1": 0.020, "drift_macro_f1_p10": 0.080}
# 每条线的固定配方：A 去掉整体响应幅值（传感器老化/浓度都会缩放它）并做类别均衡；
# B 训练目标截顶（公开验证集被长寿命轴承主导，隐藏轴承寿命未知）；C 按工况归一化传感器。
RECIPE = {"A": {"input_transform": "l2", "balanced": True},
          "B": {"input_transform": "none"}, "C": {"input_transform": "regime"}}


def _profile(key):
    path = ROOT / "baselines" / "configs" / (key + ".json")
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("profile") != key or config.get("task") not in TASKS:
        raise ValueError("dataset and baseline profile do not match")
    return config


def _parent_checkpoint(rnd):
    descriptor = getattr(rnd.parent, "descriptor", None) or {}
    paths = list(descriptor.get("checkpoint_paths")
                 or getattr(rnd.parent, "checkpoint_paths", None)
                 or [])
    name = "checkpoint.npz" if "checkpoint.npz" in paths else paths[0] if len(paths) == 1 else None
    if name is None:
        raise ValueError("parent must declare checkpoint.npz or exactly one checkpoint")
    return rnd.parent.path(name)


def _metric_spec(rnd):
    metric = rnd.task.get("metric") or EXPECTED_METRICS[rnd.dataset_key]
    direction = rnd.task.get("metric_direction") or ("higher" if metric == "macro_f1" else "lower")
    return metric, direction


def _target_summary(config, train, validation):
    if config["task"] == "classification":
        return {
            "train_class_counts": {label: int(np.sum(train["y"] == index)) for index, label in enumerate(config["classes"])},
            "validation_class_counts": {label: int(np.sum(validation["y"] == index)) for index, label in enumerate(config["classes"])},
        }
    return {
        "train_target": {name: float(value) for name, value in (
            ("mean", train["y"].mean()), ("std", train["y"].std()),
            ("min", train["y"].min()), ("max", train["y"].max()))},
        "validation_target": {name: float(value) for name, value in (
            ("mean", validation["y"].mean()), ("std", validation["y"].std()),
            ("min", validation["y"].min()), ("max", validation["y"].max()))},
    }


def _load_public(rnd, config):
    """Parse the public train/validation files once per round; every later consumer reuses the result."""
    train = read_dataset(rnd.data.train_path, config["task"], config["classes"])
    validation = read_dataset(rnd.data.validation_path, config["task"], config["classes"], train["paths"])
    if set(train["ids"]) & set(validation["ids"]):
        raise ValueError("training and validation sample IDs overlap")
    return train, validation


def _public_summary(rnd, config, datasets):
    train, validation = datasets
    scale = train["x"].std(axis=0)
    scale[scale < 1e-12] = 1
    shifts = (validation["x"].mean(axis=0) - train["x"].mean(axis=0)) / scale
    parent_path = _parent_checkpoint(rnd)
    parent = Model.load(parent_path)
    local_parent_validation = metrics(parent, validation)
    steps = int(parent.meta.get("steps") or 0)
    batch = int(parent.meta.get("batch_size") or config.get("batch_size") or 128)
    steps_per_epoch = max(1, int(math.ceil(len(train["ids"]) / float(batch))))
    summary = {
        "train_rows": len(train["ids"]), "validation_rows": len(validation["ids"]),
        "feature_count": len(train["paths"]), "train_sha256": train["sha256"],
        "validation_sha256": validation["sha256"],
        "drift": {"mean_abs_standardized_mean_shift": float(np.mean(np.abs(shifts))),
                  "max_abs_standardized_mean_shift": float(np.max(np.abs(shifts)))},
        "local_parent_validation": local_parent_validation,
        "parent_training": {"steps": steps, "batch_size": batch,
                            "epochs_equivalent": round(steps / float(steps_per_epoch), 1)},
        **_target_summary(config, train, validation),
    }
    return parent_path, parent.meta["seed"], summary


# 离线知识检索：语料在镜像 /app/knowledge_base 内，比赛时只读本地文件，不联网。
_TASK_QUERY = {
    "A": "gas sensor array drift compensation batch calibration electronic nose classification",
    "B": "rolling bearing vibration remaining useful life degradation trend regression",
    "C": "turbofan engine C-MAPSS remaining useful life sensor degradation regression",
}
_METHOD_QUERY = "fine tuning pretrained checkpoint learning rate epochs batch size stability"
_KB = None
_KB_LOADED = False


def _knowledge_base():
    global _KB, _KB_LOADED
    if not _KB_LOADED:
        _KB_LOADED = True
        try:
            from knowledge_base.retriever import KnowledgeBase

            _KB = KnowledgeBase.load(ROOT / "knowledge_base")
        except Exception:
            _KB = None
    return _KB


def _retrieval_query(key, summary):
    parts = [_TASK_QUERY[key], _METHOD_QUERY]
    drift = float((summary.get("drift") or {}).get("max_abs_standardized_mean_shift") or 0.0)
    if drift >= 0.5:
        parts.append("covariate shift distribution change domain adaptation")
    if key == "A":
        parts.append("class imbalance macro f1")
    return " ".join(parts)


def _reference_notes(key, summary):
    """返回 (证据片段, 检索元信息)。任何异常都退化为空，绝不影响提交。"""
    kb = _knowledge_base()
    if kb is None:
        return [], {}
    query = _retrieval_query(key, summary)
    try:
        notes = kb.notes(query, k=3, task=key, max_chars=1100)
        meta = {"query": query, "digest": kb.digest(), "sources": [note["source"] for note in notes]}
        return notes, meta
    except Exception:
        return [], {}


def _json_object(text):
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except (json.JSONDecodeError, TypeError):
        pass
    if not isinstance(text, str) or "{" not in text:
        return None
    try:
        value, end = json.JSONDecoder().raw_decode(text[text.index("{"):])
        if isinstance(value, dict) and not text[text.index("{") + end:].strip():
            return value
    except json.JSONDecodeError:
        pass
    return None


def _decision(text, key, config):
    defaults = dict(DEFAULTS[key])
    value = _json_object(text)
    if value is None:
        return defaults, "deterministic_fallback_invalid_json"
    decision = dict(defaults)
    for name, default in defaults.items():
        candidate = value.get(name, default)
        if isinstance(candidate, bool) or not isinstance(candidate, type(default)) or candidate not in ALLOWED[key][name]:
            return dict(defaults), "deterministic_fallback_outside_whitelist"
        decision[name] = candidate
    return decision, "model_json_validated"


def _proxy(line, model, datasets, budget=None):
    """代理口径：只看公开数据，衡量公开指标口径之外的稳健性。

    C 的公开验证集只有 FD001，但按发动机 unit 分组后仍能看最差发动机；
    代理算不出来时返回 {"error": ...}，守卫退化为不拦截，绝不影响提交。
    """
    train, validation = datasets
    try:
        if line == "A":
            from baselines.proxy import balanced_proxy

            return balanced_proxy(model, validation["x"], validation["y"])
        if line == "B":
            from baselines.proxy import bearing_lobo

            # LOBO 评估的是“配方”而不是这份权重：父、候选用同一训练预算从零训练折内模型，只差 target_cap。
            result = bearing_lobo(train, validation, hidden=model.meta["hidden"], seed=model.meta["seed"], epochs=budget["epochs"],
                                  learning_rate=budget["learning_rate"], batch_size=budget["batch_size"],
                                  target_cap=model.meta.get("target_cap"))
            result.pop("per_group_rmse", None)
            return result
        if line == "C":
            import re
            from baselines.proxy import group_worst_rmse, groups_from_ids

            groups = groups_from_ids(validation["ids"], re.compile(r".*_u(\d+)_"))
            return group_worst_rmse(model.predict, validation["x"], validation["y"], groups)
    except Exception as exc:  # noqa: BLE001 - 代理只是守卫，失败不能拖垮本轮
        return {"error": "%s: %s" % (type(exc).__name__, exc)}
    return None


def _guard(line, parent_proxy, candidate_proxy):
    """平台只在公开指标严格改进时换父产物；这里再加一道代理守卫，防止用公开口径换来的改进把稳健性换没了。"""
    if not parent_proxy or not candidate_proxy or "error" in parent_proxy or "error" in candidate_proxy:
        return True, "no_proxy"
    if line == "A":
        def proxy_score(item):
            if "proxy_score" in item:
                return item["proxy_score"]
            return 0.5 * item["macro_f1"] + 0.5 * item["drift_macro_f1_p10"]

        checks = [proxy_score(candidate_proxy) >= proxy_score(parent_proxy) - 1e-9]
        for name, max_drop in PROXY_MAX_DROP.items():
            if name in parent_proxy and name in candidate_proxy:
                checks.append(candidate_proxy[name] >= parent_proxy[name] - max_drop)
        ok = all(checks)
    else:
        if line == "C" and "worst_group_rmse" in candidate_proxy and "worst_group_rmse" in parent_proxy:
            ok = (candidate_proxy["mean_rmse"] <= parent_proxy["mean_rmse"] + 1e-9
                  and candidate_proxy["worst_group_rmse"] <= parent_proxy["worst_group_rmse"] + 1e-9
                  and candidate_proxy["p90_group_rmse"] <= parent_proxy["p90_group_rmse"] + 1e-9)
        else:
            ok = (candidate_proxy["mean_rmse"] <= parent_proxy["mean_rmse"] + 1e-9
                  and candidate_proxy["tail_mean_rmse"]["100"] <= parent_proxy["tail_mean_rmse"]["100"] + 1e-9)
    return ok, "proxy_ok" if ok else "proxy_degraded"


def _official_metric(summary, metric):
    if not isinstance(summary, dict):
        return None
    values = summary.get("metrics", summary)
    if not isinstance(values, dict):
        return None
    value = values.get(metric)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _min_delta(rnd, parent_metric):
    """换父产物的最小增益：A 用绝对 0.005；B/C 用父指标的 0.5%。未知线保持严格改进。"""
    key = getattr(rnd, "dataset_key", None)
    if key in MIN_DELTA_ABS:
        return float(MIN_DELTA_ABS[key])
    if key in MIN_DELTA_REL and parent_metric is not None:
        return abs(float(parent_metric)) * MIN_DELTA_REL[key]
    return 0.0


def _select(rnd, submitted, candidate_metric, parent_metric, direction=None, guard=True, min_delta=None):
    direction = direction or rnd.task.get("metric_direction") or "lower"
    if direction not in ("higher", "lower"):
        raise ValueError("unsupported metric direction")
    candidate_id = submitted["artifact_id"]
    parent_id = getattr(rnd.parent, "artifact_id", None) or "parent"
    if candidate_metric is None:
        return parent_id, "hold_missing_candidate_metric"
    if parent_metric is None:
        return parent_id, "hold_missing_parent_metric"
    improved = candidate_metric > parent_metric if direction == "higher" else candidate_metric < parent_metric
    if not improved:
        return parent_id, "hold_no_strict_platform_improvement"
    if min_delta is None:
        min_delta = _min_delta(rnd, parent_metric)
    gain = candidate_metric - parent_metric if direction == "higher" else parent_metric - candidate_metric
    if gain + 1e-12 < min_delta:
        return parent_id, "hold_below_min_delta"
    if not guard:
        return parent_id, "hold_proxy_degraded"
    return candidate_id, "accept_strict_platform_improvement"


def _copy_sources(candidate, key):
    names = sorted(p.relative_to(ROOT / "baselines").as_posix() for p in (ROOT / "baselines").glob("*.py"))
    names.append("configs/" + key + ".json")
    for name in names:
        destination = candidate / "baselines" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "baselines" / name, destination)
    shutil.copyfile(Path(__file__), candidate / "contest_submission.py")
    return ["baselines/" + name for name in names] + ["contest_submission.py"]


def _format_metric(value):
    return "missing" if value is None else format(value, ".12g")


def train(rnd):
    config = _profile(rnd.dataset_key)
    task = rnd.task.get("task")
    metric, direction = _metric_spec(rnd)
    if task != config["task"] or metric != EXPECTED_METRICS[rnd.dataset_key]:
        raise ValueError("task contract does not match the frozen A/B/C profile")
    history = rnd.history()
    datasets = _load_public(rnd, config)
    parent_path, seed, data_summary = _public_summary(rnd, config, datasets)
    frame = getattr(rnd, "frame", None) or {}
    parent_metric = _official_metric(frame.get("current_validation"), metric)
    allowed = {name: list(values) for name, values in ALLOWED[rnd.dataset_key].items()}
    defaults = dict(DEFAULTS[rnd.dataset_key])
    history_brief = [{key: item[key] for key in ("id", "round_index", "selected_artifact_id") if key in item}
                     for item in history[-5:]]
    reference_notes, knowledge_meta = _reference_notes(rnd.dataset_key, data_summary)
    request = {
        "instruction": ("根据公开数据摘要为“从父检查点续训”选一组超参数。只回复一个JSON对象，字段为 "
                       + "、".join(defaults) + "，取值必须落在 allowed 内；不得建议改网络宽度、随机种子或隐藏集。"
                       "若提供 training_budget，epochs 取 recommended_epochs_this_round，learning_rate 优先 preferred_learning_rate，"
                       "避免在父模型已训练的基础上重复整段预算。"
                       "reference_notes 是离线检索到的背景资料片段，仅作判断参考，不改变输出格式。"),
        "dataset_key": rnd.dataset_key, "round_index": rnd.round_index, "task": task,
        "metric": metric, "metric_direction": direction,
        "allowed": allowed, "defaults": defaults, "public_data": data_summary,
        "platform_parent_metric": parent_metric, "recent_history": history_brief,
        "reference_notes": reference_notes,
    }
    budget = {"A": (48, 0.001), "B": (23, 0.003), "C": (25, 0.002)}[rnd.dataset_key]
    target_total_epochs, preferred_lr = budget
    if preferred_lr in allowed["learning_rate"]:
        parent_epochs = float(data_summary["parent_training"]["epochs_equivalent"])
        raw = max(1, int(round(target_total_epochs - parent_epochs)))
        recommended = min(allowed["epochs"], key=lambda value: abs(value - raw))
        request["training_budget"] = {
            "target_total_epochs": target_total_epochs,
            "parent_epochs_equivalent": parent_epochs,
            "recommended_epochs_this_round": recommended,
            "preferred_learning_rate": preferred_lr,
        }
    receipt = rnd.model([{"role": "user", "content": json.dumps(request, ensure_ascii=False, sort_keys=True)}],
                        max_tokens=min(512, rnd.max_output_tokens), temperature=0)
    decision, decision_status = _decision(receipt.text, rnd.dataset_key, config)
    parent_model = Model.load(parent_path)
    parent_proxy = _proxy(rnd.dataset_key, parent_model, datasets, decision)
    hypothesis = "在完整保留父模型状态的前提下，按本线配方续训可严格改善平台指标 %s，且代理口径不退化。" % metric
    change_summary = "从父检查点续训：epochs=%d, learning_rate=%g, batch_size=%d%s；配方=%s；超参来源=%s；离线检索证据=%d 条。" % (
        decision["epochs"], decision["learning_rate"], decision["batch_size"],
        (", target_cap=%d" % decision["target_cap"]) if "target_cap" in decision else "",
        json.dumps(RECIPE[rnd.dataset_key], sort_keys=True), decision_status, len(reference_notes))
    configuration = {
        "dataset_key": rnd.dataset_key, "task": task, "metric": metric, **decision,
        "recipe": {**RECIPE[rnd.dataset_key], **({"target_cap": decision["target_cap"]} if "target_cap" in decision else {})},
        "hidden_preserved": True, "seed_preserved": True,
        "decision_status": decision_status, "model_call_id": receipt.call_id,
        "parent_artifact_id": getattr(rnd.parent, "artifact_id", None) or "parent",
        "train_sha256": data_summary["train_sha256"], "validation_sha256": data_summary["validation_sha256"],
        "knowledge_sources": knowledge_meta.get("sources", []),
        "knowledge_digest": knowledge_meta.get("digest", ""),
    }
    work = Path(
        os.environ.get("CONTEST_WORKSPACE")
        or getattr(rnd, "work", None)
        or os.environ.get("CONTEST_WORK", "/workspace")
    )
    work.mkdir(parents=True, exist_ok=True)
    candidate = work / "candidate"
    report = train_run(rnd.dataset_key, rnd.data.train_path, rnd.data.validation_path, candidate,
                       resume=parent_path, epochs=decision["epochs"], learning_rate=decision["learning_rate"],
                       batch_size=decision["batch_size"], stage_id="round-%d" % rnd.round_index,
                       selection="last",
                       datasets=datasets, recipe=configuration["recipe"])
    candidate_proxy = _proxy(rnd.dataset_key, Model.load(candidate / "checkpoint.npz"), datasets, decision)
    guard_ok, guard_status = _guard(rnd.dataset_key, parent_proxy, candidate_proxy)
    proxies = {"parent": parent_proxy, "candidate": candidate_proxy, "guard": guard_status,
               "note": "代理口径只用公开数据，不是隐藏集成绩"}
    code_paths = _copy_sources(candidate, rnd.dataset_key)
    decision_record = {"model_call_id": receipt.call_id, "model_reply_excerpt": receipt.text[:2000],
                       "decision_status": decision_status, "decision": decision, "public_data": data_summary,
                       "proxies": proxies,
                       "knowledge": {**knowledge_meta, "notes": reference_notes},
                       "note": "local_parent_validation is diagnostic only, not a platform score"}
    (candidate / "decision.json").write_text(json.dumps(decision_record, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                             encoding="utf-8")
    submitted = rnd.submit_candidate(candidate, hypothesis=hypothesis, change_summary=change_summary,
                                     configuration=configuration, seed=seed, checkpoint_paths=["checkpoint.npz"],
                                     code_paths=code_paths, predict_argv=PREDICT_ARGV)
    candidate_metric = _official_metric(submitted.get("summary") or submitted.get("validation"), metric)
    min_delta = _min_delta(rnd, parent_metric)
    platform_delta = None
    if candidate_metric is not None and parent_metric is not None:
        platform_delta = (candidate_metric - parent_metric) if direction == "higher" else (parent_metric - candidate_metric)
    selected_id, selection_status = _select(rnd, submitted, candidate_metric, parent_metric, direction, guard_ok,
                                            min_delta=min_delta)
    selection = {
        "status": selection_status, "selected_artifact_id": selected_id,
        "parent_artifact_id": getattr(rnd.parent, "artifact_id", None) or "parent",
        "candidate_artifact_id": submitted["artifact_id"],
        "metric": metric, "direction": direction,
        "parent_platform_metric": parent_metric, "candidate_platform_metric": candidate_metric,
        "platform_delta": platform_delta, "min_delta": min_delta,
        "parent_metric_source": "start.current_validation", "candidate_metric_source": "candidate_response.summary.metrics",
        "proxy_guard": guard_status,
        "proxy_metric": "balanced+drift_p10" if rnd.dataset_key == "A" else "lobo",
    }
    state = Path(rnd.state_workspace(str(work / "state")))
    state_record = {"format": "contest-submission-state.v1", "dataset_key": rnd.dataset_key,
                    "round_index": rnd.round_index, "configuration": configuration, "selection": selection,
                    "candidate_summary": submitted.get("summary"), "public_data": data_summary, "proxies": proxies,
                    "local_training_report": {"initial_epochs": report["initial_epochs"], "final_epochs": report["final_epochs"],
                                              "initial_steps": report["initial_steps"], "final_steps": report["final_steps"]}}
    encoded = json.dumps(state_record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    (state / "latest.json").write_text(encoded, encoding="utf-8")
    with (state / "rounds.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(state_record, ensure_ascii=False, allow_nan=False) + "\n")
    rnd.save_state(state)
    reason = ("模型调用 %s 的超参决策状态为 %s。平台候选 %s=%s，父模型 %s=%s（%s）；代理守卫 %s；选择状态 %s。"
              "本地训练指标仅作诊断，未参与上线判定。" % (
                  receipt.call_id, decision_status, metric, _format_metric(candidate_metric),
                  metric, _format_metric(parent_metric), direction, guard_status, selection_status))
    rnd.finish(selected_artifact_id=selected_id, hypothesis=hypothesis, change_summary=change_summary,
               reason=reason, configuration={**configuration, "selection": selection}, seed=seed,
               history_ids=[item["id"] for item in history], model_call_ids=list(rnd.call_ids))


_CACHED_PATH = None
_CACHED_MODEL = None


def predict(sample, model_dir):
    global _CACHED_PATH, _CACHED_MODEL
    checkpoint = Path(os.environ.get("CONTEST_ARTIFACT_PATH") or (Path(model_dir) / "checkpoint.npz"))
    cache_key = str(checkpoint)
    if _CACHED_MODEL is None or _CACHED_PATH != cache_key:
        _CACHED_MODEL = Model.load(checkpoint)
        _CACHED_PATH = cache_key
    if sample.task != _CACHED_MODEL.meta["task"]:
        raise ValueError("prediction task differs from checkpoint task")
    return baseline_predict(_CACHED_MODEL, sample.inputs)["outputs"]
