# Development guide

## Architecture

Two layers, deliberately separated:

- **Deterministic layer (scripts).** Pure NumPy/h5py/Pillow. Reads recordings
  read-only, emits numbers, alignments and frame sheets. No model calls, no
  network, no service. Reproducible and resumable.
- **Judgment layer (Coding Agent).** Reads the frame sheets and writes semantic
  JSON. This is where object identity, task completeness, strategy and anomalies
  are decided. The Agent may delegate batches to worker subagents.

The contract between them is the **frame sheet** + `metrics.json`; the contract
back is `semantic/<uid>.json` (see `SEMANTIC_SCHEMA.md`).

## Module responsibilities

| module | responsibility |
|---|---|
| `scripts/common.py` | `result_json()` (RESULT_JSON stdout contract), atomic JSON write/read |
| `scripts/metrics.py` | original motion/QC metrics: `arm_speed`, `motion_ref`, `idle_spans`, `idle_lead_trail`, `longest_pause`, `end_motion_ratio`, `accel_spikes` (MAD), `gripper_events` (hysteresis), `initial_pose` |
| `scripts/build_inventory.py` | enumerate episodes, dedup by uid, read root attrs, optional `config/tags.json` |
| `scripts/probe_h5.py` | per-episode stream alignment (10 Hz grid), segments, numeric metrics, exclusion flags |
| `scripts/frames.py` | decode JPEG frames, build gridded overview sheet (`--cols/--per-sheet/--sheet/--pass-id`) |
| `scripts/batch_evidence.py` | orchestrate probe+frames over the inventory (ThreadPool, idempotent) |
| `scripts/salvage_partial.py` | flexible alignment for missing camera/IK/too-short episodes; tags `camera_config/has_ik/partial` |
| `scripts/prepare_worker_input.py` | `raw_features.jsonl` + PNG→JPEG sheets + worker batch packs |
| `scripts/add_timeline.py` | camera-vs-grid span, `timeline_scale`, `timeline_divergent`, coverage |
| `aggregate_features.py` | join raw+semantic → `dataset.jsonl`, distributions, rule groups, NumPy k-means clusters |
| `scripts/derive_v11.py` | parse assertion-level `key=value` tokens + guarded text evidence → `features_v11.jsonl` with provenance |
| `scripts/select_trainset.py` | gates G1–G11, tiers T1/T2/T3, stratified split, experiment pools → `selection.json` |
| `scripts/build_html.py` + `templates/viz_template.html` | embed compact JSON + WebP sheets into one offline HTML explorer |
| `scripts/build_print_html.py` / `build_pdf.py` + `templates/print.css` | profile-driven A4 PDF report (vector / raster); see `docs/report_templates.md` |
| `reference/export_airs.py` | sample backend: align + export successful episodes to LeRobot layout |
| `reference/inspect_airs_episode.py` | dump streams/timestamps/attrs without decoding images |

## Data contracts

- `work/inventory.json` — list of `{uid, filename, path, dir, tag, outcome,
  task_completed, recording_valid, prompt, size_mb}`; `path` is mutable metadata.
- `work/scan/<uid>/metrics.json` — `{segments[], grid, excluded, eligibility,
  recording_valid, outcome, ...}`; each segment has `metrics` (frames, duration_s,
  motion_ref_rad_s, idle_*, gripper_events, accel_spikes, initial/final_pose).
- `work/raw_features.jsonl` — one row per uid: deterministic numeric + attrs +
  timeline features. **Never contains Agent inference.**
- `work/semantic/<uid>.json` — Agent inference per `SEMANTIC_SCHEMA.md`.
- `work/metrics_flat/<uid>.json` — flattened metrics used by aggregation.
- `work/dataset.jsonl` — joint raw+semantic row per uid (the analysis table).
- `work/features_v11.jsonl` — `{uid, derived:{field:{v, src, ev}}}`; `src` ∈
  token/text/text_weak/flag/none/derived (provenance).
- `work/selection.json` — `{tiers, split, excluded[], experiment_pools,
  per_episode{failed, quality, intervention, cluster, rule_group}}`.

### Main-segment convention

Numeric metrics use the **largest** segment (max frames), not `segments[0]`.
`coverage_ratio = kept frames / grid points`; `timeline_scale = camera span /
grid span`; `timeline_divergent` when scale > 1.5. A sheet's timestamps are raw
video time and may differ from the aligned numeric segment — always read both.

`longest_pause_s` is **null when there is no interior idle span** (continuous
motion), otherwise a `[start_s, end_s]` interval; the pause **duration is
end − start**. Consumers must use the duration, not treat the interval as a
scalar (a past defect treated intervals as 0). `idle_spans` counts many short
pauses separately — a "many pauses" episode can still have a short longest pause.

`rule_groups`' human-presence dimension is assertion-level three-state
(true / false / unknown) sourced from `features_v11.jsonl`; the legacy naive
keyword flag (which over-counted teleop bystanders) is deprecated for grouping.

## Extending to another LeRobot backend

The pipeline only needs a reader that exposes, per stream, `(timestamps_ns,
data, columns)`. To support a new layout:

1. Write a reader mirroring `reference/export_airs.py`'s `stream_times()` /
   `vectors()` / `alignment()` for your camera/state/action group names.
2. Point `probe_h5.py` / `frames.py` / `salvage_partial.py` at it (camera keys and
   column names are the only schema-specific constants).
3. Keep the 10 Hz grid, the main-segment convention and the uid rule unchanged so
   downstream aggregation/selection stay valid.

`reference/export_airs.py` is a concrete sample for the AIRS/LiteArm schema
(`camera_top_rgb`/`camera_wrist_rgb`, `arm_joint_state`, `ik_joint_commands`,
`feedback_q_i_rad` / `joint_q_i_rad`).

## Dev setup & testing

```bash
pip install -r requirements.txt
python -m py_compile scripts/*.py aggregate_features.py reference/*.py
```

- `metrics.py` was validated by differential testing against the prior internal
  implementation (300 random + edge-case trials, zero divergence). Keep its public
  API stable; `salvage_partial.py` imports it.
- The HTML builder can be smoke-tested headlessly: extract the inline `<script>`
  and the two JSON payloads (`id=payload`, `id=imgs`) from the generated HTML,
  stub `document`/`IntersectionObserver`/`Blob`/`URL`, `eval` the script and
  exercise filters. `node --check` validates syntax.
- Scripts use portable paths (`ROOT` derived from `__file__`); the source dataset
  dir is passed to `build_inventory.py` as argv/env. No server paths are hardcoded.

## Conventions

- Atomic writes via `common.write_json_atomic`; create-only outputs must not
  clobber concurrent workers.
- Stdout machine contract: `RESULT_JSON: {...}` for orchestrators.
- Keep raw and semantic artifacts in separate files; never merge inference into
  raw features.