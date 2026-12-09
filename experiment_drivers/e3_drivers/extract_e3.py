# -*- coding: utf-8 -*-
"""E3 提示词自进化演进曲线：汇总三线注册表 manifest 历史 metrics 与回放报告，产出 version_curves.csv。

读数口径（source 列）：
- replay16_today：本次 e3 回放（冻结 bench 16 dev 全量，bench sha 0b25504d…，与历史报告同一基准）；
- hist16_*：历史 score_only 16 dev 全量报告（同一 bench sha，逐位可复现——本次校准回放 4 个版本全部与历史读数完全一致）；
- legacy_dev5：更早基准代（8 dev 状态时代）的 5 记录切片读数，口径不同，仅供参考，不进主曲线；
- （空）：无基准读数（手工版本以假平台 hidden 复验为准，见 verify_status/hidden_metric 列）。
"""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # 论文实验
HARNESS = ROOT / "harness"
E3 = ROOT / "e3_outputs"
REPORTS = HARNESS / "state" / "prompt_evolution"

REPLAY = {line: E3 / ("replay_%s.json" % line) for line in ("A", "B", "C")}


def manifest(line):
    return json.loads((HARNESS / "prompts" / "submission" / line / "manifest.json").read_text(encoding="utf-8"))


def historical_16dev(line):
    """扫全部历史 score 报告（同 bench sha、16 dev 全量），每版本取最新一条读数。"""
    out = {}
    for path in sorted(REPORTS.glob("submission_score-*.json")):
        try:
            rep = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if rep.get("line") != line or (rep.get("bench") or {}).get("dev") != 16:
            continue
        if not str(rep.get("bench_sha256", "")).startswith("sha256:0b25504d"):
            continue
        stamp = path.stem.split("submission_score-")[1][:17]
        for version, block in (rep.get("scores") or {}).items():
            out[version] = {"source": "hist16_" + stamp, "slice": block["slice"]}
    return out


def edit_level(entry):
    met = entry.get("metrics") or {}
    m = re.match(r"L(\d)", met.get("edit") or "")
    if m:
        return "L%s" % m.group(1)
    if entry["file"].endswith("-r1.md") or "refine" in met:
        return "refine"
    if met.get("origin") == "manual":
        return "manual"
    return ""


def status_of(entry):
    met = entry.get("metrics") or {}
    if met.get("status"):
        return met["status"]
    if met.get("rollback"):
        return "rolled_back"
    gate = met.get("gate") or {}
    if gate.get("passed") is False:
        return "rejected"
    if (met.get("verification") or {}).get("status") == "cancelled":
        return "reverted"
    if (met.get("activation") or {}).get("source") == "auto":
        return "auto_promoted"
    return "registered"


def hist_legacy_dev5(met):
    block = met.get("dev_slice")
    if isinstance(block, dict) and block.get("records") == 5 and "best_rate" in block:
        return block
    return None


def hidden_verify(met):
    ver = met.get("verification")
    if not isinstance(ver, dict):
        return "", ""
    base = ver.get("baseline") or {}
    res = ver.get("result") or {}
    hidden = ""
    for src in (res, base):        # result 优先；无 result 读数时才用 baseline
        for key in ("hidden_total", "hidden_rmse", "v5_hidden_total"):
            if isinstance(src, dict) and isinstance(src.get(key), (int, float)):
                hidden = src[key]
        if hidden != "":
            break
    return ver.get("status", ""), hidden


def main():
    rows, discipline = [], []
    for line in ("A", "B", "C"):
        man = manifest(line)
        replay = json.loads(REPLAY[line].read_text(encoding="utf-8"))
        hist = historical_16dev(line)
        order = sorted(man["versions"].items(), key=lambda kv: kv[1].get("created_at") or "")
        for seq, (name, entry) in enumerate(order, start=1):
            met = entry.get("metrics") or {}
            sc = (replay.get("scores") or {}).get(name, {}).get("slice")
            src, best, util, serr, recs = ("", None, None, None, None)
            if sc:
                src = "replay16_today"
                best, util, recs = sc.get("best_rate"), sc.get("utility_mean"), sc.get("records")
                serr = round((sc.get("schema_errors") or 0) / max(recs or 1, 1), 4)
            elif name in hist:
                sl = hist[name]["slice"]
                src = hist[name]["source"]
                best, util, recs = sl.get("best_rate"), sl.get("utility_mean"), sl.get("records")
                serr = round((sl.get("schema_errors") or 0) / max(recs or 1, 1), 4)
            else:
                legacy = hist_legacy_dev5(met)
                if legacy:
                    src = "legacy_dev5"
                    best, util, recs = legacy.get("best_rate"), legacy.get("utility_mean"), legacy.get("records")
                    serr = round((legacy.get("schema_errors") or 0) / max(recs or 1, 1), 4)
            vstat, hidden = hidden_verify(met)
            rows.append({
                "line": line, "seq": seq, "version": name,
                "created_at": entry.get("created_at", ""), "parent": entry.get("parent") or "",
                "edit_level": edit_level(entry), "status": status_of(entry),
                "source": src, "records": recs, "best_rate": best, "utility_mean": util,
                "schema_error_rate": serr, "verify_status": vstat, "hidden_metric": hidden,
                "changelog": (entry.get("changelog") or "")[:160],
            })
        versions = man["versions"]
        auto = sum(1 for e in versions.values()
                   if ((e.get("metrics") or {}).get("activation") or {}).get("source") == "auto")
        rejected = sum(1 for e in versions.values() if status_of(e) == "rejected")
        rolled = sum(1 for e in versions.values()
                     if (e.get("metrics") or {}).get("rollback")
                     or status_of(e) in ("rolled_back", "reverted"))
        vfail = sum(1 for e in versions.values()
                    if ((e.get("metrics") or {}).get("verification") or {}).get("status") == "failed")
        discipline.append({"line": line, "versions": len(versions), "active": man["active"],
                           "auto_promoted": auto, "gate_rejected": rejected,
                           "rolled_back_or_reverted": rolled, "verify_failed_rollback": vfail,
                           "manual_verified_passed": sum(
                               1 for e in versions.values()
                               if ((e.get("metrics") or {}).get("verification") or {}).get("status") == "passed")})

    fields = ["line", "seq", "version", "created_at", "parent", "edit_level", "status",
              "source", "records", "best_rate", "utility_mean", "schema_error_rate",
              "verify_status", "hidden_metric", "changelog"]
    with (E3 / "version_curves.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    (E3 / "discipline_table.json").write_text(json.dumps(discipline, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(discipline, ensure_ascii=False, indent=2))
    print("rows:", len(rows), "->", E3 / "version_curves.csv")


if __name__ == "__main__":
    main()
