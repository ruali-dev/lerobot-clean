#!/usr/bin/env python3
"""Audit and export successful LiteArm AIRS demonstrations to LeRobot."""

import argparse
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re
import sys

import h5py
import numpy as np
from PIL import Image, ImageOps


CAMERAS = {"camera_top_rgb": "observation.images.scene", "camera_wrist_rgb": "observation.images.wrist"}
ARM = "arm_joint_state"
IK = "ik_joint_commands"
STATE_COLUMNS = tuple(f"feedback_q_{i}_rad" for i in range(1, 9))
ACTION_COLUMNS = tuple(f"joint_q_{i}_rad" for i in range(1, 9))
STREAM_LIMIT_MS = {**dict.fromkeys(CAMERAS, 60), ARM: 60, IK: 100}
FPS = 10
IMAGE_SIZE = 224
MIN_FRAMES = 2 * FPS
EPISODE_NAME = re.compile(r"episode-T(\d+)-\d{8}T\d+Z\.h5")


def stream_times(group):
    stamps = np.asarray(group["timestamps"], dtype=np.int64)
    if stamps.shape != (len(group["data"]),) or not len(stamps) or np.any(np.diff(stamps) <= 0):
        raise ValueError(f"Invalid timestamps in {group.name}")
    return stamps


def vectors(group, columns):
    source = json.loads(group.attrs["columns"])
    data = np.asarray(group["data"], dtype=np.float32)
    values = data[:, [source.index(column) for column in columns]]
    if not np.isfinite(values).all():
        raise ValueError(f"Non-finite control vectors in {group.name}")
    return values


