[English](README.md) | 简体中文

# lerobot-clean

**面向机器人模仿学习的 Agent 原生数据治理。**

一个轻量的 **Scripts + Skill** 工具链，在策略微调之前清洗机器人示教——优先支持
LeRobot 风格的 HDF5 片段，并以 AIRS / LiteArm schema 作为示例后端。离线、只读运行：
**无服务、无 WebUI、无数据库、不调用模型 API。** 视觉理解、语义判断与流程调度由
Coding Agent 完成；脚本只产出确定性证据（数值指标、时间戳对齐、抽帧拼图），并把
这些判断汇总为分布、运动聚类与离线报告。

<p align="center">
  <img src="assets/demo.gif" width="520" alt="外卖柜任务上的策略实机 rollout：机械臂打开柜门、伸入柜内、把纸质外卖袋提放到桌面，再关上柜门">
</p>

<p align="center"><em>外卖柜任务上的策略实机 rollout，4 倍速、循环播放——一段策略演示，并非 314 条受审计示教之一。</em></p>

## 工具链产出

![314 条示教运行总览：片段计数、物体类别、任务完整性、相机配置、人员入镜、介入等级与时长直方图](examples/case-study-314/assets/report-overview.png)

![特征分布：开门方式、抓取风格、提取策略、放置、运动质量、来源批次、对齐覆盖率直方图与数值摘要表](examples/case-study-314/assets/report-distributions.png)

![运动聚类：速度-时长散点、五张运动风格卡、高频特征组合与风格×物体热图](examples/case-study-314/assets/report-clusters.png)

*314 条示教运行的矢量 A4 报告之 300 dpi 导出图（英文标注）。*

## Agent 读什么

![单条示教的抽帧总览拼图：顶视相机行与腕部相机行，各抽 12 帧，0 到 40 秒](examples/sheet.jpg)

*唯一获准公开的示教片段：顶视 + 腕部双相机各抽 12 帧——所有语义判断都基于这张拼图写下。*

## 案例：314 条外卖柜示教

对 314 条私有遥操作示教（顶视 + 腕部相机、10 Hz 控制网格）的完整运行：打开外卖柜、
把外卖袋取到桌面、关门。所有数字都来自本仓库脚本加 Agent 判断。

- **完整性** —— 完整完成 291、中途放弃 12、部分完成 7、无法判定 3、失败 1。
- **结果标签可能出错** —— 13 条片段的标签与画面矛盾。
- **结构** —— 24 条残缺（16 仅腕部相机、4 缺控制流、4 时长过短），
  6 条时间轴失配、3 条覆盖率偏低、9 条退化（6 条零运动）。
- **人员入镜 ≠ 人工介入** —— 86 条有人员入镜、190 条无、38 条不确定；
  仅 **9** 条存在真实人手触碰或接管。
- **目录标签 ≠ 物体类别** —— 纸质外卖袋 130、绿色外卖袋 130、其他物体 35、
  其他塑料袋 16、未知 3：同一批次混放道具，类别靠视觉判定。
- **运动风格**（k-means，k=5）—— 流畅·干净型 102、慢速·多次重抓型 68、
  长时·多停顿型 66、短片段型 65、收尾空等型 13。
- **异常** —— 抓空 84 次 / 66 条、滑脱 62/60、掉落 16/16、碰撞 10/10；
  125 条被标记需细查。

硬质量闸门 G1–G11 标记 **314 条中的 95 条**（原因可重叠：操作策略 46、结构 24、
时间轴 24、完整性 23、场景 20、判读置信度 19、标签错位 13、退化 9、人工介入 9、
顶视角遮挡 7、物体类别 3），留下 **219** 条合格候选集。报告只陈述客观事实；
是否纳入训练集由操作者决定。

[`explorer.html`](examples/case-study-314/explorer.html) —— 全部 314 条的交互分析，
离线 · [`report.pdf`](examples/case-study-314/report.pdf) —— 7 页 A4 矢量报告 ·
[`case-study-314/`](examples/case-study-314/) —— profile 与复现步骤。

**原始机器人示教数据集未公开。** 本仓库只发布分析产物；真实画面仅限唯一获准公开的
示例片段。

## 为什么需要它

原始示教批次里混着成功运行与中途放弃的录制、截断的数据流、人工接管、错标的结果和
不一致的操作策略；把它们全部喂给 VLA 微调会教出分布外行为。本工具链让每条片段的
质量**可解释、可审计**——确定性指标、Agent 语义特征、运动聚类与离线报告，
没有黑盒打分器。

## 工作原理

```
episodes/*.h5
   │  build_inventory.py        稳定 uid = 录制时间戳（路径只是可变元数据）
   ▼
work/inventory.json
   │  batch_evidence.py         逐片段数值指标 + 10 Hz 流对齐
   │  probe_h5.py / frames.py   + 抽帧总览拼图（顶视 & 腕部两行）
   │  salvage_partial.py        结构残缺片段的弹性对齐
   ▼
work/scan/<uid>/{metrics.json, sheets/overview_sheet01.png}
   │  prepare_worker_input.py   raw_features.jsonl + JPEG 拼图 + worker 批次
   │  add_timeline.py           画面-控制网格跨度 / 覆盖率特征
   ▼
work/raw_features.jsonl  ──►  CODING AGENT 读拼图，写 work/semantic/<uid>.json
   │                          （物体 / 场景 / 完整性 / 操作 / 异常，
   │                           遵循 SEMANTIC_SCHEMA.md —— raw 与 semantic 分离）
   ▼
   │  aggregate_features.py     联合数据集 + 分布 + 规则组 + k-means 聚类
   │  derive_v11.py             断言级派生特征（如真实人工介入）
   │  select_trainset.py        硬质量闸门 → 合格候选集
   ▼
work/{dataset.jsonl, distributions.json, groups.json, selection.json}
   │  build_html.py             单文件离线 HTML 探索器（筛选 + 图表 + 拼图）
   │  reference/export_airs.py  导出 LeRobot 格式示例
   ▼
审计后的数据集 + 离线报告
```

