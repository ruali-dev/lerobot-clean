"""从 AIRS HDF5 抽帧并生成双相机时间戳拼图。

HDF5 内是 JPEG 字节，随机访问解码，无需整段视频。时间相对 alignment 网格 t0。

取帧模式（四选一）：
  --n 12                 全片均匀 12 个时间点（粗览）
  --times 15.3,18,21.5   指定时间点（事件锚定）
  --interval 30 35       区间内按 --fps 密集取帧（细查）
  --fps 2                全片按 fps 取帧

示例：
  python frames.py EP.h5 --out audit/T100 --n 12 --sheet
  python frames.py EP.h5 --out audit/T100 --interval 31 35 --fps 2 --pass-id refine
"""
import argparse
import io
import json
import sys
from pathlib import Path

import h5py
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reference"))
import export_airs as ea  # noqa: E402
from common import write_json_atomic  # noqa: E402

CAM_MAP = {"top": "camera_top_rgb", "wrist": "camera_wrist_rgb"}


def load_font(size):
    for name in ("DejaVuSans-Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def decode(raw, cam_key, idx):
    buf = raw[cam_key]["data"][int(idx)]
    return Image.open(io.BytesIO(bytes(buf))).convert("RGB")


def nearest_idx(ts, abs_ns):
    i = int(np.searchsorted(ts, abs_ns, side="right")) - 1
    return max(0, min(i, len(ts) - 1))


def burn_timestamp(img, text, font):
    d = ImageDraw.Draw(img)
    x, y = 6, 6
    d.text((x, y), text, font=font, fill=(255, 230, 0),
           stroke_width=2, stroke_fill=(0, 0, 0))
    return img


def fit_cell(img, long_side):
    w, h = img.size
    scale = long_side / max(w, h)
    return img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)


def make_sheet(cells_by_cam, times, cam_order, font_small, cell_long=384, gap=6, label_w=70, max_cols=6):
    n = len(times)
    cols = min(max_cols, n)
    rows_per_cam = (n + cols - 1) // cols
    fitted = {c: [fit_cell(im, cell_long) for im in cells_by_cam[c]] for c in cam_order}
    cw = max(im.width for c in cam_order for im in fitted[c])
    ch = max(im.height for c in cam_order for im in fitted[c])
    total_rows = len(cam_order) * rows_per_cam
    W = label_w + cols * cw + gap * (cols + 1)
    H = total_rows * ch + gap * (total_rows + 1) + 16
    sheet = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(sheet)
    y = gap + 12
    for c in cam_order:
        d.text((6, y + ch // 2 - 8), c, font=font_small, fill=(200, 200, 200))
        for r in range(rows_per_cam):
            x = label_w + gap
            for j in range(cols):
                idx = r * cols + j
                if idx >= n:
                    break
                sheet.paste(fitted[c][idx], (x, y))
                d.text((x + 3, y + 3), "%.1fs" % times[idx], font=font_small,
                       fill=(255, 230, 0), stroke_width=1, stroke_fill=(0, 0, 0))
                x += cw + gap
            y += ch + gap
    return sheet


def plan_times(args, dur):
    if args.times:
        ts = [float(x) for x in args.times.split(",")]
        return [t for t in ts if 0 <= t <= dur], "times"
    if args.interval:
        a, b = args.interval
        a, b = max(0.0, a), min(dur, b)
        step = 1.0 / args.fps
        ts, t = [], a
        while t <= b + 1e-6:
            ts.append(round(t, 3))
            t += step
        return ts, "interval"
    if args.fps and not args.n:
        step = 1.0 / args.fps
        ts, t = [], 0.0
        while t <= dur + 1e-6:
            ts.append(round(t, 3))
            t += step
        return ts, "fps"
    n = args.n or 12
    return [round(float(x), 3) for x in np.linspace(0, dur, n)], "uniform"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("h5", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--times", default="")
    ap.add_argument("--interval", nargs=2, type=float, metavar=("T0", "T1"))
    ap.add_argument("--fps", type=float, default=0)
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--cell", type=int, default=384)
    ap.add_argument("--per-sheet", type=int, default=5)
    ap.add_argument("--cols", type=int, default=6, help="overview grid columns")
    ap.add_argument("--cameras", nargs="+", default=["top", "wrist"], choices=list(CAM_MAP))
    ap.add_argument("--pass-id", default="p1")
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "frames").mkdir(exist_ok=True)
    (args.out / "sheets").mkdir(exist_ok=True)

    with h5py.File(args.h5, "r") as raw:
        grid, _, _, _ = ea.alignment(raw)
        t0 = int(grid[0])
        clocks = {c: np.asarray(raw[CAM_MAP[c]]["timestamps"], dtype=np.int64) for c in args.cameras}
        t_end = int(grid[-1])  # 与 metrics 对齐网格同跨度，避免相机/关节流跨度失配
        dur = (t_end - t0) / 1e9
        times, reason = plan_times(args, dur)

        font = load_font(20)
        font_small = load_font(16)
        entries, sheet_paths = [], []
        for k in range(0, len(times), args.per_sheet):
            chunk = times[k:k + args.per_sheet]
            cells = {c: [] for c in args.cameras}
            for t in chunk:
                abs_ns = t0 + int(t * 1e9)
                for cam in args.cameras:
                    ts = clocks[cam]
                    idx = nearest_idx(ts, abs_ns)
                    img = decode(raw, CAM_MAP[cam], idx)
                    fp = args.out / "frames" / ("%s_%05d.jpg" % (cam, idx))
                    img.save(fp, quality=90)
                    actual_t = round(float(int(ts[idx]) - t0) / 1e9, 3)
                    entries.append({"cam": cam, "requested_s": t, "actual_s": actual_t,
                                    "frame_idx": idx, "file": str(fp)})
                    if args.sheet:
                        cells[cam].append(burn_timestamp(img.copy(), "%s %.2fs" % (cam, actual_t), font))
            if args.sheet:
                sheet = make_sheet(cells, chunk, args.cameras, font_small, args.cell, max_cols=args.cols)
                sp = args.out / "sheets" / ("%s_sheet%02d.png" % (args.pass_id, k // args.per_sheet + 1))
                sheet.save(sp)
                sheet_paths.append(str(sp))

    manifest = {"episode": args.h5.name, "pass_id": args.pass_id, "mode": reason,
                "t0_ns": t0, "duration_s": round(dur, 3), "cameras": args.cameras,
                "frames": entries, "sheets": sheet_paths}
    mf = args.out / "frames.json"
    if mf.exists():
        old = json.loads(mf.read_text(encoding="utf-8"))
        seen = {(e["cam"], e["frame_idx"]) for e in old.get("frames", [])}
        old.setdefault("frames", []).extend(e for e in entries if (e["cam"], e["frame_idx"]) not in seen)
        old.setdefault("sheets", []).extend(s for s in sheet_paths if s not in old.get("sheets", []))
        manifest = old
    write_json_atomic(mf, manifest)
    print("RESULT_JSON: " + json.dumps(
        {"pass_id": args.pass_id, "mode": reason, "n_times": len(times),
         "n_frames_saved": len(entries), "sheets": sheet_paths}, ensure_ascii=False))


if __name__ == "__main__":
    main()
