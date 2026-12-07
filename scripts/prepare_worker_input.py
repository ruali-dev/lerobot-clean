"""汇总原始特征(raw) + 转 JPEG 总览图 + 生成 worker 分批输入包。

raw 与 semantic 分离：本脚本只产出确定性原始特征 raw_features.jsonl。
用法: python prepare_worker_input.py [--batch-size 22]
"""
import argparse
import json
import os
from pathlib import Path

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root (portable)
SCAN = os.path.join(ROOT, "work", "scan")
WORK = os.path.join(ROOT, "work")


def numeric_summary(m):
    segs = m.get("segments", [])
    if not segs:
        return {}
    sm = segs[0]["metrics"]
    return {
        "duration_s": sm.get("duration_s"), "n_frames": sm.get("frames"),
        "motion_ref_rad_s": sm.get("motion_ref_rad_s"),
        "idle_lead_s": sm.get("idle_lead_s"), "idle_trail_s": sm.get("idle_trail_s"),
        "longest_pause_s": sm.get("longest_pause_s"),
        "end_motion_ratio": sm.get("end_motion_ratio"),
        "gripper_events": sm.get("gripper_events", []),
        "accel_spikes_top3": sm.get("accel_spikes", [])[:3],
        "accel_spike_threshold": sm.get("accel_spike_threshold"),
        "initial_pose": sm.get("initial_pose"), "final_pose": sm.get("final_pose"),
        "n_idle_spans": len(sm.get("idle_spans", [])),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=22)
    args = ap.parse_args()
    inv = {r["uid"]: r for r in json.load(open(os.path.join(WORK, "inventory.json"), encoding="utf-8"))}
    idx = json.load(open(os.path.join(WORK, "scan_index.json"), encoding="utf-8"))
    raw_records, packets = [], []
    for x in idx:
        uid = x["uid"]
        mp = os.path.join(SCAN, uid, "metrics.json")
        m = json.load(open(mp, encoding="utf-8"))
        meta = inv[uid]
        png = os.path.join(SCAN, uid, "sheets", "overview_sheet01.png")
        jpg = os.path.join(SCAN, uid, "sheets", "overview.jpg")
        if os.path.exists(png) and not os.path.exists(jpg):
            Image.open(png).convert("RGB").save(jpg, quality=82)
        raw = {
            "uid": uid, "filename": meta["filename"], "tag": meta["tag"], "dir": meta["dir"],
            "prompt": meta["prompt"], "outcome_label": m.get("outcome"),
            "task_completed": m.get("task_completed"), "recording_valid": m.get("recording_valid"),
            "camera_config": m.get("camera_config", "dual"), "has_ik": m.get("has_ik", True),
            "partial": m.get("partial", False), "structural_note": m.get("structural_note"),
            "cameras_present": m.get("cameras_present", ["top", "wrist"]),
            "numeric": numeric_summary(m),
        }
        raw_records.append(raw)
        packets.append({
            "uid": uid, "tag": meta["tag"], "outcome_label": m.get("outcome"),
            "prompt": meta["prompt"], "camera_config": raw["camera_config"],
            "has_ik": raw["has_ik"], "partial": raw["partial"],
            "structural_note": raw["structural_note"],
            "sheet_uid": uid, "numeric": raw["numeric"],
        })
    raw_records.sort(key=lambda r: r["uid"])
    with open(os.path.join(WORK, "raw_features.jsonl"), "w", encoding="utf-8") as f:
        for r in raw_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    bdir = os.path.join(WORK, "worker_batches")
    os.makedirs(bdir, exist_ok=True)
    nb = 0
    for k in range(0, len(packets), args.batch_size):
        nb += 1
        json.dump(packets[k:k + args.batch_size],
                  open(os.path.join(bdir, "batch_%02d.json" % nb), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    print("raw_records", len(raw_records), "| batches", nb, "| batch_size", args.batch_size)
    from collections import Counter
    print("camera_config", dict(Counter(r["camera_config"] for r in raw_records)))
    print("partial", sum(r["partial"] for r in raw_records), "| no_ik", sum(not r["has_ik"] for r in raw_records))


if __name__ == "__main__":
    main()
