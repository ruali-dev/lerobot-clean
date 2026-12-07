"""为 raw_features.jsonl 增补确定性时间轴特征（相机/关节流跨度失配）。

timeline_scale = 相机真实跨度 / 对齐网格跨度；>1.5 视为 timeline_divergent（拼接/截断）。
只读源 HDF5。用法: python add_timeline.py
"""
import json
import os

import h5py
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root (portable)
WORK = os.path.join(ROOT, "work")
SCAN = os.path.join(WORK, "scan")
CAMS = ["camera_top_rgb", "camera_wrist_rgb"]


def span(ts):
    return float(ts[-1] - ts[0]) / 1e9 if len(ts) > 1 else 0.0


def main():
    inv = {r["uid"]: r for r in json.load(open(os.path.join(WORK, "inventory.json"), encoding="utf-8"))}
    raws = [json.loads(l) for l in open(os.path.join(WORK, "raw_features.jsonl"), encoding="utf-8")]
    n_div = 0
    for r in raws:
        uid = r["uid"]
        m = json.load(open(os.path.join(SCAN, uid, "metrics.json"), encoding="utf-8"))
        grid_dur = m.get("grid", {}).get("span_s") or (m.get("segments", [{}])[0].get("metrics", {}).get("duration_s"))
        with h5py.File(inv[uid]["path"], "r") as f:
            cam_ts = [np.asarray(f[c]["timestamps"], dtype=np.int64) for c in CAMS if c in f]
            cam_span = (min(int(t[-1]) for t in cam_ts) - max(int(t[0]) for t in cam_ts)) / 1e9 if cam_ts else 0.0
            arm_span = span(np.asarray(f["arm_joint_state"]["timestamps"], dtype=np.int64)) if "arm_joint_state" in f else 0.0
            ik_span = span(np.asarray(f["ik_joint_commands"]["timestamps"], dtype=np.int64)) if "ik_joint_commands" in f else 0.0
        scale = round(cam_span / grid_dur, 3) if grid_dur else None
        r["real_camera_duration_s"] = round(cam_span, 2)
        r["grid_duration_s"] = grid_dur
        r["arm_span_s"] = round(arm_span, 2)
        r["ik_span_s"] = round(ik_span, 2)
        r["timeline_scale"] = scale
        r["timeline_divergent"] = bool(scale and scale > 1.5)
        if r["timeline_divergent"]:
            n_div += 1
    raws.sort(key=lambda r: r["uid"])
    with open(os.path.join(WORK, "raw_features.jsonl"), "w", encoding="utf-8") as f:
        for r in raws:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("augmented", len(raws), "| timeline_divergent", n_div)


if __name__ == "__main__":
    main()
