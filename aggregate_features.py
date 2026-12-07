"""聚合 raw + semantic → 联合数据集 + 特征分布 + 可解释分组 + 数值聚类 + 报告。

数值指标取主段(最大帧数)，修正首段误取；coverage_ratio=有效段帧数/网格点数。
用法: python aggregate_features.py
"""
import json
import os
import re
from collections import Counter, defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")


def main_numeric(uid):
    mp = os.path.join(WORK, "metrics_flat", uid + ".json")
    if not os.path.exists(mp):
        return {}, 0, 0
    m = json.load(open(mp, encoding="utf-8"))
    segs = m.get("segments", [])
    grid_pts = m.get("grid", {}).get("points") or 0
    if not segs:
        return {}, 0, grid_pts
    main = max(segs, key=lambda s: s["metrics"].get("frames", 0))
    sm = main["metrics"]
    kept = sum(s["metrics"].get("frames", 0) for s in segs)
    cov = round(kept / grid_pts, 3) if grid_pts else None
    num = {
        "duration_s": sm.get("duration_s"), "n_frames": sm.get("frames"),
        "motion_ref_rad_s": sm.get("motion_ref_rad_s"),
        "idle_lead_s": sm.get("idle_lead_s"), "idle_trail_s": sm.get("idle_trail_s"),
        "longest_pause_s": sm.get("longest_pause_s"),
        "end_motion_ratio": sm.get("end_motion_ratio"),
        "n_gripper_events": len(sm.get("gripper_events", [])),
        "n_accel_spikes": len(sm.get("accel_spikes", [])),
        "max_accel_spike": max((v for _, v in sm.get("accel_spikes", [])), default=0),
        "n_idle_spans": len(sm.get("idle_spans", [])),
        "initial_pose_j4": (sm.get("initial_pose") or [None] * 8)[3],
        "coverage_ratio": cov, "n_segments": len(segs),
    }
    return num, len(segs), grid_pts


def _flat(v):
    if isinstance(v, dict):
        return " ".join(str(x) for x in v.values())
    return str(v) if v is not None else ""


def parse_flags(s):
    disc = s.get("discoveries")
    exp = disc if isinstance(disc, dict) else {}
    text = _flat(disc) + " " + _flat((s.get("scene", {}) or {}).get("viewpoint_notes")) + " " + \
        " ".join(_flat(a.get("description")) for a in (s.get("anomalies") or []) if isinstance(a, dict))
    low = text.lower()

    def explicit(name, default=None):
        v = exp.get(name, s.get(name))
        if isinstance(v, bool):
            return v
        if isinstance(v, str) and v.lower() in ("true", "false", "是", "否", "有", "无", "yes", "no"):
            return v.lower() in ("true", "是", "有", "yes")
        m = re.search(name + r"[:：\s]*(true|false|是|否|有|无|yes|no)", text, re.I)
        if not m:
            return default
        return m.group(1).lower() in ("true", "是", "有", "yes")

    human = explicit("human_in_loop")
    if human is None:
        human = any(k in text for k in ["人手", "人体", "操作员", "人工", "接管", "手按", "手掌", "手指", "上身", "举着手机"]) \
            or any(k in low for k in ["human", "operator"])
    top_occ = explicit("top_occluded")
    if top_occ is None:
        top_occ = any(k in text for k in ["top 被", "top被", "遮挡 top", "手机遮挡", "挡在 top", "top 相机被"])
    setup = explicit("scene_setup_valid", True)
    if setup is None:
        setup = not any(k in text for k in ["布景错误", "scene_setup_valid=false", "起始袋已在桌面"])
    extract = "none"
    if re.search(r"extract_strategy[:：\s]*lift|吊出|悬空", text):
        extract = "lift"
    elif re.search(r"extract_strategy[:：\s]*drag|拖出|贴桌", text):
        extract = "drag"
    door_stay = explicit("door_stay_open")
    upright = explicit("placement_upright")
    return {"human_in_loop": bool(human), "top_occluded": bool(top_occ),
            "scene_setup_valid": bool(setup), "extract_strategy": extract,
            "door_stay_open": door_stay, "placement_upright": upright}


