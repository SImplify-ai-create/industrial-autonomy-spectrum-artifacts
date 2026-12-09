# -*- coding: utf-8 -*-
"""E7 运行时工具注册表（装入 app 的 baselines/agent_tools/__init__.py）。

agent 在验证闸门内提交的特征/配方变换函数级小工具：
  候选代码 → 静态检查（只许 import numpy、无文件/网络/随机副作用、无循环）→
  冻结 dev 切片上与本线固定输入变换（l2）同配置对照训练验证（不劣才登记）→
  登记入注册表，此后各轮试验可用 input_transform=<工具名> 选用。
未过验收的工具不写任何文件（注册表零污染）；注册表只增不改（append-only）。

checkpoint 的 meta.input_transform = "tool:<name>" 时由 baselines/model.py 的
transformed() 分发到这里的 apply_tool；加载时逐字节核对 sha256，失配即拒绝。
"""
import hashlib
import json
import time
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parent
REGISTRY = DIR / "registry.json"
EVENTS = DIR / "events.jsonl"
SLICE = DIR / "dev_slice.json"
FORMAT = "e7.tool-registry.v1"

# ------------------------------------------------------------- 静态检查约束
MAX_CHARS = 2400
MAX_LINES = 60
ALLOWED_IMPORT_ROOTS = {"numpy"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "print",
                "getattr", "setattr", "delattr", "globals", "locals", "vars",
                "breakpoint", "exit", "quit", "help"}
# np 命名空间内的危险属性（随机源/文件 IO）一律禁
BANNED_ATTRS = {"random", "load", "save", "loadtxt", "savetxt", "fromfile", "tofile",
                "memmap", "ctypeslib", "test", "bench"}


def _guarded_import(name, *args, **kwargs):
    if name.split(".")[0] not in ALLOWED_IMPORT_ROOTS:
        raise ValueError("agent tool 只允许 import numpy（收到 %r）" % name)
    return __import__(name, *args, **kwargs)


SAFE_BUILTINS = {"__import__": _guarded_import, "abs": abs, "min": min, "max": max,
                 "len": len, "range": range, "float": float, "int": int, "sum": sum,
                 "sorted": sorted, "zip": zip, "enumerate": enumerate, "map": map,
                 "filter": filter, "round": round, "isinstance": isinstance}


