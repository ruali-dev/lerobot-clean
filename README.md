English | [简体中文](README_zh.md)

# lerobot-clean

**Agent-native data curation for robot imitation learning.**

A lightweight **Scripts + Skill** toolkit that cleans robot demonstrations before
policy fine-tuning — LeRobot-style HDF5 episodes first, with the AIRS / LiteArm
schema as a sample backend. It runs offline and read-only: **no service, no WebUI,
no database, no model-API calls.** The Coding Agent does the visual understanding,
semantic judgment and orchestration; the scripts only produce deterministic
evidence (numeric metrics, timestamp alignment, frame sheets) and assemble those
judgments into distributions, motion clusters and offline reports.

<p align="center">
  <img src="assets/demo.gif" width="520" alt="Policy rollout on the delivery-cabinet task: the arm opens the cabinet door, reaches in, lifts a paper bag out onto the table and closes the door again">
</p>

<p align="center"><em>Policy rollout on the delivery-cabinet task, 4× speed, looping — a policy demo, not one of the 314 audited demonstrations.</em></p>

## What the toolkit produces

![Overview of the 314-episode run: episode counts, object category, task completeness, camera configuration, person in frame, intervention level and duration histogram](examples/case-study-314/assets/report-overview.png)

![Feature distributions: door opening, grasp style, extract strategy, placement, motion quality, source batch, alignment-coverage histogram and numeric summary table](examples/case-study-314/assets/report-distributions.png)

![Motion clustering: speed-versus-duration scatter, five motion-style cards, top feature combinations and style-by-object heatmap](examples/case-study-314/assets/report-clusters.png)

*300 dpi exports of the vector A4 report from the 314-episode run (English annotation).*

## What the Agent reads

![Overview frame sheet of one demonstration: top-camera row and wrist-camera row, 12 sampled frames each, 0 to 40 seconds](examples/sheet.jpg)

*The one authorized public episode, two cameras (top + wrist), 12 sampled frames each — the sheet every semantic judgment is written from.*

## Case study — 314 delivery-cabinet demonstrations

A full run on 314 private teleoperated episodes (top + wrist cameras, 10 Hz
control grid): open a delivery cabinet, take a takeout bag onto the table, close
the door. Every number comes from this repository's scripts plus Agent judgment.

- **Completeness** — 291 complete, 12 aborted, 7 partial, 3 unclear, 1 failed.
- **Outcome labels can be wrong** — 13 episodes' label contradicts the video.
- **Structure** — 24 incomplete (16 wrist-only, 4 missing IK stream, 4 too short),
  6 timeline-divergent, 3 low coverage, 9 degenerate (6 zero-motion).
- **A person in frame is not an intervention** — someone appears in 86 episodes,
  none in 190, unknown in 38; only **9** involve real physical contact or takeover.
- **Directory tag ≠ object class** — 130 paper bags, 130 green bags, 35 other, 16
  other plastic, 3 unknown: one batch mixes props, so the class is judged visually.
- **Motion styles** (k-means, k=5) — smooth-clean 102, slow multi-regrasp 68,
  long multi-pause 66, short 65, end-idle 13.
- **Anomalies** — miss-grasp 84 events / 66 episodes, slip 62/60, drop 16/16,
  collision 10/10; 125 episodes flagged for a second look.

Hard gates G1–G11 flag **95 of 314** episodes (overlapping reasons: strategy 46, structure
24, timeline 24, completeness 23, scene 20, low confidence 19, label mismatch 13,
degenerate 9, intervention 9, top occlusion 7, object 3), leaving a clean candidate pool
of **219**. Reports stay objective-only; any training-set decision is left to the operator.

[`explorer.html`](examples/case-study-314/explorer.html) — interactive analysis of all 314
episodes, offline · [`report.pdf`](examples/case-study-314/report.pdf) — 7-page A4 vector
report · [`case-study-314/`](examples/case-study-314/) — profile and reproduce steps.

**The raw robot demonstration dataset is not public.** This repository publishes only
analysis products; real footage is limited to the single authorized example episode.

## Why

Raw demonstration batches mix successful runs with aborted recordings, truncated
streams, human takeovers, mislabeled outcomes and inconsistent strategies; feeding
all of them into a VLA fine-tune teaches out-of-distribution behaviour. This toolkit
makes every episode's quality **interpretable and auditable** — deterministic
metrics, Agent semantic features, motion clustering and offline reports, without a
black-box scorer.

## How it works

