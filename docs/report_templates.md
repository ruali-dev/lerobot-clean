# 可视化与报告模板（可复用）

本仓库把「展示模板」与「数据 / 任务相关描述」分离，使同一套可视化与 A4 报告能力
可用于任意机器人示教数据集，而不必改动模板或绘图代码。

- **展示模板（通用，随仓库发布）**
  - `templates/viz_template.html` —— 独立交互式 HTML 探索器（筛选 / 交叉热图 /
    相关矩阵 / 散点 / 运动聚类 / 质量清单 / 片段浏览）。 vanilla JS + SVG，无框架、无服务。
  - `templates/print.css` —— 打印原生 A4 样式（固定页面盒 + pt 字号 + mm 尺寸 SVG），
    供矢量 PDF 路线使用。
- **绘图 / 组装脚本（通用）** `scripts/build_html.py`、`build_print_html.py`、
  `build_pdf.py`、`build_print_pdf.py` —— 只负责把数据画成图表、拼成页面，不含任何
  数据集专属文案。
- **数据 / 任务描述（每个数据集一份，不发布）** `config/report_profile.json` ——
  标题、任务说明、类别中文标签、物体 / 聚类配色、聚类命名、示例片段、方法与口径、
  质量问题描述等。加载器 `scripts/report_profile.py` 提供通用默认值与回退。

视觉风格（纸白 + 墨黑 + 克制砖红强调）保持不变；切换数据集只改 profile。

## 数据契约（输入）

模板与脚本消费流水线产物（见 README「How it works」）：

| 文件 | 内容 |
| --- | --- |
| `work/dataset.jsonl` | 每片段合并记录（uid / 类别 / 完整性 / 相机 / numeric / semantic …） |
| `work/features_v11.jsonl` | 断言级派生特征（人入镜三态 / 介入等级 / 提取策略 …） |
| `work/groups.json` | 规则组 `rule_groups` + 数值聚类 `numeric_clusters` |
| `work/selection.json` / `selection_summary.json` | 入选 / 划分（HTML 元数据用，可选） |
| `work/sheets_flat/<uid>.jpg` | 抽帧总览图（HTML 内嵌 WebP，PDF 示例页用） |

语义字段 vocabulary 遵循 `SEMANTIC_SCHEMA.md`。示例页的「场景 / 初始状态」措辞亦按该
schema 显示；不同任务若扩展了 schema，可相应调整。

## 报告 profile（`config/report_profile.json`）

复制 `config/report_profile.example.json` 为 `config/report_profile.json`（已 gitignore），
按你的数据集填写。缺省键自动回退到通用默认值，最小 profile 也能运行。

| 键 | 说明 |
| --- | --- |
| `title` / `subtitle` / `task_line` | 报告主标题 / 副标题 / 任务说明行 |
| `html_title` / `running_head` / `footer` | HTML 标题 / 页眉 / 页脚 |
| `out_html` / `out_pdf` | 输出文件名（写在仓库根目录） |
| `labels.<field>` | 字段取值 → 中文显示。含 `object_category`、`completeness`、`camera_config`、`intervention_level`、`human_in_loop`（三态）、`door_open_method`、`grasp_style`、`extract_strategy`、`placement_target`、`motion_quality_visual`、`tag`、`cluster`（键 `C0`…`C4`）、`anomaly_type` |
| `object_colors` | 物体类别 → 十六进制色（散点 / 卡片着色）；为空则用回退调色板 |
| `cluster_colors` | 聚类 `C0`…`C4` → 十六进制色 |
| `examples` | 示例片段 uid 列表；`examples_auto` 为 true 时不足 3 个自动补「干净完整」与「标签错位」各一 |
| `examples_auto` | 默认 true；设为 false 则示例页只展示 `examples` 列出的片段（公开案例只放行授权片段时用） |
| `methods` | 「方法与口径」条目列表，支持占位符 `{n}` `{n_phys}` `{hv_true}` `{lp_max}`（由数据填充） |
| `quality_desc.<id>` | 质量问题描述，支持 `{wrist}` `{noik}` `{short}` `{zero}` |
| `distributions.left/right` | 分布页两栏显示的字段与栏标题（`field` + `label`），可换任务的操作词汇 |

加载顺序：显式路径 → `$LEROBOT_CLEAN_PROFILE` → `config/report_profile.json` →
`config/report_profile.example.json`。

## 生成命令

```bash
# 交互式 HTML（独立单文件，内嵌数据 + WebP 抽帧图）
python scripts/build_html.py

# 矢量 A4 PDF（首选：打印原生布局 + 无头 Edge；需绝对路径）
python scripts/build_print_html.py

# 无浏览器光栅回退（纯 Pillow）
python scripts/build_pdf.py

# 备选：在交互 HTML 副本上注入打印 CSS 再打印
python scripts/build_print_pdf.py
```

无头浏览器自动探测（Windows Edge / PATH 上的 msedge·chromium·chrome），可用
`$LEROBOT_CLEAN_EDGE` 指定。打印命令使用绝对路径 + `--headless=new --no-sandbox
--disable-crash-reporter`（相对路径在本沙箱会以 exit 21 失败）。

## 复用到新数据集

1. 跑完流水线得到 `work/` 产物（inventory → evidence → semantic → aggregate → derive → select）。
2. `cp config/report_profile.example.json config/report_profile.json`，填写标题 / 任务说明 /
   `object_category` 与 `tag` 标签 / 聚类命名与配色 / 示例 uid。
3. 如任务操作词汇不同，调整 `distributions` 与相应 `labels`。
4. 运行上面的生成命令。模板与绘图代码无需改动。

> 私有数据与生成的报告（`work/`、`数据特征可视化-*.html`、`数据特征报告-*.pdf`、
> `config/report_profile.json`）均已 gitignore，不随仓库发布。