def g(s, path, default="unknown"):
    cur = s
    for k in path.split("."):
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k, default)
    return cur if cur is not None else default


CAT_FIELDS = ["object.category", "scene.cabinet_door_initial", "scene.object_initial_location",
              "scene.clutter", "initial_state.arm_pose", "task.completeness",
              "operation.grasp_style", "operation.door_open_method", "operation.placement_target",
              "motion_quality_visual"]


def load():
    raw = {json.loads(l)["uid"]: json.loads(l) for l in open(os.path.join(WORK, "raw_features.jsonl"), encoding="utf-8")}
    sem = {}
    sdir = os.path.join(WORK, "semantic")
    for fn in os.listdir(sdir):
        if fn.endswith(".json"):
            try:
                s = json.load(open(os.path.join(sdir, fn), encoding="utf-8"))
                sem[s.get("uid", fn[:-5])] = s
            except Exception as e:
                print("BAD", fn, e)
    combined = []
    for uid, r in raw.items():
        s = sem.get(uid)
        num, nseg, gpts = main_numeric(uid)
        rec = {
            "uid": uid, "tag": r["tag"], "dir": r["dir"], "prompt": r["prompt"],
            "outcome_label": r["outcome_label"], "camera_config": r["camera_config"],
            "has_ik": r["has_ik"], "partial": r["partial"],
            "timeline_scale": r.get("timeline_scale"), "timeline_divergent": r.get("timeline_divergent"),
            "real_camera_duration_s": r.get("real_camera_duration_s"),
            "numeric": num, "has_semantic": s is not None,
        }
        if s:
            rec["semantic"] = s
            rec["flags"] = parse_flags(s)
            rec["completeness"] = g(s, "task.completeness")
            rec["object_category"] = g(s, "object.category")
            rec["matches_outcome_label"] = g(s, "task.matches_outcome_label", None)
            rec["needs_refine"] = s.get("needs_refine", False)
            rec["confidence"] = s.get("confidence")
        combined.append(rec)
    return combined, len(sem)


def distributions(combined):
    sr = [r for r in combined if r["has_semantic"]]
    d = {"n_total": len(combined), "n_semantic": len(sr)}
    d["raw_tag"] = dict(Counter(r["tag"] for r in combined))
    d["raw_outcome"] = dict(Counter(r["outcome_label"] for r in combined))
    d["camera_config"] = dict(Counter(r["camera_config"] for r in combined))
    d["timeline_divergent"] = sum(bool(r["timeline_divergent"]) for r in combined)
    d["partial"] = sum(bool(r["partial"]) for r in combined)
    for f in CAT_FIELDS:
        d[f] = dict(Counter(str(g(r["semantic"], f)) for r in sr))
    d["flags"] = {k: dict(Counter(str(r["flags"][k]) for r in sr)) for k in
                  ["human_in_loop", "top_occluded", "scene_setup_valid", "extract_strategy"]}
    d["matches_outcome_label"] = dict(Counter(str(r["matches_outcome_label"]) for r in sr))
    d["needs_refine"] = sum(bool(r["needs_refine"]) for r in sr)
    at = Counter(a.get("type", "other") for r in sr for a in (r["semantic"].get("anomalies") or []) if isinstance(a, dict))
    d["anomaly_types"] = dict(at)
    d["cross"] = {}
    for a, b in [("object_category", "completeness"), ("object_category", "tag"),
                 ("completeness", "motion_quality_visual"), ("object_category", "camera_config")]:
        get = (lambda r, k: r.get(k)) if a in ("object_category", "completeness", "tag", "camera_config") else (lambda r, k: g(r["semantic"], k))
        ct = Counter((str(r.get(a) if a in r else g(r["semantic"], a)),
                      str(r.get(b) if b in r else g(r["semantic"], b))) for r in sr)
        d["cross"]["%s X %s" % (a, b)] = {"%s | %s" % k: v for k, v in ct.most_common()}
    return d


