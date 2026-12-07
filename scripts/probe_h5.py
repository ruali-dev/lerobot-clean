"""Probe one AIRS HDF5 episode: outcome attrs + 10fps-grid numeric quality flags.

适配当前 HDF5 格式（group/data 矩阵 + attrs/columns）。复用 export_airs.alignment/vectors。
特征提取阶段不排除 incomplete/abort：任务完整性本身是特征。仅排除 invalid_recording / 无有效段。
只读：不解码图像，不改动源文件。输出 <out>/metrics.json + RESULT_JSON。
"""
import argparse
from pathlib import Path
import sys

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reference"))
import export_airs as ea  # noqa: E402
import metrics as M  # noqa: E402
from common import result_json, write_json_atomic  # noqa: E402

FPS = ea.FPS


def segment_metrics(state, action, fps):
    speed = M.arm_speed(state, fps)
    ref = M.motion_ref(speed)
    spans = M.idle_spans(speed, fps, ref)
    dur = len(state) / fps
    lead, trail = M.idle_lead_trail(spans, dur)
    gevents, grange = M.gripper_events(action[:, -1], fps)
    pause = M.longest_pause(spans, dur, exempt=[t for t, _ in gevents])
    spikes, thr = M.accel_spikes(state, fps)
    return {
        "frames": len(state),
        "duration_s": round(dur, 2),
        "motion_ref_rad_s": round(ref, 4),
        "idle_lead_s": round(lead, 2),
        "idle_trail_s": round(trail, 2),
        "longest_pause_s": None if pause is None else [round(pause[0], 2), round(pause[1], 2)],
        "end_motion_ratio": round(M.end_motion_ratio(speed, fps, ref), 3),
        "idle_spans": [[round(a, 2), round(b, 2)] for a, b in spans],
        "gripper_events": [[round(t, 2), k] for t, k in gevents],
        "gripper_raw_range": [round(grange[0], 4), round(grange[1], 4)],
        "accel_spikes": [[round(t, 2), round(v, 2)] for t, v in spikes],
        "accel_spike_threshold": round(thr, 2),
        "initial_pose": [round(v, 4) for v in M.initial_pose(state)],
        "final_pose": [round(v, 4) for v in state[-1].tolist()],
    }


def build_flags(sm, term):
    flags = []
    if sm["idle_lead_s"] > 1.0:
        flags.append({"kind": "idle_head", "t0": 0.0, "t1": sm["idle_lead_s"], "severity": "warn"})
    if sm["idle_trail_s"] > 1.0:
        flags.append({"kind": "idle_tail", "t0": round(sm["duration_s"] - sm["idle_trail_s"], 2),
                      "t1": sm["duration_s"], "severity": "warn"})
    if sm["longest_pause_s"] and (sm["longest_pause_s"][1] - sm["longest_pause_s"][0]) > 2.0:
        a, b = sm["longest_pause_s"]
        flags.append({"kind": "long_pause", "t0": a, "t1": b, "severity": "warn"})
    if sm["end_motion_ratio"] > 0.5:
        flags.append({"kind": "truncated_suspect", "t0": round(sm["duration_s"] - 1.0, 2),
                      "t1": sm["duration_s"], "severity": "warn"})
    for t, v in sm["accel_spikes"][:5]:
        flags.append({"kind": "action_spike", "t0": round(max(0, t - 0.3), 2),
                      "t1": round(t + 0.3, 2), "severity": "warn", "value": v})
    flags.append({"kind": "initial_pose_review", "t0": 0.0, "t1": 0.5, "severity": "info"})
    return flags


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("h5", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--episode-id", type=int, default=0)
    ap.add_argument("--dir", default="", help="来源目录短名/tag")
    args = ap.parse_args()

    with h5py.File(args.h5, "r") as raw:
        attrs = dict(raw.attrs)
        term = str(attrs.get("termination_reason", ""))
        completed = bool(attrs.get("task_completed", False))
        valid = bool(attrs.get("recording_valid", False))
        record = {
            "id": args.episode_id, "source": args.h5.name,
            "termination_reason": term, "task_completed": completed,
            "recording_valid": valid,
            "task_prompt_attr": str(attrs.get("task_prompt", "")),
            "session_config_sha256": str(attrs.get("session_config_sha256", "")),
        }
        out = {"episode": args.h5.name, "source": str(args.h5), "dir": args.dir,
               "outcome": term or "unknown", "task_completed": completed,
               "recording_valid": valid, "eligibility": record, "excluded": None}

        if not valid:
            out["excluded"] = "invalid_recording"
        else:
            try:
                grid, indices, lag_ms, segments = ea.alignment(raw)
            except (KeyError, TypeError, ValueError) as exc:
                out["excluded"] = "alignment_error: %s" % exc
                grid = None
            if grid is not None:
                state_full = ea.vectors(raw[ea.ARM], ea.STATE_COLUMNS)
                action_full = ea.vectors(raw[ea.IK], ea.ACTION_COLUMNS)
                kept = [s for s in segments if len(s) >= ea.MIN_FRAMES]
                if not kept:
                    out["excluded"] = "no_continuous_segment" if not segments else "segments_too_short"
                    out["longest_segment_frames"] = max((len(s) for s in segments), default=0)
                else:
                    seg_reports = []
                    for rows in kept:
                        st = state_full[indices[ea.ARM][rows]]
                        ac = action_full[indices[ea.IK][rows]]
                        sm = segment_metrics(st, ac, FPS)
                        seg_reports.append({
                            "first_ns": int(grid[rows[0]]), "last_ns": int(grid[rows[-1]]),
                            "t0_s": round(float(grid[rows[0]] - grid[0]) / 1e9, 3),
                            "metrics": sm, "flags": build_flags(sm, term),
                        })
                    out["grid"] = {
                        "fps": FPS, "points": len(grid), "t0_ns": int(grid[0]),
                        "span_s": round(float(grid[-1] - grid[0]) / 1e9, 3),
                        "p95_lag_ms": {k: round(float(np.percentile(v, 95)), 2) for k, v in lag_ms.items()},
                        "segments_kept": len(kept),
                    }
                    out["segments"] = seg_reports
                    main_seg = max(seg_reports, key=lambda s: s["metrics"]["frames"])
                    out["main_segment_flags"] = main_seg["flags"]

    args.out.mkdir(parents=True, exist_ok=True)
    write_json_atomic(args.out / "metrics.json", out)
    result_json({"episode": out["episode"], "outcome": out["outcome"],
                 "excluded": out["excluded"], "segments": len(out.get("segments", [])),
                 "flags": [f["kind"] for f in out.get("main_segment_flags", [])]})


if __name__ == "__main__":
    main()
