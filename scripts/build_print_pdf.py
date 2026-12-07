#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Produce a vector, print-friendly A4 PDF via headless Edge print-to-pdf.

Does NOT modify the interactive HTML: it copies it, injects an @page/print
stylesheet (hide filters/topbar/narrative/grid/modal/controls, page-break per
section) and appends worked-example + methods pages, then prints the copy.
Browser printing requires ABSOLUTE paths + --headless=new --no-sandbox
--disable-crash-reporter (relative paths fail with exit 21 in this sandbox).
Output: <profile.out_pdf> in the repo root.
"""
import base64, json, os, re, subprocess, sys
import build_pdf as B
from build_print_html import EDGE

ROOT = B.ROOT
WORK = B.WORK
SRC_HTML = os.path.join(ROOT, B.P['out_html'])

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
    ex = B.example_uids(list(rows.values()), dv)
    extra = []
    for i, u in enumerate(ex):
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
    lp_max = max((B.lp_len(r.get('numeric') or {}) for r in rows.values()), default=0.0)
    n_phys = sum(1 for u in rows if V(u, 'intervention_level') in ('contact', 'takeover', 'suspected'))
    hv_true = sum(1 for u in rows if V(u, 'human_in_loop') is True)
    mstats = {'n': len(rows), 'n_phys': n_phys, 'hv_true': hv_true, 'lp_max': '%.1f' % lp_max}
    mbody = ''.join('<p>%s</p>' % esc(t) for t in B.RP.fmt_methods(B.P, mstats))
    extra.append('<section class="sec xsec"><header class="sec"><span class="sec-n">M</span><h2>方法与口径</h2></header>' + mbody + '</section>')
    html = html.replace('</head>', PRINT_CSS + '</head>', 1)
    html = html.replace('</body>', ''.join(extra) + '</body>', 1)
    src = os.path.join(WORK, '_print_src.html')
    open(src, 'w', encoding='utf-8').write(html)
    out = os.path.join(ROOT, B.P['out_pdf'])
    cmd = [EDGE, '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-crash-reporter',
           '--no-pdf-header-footer', '--virtual-time-budget=8000',
           '--user-data-dir=' + os.path.join(WORK, '_epPrint'),
           '--print-to-pdf=' + out, src]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not os.path.exists(out):
        print('PRINT FAILED exit', p.returncode, p.stderr[-800:]); sys.exit(1)
    data = open(out, 'rb').read()
    pages = len(re.findall(rb'/Type\s*/Page[^s]', data))
    print('PDF pages', pages, 'MB', round(len(data) / 1e6, 2), '->', out)


if __name__ == '__main__':
    main()