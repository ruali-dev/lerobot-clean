"""补救结构异常 episode（缺顶相机/缺IK/过短），按可用流柔性对齐+出图+指标。

仅处理 scan_index 中非 ok 的 uid。只读源数据。输出与主批次同构的 metrics.json + 总览图，
并附加结构标签 camera_config / has_ik / structural_note。
用法: python salvage_partial.py
"""
import json
import os
import sys
from pathlib import Path

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reference"))
import export_airs as ea  # noqa: E402
import metrics as M  # noqa: E402
import frames as F  # noqa: E402
from common import write_json_atomic  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root (portable)
SCAN = os.path.join(ROOT, "work", "scan")
FPS = 10
CAMS = {"top": "camera_top_rgb", "wrist": "camera_wrist_rgb"}


def flex_alignment(raw, cam_keys, has_ik):
    streams = list(cam_keys) + ["arm_joint_state"] + (["ik_joint_commands"] if has_ik else [])
    limits = {**{c: 60 for c in cam_keys}, "arm_joint_state": 60, "ik_joint_commands": 100}
    clocks = {s: np.asarray(raw[s]["timestamps"], dtype=np.int64) for s in streams}
    first = max(t[0] for t in clocks.values())
    last = min(t[-1] for t in clocks.values())
    grid = np.arange(first, last + 1, 1_000_000_000 // FPS, dtype=np.int64)
    indices = {s: np.searchsorted(t, grid, side="right") - 1 for s, t in clocks.items()}
    lag = {s: (grid - t[indices[s]]) / 1e6 for s, t in clocks.items()}
    fresh = np.logical_and.reduce([lag[s] <= limits[s] for s in streams])
    valid = np.flatnonzero(fresh)
    segs = [seg for seg in np.split(valid, np.flatnonzero(np.diff(valid) != 1) + 1) if len(seg)]
    return grid, indices, lag, segs


def compute_metrics(state, action, fps):
    speed = M.arm_speed(state, fps)
    ref = M.motion_ref(speed)
    spans = M.idle_spans(speed, fps, ref)
    dur = len(state) / fps
    lead, trail = M.idle_lead_trail(spans, dur)
    spikes, thr = M.accel_spikes(state, fps)
    sm = {
        "frames": len(state), "duration_s": round(dur, 2),
        "motion_ref_rad_s": round(ref, 4),
        "idle_lead_s": round(lead, 2), "idle_trail_s": round(trail, 2),
        "end_motion_ratio": round(M.end_motion_ratio(speed, fps, ref), 3),
        "idle_spans": [[round(a, 2), round(b, 2)] for a, b in spans],
        "accel_spikes": [[round(t, 2), round(v, 2)] for t, v in spikes],
        "accel_spike_threshold": round(thr, 2),
        "initial_pose": [round(v, 4) for v in M.initial_pose(state)],
        "final_pose": [round(v, 4) for v in state[-1].tolist()],
    }
    if action is not None:
        gevents, grange = M.gripper_events(action[:, -1], fps)
        pause = M.longest_pause(spans, dur, exempt=[t for t, _ in gevents])
        sm["gripper_events"] = [[round(t, 2), k] for t, k in gevents]
        sm["gripper_raw_range"] = [round(grange[0], 4), round(grange[1], 4)]
        sm["longest_pause_s"] = None if pause is None else [round(pause[0], 2), round(pause[1], 2)]
    else:
        sm["gripper_events"] = []
        sm["gripper_raw_range"] = None
        sm["longest_pause_s"] = None
    return sm


def main():
    idx = json.load(open(os.path.join(ROOT, "work", "scan_index.json"), encoding="utf-8"))
    inv = {r["uid"]: r for r in json.load(open(os.path.join(ROOT, "work", "inventory.json"), encoding="utf-8"))}
    todo = [x["uid"] for x in idx if x["status"] != "ok"]
    font = F.load_font(20)
    font_small = F.load_font(16)
    done = 0
    for uid in todo:
        rec = inv[uid]
        out = os.path.join(SCAN, uid)
        os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
        with h5py.File(rec["path"], "r") as raw:
            present = [c for c in CAMS if CAMS[c] in raw]
            cam_keys = [CAMS[c] for c in present]
            has_ik = "ik_joint_commands" in raw
            has_arm = "arm_joint_state" in raw
            attrs = dict(raw.attrs)
            grid, indices, lag, segs = flex_alignment(raw, cam_keys, has_ik)
            rows = max(segs, key=len) if segs else np.arange(len(grid))
            state = ea.vectors(raw[ea.ARM], ea.STATE_COLUMNS)[indices[ea.ARM][rows]] if has_arm else None
            action = ea.vectors(raw[ea.IK], ea.ACTION_COLUMNS)[indices[ea.IK][rows]] if has_ik else None
            sm = compute_metrics(state, action, FPS) if state is not None else {"frames": len(rows)}
            t0 = int(grid[0])
            clocks = {c: np.asarray(raw[CAMS[c]]["timestamps"], dtype=np.int64) for c in present}
            t_end = min(int(ts[-1]) for ts in clocks.values())
            dur = (t_end - t0) / 1e9
            times = [round(float(x), 3) for x in np.linspace(0, dur, min(12, max(2, len(grid))))]
            cells = {c: [] for c in present}
            for t in times:
                abs_ns = t0 + int(t * 1e9)
                for c in present:
                    ts = clocks[c]
                    i = F.nearest_idx(ts, abs_ns)
                    img = F.decode(raw, CAMS[c], i)
                    at = round(float(int(ts[i]) - t0) / 1e9, 3)
                    cells[c].append(F.burn_timestamp(img.copy(), "%s %.2fs" % (c, at), font))
            sheet = F.make_sheet(cells, times, present, font_small, 384, max_cols=6)
            sheet.save(os.path.join(out, "sheets", "overview_sheet01.png"))
            prev = json.load(open(os.path.join(out, "metrics.json"), encoding="utf-8"))
            note = prev.get("excluded")
            m = {
                "episode": rec["filename"], "source": rec["path"], "dir": rec["tag"],
                "outcome": str(attrs.get("termination_reason", "unknown")),
                "task_completed": bool(attrs.get("task_completed", False)),
                "recording_valid": bool(attrs.get("recording_valid", False)),
                "eligibility": prev.get("eligibility"), "excluded": None,
                "partial": True, "structural_note": note,
                "camera_config": "dual" if len(present) == 2 else ("wrist_only" if present == ["wrist"] else "top_only"),
                "has_ik": has_ik, "cameras_present": present,
                "grid": {"fps": FPS, "points": len(grid), "t0_ns": t0, "span_s": round(dur, 3)},
                "segments": [{"first_ns": int(grid[rows[0]]), "last_ns": int(grid[rows[-1]]),
                              "t0_s": 0.0, "metrics": sm, "flags": []}],
                "main_segment_flags": [],
            }
            write_json_atomic(os.path.join(out, "metrics.json"), m)
        done += 1
        print("salvaged", uid, m["camera_config"], "ik=", has_ik, "frames=", sm.get("frames"), flush=True)
    # update index
    for x in idx:
        if x["uid"] in todo:
            x["status"] = "ok_partial"
            x["has_sheet"] = True
    write_json_atomic(os.path.join(ROOT, "work", "scan_index.json"), idx)
    print("SALVAGE DONE", done)


if __name__ == "__main__":
    main()
