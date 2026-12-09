# -*- coding: utf-8 -*-
"""E1 对齐校验：用本目录 loader 重产三线特征，与比赛起点包 public 片逐位比对。

用法：
  py loaders\\verify_alignment.py            # 全部线（B 线首次会提取 12 根轴承特征，较慢）
  py loaders\\verify_alignment.py A          # 只跑 A 线
  py loaders\\verify_alignment.py B
  py loaders\\verify_alignment.py C

结果同时打印并写入 e1_outputs\\data_check.json。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

PKG_ROOT = HERE.parents[1]
OUT = HERE.parent / "e1_outputs"


def rows_of(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def compare(name, mine, theirs, atol=1e-9):
    """mine/theirs: 同长度数值数组。返回 (ok, max_abs_diff, 统计dict)。"""
    mine = np.asarray(mine, dtype=np.float64)
    theirs = np.asarray(theirs, dtype=np.float64)
    if mine.shape != theirs.shape:
        return False, None, {"error": "shape %s vs %s" % (mine.shape, theirs.shape)}
    diff = np.abs(mine - theirs)
    bad = int(np.sum(~(diff <= atol)))
    return bad == 0, (float(diff.max()) if diff.size else 0.0), {"rows": int(mine.shape[0]), "beyond_atol": bad}


def check_a(report):
    from gas_sensor import competition_view

    view = competition_view()
    pkg = PKG_ROOT / "cpu-a-guide-20261110-v1" / "public"
    for split, data in (("train", view["train"]), ("validation", view["validation"])):
        rows = rows_of(pkg / (split + ".jsonl"))
        result = {
            "rows": len(rows),
            "row_count_match": len(rows) == len(data["y_names"]),
            "label_match": all(r["answer"] == name for r, name in zip(rows, data["y_names"])),
            "id_match": all(r["meta"]["source_batch"] == b and r["meta"]["source_index"] == i
                            for r, b, i in zip(rows, data["groups"], data["line_index"])),
        }
        mine_x = data["X"]
        theirs_x = np.asarray([r["inputs"]["features"] for r in rows])
        ok, maxdiff, stats = compare("A." + split, mine_x, theirs_x)
        result["features"] = {"max_abs_diff": maxdiff, **stats}
        result["aligned"] = bool(ok and result["row_count_match"] and result["label_match"] and result["id_match"])
        report["A"][split] = result


def check_b(report):
    import xjtu_sy

    pkg = PKG_ROOT / "cpu-b-rul-20261110-v1" / "public"
    by_bearing = xjtu_sy.load_bearings()          # {"Bearing1_1": {...X,y...}, ...}
    for split in ("train", "validation"):
        rows = rows_of(pkg / (split + ".jsonl"))
        result = {"rows": len(rows), "bearings": {}}
        cursor = {}
        ok_all, label_ok, id_ok = True, True, True
        for r in rows:
            bearing = "%s_%s" % (r["id"].split("_")[1], r["id"].split("_")[2])
            snap = int(r["id"].rsplit("_s", 1)[1])
            cursor[bearing] = cursor.get(bearing, 0) + 1
            data = by_bearing.get(bearing)
            if data is None or snap > len(data["y"]):
                id_ok = False
                continue
            mine = data["X"][snap - 1]
            theirs = np.asarray(list(r["inputs"]["features"]["horizontal"].values())
                                + list(r["inputs"]["features"]["vertical"].values()))
            ok, maxdiff, _ = compare("B", mine, theirs)
            label_ok = label_ok and abs(data["y"][snap - 1] - float(r["answer"])) <= 1e-9
            id_ok = id_ok and (data["groups"][snap - 1] == bearing)
            entry = result["bearings"].setdefault(bearing, {"rows": 0, "beyond_atol": 0, "max_abs_diff": 0.0})
            entry["rows"] += 1
            entry["beyond_atol"] += 0 if ok else 1
            entry["max_abs_diff"] = max(entry["max_abs_diff"], maxdiff)
            ok_all = ok_all and ok
        result["aligned"] = bool(ok_all and label_ok and id_ok)
        result["labels_match"] = label_ok
        result["ids_match"] = id_ok
        report["B"][split] = result


def check_c(report):
    import cmapss

    pkg = PKG_ROOT / "cpu-c-guide-20261110-v1" / "public"
    cache = {}
    for split in ("train", "validation"):
        rows = rows_of(pkg / (split + ".jsonl"))
        result = {"rows": len(rows), "subsets": {}}
        ok_all, label_ok, id_ok = True, True, True
        for r in rows:
            meta = r["meta"]
            subset = meta["source_subset"]
            if subset not in cache:
                cache[subset] = cmapss.load_train(subset)
            data = cache[subset]
            unit, cycle = meta["unit"], meta["cycle"]
            row = data["row_of"][(unit, cycle)]
            mine = data["X"][row]
            theirs = np.asarray(r["inputs"]["settings"] + r["inputs"]["sensors"])
            ok, maxdiff, _ = compare("C", mine, theirs)
            label_ok = label_ok and abs(data["y"][row] - float(r["answer"])) <= 1e-9
            id_ok = id_ok and data["groups"][row] == "%s_u%03d" % (subset, unit)
            entry = result["subsets"].setdefault(subset, {"rows": 0, "beyond_atol": 0, "max_abs_diff": 0.0})
            entry["rows"] += 1
            entry["beyond_atol"] += 0 if ok else 1
            entry["max_abs_diff"] = max(entry["max_abs_diff"], maxdiff)
            ok_all = ok_all and ok
        result["aligned"] = bool(ok_all and label_ok and id_ok)
        result["labels_match"] = label_ok
        result["ids_match"] = id_ok
        report["C"][split] = result


def main():
    targets = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C"]
    report = {"A": {}, "B": {}, "C": {}}
    if "A" in targets:
        check_a(report)
    if "B" in targets:
        check_b(report)
    if "C" in targets:
        check_c(report)
    OUT.mkdir(exist_ok=True)
    (OUT / "data_check.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)),
        encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2,
                     default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    main()
