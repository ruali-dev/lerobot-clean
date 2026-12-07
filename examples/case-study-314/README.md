# Case study — 314 delivery-cabinet demonstrations

A real end-to-end run of lerobot-clean on a private batch of **314 teleoperated
demonstrations** (AIRS / LiteArm HDF5 backend): open a delivery cabinet, take a
takeout bag out onto the table, close the door. Top + wrist cameras, 10 Hz
control grid. Every number below comes from the scripts in this repository plus
Coding-Agent visual judgment — no service, no model API, no database.

## Artifacts

| file | what it is |
|---|---|
| [`explorer.html`](explorer.html) | the complete interactive analysis of all 314 episodes (0.7 MB): filters, scatter, distributions, rule groups, motion clusters, per-episode evidence. Open directly in a browser, fully offline |
| [`report.pdf`](report.pdf) | 7-page A4 vector report (print-native HTML → headless Edge): overview, distributions, correlations, clusters, quality issues, worked example, methods |
| [`report_profile.json`](report_profile.json) | the filled report profile that produced both reports |
| [`redact_frames.js`](redact_frames.js) | post-processing that limits embedded raw frame sheets to authorized uids |
| [`assets/`](assets/) | screenshots of the explorer and report pages |

**The raw robot demonstration dataset is not public.** This repository publishes
only analysis products: numeric and semantic evidence for all 314 episodes is
included, but real footage is limited to the single authorized example episode
(`20261125T121706688545Z`, see [`../`](../)). Other episodes open with their
numeric/semantic evidence and no frame sheet; the full-frame explorer stays
private.

## Pipeline as run

```bash
python scripts/build_inventory.py /path/to/episodes     # 314 uids = recording timestamps
python scripts/batch_evidence.py --workers 6            # numeric metrics + stream alignment
python scripts/salvage_partial.py                       # flexible alignment for broken streams
python scripts/prepare_worker_input.py --batch-size 22  # raw_features.jsonl + JPEG sheets
python scripts/add_timeline.py                          # camera-vs-grid span / coverage
# AGENT STEP: worker subagents read each sheet in small batches and write
# work/semantic/<uid>.json per SEMANTIC_SCHEMA.md (314 judgments, raw kept separate)
python aggregate_features.py                            # distributions + rule groups + k-means
python scripts/derive_v11.py                            # assertion-level derived features
python scripts/select_trainset.py                       # hard quality gates -> clean pool
python scripts/build_html.py                            # interactive explorer
python scripts/build_print_html.py                      # A4 vector PDF
```

## What the analysis found

- **Completeness** — 291 complete, 12 aborted, 7 partial, 3 unclear, 1 failed.
- **Labels lie sometimes** — 13 episodes' outcome label contradicts the video.
- **Structure** — 24 incomplete episodes (16 wrist-only, 4 missing IK stream,
  4 too short); 6 timeline-divergent (camera span / grid span > 1.5); 3 low
  coverage; 9 degenerate (6 zero-motion).
- **Humans ≠ intervention** — a person appears in frame in 86 episodes, none in
  190, unknown in 38; only **9** involve real physical intervention. The
  assertion-level three-state is kept separate from the intervention level.
- **Tag ≠ object class** — 130 paper bags, 130 green bags, 35 other, 16 other
  plastic, 3 unknown; one batch mixes props, so object class must be judged
  visually, never inferred from the directory name.
- **Motion styles** (k-means, k=5) — slow multi-regrasp 68, long-pause 66,
  short 65, end-idle 13, smooth-clean 102.
- **Semantic anomalies** — miss-grasp 84 events / 66 episodes, slip 62/60,
  drop 16/16, collision 10/10; 125 episodes flagged for a second look.

## Audit outcome

Hard gates G1–G11 flag 95 of 314 episodes (overlapping reasons: strategy 46,
structure 24, timeline 24, completeness 23, scene 20, low confidence 19, label
mismatch 13, degenerate 9, intervention 9, top occlusion 7, object 3), leaving a
clean candidate pool of 219. The reports stay objective-only
(`docs/viz_content_spec.md`); any training-set decision is left to the operator.

## Reports

![episode counts, category distributions and duration histogram](assets/report-overview.png)

![operation distributions, alignment coverage and numeric summary](assets/report-distributions.png)

![complete motion clustering: scatter, five style cards, feature combinations, style-object heatmap](assets/report-clusters.png)

All figures are 300 dpi exports of the vector A4 report (English annotation),
cropped to the content — no browser screenshots.

## Reproduce

```bash
cp examples/case-study-314/report_profile.json config/report_profile.json
python scripts/build_html.py          # full explorer (all frame sheets) at repo root
node examples/case-study-314/redact_frames.js explorer.html \
     examples/case-study-314/explorer.html 20261125T121706688545Z
python scripts/build_print_html.py    # examples_auto=false -> 7 pages, report.pdf
```

`examples_auto: false` makes the report show only the uids listed in
`examples` — the switch used here to keep unpublished episodes' frames out of
the public PDF. See `docs/report_templates.md` for the full profile schema.
