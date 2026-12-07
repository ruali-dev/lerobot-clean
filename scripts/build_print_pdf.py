#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Produce a vector, print-friendly A4 PDF via headless Edge print-to-pdf.

Does NOT modify the interactive HTML: it copies it, injects an @page/print
stylesheet (hide filters/topbar/narrative/grid/modal/controls, page-break per
section) and appends worked-example + methods pages, then prints the copy.
Browser printing requires ABSOLUTE paths + --headless=new --no-sandbox
--disable-crash-reporter (relative paths fail with exit 21 in this sandbox).
Output: 数据特征报告-314.pdf (repo root + lerobot-clean copy).
"""
import base64, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
SRC_HTML = os.path.join(ROOT, '数据特征可视化-314.html')

PRINT_CSS = """
<style id="printcss">
@page { size: A4; margin: 14mm 12mm; }
html,body { background:#f4f1e8 !important; }
.side, .topbar, #narrative, #grid, .more-wrap, #modal, #toast,
.btn, .sec-h, .mast-meta a, .chip, input, select, .tog { display:none !important; }
.wrap, .col { display:block !important; width:auto !important; max-width:none !important; }
.main, .col { padding:0 !important; margin:0 !important; }
.mast { padding:0 0 8mm 0 !important; border:none !important; }
.mast h1 { font-size:26pt !important; }
.sec { page-break-before:always; break-before:page; padding-top:0 !important; }
#sec-kpi { page-break-before:avoid; break-before:auto; }
.panel, .row>.panel, .kpi, .cl-card, .q-row, table { break-inside:avoid; page-break-inside:avoid; }
.row { display:flex !important; gap:6mm !important; }
svg { max-width:100% !important; height:auto !important; }
.xsec img { width:100%; border:1px solid #d6d0c2; }
.xsec p { font-size:9.5pt; line-height:1.5; margin:2mm 0; }
body { -webkit-print-color-adjust:exact; print-color-adjust:exact; }
</style>
"""


def esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def main():
    html = open(SRC_HTML, encoding='utf-8').read()
    rows = {json.loads(l)['uid']: json.loads(l) for l in open(os.path.join(WORK, 'dataset.jsonl'), encoding='utf-8') if l.strip()}
    dv = {}
    for l in open(os.path.join(WORK, 'features_v11.jsonl'), encoding='utf-8'):
        if l.strip():
            r = json.loads(l); dv[r['uid']] = r['derived']
    def V(u, k):
        x = dv[u].get(k); return x.get('v') if isinstance(x, dict) else x
    green = '20261125T121706688545Z'
    paper = next(u for u, r in rows.items() if r['object_category'] == 'paper_takeout_bag' and r['completeness'] == 'complete' and r['camera_config'] == 'dual' and V(u, 'intervention_level') == 'none')
    bad = next(u for u, r in rows.items() if r.get('matches_outcome_label') is False)
    extra = []
    for i, u in enumerate([green, paper, bad]):
        r = rows[u]; sem = r['semantic']; nn = r['numeric'] or {}; op = sem.get('operation') or {}
        img = ''
        sp = os.path.join(WORK, 'sheets_flat', u + '.jpg')
        if os.path.exists(sp):
            img = '<img src="data:image/jpeg;base64,%s">' % base64.b64encode(open(sp, 'rb').read()).decode()
        ano = sem.get('anomalies') or []
        extra.append(
            '<section class="sec xsec"><header class="sec"><span class="sec-n">EX%d</span><h2>示例 %d · %s</h2></header>'
            '%s<p><b>物体/完整性/相机：</b>%s · %s · %s</p>'
            '<p><b>观察目标：</b>%s</p>'
            '<p><b>操作：</b>开门 %s · 抓取 %s · 放置 %s · 重抓 %s</p>'
            '<p><b>数值：</b>时长 %.1fs · 覆盖率 %.2f · 速度 %.2f · 介入 %s · 异常 %d 项 · 置信 %.2f</p>'
            '<p><b>完成证据：</b>%s</p></section>' % (
                i + 1, i + 1, u, img,
                esc(r['object_category']), esc(r['completeness']), esc(r['camera_config']),
                esc((sem.get('task') or {}).get('observed_goal', '')),
                esc(op.get('door_open_method')), esc(op.get('grasp_style')), esc(op.get('placement_target')), esc(op.get('regrasp_count')),
                nn.get('duration_s') or 0, nn.get('coverage_ratio') or 0, nn.get('motion_ref_rad_s') or 0,
                esc(V(u, 'intervention_level')), len(ano), sem.get('confidence') or 0,
                esc(((sem.get('task') or {}).get('completion_evidence') or '')[:160])))
    extra.append(
        '<section class="sec xsec"><header class="sec"><span class="sec-n">M</span><h2>方法与口径</h2></header>'
        '<p>稳定标识 uid=录制时间戳；目录路径仅作可变元数据；按 uid 断点续扫；源录制只读。</p>'
        '<p>原始数值/HDF5 attrs 与 Agent 语义推断分离存储；10Hz 对齐网格；主段取最大帧数段；覆盖率=有效帧/网格点。</p>'
        '<p>最长中途停顿 null=无中途停顿，[起,止] 区间长度=止−起（全数据最大 1.6s）。</p>'
        '<p>人工介入按断言级判定（否定/建议/遥操作入镜不计）；物理介入仅 9 条；人员入镜 86 条属遥操作常态。</p>'
        '<p>运动聚类=主段数值标准化 k-means(k=5)；规则组=物体×完整性×相机×人入镜。</p>'
        '<p>训练决策（分层/入选条件/划分/对照池）见训练集筛选方案，不在本画像。代码：github.com/ruali-dev/lerobot-clean。</p>'
        '</section>')
    html = html.replace('</head>', PRINT_CSS + '</head>', 1)
    html = html.replace('</body>', ''.join(extra) + '</body>', 1)
    src = os.path.join(WORK, '_print_src.html')
    open(src, 'w', encoding='utf-8').write(html)
    out = os.path.join(os.path.dirname(ROOT), '数据特征报告-314.pdf')
    cmd = [EDGE, '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-crash-reporter',
           '--no-pdf-header-footer', '--virtual-time-budget=8000',
           '--user-data-dir=' + os.path.join(WORK, '_epPrint'),
           '--print-to-pdf=' + out, src]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not os.path.exists(out):
        print('PRINT FAILED exit', p.returncode, p.stderr[-800:]); sys.exit(1)
    data = open(out, 'rb').read()
    pages = len(re.findall(rb'/Type\s*/Page[^s]', data))
    import shutil
    shutil.copy(out, os.path.join(ROOT, '数据特征报告-314.pdf'))
    print('PDF pages', pages, 'MB', round(len(data) / 1e6, 2), '->', out)


if __name__ == '__main__':
    main()