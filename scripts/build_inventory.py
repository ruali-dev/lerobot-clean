"""建立全部 episode 清单：稳定 uid 键控，目录路径仅作可变元数据。

uid = 文件名中的录制时间戳 (\\d{8}T\\d+Z)，内禀于录制，不随目录改名变化。
原始标注(attrs/数值)与 Agent 语义标签分开存储；按 uid 断点续扫；只读源数据。
用法: python build_inventory.py <episodes_dir>   (或设 LEROBOT_CLEAN_BASE)
"""
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

import h5py

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root (portable)
# Read-only source dataset dir: argv[1] or env LEROBOT_CLEAN_BASE.
BASE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("LEROBOT_CLEAN_BASE", "")
OUT = os.path.join(ROOT, "work", "inventory.json")
UID_RE = re.compile(r"(\d{8}T\d+Z)")

# Optional task-dir -> short-tag map. Project-specific config lives in config/tags.json
# (gitignored); see config/tags.example.json. Falls back to the directory name.
_tags_path = os.path.join(ROOT, "config", "tags.json")
TAGS = json.load(open(_tags_path, encoding="utf-8")) if os.path.exists(_tags_path) else {}


def make_uid(stem):
    m = UID_RE.search(stem)
    return m.group(1) if m else stem


def main():
    if not BASE or not os.path.isdir(BASE):
        raise SystemExit("usage: python build_inventory.py <episodes_dir>  (or set LEROBOT_CLEAN_BASE)")
    by_uid = {}
    dup = defaultdict(list)
    for d in sorted(os.listdir(BASE)):
        full = os.path.join(BASE, d)
        if not os.path.isdir(full) or d == ".trash":
            continue
        tag = TAGS.get(d, d[:16])
        for p in sorted(glob.glob(os.path.join(full, "*.h5"))):
            stem = os.path.basename(p)[:-3]
            uid = make_uid(stem)
            try:
                with h5py.File(p, "r") as f:
                    outcome = str(f.attrs.get("termination_reason", "")) or "unknown"
                    completed = bool(f.attrs.get("task_completed", False))
                    valid = bool(f.attrs.get("recording_valid", False))
                    prompt_attr = str(f.attrs.get("task_prompt", ""))
            except Exception:
                outcome, completed, valid, prompt_attr = "unknown", False, False, ""
            rec = {
                "uid": uid, "filename": os.path.basename(p), "path": p,
                "dir": d, "tag": tag, "outcome": outcome, "task_completed": completed,
                "recording_valid": valid,
                "prompt": prompt_attr or (d.replace("-", " ") if d != "loose" else None),
                "size_mb": round(os.path.getsize(p) / 1e6, 1),
            }
            if uid in by_uid:
                dup[uid].append(p)
            else:
                by_uid[uid] = rec
    for p in sorted(glob.glob(os.path.join(BASE, "*.h5"))):
        stem = os.path.basename(p)[:-3]
        uid = make_uid(stem)
        if uid in by_uid:
            dup[uid].append(p)
            continue
        try:
            with h5py.File(p, "r") as f:
                outcome = str(f.attrs.get("termination_reason", "")) or "unknown"
        except Exception:
            outcome = "unknown"
        by_uid[uid] = {"uid": uid, "filename": os.path.basename(p), "path": p,
                       "dir": "loose", "tag": "loose", "outcome": outcome,
                       "task_completed": None, "recording_valid": None, "prompt": None,
                       "size_mb": round(os.path.getsize(p) / 1e6, 1)}
    inv = sorted(by_uid.values(), key=lambda r: r["uid"])
    for uid, paths in dup.items():
        by_uid[uid]["duplicate_paths"] = paths
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(inv, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("unique_uid", len(inv), "| duplicate_uids", len(dup))
    print("by_tag", dict(Counter(x["tag"] for x in inv)))
    print("by_outcome", dict(Counter(x["outcome"] for x in inv)))
    if dup:
        print("DUP uids:", list(dup)[:10])


if __name__ == "__main__":
    main()
