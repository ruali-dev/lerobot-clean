---
name: lerobot-clean
description: Clean and curate robot imitation-learning demonstrations (LeRobot-style HDF5) before policy fine-tuning. Use when asked to audit, scan, cluster, filter or select a training set from a batch of robot demo episodes. The Agent does the visual/semantic judgment; scripts produce deterministic evidence only.
---

# Skill: robot demonstration curation

You are a Coding Agent cleaning a batch of robot demonstrations. **No service,
WebUI, database or model-API calls.** You read frame sheets yourself (or via
worker subagents) and write structured semantic judgments. Scripts only compute
deterministic numbers and assemble results.

## Hard rules

1. **Read-only source.** Never move, rename or modify the original recordings.
2. **Stable uid.** Identify every episode by the recording timestamp in its
   filename (`\d{8}T\d+Z`), never by directory path. Paths are mutable metadata.
3. **Separate raw from semantic.** Deterministic metrics/attrs →
   `work/raw_features.jsonl`, `work/metrics_flat/<uid>.json`. Your visual
   inference → `work/semantic/<uid>.json`. Never overwrite raw with inference.
4. **Resumable.** Skip any uid that already has its output. Write atomically;
   create-only writes must not clobber a concurrent worker's result.
5. **Evidence over labels.** `outcome_label` / `task_completed` can be wrong.
   Judge completeness from frames; record `matches_outcome_label`.
6. **Do not trust `gripper_events` as grasp/release timestamps.** Threshold
   crossings lag, miss releases in the hysteresis dead zone, and the first
   open/close pair is often the door, not the grasp. Anchor events on frames.
7. **Human intervention by assertion, not keyword.** "Operator hand in frame"
   (teleop normal) is NOT physical intervention. Only count contact/takeover when
   the record asserts a hand moved the object/cabinet. Negations, suggestions and
   speculation ("可能…", "建议把…作为特征") must not be counted.

## Workflow

Run scripts from the repo root with the project Python (numpy/h5py/Pillow).

1. `python scripts/build_inventory.py <episodes_dir>` → `work/inventory.json`.
2. `python scripts/batch_evidence.py --workers 6` then
   `python scripts/salvage_partial.py` → per-uid `metrics.json` + overview sheet.
3. `python scripts/prepare_worker_input.py --batch-size 22` and
   `python scripts/add_timeline.py` → `raw_features.jsonl` + JPEG sheets + batches.
4. **Semantic scan (the Agent step).** For each episode, read its overview sheet
   (top + wrist rows, ~12 frames) and write `work/semantic/<uid>.json` following
   `SEMANTIC_SCHEMA.md`. Delegate small batches (≈5 episodes) to fresh worker
   subagents; long-lived continued workers overflow context. Verify each JSON
   parses; fall back to lead for stragglers. Keep going until every uid is done.
5. `python aggregate_features.py` → `dataset.jsonl`, `distributions.json`,
   `groups.json` (rule groups + numeric k-means clusters).
6. `python scripts/derive_v11.py` → assertion-level derived features
   (intervention level, extract strategy, door/placement flags) with provenance.
7. `python scripts/select_trainset.py` → hard gates G1–G11, tiers T1/T2/T3,
   train/val split, experiment pools.
8. `python scripts/build_html.py` → single offline HTML explorer.
9. `python scripts/build_print_html.py` → vector A4 PDF report (headless Edge).
   Display content (titles / labels / colours / cluster names / examples) comes from
   `config/report_profile.json` (copy `report_profile.example.json`); the visual
   templates stay generic — see `docs/report_templates.md`.

## Semantic annotation contract

See `SEMANTIC_SCHEMA.md`. Minimum fields: `object{category,color,count}`,
`scene{cabinet_present,object_initial_location,...}`, `initial_state`,
`task{observed_goal,completeness,phases_present,phases_missing,completion_evidence,
matches_outcome_label}`, `operation{grasp_style,door_open_method,regrasp_count,
placement_target,strategy_notes}`, `motion_quality_visual`, `anomalies[]`,
`discoveries`, `confidence`, `needs_refine`.

Write extra observed features as explicit `key=value` tokens inside `discoveries`
(e.g. `human_in_loop=yes | human_hand_on_object=no | extract_strategy=lift |
door_stay_open=true | placement_upright=true | top_occluded=partial`). The
derivation step parses these tokens; free prose alone is under-counted.

## Selection gates (do not change the statistics)

G1 complete · G2 label consistent · G3 dual camera + IK + not partial ·
G4 coverage ≥ 0.80 & not timeline-divergent · G5 non-degenerate ·
G6 no physical intervention · G7 scene matches task · G8 known object ·
G9 consistent strategy (handle_hook + table + valid door method + not drag) ·
G10 top usable · G11 confidence ≥ 0.6.

Tiers: **T1** core (smooth/moderate, regrasp ≤ 2, coverage ≥ 0.95, paper/green,
no physical intervention) · **T2** extended · **T3** review. Report counts and
distributions; never silently drop data — excluded episodes go to experiment
pools with reasons.

## Reporting

Report the funnel (total → gate pool → tiers), per-tier distributions, the
corrected human-intervention count, label mismatches, timeline-repair candidates,
and concrete fine-tune recommendations (prompt unification, norm stats on the
selected pool, re-cut low-coverage segments). Keep raw and semantic artifacts
separate and resumable throughout.