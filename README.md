# lerobot-clean

A lightweight, **Scripts + Skill** toolkit for cleaning robot imitation-learning
demonstrations before policy fine-tuning. First target: LeRobot-style HDF5
episodes (the schema used by AIRS / LiteArm collection is included as a sample
backend).

**There is no service, no WebUI, no database, and no model-API calls.** The
Coding Agent itself does the visual understanding, semantic judgment and
orchestration; the scripts only produce deterministic evidence (numeric metrics,
timestamp alignment, frame sheets) and assemble the Agent's judgments into
distributions, motion clusters and offline visual reports.

![episode counts, category distributions and duration histogram](examples/case-study-314/assets/report-overview.png)

![operation distributions, alignment coverage and numeric summary](examples/case-study-314/assets/report-distributions.png)

*Figures exported at 300 dpi from the A4 report of the 314-episode case study.*

![dual-camera overview sheet of one demonstration](examples/sheet.jpg)

*Method example — one demonstration, two cameras (top + wrist), 12 sampled
frames each: the public example episode, 0–40 s.*

## Why

Raw demonstration batches mix successful runs with aborted recordings, truncated
streams, human takeovers, mislabeled outcomes and inconsistent strategies.
Feeding all of them into a VLA fine-tune teaches out-of-distribution behaviour.
This toolkit makes every episode's quality **interpretable and auditable** —
deterministic metrics, Agent semantic features, motion clustering and offline
visual reports — without a black-box scorer.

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
reference/          sample AIRS/LiteArm HDF5 backend (export_airs.py, inspect_airs_episode.py)
aggregate_features.py  joint dataset + distributions + clustering
SEMANTIC_SCHEMA.md  the Agent semantic annotation contract
SKILL.md            instructions for a Coding Agent to run the whole workflow
config/             tags.example.json + report_profile.example.json (copy & fill for your dataset)
examples/           one frame sheet + its Agent analysis + numeric metrics
examples/case-study-314/  real 314-episode run: interactive HTML + A4 PDF + profile
docs/development.md architecture, data contracts, extending to other backends
docs/display_glossary.md  unified natural-Chinese display wording (reader-facing)
docs/viz_content_spec.md  HTML scope: objective features / quality, not training decisions
docs/report_templates.md  reusable visualization & A4 report templates (profile vs template)
third_party/        licenses of consulted reference projects
```

`work/`, `audit/` and the full private reports are **gitignored**. A redacted
public subset of one real run lives in
[`examples/case-study-314/`](examples/case-study-314/).

## Quickstart

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt              # numpy, h5py, Pillow  (Python >= 3.9)

# 1. inventory (read-only source dir)
python scripts/build_inventory.py /path/to/episodes

# 2. deterministic evidence for every episode (resumable)
python scripts/batch_evidence.py --workers 6
python scripts/salvage_partial.py

# 3. raw features + worker input packs
python scripts/prepare_worker_input.py --batch-size 22
python scripts/add_timeline.py

# 4. AGENT STEP: read each sheet, write work/semantic/<uid>.json per SEMANTIC_SCHEMA.md
#    (see SKILL.md — delegate small batches to worker subagents, keep raw/semantic separate)

# 5. aggregate, derive, select
python aggregate_features.py
python scripts/derive_v11.py
python scripts/select_trainset.py

# 6. visualize (single offline HTML)
#    first: cp config/report_profile.example.json config/report_profile.json
#           and fill in titles / category labels / cluster names for your dataset
python scripts/build_html.py

# 7. print-friendly A4 PDF (print-native layout, headless Edge; absolute paths)
python scripts/build_print_html.py
#    alternatives: build_print_pdf.py (print CSS over a copy of the interactive HTML),
#                  build_pdf.py (no-browser raster fallback)
```

## Visualization & report templates

The HTML explorer and the A4 PDF report are **reusable across datasets**: generic
visual templates (`templates/viz_template.html`, `templates/print.css`) and chart
emitters are separated from all dataset/task-specific display content, which lives
in a single **report profile** (`config/report_profile.json`, gitignored). Switching
datasets means editing the profile (titles, category labels, colours, cluster names,
worked examples, methods wording) — not the templates or the drawing code. The
visual style is preserved; no framework or service is introduced. See
[`docs/report_templates.md`](docs/report_templates.md) for the profile schema and the
reuse workflow.

## Expected episode schema

The sample backend (`reference/export_airs.py`) expects, per HDF5 file:

- camera groups (`camera_top_rgb`, `camera_wrist_rgb`) with JPEG-encoded `data`
  and a `timestamps` array (ns);
- `arm_joint_state` / `ik_joint_commands` groups with a `data` matrix and a
  `columns` JSON attr naming the fields;
- root attrs such as `termination_reason`, `task_completed`, `recording_valid`
  (and optionally `task_prompt`).

Other LeRobot layouts can be supported by writing a small reader that exposes the
same `(timestamps, data, columns)` contract — see `docs/development.md`.

## Example

[`examples/`](examples/) contains one complete demonstration: the overview frame
sheet (`sheet.jpg`), the Agent's semantic analysis (`semantic.json`) and the
deterministic metrics (`metrics.json`). It shows a green takeout bag being taken
out of a cabinet and the door closed — a clean episode that passes every hard gate.

## Case study

[`examples/case-study-314/`](examples/case-study-314/) is a full run on 314
delivery-cabinet demonstrations: completeness and label audit, assertion-level
human presence, Agent semantic features, five motion clusters, and the complete
interactive explorer plus A4 PDF report. **The raw demonstration dataset is not
public** — only analysis products are shown, and real footage is limited to the
one authorized example episode.

![complete motion clustering: scatter, five style cards, feature combinations, style-object heatmap](examples/case-study-314/assets/report-clusters.png)

## License & attribution

Apache-2.0 (see `LICENSE`). Consulted reference projects and their licenses are
listed in `NOTICE` and `third_party/`. `scripts/metrics.py` is an independent
implementation; no code from the unlicensed *LeRobot Data Curation* project is
redistributed.