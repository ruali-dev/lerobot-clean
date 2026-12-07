English | [简体中文](README_zh.md)

# lerobot-clean

**Audit and clean robot imitation-learning demonstrations before policy fine-tuning.**

Before you feed teleoperation data into a policy fine-tune (a VLA or visuomotor model), `lerobot-clean` helps you inspect what is actually inside each trajectory. It uses a lightweight **Scripts + Skill** architecture and runs offline, read-only: **no background servers, no WebUI, no database, no model-API calls.** Deterministic Python scripts compute kinematic metrics and frame contact sheets; the Coding Agent does the visual inspection and semantic judgment; standalone builders compile everything into an interactive offline HTML explorer and A4 vector reports.

> Built for LeRobot-style HDF5 trajectories first, with a complete sample backend for the AIRS / LiteArm schema.

<p align="center">
  <img src="assets/demo.gif" width="520" alt="Policy rollout on the delivery-cabinet task: the arm opens the cabinet door, reaches in, lifts a paper bag out onto the table and closes the door again">
</p>

<p align="center"><em>4× speed policy rollout on the delivery-cabinet task (shown for task context; not one of the 314 audited episodes).</em></p>

## Why This Exists

Real teleoperation batches mix in dirty data that looks like "success" but degrades policy learning:

- **Mislabeled outcomes**: root attributes say `goal_reached` while the video does not show a clean successful run.
- **Timeline drift**: camera streams and joint control logs span different windows, so visible motions and the low-dimensional state arrays disagree.
- **Hidden human intervention**: operators routinely appear in frame during teleoperation; a few episodes contain real hand contact or takeover.
- **Noisy folder labels**: recording directories often mix object materials and styles, so folder-based dataset splits introduce confounds.

Instead of an opaque quality score, `lerobot-clean` pairs **interpretable, traceable** objective metrics with visual semantic labels per trajectory, leaving the keep-or-drop decision to you.

## How It Works & Core Design

```text
episodes/*.h5 (read-only throughout)
   │  build_inventory.py        Index episodes by recording timestamp (stable uid)
   ▼
work/inventory.json
   │  batch_evidence.py         Kinematic & QC metrics on the unified 0.1 s timeline
   │  probe_h5.py / frames.py   12-frame top + wrist overview contact sheets
   │  salvage_partial.py        Recover single-camera or partial-stream episodes
   ▼
work/scan/<uid>/{metrics.json, sheets/overview_sheet01.png}
   │  prepare_worker_input.py   Package raw features & batched sheet-review inputs
   │  add_timeline.py           Camera-vs-control span ratio & coverage
   ▼
work/raw_features.jsonl  ──►  CODING AGENT inspects sheets → work/semantic/<uid>.json
   │                          (object, scene, completion, actions & anomalies
   │                           per SEMANTIC_SCHEMA.md)
   ▼
   │  aggregate_features.py     Merge metrics + semantics; rule groups & k-means
   │  derive_v11.py             Derive state flags (e.g. in-frame vs. physical intervention)
   │  select_trainset.py        Apply 11 hard quality filters → clean candidate pool
   ▼
work/{dataset.jsonl, distributions.json, groups.json, selection.json}
   │  build_html.py             Single-file offline HTML explorer
   │  build_print_html.py       Print-native A4 vector PDF report
   ▼
Audited dataset + offline reports
```

Four core design rules:

- **Stable UIDs**: every episode is keyed by its recording timestamp parsed from the filename—never by folder path. Reorganizing directories never invalidates an audit.
- **Facts vs. inference separated**: deterministic numbers and HDF5 attributes live in `raw_features.jsonl` and `metrics_flat/`; visual labels live in `semantic/<uid>.json`. Neither overwrites the other, so refining visual prompts never recomputes kinematics.
- **Resumable by default**: every pipeline stage tracks progress by `uid` and skips completed episodes on rerun.
- **Strictly read-only**: source recording directories are never moved, renamed, or modified.

## What the Agent Reads & What the Toolkit Produces

**1. Input to the Coding Agent:**

