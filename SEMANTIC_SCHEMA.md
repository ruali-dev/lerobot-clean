# 语义特征 Schema（Agent 视觉推断）v1.0

本阶段目标：为每条 episode 提取**可解释特征**用于聚类/分组与后续对照实验，**不做 keep/drop 裁决**。
原始标注（HDF5 attrs + 数值指标）已单独存于 `raw_features.jsonl`；本文件定义的 `semantic/<uid>.json`
只存 **Agent 通过看图推断的语义标签**，不要重复抄写原始数值。

## 输入（每条 episode）
- 批次包 `work/worker_batches/batch_XX.json` 中的一项：`uid / tag / prompt / outcome_label /
  camera_config / has_ik / partial / structural_note / numeric`。
- 总览图 `work/sheets_flat/<uid>.jpg`：top 相机与 wrist 相机各 12 帧网格，左上角黄色为时间戳(秒)。
  wrist_only 的只有 wrist 行。`numeric` 含时长/夹爪事件时刻/加速度尖峰/初始位姿等，供交叉印证。

## 输出：写到 `work/semantic/<uid>.json`，字段如下（枚举值尽量选最贴近的，无法判断用 unknown）
```json
{
  "uid": "20261130T120240139858Z",
  "schema_version": "1.0",
  "object": {
    "category": "green_takeout_bag | paper_takeout_bag | plastic_bag_other | box | bottle | no_object | other | unknown",
    "color": "green",
    "brand_text": "三餐知味 | null",
    "count": 1,
    "notes": "物体外观/大小/状态补充"
  },
  "scene": {
    "cabinet_present": true,
    "cabinet_door_initial": "closed | open | ajar | no_cabinet | unknown",
    "object_initial_location": "inside_cabinet | on_table | on_counter | held_by_gripper | floor | unknown",
    "background": "black_curtain",
    "clutter": "low | medium | high",
    "viewpoint_notes": "top 俯视斜角; wrist 近景; 视角/遮挡特点"
  },
  "initial_state": {
    "arm_pose": "folded_rest | extended_forward | near_cabinet | raised | unknown",
    "gripper_initial": "open | closed | unknown",
    "object_already_grasped": false
  },
  "task": {
    "observed_goal": "打开柜门取出绿色外卖袋并关门",
    "completeness": "complete | partial | aborted | failed | unclear",
    "phases_present": ["approach","open_door","reach_in","grasp","extract","close_door","place","retract"],
    "phases_missing": ["close_door"],
    "completion_evidence": "看到袋子被完全取出/门关闭的具体时刻与画面依据",
    "matches_outcome_label": true
  },
  "operation": {
    "grasp_style": "handle_hook | side_pinch | top_grasp | envelop | push_slide | none | unknown",
    "door_open_method": "pull_handle | edge_pull | push | none | unknown",
    "regrasp_count": 0,
    "placement_target": "table | counter | inside_cabinet | none | unknown",
    "strategy_notes": "操作策略/手法特点"
  },
  "motion_quality_visual": "smooth | moderate | jerky | hesitant | many_pauses | unknown",
  "anomalies": [
    {"type":"collision | drop | slip | miss_grasp | retry | occlusion | truncation | shake | other",
     "time_s": 18.5, "severity":"info | warn | error", "description":"具体描述"}
  ],
  "discoveries": "自主发现的新特征/值得注意的现象（自由文本）",
  "confidence": 0.85,
  "frames_used": 12,
  "needs_refine": false,
  "refine_reason": null
}
```

## 填写规则
1. **看图判断**：completeness/phases/object/initial_state/operation 必须以总览图为依据；
   `completion_evidence` 给出画面时刻依据。不要仅凭 outcome_label 或 prompt 推断完成度。
2. **交叉印证**：`numeric.gripper_events` 的开合时刻可辅助定位抓取/释放；`accel_spikes_top3`
   提示可能的碰撞/急动时刻，但是否真异常需看图确认（快挥≠碰撞）。
3. **motion_quality_visual** 结合画面流畅度与 numeric（idle/pause/spike）综合判断。
4. **matches_outcome_label**：视觉完成度与 outcome_label(goal_reached/operator_abort) 是否一致；
   不一致时在 discoveries 说明（这是重要发现）。
5. **partial/structural_note**：若 camera_config=wrist_only 或 has_ik=false 或 partial=true，
   在 viewpoint_notes/discoveries 注明证据受限，confidence 酌情降低。
6. **needs_refine**：若 12 帧不足以判断关键异常/完成度，置 true 并写 refine_reason（给出建议细查时间段）。
7. 每条独立判断，不要套模板；发现新特征写进 discoveries（用于后续补充 schema）。
8. 只写该 uid 的 JSON 文件，UTF-8，确保是合法 JSON。
