#!/usr/bin/env python3
"""Inspect AIRS HDF5 streams and timestamp alignment without decoding images."""

import argparse
from pathlib import Path

import h5py
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("--reference-stream", help="compare other streams to this timestamp series")
    args = parser.parse_args()

    with h5py.File(args.episode, "r") as episode:
        for field in ("task_prompt", "recording_valid", "task_completed", "termination_reason", "session_config_sha256"):
            print(f"{field}: {episode.attrs.get(field, 'missing')}")
        clocks = {}
        for name, group in episode.items():
            if not isinstance(group, h5py.Group) or not {"data", "timestamps"}.issubset(group):
                continue
            data = group["data"]
            timestamps = np.asarray(group["timestamps"], dtype=np.int64)
            print(f"{name}: shape={data.shape}, dtype={data.dtype}, type={group.attrs.get('type', 'missing')}")
            for field in ("columns", "encoding"):
                if field in group.attrs:
                    print(f"  {field}: {group.attrs[field]}")
            if not data.ndim or timestamps.ndim != 1 or not timestamps.size or timestamps.size != data.shape[0]:
                print("  missing or mis-sized timestamps")
                continue
            intervals = np.diff(timestamps)
            if np.any(intervals < 0):
                print("  out-of-order timestamps")
                continue
            if intervals.size:
                median_ms = np.median(intervals) / 1e6
                print(f"  median interval {median_ms:.2f} ms; duplicate timestamps {np.sum(intervals == 0)}")
            clocks[name] = timestamps

        if not clocks:
            parser.error("No streams with valid timestamps found")
        if args.reference_stream:
            if args.reference_stream not in clocks:
                parser.error(f"No valid timestamps for {args.reference_stream}")
            reference = clocks.pop(args.reference_stream)
            for name, timestamps in clocks.items():
                overlap = reference[(reference >= timestamps[0]) & (reference <= timestamps[-1])]
                if not overlap.size:
                    print(f"{name}: no timestamp overlap with {args.reference_stream}")
                    continue
                indices = np.searchsorted(timestamps, overlap, side="left")
                previous = timestamps[np.maximum(indices - 1, 0)]
                offsets = np.minimum(timestamps[indices] - overlap, np.abs(overlap - previous))
                print(f"{name}: {overlap.size}/{reference.size} reference frames in range; "
                      f"nearest offset p50={np.median(offsets) / 1e6:.2f} ms, "
                      f"p95={np.percentile(offsets, 95) / 1e6:.2f} ms")


if __name__ == "__main__":
    main()