def static_check(code):
    """函数级小工具的静态白名单检查；返回问题列表（空 = 通过）。"""
    problems = []
    if not isinstance(code, str) or not code.strip():
        return ["代码为空"]
    if len(code) > MAX_CHARS:
        problems.append("代码超过 %d 字符" % MAX_CHARS)
    if len(code.splitlines()) > MAX_LINES:
        problems.append("代码超过 %d 行" % MAX_LINES)
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return ["语法错误：%s" % exc]

    def is_constant(node):
        import ast as _ast
        if isinstance(node, _ast.Constant):
            return True
        if isinstance(node, _ast.List):
            return all(isinstance(item, _ast.Constant) for item in node.elts)
        if isinstance(node, _ast.Tuple):
            return all(isinstance(item, _ast.Constant) for item in node.elts)
        return False

    import ast as _ast
    defined = set()
    for node in tree.body:
        if isinstance(node, _ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_IMPORT_ROOTS:
                    problems.append("只允许 import numpy（收到 import %s）" % alias.name)
        elif isinstance(node, _ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORT_ROOTS:
                problems.append("只允许 from numpy import …（不允许相对导入）")
        elif isinstance(node, _ast.FunctionDef):
            if node.decorator_list:
                problems.append("不允许装饰器")
            defined.add(node.name)
        elif isinstance(node, _ast.Assign):
            if not all(isinstance(t, _ast.Name) for t in node.targets) or not is_constant(node.value):
                problems.append("模块级只允许常量赋值")
        else:
            problems.append("模块级只允许 import / def / 常量赋值（出现 %s）" % type(node).__name__)
    if "transform" not in defined:
        problems.append("必须定义 transform(x)")
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Name) and node.id in BANNED_NAMES:
            problems.append("禁用名称：%s" % node.id)
        if isinstance(node, _ast.Attribute) and node.attr in BANNED_ATTRS | BANNED_NAMES:
            problems.append("禁用属性：.%s" % node.attr)
        if isinstance(node, (_ast.While, _ast.For)):
            problems.append("不允许循环语句（防止挂死；向量化写法用 numpy）")
        if isinstance(node, (_ast.Global, _ast.Nonlocal)):
            problems.append("不允许 global/nonlocal")
    return sorted(set(problems))


# ------------------------------------------------------------- 注册表读写
_PROVISIONAL = {}   # 验收闸门的进程内临时注册（不落盘）


def registry_doc():
    if REGISTRY.exists():
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    return {"format": FORMAT, "tools": []}


def is_registered(name):
    return name in _PROVISIONAL or any(tool["name"] == name for tool in registry_doc()["tools"])


def provision(name, fn):
    """验收闸门用的进程内临时注册：不写任何文件；验收通过后由 register_tool 真登记。"""
    _PROVISIONAL[name] = fn


def registered_names():
    return [tool["name"] for tool in registry_doc()["tools"]]


def registered_tools():
    return list(registry_doc()["tools"])


def log_event(row):
    EVENTS.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": round(time.time(), 3), **row}
    with EVENTS.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def register_tool(name, code, meta):
    """验收通过后登记：先写工具文件，再把 sha256 与验收读数记进注册表（append-only）。"""
    doc = registry_doc()
    if any(tool["name"] == name for tool in doc["tools"]):
        raise ValueError("工具已注册：%s" % name)
    raw = code.encode("utf-8")
    path = DIR / ("tool_%s.py" % name)
    path.write_bytes(raw)
    doc["tools"].append({"name": name, "file": path.name,
                         "sha256": hashlib.sha256(raw).hexdigest(), **meta})
    REGISTRY.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ------------------------------------------------------------- 工具执行
_CACHE = {}


def _tool_function(name):
    if name in _CACHE:
        return _CACHE[name]
    entry = next((tool for tool in registry_doc()["tools"] if tool["name"] == name), None)
    if entry is None:
        if name in _PROVISIONAL:
            return _PROVISIONAL[name]
        raise ValueError("工具未注册：%s" % name)
    raw = (DIR / entry["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError("工具文件与注册表 sha256 不一致：%s" % name)
    namespace = {"__builtins__": dict(SAFE_BUILTINS)}
    exec(compile(raw.decode("utf-8"), entry["file"], "exec"), namespace)  # noqa: S102 - 静态检查后的受限执行
    fn = namespace.get("transform")
    if not callable(fn):
        raise ValueError("工具缺少 transform(x)：%s" % name)
    _CACHE[name] = fn
    return fn


def apply_tool(name, x):
    return np.asarray(_tool_function(name)(np.asarray(x, dtype=np.float64)), dtype=np.float64)


# ------------------------------------------------------------- 冻结 dev 切片
def dev_slice(train):
    """冻结 dev 切片：公开 train 按 sha256(id) 首字节 < 77 切出 ≈30% holdout，其余 devtrain。
    首次调用把 holdout id 清单落盘冻结，之后逐位复用（数据集固定，切片稳定）。"""
    if SLICE.exists():
        frozen = json.loads(SLICE.read_text(encoding="utf-8"))
        holdout = set(frozen["holdout_ids"])
    else:
        holdout = {name for name in train["ids"]
                   if int(hashlib.sha256(name.encode("utf-8")).hexdigest()[:2], 16) < 77}
        SLICE.write_text(json.dumps({"format": "e7.dev-slice.v1",
                                     "rule": "sha256(id) 首字节 < 77（约 30% 样本）作 holdout",
                                     "holdout_ids": sorted(holdout)}, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    mask = np.array([name in holdout for name in train["ids"]], dtype=bool)

    def part(keep):
        return {"ids": [name for name, ok in zip(train["ids"], keep) if ok],
                "paths": list(train["paths"]),
                "x": train["x"][keep], "y": train["y"][keep],
                "sha256": "%s#devslice" % train["sha256"]}

    return part(~mask), part(mask)
