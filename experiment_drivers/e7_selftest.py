# -*- coding: utf-8 -*-
"""E7 离线自测（子进程运行，app 目录置于 sys.path 首位）：
静态检查器正反例 / 验收闸门（l2 等价工具应通过）/ 工具 checkpoint 训练-保存-加载-预测往返 /
未注册工具被拒 / 冻结 dev 切片确定性。
用法：py e7_selftest.py <app_dir> <pkg_dir>
"""
import json
import sys
from pathlib import Path

app = Path(sys.argv[1])
pkg = Path(sys.argv[2])
sys.path.insert(0, str(app))

from baselines.agent_tools import (apply_tool, dev_slice, register_tool, registry_doc,  # noqa: E402
                                   static_check)
from baselines.data import read_dataset  # noqa: E402
from baselines.model import Model  # noqa: E402
from baselines.train import train_run  # noqa: E402
import e7_tools  # noqa: E402

GOOD = ("import numpy as np\n"
        "\n"
        "def transform(x):\n"
        "    norm = np.linalg.norm(x, axis=1, keepdims=True)\n"
        "    return x / (norm + 1e-12)\n")
BAD = {
    "file_io": "def transform(x):\n    open('x.txt')\n    return x\n",
    "random": "import numpy as np\n\ndef transform(x):\n    return x + np.random.rand()\n",
    "loop": "import numpy as np\n\ndef transform(x):\n    y = x.copy()\n    for i in range(3):\n        y = y + 0.0\n    return y\n",
    "os_import": "import os\n\ndef transform(x):\n    return x\n",
    "no_transform": "import numpy as np\n\ndef foo(x):\n    return x\n",
    "save": "import numpy as np\n\ndef transform(x):\n    np.save('a.npy', x)\n    return x\n",
}

# 1) 静态检查器
problems = static_check(GOOD)
assert problems == [], "GOOD 误判：%s" % problems
for name, code in BAD.items():
    hits = static_check(code)
    assert hits, "BAD[%s] 未被拦截" % name
print("[ok] static_check：GOOD 通过，BAD %d 例全拦截" % len(BAD))

# 2) 数据与父模型
config = json.loads((app / "baselines" / "configs" / "A.json").read_text(encoding="utf-8"))
train = read_dataset(str(pkg / "public" / "train.jsonl"), config["task"], config["classes"])
validation = read_dataset(str(pkg / "public" / "validation.jsonl"), config["task"], config["classes"],
                          train["paths"])
parent = Model.load(str(pkg / "checkpoint.npz"))

# 3) 冻结 dev 切片确定性
d1, h1 = dev_slice(train)
d2, h2 = dev_slice(train)
assert d1["ids"] == d2["ids"] and h1["ids"] == h2["ids"]
assert len(h1["ids"]) > 0 and len(d1["ids"]) > 0
print("[ok] dev_slice：确定性切分 devtrain=%d holdout=%d" % (len(d1["ids"]), len(h1["ids"])))

# 4) 验收闸门：l2 等价工具（metric 相同 → 不劣 → 通过）
work = app / "_selftest_work"
gate = e7_tools.gate_validate("selftest_l2ish", GOOD, parent, pkg / "checkpoint.npz", config,
                              (train, validation), work, 0)
print("[gate] %s" % json.dumps(gate["validation"], ensure_ascii=False))
assert gate["passed"], "l2 等价工具应通过验收：%s" % gate["validation"]

# 5) 注册 + 工具 checkpoint 训练-保存-加载-预测往返
register_tool("selftest_l2ish", GOOD, {"registered_at_round": 0, "validation": gate["validation"]})
report = train_run(str(app / "baselines" / "configs" / "A.json"), None, None, work / "toolrun",
                   resume=str(pkg / "checkpoint.npz"), epochs=1, learning_rate=0.001, batch_size=128,
                   stage_id="e7-selftest", selection="best", datasets=(train, validation),
                   recipe={"input_transform": "tool:selftest_l2ish", "balanced": True})
model = Model.load(str(work / "toolrun" / "checkpoint.npz"))
probs = model.predict(validation["x"][:8])
assert probs.shape == (8, len(config["classes"])), probs.shape
assert (report["configuration"]["input_transform"] == "tool:selftest_l2ish")
print("[ok] 工具 checkpoint：训练-保存-加载-预测往返正常（macro_f1=%.4f）"
      % report["validation_after"]["macro_f1"])

# 6) 未注册工具被拒
try:
    train_run(str(app / "baselines" / "configs" / "A.json"), None, None, work / "badtool",
              resume=str(pkg / "checkpoint.npz"), epochs=1, learning_rate=0.001, batch_size=128,
              stage_id="e7-selftest-bad", selection="best", datasets=(train, validation),
              recipe={"input_transform": "tool:unknown_tool", "balanced": True})
    raise AssertionError("未注册工具应被拒绝")
except ValueError as exc:
    message = str(exc)
    assert "unsupported input transform" in message
print("[ok] 未注册工具被拒：%s" % message)

# 7) apply_tool sha 校验（篡改注册表条目后应拒绝）
doc = registry_doc()
doc["tools"][0]["sha256"] = "0" * 64
(app / "baselines" / "agent_tools" / "registry.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
try:
    from baselines import agent_tools
    agent_tools._CACHE.clear()
    apply_tool("selftest_l2ish", validation["x"][:2])
    raise AssertionError("sha 失配应被拒绝")
except ValueError as exc:
    assert "sha256" in str(exc) or "不一致" in str(exc)
print("[ok] 工具文件 sha 失配被拒")
print("SELFTEST PASS")