def rule_groups(combined):
    sr = [r for r in combined if r["has_semantic"]]
    # Assertion-level human presence (three-state). The legacy naive flag over-counted
    # teleop bystanders; prefer features_v11 and fall back only when it is absent.
    hv = {}
    fp = os.path.join(WORK, "features_v11.jsonl")
    if os.path.exists(fp):
        for line in open(fp, encoding="utf-8"):
            if line.strip():
                rr = json.loads(line)
                v = rr.get("derived", {}).get("human_in_loop")
                v = v.get("v") if isinstance(v, dict) else v
                hv[rr["uid"]] = True if v is True else (False if v is False else "unknown")
    groups = defaultdict(list)
    for r in sr:
        h = hv.get(r["uid"], r["flags"]["human_in_loop"])
        key = (r["object_category"], r["completeness"], r["camera_config"], h)
        groups[key].append(r)
    out = []
    for k, ms in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        durs = [m["numeric"]["duration_s"] for m in ms if m["numeric"].get("duration_s")]
        out.append({"group_key": {"object_category": k[0], "completeness": k[1],
                                  "camera_config": k[2], "human_in_loop": k[3]},
                    "n": len(ms), "uids": [m["uid"] for m in ms],
                    "mean_duration_s": round(float(np.mean(durs)), 2) if durs else None,
                    "top_grasp": dict(Counter(g(m["semantic"], "operation.grasp_style") for m in ms).most_common(2)),
                    "top_motion": dict(Counter(g(m["semantic"], "motion_quality_visual") for m in ms).most_common(2))})
    return out


def kmeans(combined, k=5):
    sr = [r for r in combined if r["has_semantic"] and r["numeric"].get("duration_s")]
    keys = ["duration_s", "motion_ref_rad_s", "idle_lead_s", "idle_trail_s", "end_motion_ratio",
            "n_gripper_events", "n_accel_spikes", "n_idle_spans", "coverage_ratio"]
    X = np.array([[r["numeric"].get(kk) or 0 for kk in keys] for r in sr], float)
    if len(X) < k:
        return []
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1
    Z = (X - mu) / sd
    cent = Z[np.random.default_rng(0).choice(len(Z), k, replace=False)]
    for _ in range(60):
        lab = ((Z[:, None, :] - cent[None, :, :]) ** 2).sum(-1).argmin(1)
        new = np.array([Z[lab == j].mean(0) if (lab == j).any() else cent[j] for j in range(k)])
        if np.allclose(new, cent):
            break
        cent = new
    out = []
    for j in range(k):
        idx = np.flatnonzero(lab == j)
        out.append({"cluster": j, "n": len(idx), "uids": [sr[i]["uid"] for i in idx],
                    "centroid": {kk: round(float(cent[j][i] * sd[i] + mu[i]), 3) for i, kk in enumerate(keys)},
                    "completeness": dict(Counter(sr[i]["completeness"] for i in idx)),
                    "object": dict(Counter(sr[i]["object_category"] for i in idx))})
    return out


def main():
    combined, nsem = load()
    with open(os.path.join(WORK, "dataset.jsonl"), "w", encoding="utf-8") as f:
        for r in combined:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    dist = distributions(combined)
    groups = rule_groups(combined)
    cl = kmeans(combined, 5)
    json.dump(dist, open(os.path.join(WORK, "distributions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"rule_groups": groups, "numeric_clusters": cl}, open(os.path.join(WORK, "groups.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("combined", len(combined), "| semantic", nsem, "| rule_groups", len(groups), "| clusters", len(cl))
    print("completeness", dist.get("task.completeness"))
    print("object", dist.get("object.category"))
    print("human_in_loop", dist["flags"]["human_in_loop"])
    for grp in groups[:15]:
        print("  %-70s n=%d" % (json.dumps(grp["group_key"], ensure_ascii=False), grp["n"]))


if __name__ == "__main__":
    main()