Scripts render a dual-view contact sheet per episode (12 evenly sampled frames each from the top and wrist cameras, with timestamps). The Agent inspects the sheet against `SEMANTIC_SCHEMA.md` and emits structured JSON annotations:

![Overview frame sheet of one demonstration: top-camera row and wrist-camera row, 12 sampled frames each, 0 to 40 seconds](examples/sheet.jpg)

*The single authorized public demonstration episode (0–40 s); every visual judgment is written from sheets like this.*

**2. Offline reports after the audit:**

No backend service needed: a standalone interactive HTML explorer and print-native A4 vector reports:

![Overview of the 314-episode run: episode counts, object category, task completeness, camera configuration, person in frame, intervention level and duration histogram](examples/case-study-314/assets/report-overview.png)

![Feature distributions: door opening, grasp style, extract strategy, placement, motion quality, source batch, alignment-coverage histogram and numeric summary table](examples/case-study-314/assets/report-distributions.png)

![Motion clustering: speed-versus-duration scatter, five motion-style cards, top feature combinations and style-by-object heatmap](examples/case-study-314/assets/report-clusters.png)

*300 dpi exports of the 314-episode vector A4 report (English annotation).*

## Case Study: Auditing 314 Delivery-Cabinet Demonstrations

We ran the full pipeline on 314 private teleoperated episodes (dual cameras, frames and control streams aligned on a common 0.1 s timeline; task: open a delivery cabinet, place the takeout bag on the table, close the door):

- **Task completion**: 291 complete, 12 aborted, 7 partial, 3 unclear, 1 failed.
- **Mislabeled outcomes**: 13 episodes marked `goal_reached` contradicted the video.
- **Structural & timeline issues**: 24 incomplete streams (16 wrist-only, 4 missing IK stream, 4 too short), 6 timeline mismatches, 3 low alignment-coverage episodes, 9 degenerate clips (6 strictly zero-motion).
- **In-frame operator ≠ intervention**: a person appears in frame in 86 episodes (190 none, 38 unknown), but true physical contact or takeover occurred in only **9**.
- **Folder name ≠ object class**: visual inspection identified 130 paper bags, 130 green bags, 35 other objects, 16 other plastic bags, 3 unknown—single collection batches mixed bag materials and styles.
- **Five motion styles (k-means)**: smooth-clean (102), slow multi-regrasp (68), long multi-pause (66), short (65), end-idle (13).
- **Execution anomalies**: miss-grasp in 66 episodes (84 events), slip in 60 (62 events), drop in 16, collision in 10; 125 episodes flagged for a second look.

Applying 11 hard quality filter rules (overlapping flags: strategy 46, structure 24, timeline 24, completeness 23, scene 20, low confidence 19, label mismatch 13, degenerate 9, physical intervention 9, top occlusion 7, unknown object 3) isolated **95** problematic episodes and left **219** clean candidates. Reports stay objective-only; any training-set decision is left to the operator.

- Interactive offline explorer: [`examples/case-study-314/explorer.html`](examples/case-study-314/explorer.html)
- 7-page A4 vector report: [`examples/case-study-314/report.pdf`](examples/case-study-314/report.pdf)
- Profile & reproduction steps: [`examples/case-study-314/`](examples/case-study-314/)

> The raw private dataset is not published. This repository contains only redacted analysis artifacts and one authorized sample episode.

## Quickstart

```bash
# 1. Environment setup (Python >= 3.9)
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt                # numpy, h5py, Pillow only

# 2. Extract deterministic metrics & contact sheets (read-only on source data)
python scripts/build_inventory.py /path/to/episodes
python scripts/batch_evidence.py --workers 6
python scripts/salvage_partial.py
python scripts/prepare_worker_input.py --batch-size 22
python scripts/add_timeline.py

# 3. Visual semantic annotation (by the Coding Agent)
#    Inspect work/sheets_flat/<uid>.jpg and write work/semantic/<uid>.json per SEMANTIC_SCHEMA.md
#    See SKILL.md for full orchestration instructions

# 4. Aggregate features, derive flags & filter candidates
python aggregate_features.py
python scripts/derive_v11.py
python scripts/select_trainset.py

# 5. Build offline reports (copy & fill the report profile first)
cp config/report_profile.example.json config/report_profile.json
python scripts/build_html.py          # Standalone offline HTML explorer
python scripts/build_print_html.py    # Print-native A4 HTML (Edge prints it to vector PDF)
```

