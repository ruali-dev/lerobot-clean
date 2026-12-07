# 展示口径 · 统一自然中文 glossary

面向**不了解项目的读者**的 HTML/报告展示文案口径。**只改展示层**：内部字段名、
payload 键、筛选逻辑、统计口径一律不变；原始代码/键可保留在 tooltip 或次级位置。
原则：主展示用自然中文短语，避免 T1/G9/C4/E1 这类内部代号直接面向读者。

> 范围说明：第 1/2/4 节（训练分层、入选条件、对照池）词条**仅供训练集方案文档**
> 使用；HTML 已重定位为数据客观画像，不再展示这些训练决策内容（见
> `docs/viz_content_spec.md`）。其余词条为 HTML 与报告共用。

## 1. 训练分层与集合

| 内部 | 展示 |
|---|---|
| T1 / T1_core | 精选核心集 |
| T2 / T2_extended | 扩展训练集 |
| T3 / T3_review | 待人工复核 |
| X / excluded | 未入选 |
| pool / 通过闸门 | 合格候选集 |
| T1T2 | 建议训练集（核心+扩展） |
| train | 训练子集 |
| val | 验证子集 |
| 闸门 / 闸门漏斗 | 入选条件 / 入选条件漏斗 |
| 出池 | 未入选 |
| 数值簇 | 运动风格 |
| 规则组 | 特征组合 |
| Episode | 示教片段 |
| uid | 片段编号（录制时间戳） |
| 抽帧拼图 | 抽帧总览图 |

## 2. 入选条件（原 G1–G11）

| 内部 | 展示 |
|---|---|
| G1_completeness | 任务完整完成 |
| G2_label_mismatch | 记录标签与画面一致 |
| G3_structure | 双相机与控制流齐全 |
| G4_timeline | 动作与画面时间对齐 |
| G5_degenerate | 非空、非静止片段 |
| G6_intervention | 无人工触碰或接管 |
| G7_scene | 场景与任务设定匹配 |
| G8_object | 物体类别明确 |
| G9_strategy | 操作策略一致 |
| G10_top_occluded | 顶视角画面可用 |
| G11_low_confidence | 判读置信度足够 |

## 3. 运动风格（原数值簇 C0–C4）

| 内部 | 展示 | 依据（质心） |
|---|---|---|
| C0 | 慢速·多次重抓型 | 时长38s、开合事件7.1、绿袋为主 |
| C1 | 长时·多停顿型 | 时长46s、急动6.3、空闲段5.2、纸袋为主 |
| C2 | 短片段型 | 时长27s、含较多失败/中断 |
| C3 | 收尾空等型 | 尾部空闲0.43s、结束仍在动比例低 |
| C4 | 流畅·干净型 | 时长26s、速度参考1.02、急动1.2、几乎全完整 |

## 4. 对照/实验池（原 E1–E8、H）

| 内部 | 展示 |
|---|---|
| E1_wrist_only | 仅腕部相机 · 相机对照 |
| E2_drag_strategy | 拖拽取出 · 策略对照 |
| E3_failure_recovery | 失败/中断 · 恢复训练 |
| E4_timeline_repair | 时间轴待修复 |
| E5_scene_variant | 场景变体（无柜/桌面） |
| E6_label_fix | 标签待校正 |
| E7_physical_intervention | 人工介入 · 污染对照 |
| E8_no_ik | 缺控制流 |
| H_none | 无人入镜组 |
| H_visible | 有人入镜组（遥操作常态） |

## 5. 数值指标

| 内部 | 展示 |
|---|---|
| dur / duration_s | 片段时长（秒） |
| cov / coverage_ratio | 动作-画面对齐覆盖率 |
| mot / motion_ref_rad_s | 运动速度参考（rad/s） |
| rg / regrasp_count | 重抓次数 |
| sp / n_accel_spikes | 急动次数 |
| lp / longest_pause_s | 最长中途停顿（秒）；null=无中途停顿 |
| ts / timeline_scale | 画面/动作时长比 |
| it / idle_trail_s | 收尾空等（秒） |
| nf / n_frames | 帧数 |
| cf / confidence | 判读置信度 |
| nr / needs_refine | 需细查 |

## 6. 类别取值

物体：paper_takeout_bag→纸质外卖袋；green_takeout_bag→绿色外卖袋；
plastic_bag_other→其他塑料袋；other→其他物体；unknown→未知。
完整性：complete→完整完成；aborted→中途放弃；partial→部分完成；
unclear→无法判定；failed→失败。
相机：dual→双相机；wrist_only→仅腕部相机。
介入等级：none→无人工；visible_only→仅人员入镜；unknown→不确定；
suspected→疑似触碰；contact→人手触碰；takeover→人工接管。
人员入镜(human_in_loop)：true→有人员入镜；false→无人员入镜；unknown→不确定。
人手触碰物(human_hand_on_object)：true→人手触碰物体；false→未触碰；
suspected→疑似；unknown→不确定。
开门：edge_pull→拉门边；pull_handle→拉把手；none→无开门；unknown→未知。
抓取：handle_hook→勾提手；side_pinch→侧捏；top_grasp→顶抓；none→无抓取；unknown→未知。
提取：lift→提举取出；drag→拖拽取出；none→无；unknown→未记录。
放置：table→桌面；none→无放置；unknown→未知。
运动质量：smooth→流畅；moderate→中等；hesitant→犹豫；jerky→急动；
many_pauses→多停顿；unknown→未知。
顶视角遮挡：none→无遮挡；minor→轻微；partial→部分；significant→严重；unknown→未知。
门留开/放置直立：true→是；false→否；unknown→未记录。
outcome_label：goal_reached→目标达成；operator_abort→操作员中止。
异常类型：shake→急动；retry→重试；miss_grasp→抓空；slip→滑脱；drop→掉落；
collision→碰撞；occlusion→遮挡；truncation→截断；other→其他。
严重度：info→提示；warn→注意；error→严重。

## 7. 来源批次（tag）

cab_takeout_A→外卖柜批次A；cab_takeout_B→外卖柜批次B；
cab_takeout_C_v2→外卖柜批次C(v2)；cab_green→绿袋批次；loose→散放批次；
pick_delivery_bag→取袋批次；pick_place_close→取放关门批次。
展示为「来源批次：<自然名>」，原始 tag 保留在 tooltip。

## 8. 筛选开关

td/timeline_divergent→时间轴失配；partial→结构残缺；
ml(matches_outcome_label=false)→标签错位；nr/needs_refine→需细查；
noik→缺控制流；wrist→仅腕部相机；drag→拖拽策略；phys→人工介入。

## 9. 布尔与缺失的统一兜底

true→是；false→否；null/undefined/''/None→—；unknown→未知（提取策略/门留开/
放置直立等"未记录"语义的用「未记录」）。任何位置不得出现字面量
undefined/null/None/unknown。