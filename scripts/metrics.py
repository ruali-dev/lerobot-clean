"""Deterministic motion / QC metrics on (T, D) state-action matrices. Pure NumPy.

Original implementation of standard signal-processing checks: joint speed, idle
segmentation, acceleration outliers (median + k*MAD), and gripper hysteresis.
Consulted references: Argus (Apache-2.0, Pantheon Industries) and LeRobot Data
Curation (unlicensed; no source code redistributed). See NOTICE for attribution.

Convention: the last dimension is the gripper; the remaining dimensions are the arm.
Thresholds are first-pass defaults and should be calibrated per dataset.
"""
import numpy as np


def arm_speed(q, fps):
    """Per-step arm joint speed norm (rad/s); gripper column excluded. Length T."""
    joints = np.asarray(q, dtype=float)[:, :-1]
    if joints.shape[0] < 2:
        return np.zeros(joints.shape[0])
    step = np.linalg.norm(np.diff(joints, axis=0), axis=1) * fps
    return np.append(step, step[-1])


def motion_ref(speed):
    """Episode-local 'moving' reference: median of speeds above half the p90."""
    s = np.asarray(speed, dtype=float)
    if s.size == 0 or float(s.max()) <= 0:
        return 0.0
    p90 = float(np.percentile(s, 90))
    active = s[s > p90 / 2.0]
    return float(np.median(active)) if active.size else p90


def idle_spans(speed, fps, ref, factor=0.05):
    """Contiguous below-threshold spans as (start_s, end_s) pairs."""
    s = np.asarray(speed, dtype=float)
    if ref <= 0:
        return []
    below = s < factor * ref
    spans = []
    start = None
    for i, flag in enumerate(below):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            spans.append((start / fps, i / fps))
            start = None
    if start is not None:
        spans.append((start / fps, len(below) / fps))
    return spans


def idle_lead_trail(spans, dur, eps=0.05):
    """Idle time attached to the very start / very end of the episode."""
    lead = spans[0][1] if spans and spans[0][0] <= eps else 0.0
    trail = dur - spans[-1][0] if spans and spans[-1][1] >= dur - eps else 0.0
    return float(lead), float(trail)


def longest_pause(spans, dur, exempt=(), eps=0.05):
    """Longest interior idle span; spans within +/-1s of exempt times are skipped."""
    best = None
    for a, b in spans:
        if a <= eps or b >= dur - eps:
            continue
        if any(a <= x + 1.0 and b >= x - 1.0 for x in exempt):
            continue
        if best is None or (b - a) > (best[1] - best[0]):
            best = (a, b)
    return best


def end_motion_ratio(speed, fps, ref, tail_s=1.0):
    """Median speed over the last tail_s, normalised by ref. High => cut mid-motion."""
    s = np.asarray(speed, dtype=float)
    if ref <= 0 or s.size == 0:
        return 0.0
    k = max(1, int(tail_s * fps))
    return float(np.median(s[-k:]) / ref)


def accel_spikes(q, fps, k=8.0, top=10):
    """Arm acceleration outliers above median + k*1.4826*MAD.

    Returns ([(t_s, value)] sorted by magnitude desc, threshold).
    """
    joints = np.asarray(q, dtype=float)[:, :-1]
    if joints.shape[0] < 3:
        return [], 0.0
    acc = np.linalg.norm(np.diff(joints, n=2, axis=0), axis=1) * (fps ** 2)
    med = float(np.median(acc))
    mad = float(np.median(np.abs(acc - med))) * 1.4826
    thr = med + k * mad
    hits = np.flatnonzero(acc > thr) + 1
    ranked = sorted(((float(i / fps), float(acc[i - 1])) for i in hits),
                    key=lambda tv: tv[1], reverse=True)
    return ranked[:top], float(thr)


def gripper_events(g, fps, lo=0.4, hi=0.6):
    """Hysteresis open/close transitions on min-max normalised gripper command.

    Returns (events [(t_s, 'open'|'close')], (raw_min, raw_max)).
    Note: threshold crossings are not reliable grasp/release timestamps; verify
    against frames before using them as event anchors.
    """
    cmd = np.asarray(g, dtype=float)
    if cmd.size == 0:
        return [], (0.0, 0.0)
    raw_min, raw_max = float(cmd.min()), float(cmd.max())
    if raw_max - raw_min < 1e-9:
        return [], (raw_min, raw_max)
    norm = (cmd - raw_min) / (raw_max - raw_min)
    opened = bool(norm[0] >= 0.5)
    events = []
    for i, v in enumerate(norm):
        if opened and v < lo:
            opened = False
            events.append((i / fps, "close"))
        elif not opened and v > hi:
            opened = True
            events.append((i / fps, "open"))
    return events, (raw_min, raw_max)


def initial_pose(q, n=5):
    """Mean state vector over the first n frames (all dimensions)."""
    return np.asarray(q, dtype=float)[:n].mean(axis=0).tolist()