`build_print_pdf.py` / `build_pdf.py` need no browser.

## For AI Agents

If you are a Coding Agent operating in this repository for data cleaning or further development:

1. **Start here**: read [`SKILL.md`](SKILL.md) for full workflow orchestration and [`SEMANTIC_SCHEMA.md`](SEMANTIC_SCHEMA.md) for the exact JSON output contract.
2. **Read-only rule**: never move, rename, or modify files in the source HDF5 episode directory.
3. **Storage isolation**: write visual annotations exclusively to `work/semantic/<uid>.json`; never overwrite `work/metrics_flat/<uid>.json` or `work/raw_features.jsonl`.
4. **UID keying**: always index and deduplicate by recording timestamp `uid`, never infer object class from directory names.

## Repository Layout

```text
lerobot-clean/
├── SKILL.md                    # Instructions for Coding Agents running the full workflow
├── SEMANTIC_SCHEMA.md          # Field definitions and rules for visual annotation
├── aggregate_features.py       # Joins metrics + semantics; rule groups & motion clustering
├── scripts/
│   ├── common.py               # JSON contract & atomic file writes
│   ├── metrics.py              # NumPy kinematic & QC metrics (speed, idle, MAD spikes, gripper)
│   ├── build_inventory.py      # Indexes HDF5 files by recording-timestamp uid
│   ├── probe_h5.py / frames.py # HDF5 inspection & dual-view contact-sheet rendering
│   ├── batch_evidence.py       # Resumable batch extraction of metrics & sheets
│   ├── salvage_partial.py      # Aligns single-camera or structurally incomplete episodes
│   ├── prepare_worker_input.py # Packages inputs for batched Agent sheet review
│   ├── add_timeline.py         # Camera-vs-control span ratios & alignment coverage
│   ├── derive_v11.py           # Rule-based derived boolean flags
│   ├── select_trainset.py      # Hard quality filters → clean candidate pool list
│   └── build_html.py / build_print_html.py / build_pdf.py / report_profile.py
├── templates/                  # Generic HTML & print layout templates (dataset-agnostic)
├── assets/                     # README display media (demo.gif)
├── config/                     # Example tag & report profile configs (tags / report_profile)
├── reference/                  # Sample AIRS / LiteArm HDF5 reader & LeRobot exporter
├── examples/                   # 1 public sample sheet + redacted 314-episode case study
└── docs/                       # Architecture guide, report template docs & display glossary
```

`work/`, `audit/` and the full private reports are **gitignored**; what ships is the redacted analysis subset (see [`examples/case-study-314/`](examples/case-study-314/)). The HTML explorer and A4 report are reusable across datasets: generic templates are separated from dataset-specific display content (the report profile)—see [`docs/report_templates.md`](docs/report_templates.md).

## Supporting Other Dataset Schemas

The sample backend (`reference/export_airs.py`) expects camera groups (`camera_top_rgb`, `camera_wrist_rgb`) with JPEG-encoded `data` and nanosecond `timestamps`; joint/command groups (`arm_joint_state`, `ik_joint_commands`) with a `data` matrix and a `columns` JSON attr; and root attrs such as `termination_reason`, `task_completed`, `recording_valid`. To adapt `lerobot-clean` to another LeRobot layout, implement a lightweight reader exposing the same `(timestamps, data, columns)` contract—see [`docs/development.md`](docs/development.md).

## License & Attribution

Licensed under Apache-2.0 (`LICENSE`). Consulted reference projects and their licenses are listed in `NOTICE` and `third_party/`. `scripts/metrics.py` is an independent clean-room implementation; no code from the unlicensed *LeRobot Data Curation* project is redistributed.
