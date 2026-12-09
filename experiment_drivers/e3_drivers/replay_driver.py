# -*- coding: utf-8 -*-
"""E3 回放驱动：不动 harness 副本任何既有文件，只新增文件。

- 预算：指向全新 state/budget_e3.jsonl（原 budget.jsonl 已近 2M token 上限，保持原样不重置）；
- 缓存：把原 cache.jsonl 复制净化（剔除 llm_unavailable 中毒行）到 cache_e3.jsonl，仅用净化副本；
- 报告：照常新增到 state/prompt_evolution/（score-only 模式，不改 active、不写触发指纹）。

用法：py replay_driver.py <line> <v1,v2,...>
"""
import json
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[2] / "harness"
sys.path.insert(0, str(HARNESS / "tools"))
sys.path.insert(0, str(HARNESS))

import evolve_submission as vs  # noqa: E402
import evolve_prompts as ep  # noqa: E402


def main():
    line, versions_arg = sys.argv[1], sys.argv[2]
    versions = [v.strip() for v in versions_arg.split(",") if v.strip()]

    # 1) 全新预算账本（增量文件；不触碰原 state/budget.jsonl）
    vs.BUDGET = HARNESS / "state" / "budget_e3.jsonl"

    # 2) 净化缓存副本（增量文件；剔除 llm_unavailable 行，其余原样复用）
    src = HARNESS / "artifacts" / "prompt_evolution" / "cache.jsonl"
    dst = HARNESS / "artifacts" / "prompt_evolution" / "cache_e3.jsonl"
    rows = [json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]
    clean = [r for r in rows if "llm_unavailable" not in (r.get("schema_error") or "")]
    dst.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in clean) + "\n", encoding="utf-8")
    print("[driver] cache: %d rows -> %d clean rows (poisoned %d)" % (len(rows), len(clean), len(rows) - len(clean)))
    vs.CACHE = dst

    summary = vs.score_versions(versions, 0, line)
    out = Path(summary["report"])
    print(json.dumps({k: summary[k] for k in ("status", "line", "active", "active_unchanged", "report")}, ensure_ascii=False))
    print("[driver] scores:")
    for v, s in summary["scores"].items():
        sl = s["slice"]
        print("  %s best_rate=%.4f utility=%.5f schema=%s/%s tokens=%s" % (
            v, sl["best_rate"], sl["utility_mean"], sl.get("schema_errors"), sl.get("records"), sl.get("tokens")))


if __name__ == "__main__":
    main()