设计不变量：

- **稳定标识。** `uid` 取自文件名解析出的录制时间戳，而非目录路径；
  重新组织目录不会使审计失效。
- **raw 与 semantic 分离。** 确定性数值 / HDF5 属性存于
  `raw_features.jsonl` / `metrics_flat/`；Agent 视觉推断存于
  `semantic/<uid>.json`，二者从不混放。
- **可断点续跑。** 每个阶段按 uid 跳过已处理的片段。
- **只读。** 源录制文件从不移动或修改。

## 快速开始

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt                # numpy、h5py、Pillow（Python >= 3.9）

python scripts/build_inventory.py /path/to/episodes       # 1. 清单（只读源目录）
python scripts/batch_evidence.py --workers 6              # 2. 确定性证据（可续跑）
python scripts/salvage_partial.py
python scripts/prepare_worker_input.py --batch-size 22    # 3. raw 特征 + worker 输入包
python scripts/add_timeline.py

# 4. AGENT 步骤：读每张拼图，按 SEMANTIC_SCHEMA.md 写 work/semantic/<uid>.json
#    （见 SKILL.md —— 小批次委派给 worker 子代理，raw/semantic 保持分离）

python aggregate_features.py                              # 5. 汇总、派生、筛选
python scripts/derive_v11.py
python scripts/select_trainset.py

python scripts/build_html.py                              # 6. 单文件离线 HTML 探索器
python scripts/build_print_html.py                        # 7. 打印原生 A4 矢量 PDF
```

第 6–7 步的展示内容读自 `config/report_profile.json`
（先 `cp config/report_profile.example.json config/report_profile.json`，再填写
标题 / 标签 / 聚类名）；`build_print_pdf.py` / `build_pdf.py` 无需浏览器。

## 仓库结构

```
scripts/            可复用的流水线 + 分析脚本（路径可移植）
  common.py         RESULT_JSON 契约 + 原子 JSON 写入
  metrics.py        原创 NumPy 运动/QC 指标（速度、空闲、MAD 急动、夹爪）
  build_inventory.py probe_h5.py frames.py batch_evidence.py salvage_partial.py
  prepare_worker_input.py add_timeline.py derive_v11.py select_trainset.py
  build_html.py build_print_html.py build_pdf.py  报告构建器（profile 驱动）
  report_profile.py  report profile 加载器（数据集展示内容）
templates/          通用视觉模板（viz_template.html、print.css）
assets/             README 展示媒体（demo.gif）
reference/          AIRS/LiteArm HDF5 示例后端（export_airs.py、inspect_airs_episode.py）
aggregate_features.py  联合数据集 + 分布 + 聚类
SEMANTIC_SCHEMA.md  Agent 语义标注契约
SKILL.md            Coding Agent 跑完整工作流的说明
config/             tags.example.json + report_profile.example.json（复制后按你的数据集填写）
examples/           一条公开片段：抽帧拼图 + Agent 分析 + 数值指标
examples/case-study-314/  真实 314 条运行：交互 HTML + A4 PDF + profile
docs/development.md 架构、数据契约、扩展到其他后端
docs/report_templates.md  可复用可视化与 A4 报告模板（profile 与 template 分离）
docs/display_glossary.md · docs/viz_content_spec.md  展示措辞与 HTML 范围
third_party/        参考过的项目之许可证
```

`work/`、`audit/` 与完整私有报告均被 **gitignore**；一次真实运行的脱敏公开子集见
[`examples/case-study-314/`](examples/case-study-314/)。

HTML 探索器与 A4 报告可跨数据集复用：通用模板与数据集专属展示内容分离，后者集中在
一份 report profile 中——见 [`docs/report_templates.md`](docs/report_templates.md)。

## 期望的示教数据结构

示例后端（`reference/export_airs.py`）期望相机组（`camera_top_rgb`、
`camera_wrist_rgb`）含 JPEG 编码的 `data` 与 `timestamps` 数组（ns）；
`arm_joint_state` / `ik_joint_commands` 组含 `data` 矩阵与 `columns` JSON 属性；
以及 `termination_reason`、`task_completed`、`recording_valid` 等根属性。
其他 LeRobot 布局只需一个暴露相同 `(timestamps, data, columns)` 契约的小 reader
——见 `docs/development.md`。

## 许可证与署名

Apache-2.0（见 `LICENSE`）。参考过的项目及其许可证列于 `NOTICE` 与 `third_party/`。
`scripts/metrics.py` 为独立实现；未再分发无许可证的 *LeRobot Data Curation* 项目的
任何代码。
