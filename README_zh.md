[English](README.md) | 简体中文

# lerobot-clean

**面向机器人模仿学习的示教数据审计与清洗工具。**

在把遥操作数据送入策略微调（如 VLA 模型）之前，`lerobot-clean` 帮你把每条轨迹的质量盘点清楚。它采用轻量的 **Scripts + Skill** 架构，离线、只读运行：**不启后台服务、不依赖 WebUI 或数据库、不调用任何模型 API**——确定性的运动学计算与抽帧拼图交给 Python 脚本，视觉理解与语义判断交给 Coding Agent，最后汇总为可交互的离线探索器与 A4 矢量报告。

> 优先支持 LeRobot 风格的 HDF5 示教数据，仓库内附带 AIRS / LiteArm 数据格式的完整适配示例。

<p align="center">
  <img src="assets/demo.gif" width="520" alt="外卖柜任务上的策略实机 rollout：机械臂打开柜门、伸入柜内、把纸质外卖袋提放到桌面，再关上柜门">
</p>

<p align="center"><em>外卖柜取袋任务的策略实机演示（4 倍速循环播放，仅作任务场景示意，非受审计的 314 条原始示教）。</em></p>

## 为什么需要这个工具

真实采集的遥操作批次里，往往混着表面看是“成功”、实际会污染训练的脏数据：

- **结果标签与画面矛盾**：底层属性标着 `goal_reached`，画面却并非一次干净的成功完成。
- **相机与动作时间轴失配**：视频流与关节控制流跨度不一致，画面里的动作与低维动作序列对不上。
- **隐性人工介入**：遥操作时操作员入镜很常见，但少数片段存在人手触碰物体或直接接管。
- **文件夹命名不准**：不同批次目录里经常混放多种材质或款型的物体，按文件夹名划分数据会引入混杂。

`lerobot-clean` 不做黑盒打分，而是为每条轨迹提供**可解释、可追溯**的客观指标与视觉语义标签，把“留哪些数据进训练集”的决定权交还给开发者。

## 工作原理与核心设计

```text
episodes/*.h5（原始数据，全程只读）
   │  build_inventory.py        按录制时间戳生成稳定 uid（不依赖目录名）
   ▼
work/inventory.json
   │  batch_evidence.py         计算 0.1 s 统一时间轴上的运动学指标
   │  probe_h5.py / frames.py   生成顶视 + 腕部双视角 12 帧总览拼图
   │  salvage_partial.py        抢救单相机或控制流残缺的片段
   ▼
work/scan/<uid>/{metrics.json, sheets/overview_sheet01.png}
   │  prepare_worker_input.py   打包原始特征与批量看图输入
   │  add_timeline.py           计算相机与控制流的跨度比及覆盖率
   ▼
work/raw_features.jsonl  ──►  CODING AGENT 看拼图，输出 work/semantic/<uid>.json
   │                          （按 SEMANTIC_SCHEMA.md 标注物体、场景、完成度、动作与异常）
   ▼
   │  aggregate_features.py     合并客观指标与语义标签，执行规则分组与 k-means 聚类
   │  derive_v11.py             归纳派生状态标签（如区分“仅人入镜”与“真实动手干预”）
   │  select_trainset.py        应用 11 项硬性质量过滤规则，筛出合格候选集
   ▼
work/{dataset.jsonl, distributions.json, groups.json, selection.json}
   │  build_html.py             生成单文件离线 HTML 交互探索器
   │  build_print_html.py       生成可打印的 A4 矢量 PDF 报告
   ▼
审计结果 + 离线可视化报告
```

四条核心设计原则：

- **时间戳唯一索引**：每条轨迹以文件名解析出的录制时间戳作为唯一标识（uid），重新整理文件夹或修改目录名不会使历史审计失效。
- **客观数据与语义推断分离**：确定性数值与原始 HDF5 属性存放在 `raw_features.jsonl` 和 `metrics_flat/`；视觉判读结果存放在 `semantic/<uid>.json`，二者互不覆盖，调整提示词时无需重跑数值提取。
- **原生支持断点续跑**：每个处理阶段均按 `uid` 自动跳过已完成条目。
- **严格只读**：绝不移动、修改或覆盖任何原始示教文件。

## Agent 看什么 & 工具链产出什么

**1. Agent 的输入：**

脚本会为每条轨迹自动拼接一张双视角总览图（顶视 + 腕部相机各均匀抽取 12 帧，标注时间戳），Agent 对照 `SEMANTIC_SCHEMA.md` 看图即可输出结构化语义判断：

