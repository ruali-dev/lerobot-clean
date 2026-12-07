"""批量为每条 episode 生成数值指标 + 粗览拼图（幂等可续跑）。

用法: python batch_evidence.py [--limit N] [--workers K]
输出: work/scan/<uid>/{metrics.json,frames.json,sheets/overview_sheet01.png}
仅依赖工作站本地文件，只读源 HDF5。
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root (portable)
SCRIPTS = os.path.join(ROOT, "scripts")
INV = os.path.join(ROOT, "work", "inventory.json")
SCAN = os.path.join(ROOT, "work", "scan")
PY = sys.executable


def process(rec):
    eid = rec["uid"]
    out = os.path.join(SCAN, eid)
    os.makedirs(out, exist_ok=True)
    metrics = os.path.join(out, "metrics.json")
    sheet = os.path.join(out, "sheets", "overview_sheet01.png")
    status = {"uid": eid, "dir": rec["tag"], "outcome": rec["outcome"]}
    try:
        if not os.path.exists(metrics):
            r = subprocess.run([PY, os.path.join(SCRIPTS, "probe_h5.py"), rec["path"],
                                "--out", out, "--dir", rec["tag"]],
                               capture_output=True, text=True, timeout=300)
            if r.returncode != 0:
                status["status"] = "probe_error"
                status["error"] = r.stderr[-500:]
                return status
        m = json.load(open(metrics, encoding="utf-8"))
        status["excluded"] = bool(m.get("excluded"))
        status["n_frames"] = m["segments"][0]["metrics"]["frames"] if m.get("segments") else 0
        if not os.path.exists(sheet) and not status["excluded"]:
            r = subprocess.run([PY, os.path.join(SCRIPTS, "frames.py"), rec["path"],
                                "--out", out, "--n", "12", "--per-sheet", "12", "--cols", "6",
                                "--sheet", "--pass-id", "overview"],
                               capture_output=True, text=True, timeout=300)
            if r.returncode != 0:
                status["status"] = "frames_error"
                status["error"] = r.stderr[-500:]
                return status
        status["status"] = "ok" if os.path.exists(sheet) else "excluded_no_sheet"
        status["has_sheet"] = os.path.exists(sheet)
    except Exception as e:
        status["status"] = "error"
        status["error"] = str(e)[:500]
    return status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    inv = json.load(open(INV, encoding="utf-8"))
    if args.limit:
        inv = inv[:args.limit]
    os.makedirs(SCAN, exist_ok=True)
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(process, rec): rec for rec in inv}
        for i, fut in enumerate(as_completed(futs), 1):
            results.append(fut.result())
            if i % 25 == 0 or i == len(inv):
                print("progress %d/%d" % (i, len(inv)), flush=True)
    results.sort(key=lambda x: x["uid"])
    json.dump(results, open(os.path.join(ROOT, "work", "scan_index.json"), "w",
                            encoding="utf-8"), ensure_ascii=False, indent=1)
    from collections import Counter
    print("DONE", dict(Counter(r["status"] for r in results)))


if __name__ == "__main__":
    main()