```
episodes/*.h5
   │  build_inventory.py        stable uid = recording timestamp (path is mutable metadata)
   ▼
work/inventory.json
   │  batch_evidence.py         per-episode numeric metrics + 10 Hz stream alignment
   │  probe_h5.py / frames.py   + overview frame sheet (top & wrist rows)
   │  salvage_partial.py        flexible alignment for structurally broken episodes
   ▼
work/scan/<uid>/{metrics.json, sheets/overview_sheet01.png}
   │  prepare_worker_input.py   raw_features.jsonl + JPEG sheets + worker batches
   │  add_timeline.py           camera-vs-grid span / coverage features
   ▼
work/raw_features.jsonl  ──►  CODING AGENT reads sheets, writes work/semantic/<uid>.json
   │                          (object / scene / completeness / operation / anomalies,
   │                           per SEMANTIC_SCHEMA.md — raw and semantic kept separate)
   ▼
   │  aggregate_features.py     joint dataset + distributions + rule groups + k-means clusters
   │  derive_v11.py             assertion-level derived features (e.g. real human intervention)
   │  select_trainset.py        hard quality gates → clean candidate pool
   ▼
work/{dataset.jsonl, distributions.json, groups.json, selection.json}
   │  build_html.py             single standalone HTML explorer (filters + charts + sheets)
   │  reference/export_airs.py  sample export to LeRobot format
   ▼
audited dataset + offline reports
```

Design invariants:

- **Stable identity.** `uid` is the recording timestamp parsed from the filename,
  not the directory path. Re-organising directories never invalidates an audit.
- **Raw vs semantic separation.** Deterministic numbers/HDF5 attrs live in
  `raw_features.jsonl` / `metrics_flat/`; Agent visual inference lives in
  `semantic/<uid>.json`. They are never mixed.
- **Resumable.** Every stage skips episodes already processed (keyed by uid).
- **Read-only.** Source recordings are never moved or modified.

## Quickstart

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt                # numpy, h5py, Pillow  (Python >= 3.9)

python scripts/build_inventory.py /path/to/episodes       # 1. inventory (read-only source dir)
python scripts/batch_evidence.py --workers 6              # 2. deterministic evidence (resumable)
python scripts/salvage_partial.py
python scripts/prepare_worker_input.py --batch-size 22    # 3. raw features + worker input packs
python scripts/add_timeline.py

# 4. AGENT STEP: read each sheet, write work/semantic/<uid>.json per SEMANTIC_SCHEMA.md
#    (see SKILL.md — delegate small batches to worker subagents, keep raw/semantic separate)

python aggregate_features.py                              # 5. aggregate, derive, select
python scripts/derive_v11.py
python scripts/select_trainset.py

python scripts/build_html.py                              # 6. single offline HTML explorer
python scripts/build_print_html.py                        # 7. print-native A4 vector PDF
```

Steps 6–7 read display content from `config/report_profile.json`
(`cp config/report_profile.example.json config/report_profile.json`, then fill in
titles / labels / cluster names); `build_print_pdf.py` / `build_pdf.py` need no browser.

## Repository layout

```
scripts/            reusable pipeline + analysis scripts (portable paths)
  common.py         RESULT_JSON contract + atomic JSON writes
  metrics.py        original NumPy motion/QC metrics (speed, idle, MAD spikes, gripper)
  build_inventory.py probe_h5.py frames.py batch_evidence.py salvage_partial.py
  prepare_worker_input.py add_timeline.py derive_v11.py select_trainset.py
  build_html.py build_print_html.py build_pdf.py  report builders (profile-driven)
  report_profile.py  report profile loader (dataset display content)
templates/          generic visual templates (viz_template.html, print.css)
assets/             README display media (demo.gif)
reference/          sample AIRS/LiteArm HDF5 backend (export_airs.py, inspect_airs_episode.py)
aggregate_features.py  joint dataset + distributions + clustering
SEMANTIC_SCHEMA.md  the Agent semantic annotation contract
SKILL.md            instructions for a Coding Agent to run the whole workflow
config/             tags.example.json + report_profile.example.json (copy & fill for your dataset)
examples/           one public episode: frame sheet + Agent analysis + numeric metrics
examples/case-study-314/  real 314-episode run: interactive HTML + A4 PDF + profile
docs/development.md architecture, data contracts, extending to other backends
docs/report_templates.md  reusable visualization & A4 report templates (profile vs template)
docs/display_glossary.md · docs/viz_content_spec.md  display wording and HTML scope
third_party/        licenses of consulted reference projects
```

`work/`, `audit/` and the full private reports are **gitignored**; a redacted public
subset of one real run lives in [`examples/case-study-314/`](examples/case-study-314/).

The HTML explorer and the A4 report are reusable across datasets: generic templates
are separated from dataset-specific display content, which lives in one report
profile — see [`docs/report_templates.md`](docs/report_templates.md).

## Expected episode schema

The sample backend (`reference/export_airs.py`) expects camera groups (`camera_top_rgb`,
`camera_wrist_rgb`) with JPEG-encoded `data` and a `timestamps` array (ns);
`arm_joint_state` / `ik_joint_commands` groups with a `data` matrix and a `columns`
JSON attr; and root attrs such as `termination_reason`, `task_completed`,
`recording_valid`. Other LeRobot layouts need only a small reader exposing the same
`(timestamps, data, columns)` contract — see `docs/development.md`.

## License & attribution

Apache-2.0 (see `LICENSE`). Consulted reference projects and their licenses are listed
in `NOTICE` and `third_party/`. `scripts/metrics.py` is an independent implementation;
no code from the unlicensed *LeRobot Data Curation* project is redistributed.