def alignment(raw):
    """Select the most recent timestamp in each stream on a common 10 Hz grid."""
    clocks = {name: stream_times(raw[name]) for name in STREAM_LIMIT_MS}
    for name in CAMERAS:
        if raw[name].attrs.get("encoding", "").lower() != "jpeg":
            raise ValueError(f"Expected JPEG encoding in {name}")
    for name, columns in ((ARM, STATE_COLUMNS), (IK, ACTION_COLUMNS)):
        vectors(raw[name], columns)
    first = max(t[0] for t in clocks.values())
    last = min(t[-1] for t in clocks.values())
    grid = np.arange(first, last + 1, 1_000_000_000 // FPS, dtype=np.int64)
    indices = {name: np.searchsorted(t, grid, side="right") - 1 for name, t in clocks.items()}
    lag_ms = {name: (grid - t[indices[name]]) / 1e6 for name, t in clocks.items()}
    fresh = np.logical_and.reduce([lag_ms[name] <= limit for name, limit in STREAM_LIMIT_MS.items()])
    valid = np.flatnonzero(fresh)
    segments = [segment for segment in np.split(valid, np.flatnonzero(np.diff(valid) != 1) + 1)
                if len(segment)]
    return grid, indices, lag_ms, segments


def inspect_episode(path, episode_id, min_frames=MIN_FRAMES):
    with h5py.File(path, "r") as raw:
        deformable = raw.attrs.get("deformable_objects")
        record = {
            "id": episode_id,
            "source": path.name,
            "session_config_sha256": str(raw.attrs.get("session_config_sha256", "")),
            "termination_reason": str(raw.attrs.get("termination_reason", "")),
            "task_prompt": str(raw.attrs.get("task_prompt", "")),
            "task_structure": str(raw.attrs["task_structure"]) if "task_structure" in raw.attrs else None,
            "deformable_objects": None if deformable is None else bool(deformable),
        }
        if not raw.attrs.get("recording_valid"):
            return record | {"excluded": "invalid_recording"}
        if not raw.attrs.get("task_completed") or record["termination_reason"] != "goal_reached":
            return record | {"excluded": "incomplete_task"}
        if not str(raw.attrs.get("task_prompt", "")).strip():
            return record | {"excluded": "missing_task_prompt"}
        try:
            grid, _, lags, segments = alignment(raw)
        except (KeyError, TypeError, ValueError) as exc:
            return record | {"excluded": str(exc)}
        kept = [rows for rows in segments if len(rows) >= min_frames]
        if not kept:
            return record | {
                "excluded": "no_continuous_segment" if not segments else "segments_too_short",
                "candidate_frames": len(grid),
                "longest_segment_frames": max((len(rows) for rows in segments), default=0),
            }
        return record | {
            "candidate_frames": len(grid),
            "p95_lag_ms": {key: round(float(np.percentile(lag, 95)), 2) for key, lag in lags.items()},
            "segments": [{"first_ns": int(grid[rows[0]]), "last_ns": int(grid[rows[-1]]), "frames": len(rows)}
                         for rows in kept],
        }


def image_frame(group, index):
    with Image.open(BytesIO(bytes(group["data"][index]))) as image:
        if image.format != "JPEG":
            raise ValueError(f"Invalid JPEG payload at {group.name}[{index}]")
        image.draft("RGB", (IMAGE_SIZE, IMAGE_SIZE))
        return np.asarray(ImageOps.pad(image.convert("RGB"), (IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR))


def export(root, output, format_version, records, prompt=None, min_frames=MIN_FRAMES):
    if format_version == "v2.1":
        from lerobot.common.datasets.lerobot_dataset import LeRobotDataset
    else:
        from lerobot.datasets import LeRobotDataset

    rgb = {"dtype": "image", "shape": (IMAGE_SIZE, IMAGE_SIZE, 3), "names": ["height", "width", "channels"]}
    features = {
        **dict.fromkeys(CAMERAS.values(), rgb),
        "observation.state": {"dtype": "float32", "shape": (8,), "names": [*STATE_COLUMNS[:7], "gripper_feedback"]},
        "action": {"dtype": "float32", "shape": (8,), "names": [*ACTION_COLUMNS[:7], "ik_gripper_target_rad"]},
    }
    dataset = LeRobotDataset.create(
        repo_id=f"local/{output.name}", root=output, fps=FPS, robot_type="litearm_zyc",
        features=features, use_videos=False,
    )
    episode_index = 0
    try:
        for record in records:
            if "excluded" in record:
                continue
            with h5py.File(root / record["source"], "r") as raw:
                _, indices, _, all_segments = alignment(raw)
                segments = [rows for rows in all_segments if len(rows) >= min_frames]
                state = vectors(raw[ARM], STATE_COLUMNS)
                action = vectors(raw[IK], ACTION_COLUMNS)
                task = prompt or str(raw.attrs["task_prompt"])
                for rows, span in zip(segments, record["segments"], strict=True):
                    for row in rows:
                        frame = {key: image_frame(raw[name], indices[name][row]) for name, key in CAMERAS.items()}
                        dataset.add_frame(frame | {
                            "observation.state": state[indices[ARM][row]],
                            "action": action[indices[IK][row]],
                            "task": task,
                        })
                    dataset.save_episode()
                    span["dataset_episode_index"] = episode_index
                    episode_index += 1
            print(f"Exported {record['source']}", flush=True)
    finally:
        if format_version == "v3.0":
            dataset.finalize()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--report", type=Path, required=True, help="new JSON audit/traceability manifest")
    parser.add_argument("--output", type=Path, help="new dataset directory; omit for metadata-only audit")
    parser.add_argument("--format", choices=("v2.1", "v3.0"), default="v2.1")
    parser.add_argument("--prompt", help="override the HDF5 task_prompt for every frame (unify phrasing variants)")
    parser.add_argument("--min-segment-frames", type=int, default=MIN_FRAMES,
                        help=f"drop contiguous segments shorter than this (default: {MIN_FRAMES} = 2*FPS)")
    parser.add_argument("--task-structure", choices=("atomic_single", "composite_multistage", "long_horizon"),
                        help="recorded override for the task_structure attr (does not touch the HDF5)")
    parser.add_argument("--deformable-objects", choices=("true", "false"),
                        help="recorded override for the deformable_objects attr (does not touch the HDF5)")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--episode-ids", type=int, nargs="+")
    selection.add_argument("--episode-files", nargs="+", help="select exact source basenames")
    args = parser.parse_args()
    if args.min_segment_frames < 1:
        parser.error("--min-segment-frames must be positive")
    if args.prompt is not None and not args.prompt.strip():
        parser.error("--prompt must not be empty")
    if args.report.exists() or args.report.is_symlink() or (args.output and (args.output.exists() or args.output.is_symlink())):
        parser.error("Use new paths for the report and dataset")
    if args.output and args.output.resolve().is_relative_to(args.source.resolve()):
        parser.error("Write the derived dataset outside the raw data tree")
    if args.report.resolve().is_relative_to(args.source.resolve()):
        parser.error("Write the manifest outside the raw data tree")

    files = sorted((int(m[1]), path) for path in args.source.glob("*.h5") if (m := EPISODE_NAME.fullmatch(path.name)))
    if not files:
        parser.error(f"No AIRS episodes found under {args.source}")
    if args.episode_ids:
        ids = Counter(i for i, _ in files)
        if any(ids[i] != 1 for i in args.episode_ids):
            parser.error("Selected IDs must exist and be unique; use --episode-files for repeated IDs")
        files = [(i, path) for i, path in files if i in args.episode_ids]
    if args.episode_files:
        if not set(args.episode_files) <= {path.name for _, path in files}:
            parser.error("Each --episode-files entry must match a source basename")
        files = [(i, path) for i, path in files if path.name in args.episode_files]
    records = [inspect_episode(path, i, args.min_segment_frames) for i, path in files]
    eligible = [r for r in records if "excluded" not in r]

    def single(values):
        values = {value for value in values if value is not None}
        return next(iter(values)) if len(values) == 1 else None

    prompt_values = {r["task_prompt"] for r in records}
    structure_values = {r["task_structure"] for r in records if r["task_structure"]}
    deformable_values = {r["deformable_objects"] for r in records if r["deformable_objects"] is not None}
    effective_prompt = args.prompt or single(prompt_values)
    effective_structure = args.task_structure or single(structure_values)
    effective_deformable = (args.deformable_objects == "true") if args.deformable_objects else single(deformable_values)

    if args.prompt and prompt_values and prompt_values != {args.prompt}:
        print(f"WARNING: --prompt replaces {len(prompt_values)} source prompt(s)", file=sys.stderr)
    if not args.prompt and len(prompt_values) > 1:
        print("WARNING: multiple task prompts in the source dir; export one task per dataset", file=sys.stderr)
    if args.task_structure and structure_values and structure_values != {args.task_structure}:
        print(f"WARNING: task_structure override {sorted(structure_values)} -> {args.task_structure}", file=sys.stderr)
    if args.deformable_objects is not None and deformable_values and deformable_values != {effective_deformable}:
        print(f"WARNING: deformable_objects override {sorted(deformable_values)} -> {effective_deformable}", file=sys.stderr)

    if args.output:
        if not eligible:
            parser.error("No eligible episodes to export")
        export(args.source, args.output, args.format, records,
               prompt=args.prompt, min_frames=args.min_segment_frames)
    report = {
        "fps": FPS,
        "lag_limit_ms": STREAM_LIMIT_MS,
        "min_segment_frames": args.min_segment_frames,
        "dataset_format": args.format if args.output else None,
        "task_prompt": effective_prompt,
        "task_structure": effective_structure,
        "deformable_objects": effective_deformable,
        "episodes": records,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)
        file.write("\n")
    count = sum(len(r["segments"]) for r in eligible)
    frames = sum(segment["frames"] for r in eligible for segment in r["segments"])
    print(f"{len(eligible)}/{len(records)} eligible source episodes; {count} contiguous segments; {frames} frames")


if __name__ == "__main__":
    main()