![单条示教的抽帧总览拼图：顶视相机行与腕部相机行，各抽 12 帧，0 到 40 秒](examples/sheet.jpg)

*仓库内唯一获准公开的原始示教抽帧样张（0–40 秒），所有语义标签均基于此类拼图生成。*

**2. 审计完成后生成的离线报告：**

无需启动任何后端服务，直接生成单文件交互网页与可打印的 A4 矢量报告：

![314 条示教运行总览：片段计数、物体类别、任务完整性、相机配置、人员入镜、介入等级与时长直方图](examples/case-study-314/assets/report-overview-zh.png)

![特征分布：开门方式、抓取风格、提取策略、放置、运动质量、来源批次、对齐覆盖率直方图与数值摘要表](examples/case-study-314/assets/report-distributions-zh.png)

![运动聚类：速度-时长散点、五张运动风格卡、高频特征组合与风格×物体热图](examples/case-study-314/assets/report-clusters-zh.png)

*314 条示教实测的矢量 A4 报告之 300 dpi 导出图。*

## 实测案例：314 条外卖柜取袋示教审计

我们在 314 条私有遥操作示教（双相机，画面与动作按 0.1 s 步长统一对齐；任务为“打开外卖柜 → 取出袋子放上桌面 → 关门”）上运行了完整流程，核心盘点结果如下：

- **任务完成度**：完整完成 291 条、中途放弃 12 条、部分完成 7 条、无法判定 3 条、失败 1 条。
- **原始标签错误**：13 条底层标为“成功”的片段与实际画面矛盾。
- **结构与时间轴异常**：24 条结构残缺（16 条仅腕部相机、4 条缺控制流、4 条过短），6 条画面与动作时间轴失配，3 条对齐覆盖率偏低，9 条退化片段（其中 6 条全程零运动）。
- **人员入镜 ≠ 人工介入**：86 条有人员入镜、190 条无、38 条不确定；但真正发生人手触碰物体或接管操作的仅有 **9** 条。
- **目录名与物体不符**：视觉盘点出纸质外卖袋 130 条、绿色外卖袋 130 条、其他物体 35 条、其他塑料袋 16 条、未知 3 条——同一采集批次内常混放不同材质和款型的袋子。
- **五类运动风格（k-means 聚类）**：流畅·干净型（102 条）、慢速·多次重抓型（68 条）、长时·多停顿型（66 条）、短片段型（65 条）、收尾空等型（13 条）。
- **操作异常**：抓空 66 条（84 次）、滑脱 60 条（62 次）、掉落 16 条、碰撞 10 条；另有 125 条标记为需细查。

通过 11 项硬性质量过滤规则（涵盖操作策略异常 46、结构残缺 24、时间轴失配 24、任务未完成 23、场景异常 20、判读置信度低 19、标签错位 13、退化片段 9、人工介入 9、顶视角遮挡 7、物体类别未知 3，单条可命中多项），系统共标出 **95 条**问题片段，留下 **219 条**合格候选集。报告只陈述客观事实；是否纳入训练集由操作者决定。

- 查看离线交互网页：[`examples/case-study-314/explorer.html`](examples/case-study-314/explorer.html)
- 查看 7 页 A4 矢量报告：[`examples/case-study-314/report.pdf`](examples/case-study-314/report.pdf)
- 查看配置与复现说明：[`examples/case-study-314/`](examples/case-study-314/)

> 原始私有示教数据集未公开，仓库仅包含脱敏后的分析产物与一条获准公开的示例片段。

## 快速开始

```bash
# 1. 配置环境（Python >= 3.9）
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt                # 仅需 numpy、h5py、Pillow

# 2. 提取确定性指标与抽帧拼图（只读源目录）
python scripts/build_inventory.py /path/to/episodes
python scripts/batch_evidence.py --workers 6
python scripts/salvage_partial.py
python scripts/prepare_worker_input.py --batch-size 22
python scripts/add_timeline.py

# 3. 视觉语义标注（由 Coding Agent 执行）
#    读取 work/sheets_flat/<uid>.jpg，按 SEMANTIC_SCHEMA.md 写入 work/semantic/<uid>.json
#    完整 Agent 调度规范见 SKILL.md

# 4. 聚合特征、派生标签与质量筛选
python aggregate_features.py
python scripts/derive_v11.py
python scripts/select_trainset.py

# 5. 生成离线可视化报告（先复制并填写 report profile）
cp config/report_profile.example.json config/report_profile.json
python scripts/build_html.py          # 单文件离线 HTML 探索器
python scripts/build_print_html.py    # 打印原生 A4 HTML（Edge 打印即矢量 PDF）
```

