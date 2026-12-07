# Example episode

For a full-dataset run (314 episodes) with the interactive HTML and A4 PDF
reports, see [`case-study-314/`](case-study-314/).

A single complete demonstration, shown end to end: the deterministic evidence the
scripts produce, and the semantic judgment the Coding Agent writes after reading
the frame sheet.

- **uid** `20261125T121706688545Z` (recording timestamp — the stable identity)
- **object** green takeout bag (三餐知味), 1 count
- **task** open the cabinet door, take the green bag out onto the table, close the door
- **completeness** complete · **outcome label** goal_reached · **matches label** true
- **camera** dual (top + wrist) · **tier** T1 core · **intervention** none

## Files

| file | what it is | produced by |
|---|---|---|
| `sheet.jpg` | overview frame sheet: top row + wrist row, 12 frames each, timestamps 0.0→40.3 s | `frames.py` |
| `metrics.json` | deterministic numeric metrics + 10 Hz stream alignment / segments | `probe_h5.py` |
| `semantic.json` | the Agent's visual/semantic analysis (schema v1.0) | Coding Agent |
| `episode.json` | short summary used to place this episode in the selection | `select_trainset.py` |

## Reading the sheet

Top row (overview): 0 s door closed, table empty → 3.7–7.3 s door pulled open →
14.7–18.3 s arm reaches in → 22 s bag lifted out, hanging from the gripper →
25.6–29.3 s bag standing on the table → 36.6–40.3 s door closed again.

Wrist row: close-up, mostly occluded by the gripper fingers / metal bar; the bag
and door are visible only around 3.7–14.7 s and 22–29 s. This is why the wrist
camera alone is insufficient and `top_occluded` / camera config matter.

## What the Agent concluded (see `semantic.json`)

- `grasp_style=handle_hook`, `door_open_method=edge_pull`, `regrasp_count=1`,
  `placement_target=table`.
- Two `info` anomalies: a fast reach-in acceleration spike (15 s, no collision)
  and a post-placement gripper re-close used to push the door (27.4 s) — **not** a
  grasp failure.
- `discoveries`: the door is closed with an empty gripper (back/side of the jaw),
  so `close_door` need not produce a new gripper-close event; `end_motion_ratio`
  0.969 matches the arm still retracting at 40.3 s.

This episode passes every hard gate and lands in **T1 core**: complete, dual
camera, full timeline coverage, no human intervention, consistent strategy.