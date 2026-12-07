#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Report profile loader: separates dataset/task display content from templates.

A profile is a JSON file describing everything dataset-specific that the HTML
explorer and the A4 PDF report show: titles, running head/footer, category label
maps, object/cluster colours, cluster names, worked-example uids, methods bullets
and quality-issue descriptions. The visual templates (templates/) and the chart
emitters stay generic; only the profile changes between datasets.

Resolution order:
  1. explicit path argument
  2. $LEROBOT_CLEAN_PROFILE
  3. config/report_profile.json        (your dataset, gitignored)
  4. config/report_profile.example.json (generic fallback, shipped)

Missing keys fall back to the generic DEFAULT below, so a minimal profile works.
"""
import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Generic, task-agnostic defaults. Category vocabularies follow SEMANTIC_SCHEMA.md;
# object_category / tag / cluster names are dataset-specific and should be set in
# your own profile. {n_phys}/{hv_true}/{lp_max}/{n} are filled from the data.
DEFAULT = {
    "title": "示教片段客观画像",
    "subtitle": "客观特征 · 分布 · 关联 · 运动聚类 · 数据质量",
    "task_line": "稳定 uid（录制时间戳）· 只读分析",
    "html_title": "示教片段 · 客观特征与质量画像",
    "running_head": "示教片段 · 客观特征与质量画像",
    "footer": "lerobot-clean · 数据客观画像",
    "out_html": "数据特征可视化.html",
    "out_pdf": "数据特征报告.pdf",
    "labels": {
        "object_category": {},
        "completeness": {"complete": "完整完成", "aborted": "中途放弃", "partial": "部分完成",
                          "unclear": "无法判定", "failed": "失败"},
        "camera_config": {"dual": "双相机", "wrist_only": "仅腕部相机"},
        "intervention_level": {"none": "无人工", "visible_only": "仅人员入镜", "unknown": "不确定",
                                "suspected": "疑似触碰", "contact": "人手触碰", "takeover": "人工接管"},
        "human_in_loop": {"True": "有人员入镜", "False": "无人员入镜", "unknown": "不确定"},
        "door_open_method": {"edge_pull": "拉门边", "pull_handle": "拉把手", "none": "无开门", "unknown": "未知"},
        "grasp_style": {"handle_hook": "勾提手", "side_pinch": "侧捏", "top_grasp": "顶抓", "none": "无抓取", "unknown": "未知"},
        "extract_strategy": {"lift": "提举取出", "drag": "拖拽取出", "none": "无", "unknown": "未记录"},
        "placement_target": {"table": "桌面", "none": "无放置", "unknown": "未知"},
        "motion_quality_visual": {"smooth": "流畅", "moderate": "中等", "hesitant": "犹豫", "jerky": "急动",
                                   "many_pauses": "多停顿", "unknown": "未知"},
        "tag": {},
        "cluster": {"C0": "运动风格 0", "C1": "运动风格 1", "C2": "运动风格 2", "C3": "运动风格 3", "C4": "运动风格 4"},
        "anomaly_type": {"miss_grasp": "抓空", "slip": "滑脱", "drop": "掉落", "collision": "碰撞",
                          "shake": "急动", "retry": "重试", "occlusion": "遮挡", "truncation": "截断"},
    },
    "object_colors": {},
    "cluster_colors": {"C0": "#f778ba", "C1": "#ffa657", "C2": "#79c0ff", "C3": "#d2a8ff", "C4": "#56d364"},
    "examples": [],
    "examples_auto": True,
    "methods": [
        "稳定标识 uid=录制时间戳；目录路径仅作可变元数据；按 uid 断点续扫；源录制只读。",
        "原始数值/HDF5 attrs 与 Agent 语义推断分离存储，互不覆盖。",
        "10Hz 对齐网格；主段取最大帧数段；覆盖率=有效帧/网格点；时长比=相机跨度/网格跨度。",
        "最长中途停顿 null=无中途停顿；[起,止] 区间长度=止−起（全数据最大 {lp_max}s）。",
        "人工介入按断言级判定（否定/建议/遥操作入镜不计）；物理介入 {n_phys} 条。",
        "运动聚类=主段数值标准化 k-means(k=5)；规则组=物体×完整性×相机×人入镜。",
        "训练决策（分层/入选条件/划分/对照池）见训练集筛选方案，不在本画像。",
        "代码与交互版：github.com/ruali-dev/lerobot-clean（Scripts + Skill，无服务/无模型API）。",
    ],
    "quality_desc": {
        "label": "结果标注与画面内容对不上",
        "td": "相机跨度/对齐网格跨度 >1.5，事件时刻不可对齐",
        "lowcov": "有效帧/网格点 <0.8",
        "partial": "仅腕 {wrist} / 缺控制流 {noik} / 过短 {short}",
        "degen": "时长<5s 或速度≈0 或帧数<50；严格零运动 {zero}",
        "phys": "人手移动物体或接管收尾",
        "topocc": "顶视角被人体/设备长时间遮挡",
        "nr": "12 帧总览不足判定，建议事件锚定细查",
    },
    "distributions": {
        "left": [{"field": "door_open_method", "label": "开门方式"},
                  {"field": "extract_strategy", "label": "提取策略"},
                  {"field": "motion_quality_visual", "label": "运动质量"}],
        "right": [{"field": "grasp_style", "label": "抓取"},
                   {"field": "placement_target", "label": "放置"},
                   {"field": "tag", "label": "来源批次"}],
    },
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load(path=None):
    if not path:
        path = os.environ.get('LEROBOT_CLEAN_PROFILE') or os.path.join(ROOT, 'config', 'report_profile.json')
    if not os.path.exists(path):
        path = os.path.join(ROOT, 'config', 'report_profile.example.json')
    over = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    return _merge(DEFAULT, over)


def lab(p, field, value, default=None):
    """Display label for a category value; falls back to the raw value."""
    m = p.get('labels', {}).get(field, {})
    key = str(value) if isinstance(value, bool) else value
    return m.get(key, m.get(value, default if default is not None else value))


def fmt_methods(p, stats):
    return [t.format(**stats) for t in p.get('methods', [])]


def fmt_quality(p, key, stats):
    t = p.get('quality_desc', {}).get(key, '')
    try:
        return t.format(**stats)
    except (KeyError, IndexError):
        return t