`build_print_pdf.py` / `build_pdf.py` 无需浏览器。

## 给 AI Agent 的协作约定

如果你是接管本仓库执行数据清洗或二次开发的 Coding Agent：

1. **入口规范**：先阅读根目录的 [`SKILL.md`](SKILL.md)（完整工作流调度说明）与 [`SEMANTIC_SCHEMA.md`](SEMANTIC_SCHEMA.md)（语义标注字段与枚举契约）。
2. **只读红线**：严禁移动、重命名或修改原始 HDF5 数据目录。
3. **存储隔离**：视觉判读结果只写入 `work/semantic/<uid>.json`，绝对不要修改或覆盖 `work/metrics_flat/<uid>.json` 与 `work/raw_features.jsonl`。
4. **索引准则**：所有调度与去重一律以录制时间戳 `uid` 为准，禁止根据文件夹路径名称推断物体类别。

## 仓库结构

```text
lerobot-clean/
├── SKILL.md                    # Coding Agent 执行完整清洗流水线的操作指南
├── SEMANTIC_SCHEMA.md          # 视觉语义标注的字段定义与判定规范
├── aggregate_features.py       # 合并客观指标与语义结果，执行规则分组与运动聚类
├── scripts/
│   ├── common.py               # JSON 契约与原子写入工具
│   ├── metrics.py              # 运动学与质控指标计算（速度、空闲、MAD 急动、夹爪事件）
│   ├── build_inventory.py      # 扫描 HDF5 目录并建立时间戳 uid 索引
│   ├── probe_h5.py / frames.py # HDF5 结构探测与双视角抽帧拼图
│   ├── batch_evidence.py       # 批量提取确定性数值与拼图（支持断点续跑）
│   ├── salvage_partial.py      # 处理单相机或控制流残缺的片段
│   ├── prepare_worker_input.py # 打包 Agent 批量审阅所需的输入文件
│   ├── add_timeline.py         # 计算相机与控制流的时间跨度比和覆盖率
│   ├── derive_v11.py           # 基于规则归纳派生二值状态标签
│   ├── select_trainset.py      # 应用硬性质量过滤规则，生成合格候选集清单
│   └── build_html.py / build_print_html.py / build_pdf.py / report_profile.py
├── templates/                  # 通用 HTML 与打印排版模板（与具体数据集解耦）
├── assets/                     # README 展示媒体（demo.gif）
├── config/                     # 标签与报告展示配置模板（tags / report_profile）
├── reference/                  # AIRS / LiteArm HDF5 格式读写与 LeRobot 导出示例
├── examples/                   # 1 条公开示例拼图 + 314 条实测脱敏案例报告
└── docs/                       # 架构扩展指南、报告模板说明与字段术语表
```

`work/`、`audit/` 与完整私有报告均被 **gitignore**；公开的是脱敏分析产物（见 [`examples/case-study-314/`](examples/case-study-314/)）。HTML 探索器与 A4 报告可跨数据集复用：通用模板与数据集展示内容（report profile）分离，见 [`docs/report_templates.md`](docs/report_templates.md)。

## 接入其他数据格式

仓库默认以 AIRS / LiteArm HDF5 结构作为示例后端（见 `reference/export_airs.py`）：相机组（`camera_top_rgb`、`camera_wrist_rgb`）含 JPEG 编码的 `data` 与纳秒 `timestamps`；关节/指令组（`arm_joint_state`、`ik_joint_commands`）含 `data` 矩阵与 `columns` JSON 属性；以及 `termination_reason`、`task_completed`、`recording_valid` 等根属性。如需接入其他 LeRobot 数据布局，只需编写一个暴露相同 `(timestamps, data, columns)` 接口的轻量读取器，详见 [`docs/development.md`](docs/development.md)。

## 许可证与致谢

本项目基于 Apache-2.0 协议开源（见 `LICENSE`）。开发过程中参考的开源项目及其许可证声明见 `NOTICE` 与 `third_party/`；其中 `scripts/metrics.py` 为完全独立实现，未再分发无许可证的 *LeRobot Data Curation* 项目的任何代码。
