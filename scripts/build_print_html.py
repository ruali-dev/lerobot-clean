#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Print-native A4 report: fixed A4 page boxes + pt typography + balanced pages.

Generates a static print HTML (vector SVG charts sized in mm so text renders at
exact pt sizes), then headless Edge print-to-pdf. Reuses build_pdf's data loading
and label maps. Does NOT touch the interactive HTML. Crisp vector text (unlike the
raster build_pdf.py) with rich, whitespace-balanced pagination (unlike printing the
screen-oriented interactive layout). The print stylesheet lives in
templates/print.css; dataset-specific strings come from the report profile.
Output: <profile.out_pdf> in the repo root.
"""
import base64, collections, json, math, os, re, subprocess, sys
import build_pdf as B

ROOT = B.ROOT; WORK = B.WORK


def _find_edge():
    e = os.environ.get('LEROBOT_CLEAN_EDGE')
    if e:
        return e
    win = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
    if os.path.exists(win):
        return win
    import shutil
    for name in ('msedge', 'microsoft-edge', 'chromium', 'chrome', 'google-chrome'):
        w = shutil.which(name)
        if w:
            return w
    return win


EDGE = _find_edge()
U = 96 / 25.4  # svg user units per mm (1 unit = 1 css px @96dpi)
def pu(pt): return pt / 0.75  # pt -> svg user units
CWmm = 186.0

_CSS_FALLBACK = """
@page{size:A4;margin:0}
*{box-sizing:border-box}
body{margin:0;background:#f4f1e8;color:#151515;font-family:"Microsoft YaHei","SimHei",sans-serif}
.page{width:210mm;height:296mm;padding:12mm 12mm 12mm;page-break-after:always;position:relative;overflow:hidden;background:#f4f1e8}
.page:last-child{page-break-after:auto}
.hd{display:flex;justify-content:space-between;font-size:8pt;color:#7a766a;border-bottom:.5mm solid #151515;padding-bottom:2mm;margin-bottom:4mm}
.ft{position:absolute;bottom:6mm;left:12mm;right:12mm;display:flex;justify-content:space-between;font-size:7.5pt;color:#7a766a;border-top:.3mm solid #d6d0c2;padding-top:2mm}
h1{font-size:22pt;margin:0 0 2mm;line-height:1.15}
h2{font-size:13pt;margin:0 0 3mm}
h3{font-size:10.5pt;margin:3.5mm 0 1.5mm}
.sub{font-size:9.5pt;color:#7a766a;margin:0 0 3mm}
.acc{color:#c2410c}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:3mm;margin:3mm 0 4mm}
.kpi b{font-size:18pt;display:block;line-height:1.1}
.kpi span{font-size:8.5pt;color:#7a766a}
.brow{display:flex;align-items:center;margin:0 0 1.1mm}
.bl{width:34mm;font-size:9pt;flex:none;overflow:hidden;white-space:nowrap}
.bt{flex:1;height:3.2mm;background:#e8e4d8}
.bt i{display:block;height:100%;background:#151515}
.bn{width:12mm;text-align:right;font-size:9pt;color:#7a766a;flex:none}
.two{display:flex;gap:6mm}.two>div{flex:1;min-width:0}
.two .bl{width:26mm}.two .bn{width:10mm}
svg{display:block;margin:1mm 0}
.card{border-left:2.5mm solid #151515;padding:1mm 0 1mm 3mm;margin:0 0 3mm}
.card .t{font-size:11pt;font-weight:bold}
.card .n{float:right;font-size:11pt}
.card .p{font-size:8.5pt;color:#7a766a;margin-top:1mm}
.qrow{margin:0 0 2.2mm;border-bottom:.2mm solid #d6d0c2;padding-bottom:1.5mm}
.qrow .t{font-size:10pt}.qrow .n{float:right;font-size:10pt;color:#c2410c}
.qrow .d{font-size:8.5pt;color:#7a766a;margin-top:.6mm}
.note{font-size:8.5pt;color:#c2410c;margin:1.5mm 0}
.ex img{width:100%;border:.3mm solid #d6d0c2}
.ex p{font-size:9pt;line-height:1.45;margin:1.6mm 0}
table{border-collapse:collapse;width:100%;font-size:8.5pt}
td,th{border:.2mm solid #d6d0c2;padding:1.2mm 2mm;text-align:left}
th{background:#e8e4d8}
ul{margin:1mm 0;padding-left:5mm}li{font-size:9pt;margin:0 0 1.6mm;line-height:1.4}
"""


def _read_css():
    p = os.path.join(ROOT, 'templates', 'print.css')
    if os.path.exists(p):
        return open(p, encoding='utf-8').read()
    return _CSS_FALLBACK


CSS = _read_css()


def svg(wmm, hmm, inner):
    return '<svg width="%.1fmm" height="%.1fmm" viewBox="0 0 %.1f %.1f">%s</svg>' % (wmm, hmm, wmm * U, hmm * U, inner)


def bars(counts, mapping=None, half=False):
    items = sorted(counts.items(), key=lambda kv: -kv[1]); mx = max(counts.values())
    out = []
    for k, v in items:
        lab = (mapping or {}).get(k, k)
        out.append('<div class="brow"><span class="bl">%s</span><span class="bt"><i style="width:%.1f%%"></i></span><span class="bn">%d</span></div>' % (B_esc(lab), 100 * v / mx, v))
    return ''.join(out)


def B_esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def hist(vals, bins, label, wmm=CWmm, hmm=40):
    cnt = [0] * (len(bins) - 1)
    for v in vals:
        for i in range(len(bins) - 1):
            if bins[i] <= v < bins[i + 1]: cnt[i] += 1; break
        else:
            if v >= bins[-1]: cnt[-1] += 1
    mx = max(1, max(cnt)); vw = wmm * U; vh = hmm * U
    padL = 4 * U; padB = 7 * U; padT = 6 * U
    pw = vw - padL - 2 * U; ph = vh - padB - padT
    bw = pw / len(cnt); s = []
    s.append('<text x="0" y="%f" font-size="%f" fill="#7a766a">%s</text>' % (4 * U, pu(8.5), B_esc(label)))
    base = padT + ph
    for i, c in enumerate(cnt):
        x = padL + i * bw; h = ph * c / mx
        s.append('<rect x="%f" y="%f" width="%f" height="%f" fill="#151515"/>' % (x + .6 * U, base - h, bw - 1.2 * U, h))
        if c: s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a" text-anchor="middle">%d</text>' % (x + bw / 2, base - h - 1.2 * U, pu(7.5), c))
    s.append('<line x1="%f" y1="%f" x2="%f" y2="%f" stroke="#d6d0c2" stroke-width="%f"/>' % (padL, base, padL + pw, base, .3 * U))
    for i in range(len(bins) - 1):
        if i % 2 == 0:
            s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a">%s</text>' % (padL + i * bw, base + 4 * U, pu(7.5), bins[i]))
    return svg(wmm, hmm, ''.join(s))


def heatmap(xs, ys, mat, wmm=CWmm, rowmm=7):
    lw = 34; cw = (wmm - lw) / len(xs); hmm = 8 + rowmm * len(ys)
    vw = wmm * U; vh = hmm * U; mx = max(1, max(max(r) for r in mat)); s = []
    for j, x in enumerate(xs):
        s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a" text-anchor="middle">%s</text>' % ((lw + j * cw + cw / 2) * U, 4 * U, pu(8), B_esc(x)))
    for i, y in enumerate(ys):
        yy = (8 + i * rowmm) * U
        s.append('<text x="0" y="%f" font-size="%f" fill="#151515">%s</text>' % (yy + 4 * U, pu(8.5), B_esc(y)))
        for j in range(len(xs)):
            v = mat[i][j]; t = (v / mx) ** .6
            col = tuple(int(B.PAPER[k] + (B.INK[k] - B.PAPER[k]) * t) for k in range(3))
            x0 = (lw + j * cw) * U
            s.append('<rect x="%f" y="%f" width="%f" height="%f" fill="rgb(%d,%d,%d)"/>' % (x0, yy, (cw - .8) * U, (rowmm - .8) * U, *col))
            if v:
                tc = '#f4f1e8' if t > .5 else '#151515'
                s.append('<text x="%f" y="%f" font-size="%f" fill="%s" text-anchor="middle">%d</text>' % (x0 + cw * U / 2, yy + 4 * U, pu(8), tc, v))
    return svg(wmm, hmm, ''.join(s))


def corr(labels, mat, cellmm=15):
    lw = 26; n = len(labels); wmm = lw + cellmm * n; hmm = 8 + cellmm * n
    s = []
    for j, l in enumerate(labels):
        s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a" text-anchor="middle">%s</text>' % ((lw + j * cellmm + cellmm / 2) * U, 4 * U, pu(7.5), B_esc(l)))
    for i in range(n):
        yy = (8 + i * cellmm) * U
        s.append('<text x="0" y="%f" font-size="%f" fill="#151515">%s</text>' % (yy + cellmm * U / 2, pu(7.5), B_esc(labels[i])))
        for j in range(n):
            r = mat[i][j]
            if r is None: col = B.FAINT; txt = '—'
            else:
                if abs(r) < .005: r = 0.0
                a = abs(r) * .85 + .1
                base = (86, 211, 100) if r > 0 else (194, 65, 12)
                col = tuple(int(B.PAPER[k] + (base[k] - B.PAPER[k]) * a) for k in range(3))
                txt = '%.2f' % r
            x0 = (lw + j * cellmm) * U
            s.append('<rect x="%f" y="%f" width="%f" height="%f" fill="rgb(%d,%d,%d)"/>' % (x0, yy, (cellmm - .6) * U, (cellmm - .6) * U, *col))
            s.append('<text x="%f" y="%f" font-size="%f" fill="#151515" text-anchor="middle">%s</text>' % (x0 + cellmm * U / 2, yy + cellmm * U / 2 + 1 * U, pu(7), txt))
    return svg(wmm, hmm, ''.join(s))


def scatter(pts, xlab, ylab, wmm=CWmm, hmm=58):
    vw = wmm * U; vh = hmm * U; padL = 14 * U; padB = 9 * U; padT = 8 * U; padR = 3 * U
    pw = vw - padL - padR; ph = vh - padB - padT
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1 = min(xs), max(xs); y0, y1 = min(ys), max(ys)
    if x1 == x0: x1 += 1
    if y1 == y0: y1 += 1
    s = []
    for i in range(5):
        gx = x0 + (x1 - x0) * i / 4; gy = y0 + (y1 - y0) * i / 4
        px = padL + pw * i / 4; py = padT + ph - ph * i / 4
        s.append('<line x1="%f" y1="%f" x2="%f" y2="%f" stroke="#d6d0c2" stroke-width="%f"/>' % (px, padT, px, padT + ph, .25 * U))
        s.append('<line x1="%f" y1="%f" x2="%f" y2="%f" stroke="#d6d0c2" stroke-width="%f"/>' % (padL, py, padL + pw, py, .25 * U))
        s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a" text-anchor="middle">%.0f</text>' % (px, padT + ph + 4 * U, pu(7.5), gx))
        s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a" text-anchor="end">%.2f</text>' % (padL - 1.5 * U, py + 1 * U, pu(7.5), gy))
    for x, y, c in pts:
        px = padL + pw * (x - x0) / (x1 - x0); py = padT + ph - ph * (y - y0) / (y1 - y0)
        s.append('<circle cx="%f" cy="%f" r="%f" fill="rgb(%d,%d,%d)"/>' % (px, py, 1.5 * U, *c))
    s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a" text-anchor="middle">%s</text>' % (padL + pw / 2, vh - 1.5 * U, pu(8), B_esc(xlab)))
    s.append('<text x="%f" y="%f" font-size="%f" fill="#7a766a">%s</text>' % (0, 3 * U, pu(8), B_esc(ylab)))
    return svg(wmm, hmm, ''.join(s))


def page(idx, total, section, body):
    return ('<section class="page"><div class="hd"><span>%s</span><span>%s</span></div>%s'
            '<div class="ft"><span>%s</span><span>%d / %d</span></div></section>') % (B.P['running_head'], section, body, B.P['footer'], idx, total)


def fval(r, dv, f):
    """Generic categorical field accessor: derived -> semantic.operation -> semantic -> top-level."""
    x = (dv.get(r['uid']) or {}).get(f)
    if isinstance(x, dict):
        return x.get('v')
    if x is not None:
        return x
    sem = r.get('semantic') or {}
    op = sem.get('operation') or {}
    if f in op:
        return op[f]
    if f in sem:
        return sem[f]
    return r.get(f)


def main():
    rows, dv, g = B.load()
    n = len(rows)
    def cnt(f):
        c = collections.Counter()
        for r in rows: c[f(r)] += 1
        return dict(c)
    obj = cnt(lambda r: r['object_category']); comp = cnt(lambda r: r['completeness'])
    cam = cnt(lambda r: r['camera_config']); il = cnt(lambda r: B.V(dv[r['uid']], 'intervention_level'))
    hv = cnt(lambda r: str(B.V(dv[r['uid']], 'human_in_loop')))
    door = cnt(lambda r: (r['semantic'].get('operation') or {}).get('door_open_method'))
    grasp = cnt(lambda r: (r['semantic'].get('operation') or {}).get('grasp_style'))
    ext = cnt(lambda r: B.V(dv[r['uid']], 'extract_strategy'))
    place = cnt(lambda r: (r['semantic'].get('operation') or {}).get('placement_target'))
    mq = cnt(lambda r: r['semantic'].get('motion_quality_visual'))
    tag = cnt(lambda r: r['tag'])
    durs = [(r['numeric'] or {}).get('duration_s') or 0 for r in rows]
    covs = [(r['numeric'] or {}).get('coverage_ratio') or 0 for r in rows]
    Q = collections.Counter(); anoep = collections.Counter()
    for r in rows:
        nn = r['numeric'] or {}; sem = r['semantic'] or {}
        if r.get('matches_outcome_label') is False: Q['label'] += 1
        if r.get('timeline_divergent'): Q['td'] += 1
        if (nn.get('coverage_ratio') or 1) < .8: Q['lowcov'] += 1
        if r.get('partial'): Q['partial'] += 1
        if r.get('camera_config') == 'wrist_only': Q['wrist'] += 1
        if not r.get('has_ik'): Q['noik'] += 1
        if (nn.get('duration_s') or 0) < 5 or (nn.get('motion_ref_rad_s') or 0) < .05 or (nn.get('n_frames') or 0) < 50: Q['degen'] += 1
        if (nn.get('motion_ref_rad_s') or 0) == 0: Q['zero'] += 1
        if B.V(dv[r['uid']], 'top_occluded') == 'significant': Q['topocc'] += 1
        if B.V(dv[r['uid']], 'intervention_level') in ('contact', 'takeover', 'suspected'): Q['phys'] += 1
        if r.get('needs_refine'): Q['nr'] += 1
        seen = set()
        for a in (sem.get('anomalies') or []):
            t = a.get('type')
            if t in ('miss_grasp', 'slip', 'drop', 'collision', 'shake', 'retry', 'occlusion', 'truncation'):
                Q['ano_' + t] += 1; seen.add(t)
        for t in seen: anoep[t] += 1
    clmap = {u: c['cluster'] for c in g['numeric_clusters'] for u in c['uids']}
    ex = B.example_uids(rows, dv)
    pages = []; TOTAL = 6 + len(ex)
    # P1
    kpis = [('示教片段', n), ('完整完成', comp.get('complete', 0)), ('双相机', cam.get('dual', 0)), ('人工介入', Q['phys']),
            ('标签错位', Q['label']), ('时间轴失配', Q['td']), ('结构残缺', Q['partial']), ('需细查', Q['nr'])]
    b = '<h1>%s</h1><p class="sub acc">%s</p>' % (B_esc(B.P['title']), B_esc(B.P['subtitle']))
    b += '<p class="sub">%s</p>' % B_esc(B.P['task_line'])
    b += '<div class="kpis">' + ''.join('<div class="kpi"><b>%d</b><span>%s</span></div>' % (v, l) for l, v in kpis) + '</div>'
    b += '<h3>物体类别</h3>' + bars(obj, B.OBJ)
    b += '<h3>任务完整性</h3>' + bars(comp, B.COMP)
    b += '<div class="two"><div><h3>相机</h3>' + bars(cam, B.CAM) + '</div><div><h3>人员入镜</h3>' + bars(hv, B.HV) + '</div></div>'
    b += '<h3>人工介入等级</h3>' + bars(il, B.IL)
    b += hist(durs, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90], '片段时长（秒）')
    pages.append(page(1, TOTAL, '概览', b))
    # P2
    b = '<h2>特征分布</h2>'
    def distbars(side):
        out = ''
        for it in B.P['distributions'][side]:
            c = cnt(lambda r: fval(r, dv, it['field']))
            out += '<h3>%s</h3>' % B_esc(it['label']) + bars(c, B.P['labels'].get(it['field'], {}))
        return out
    b += '<div class="two"><div>' + distbars('left') + '</div><div>' + distbars('right') + '</div></div>'
    b += hist(covs, [.5, .6, .7, .8, .9, .95, 1.0, 1.01], '动作-画面对齐覆盖率')
    b += '<h3>数值概览（主段）</h3><table><tr><th>指标</th><th>最小</th><th>中位</th><th>均值</th><th>最大</th></tr>'
    for lab, vals in [('时长 s', durs), ('覆盖率', covs), ('速度参考', [(r['numeric'] or {}).get('motion_ref_rad_s') or 0 for r in rows]), ('重抓次数', [((r['semantic'].get('operation') or {}).get('regrasp_count') or 0) for r in rows])]:
        v = sorted(vals); nn = len(v)
        b += '<tr><td>%s</td><td>%.2f</td><td>%.2f</td><td>%.2f</td><td>%.2f</td></tr>' % (lab, v[0], v[nn // 2], sum(v) / nn, v[-1])
    b += '</table>'
    pages.append(page(2, TOTAL, '分布', b))
    # P3
    oks = B.obj_order(rows)
    cks = ['complete', 'aborted', 'partial', 'unclear', 'failed']
    mat = [[sum(1 for r in rows if r['object_category'] == ok and r['completeness'] == ck) for ok in oks] for ck in cks]
    b = '<h2>特征关联</h2>'
    b += heatmap([B.OBJ[k] for k in oks], [B.COMP[k] for k in cks], mat)
    fields = ['dur', 'cov', 'mot', 'rg', 'sp', 'lp', 'ts', 'it']
    labels = ['时长', '覆盖率', '速度', '重抓', '急动', '停顿', '时长比', '空等']
    def fv(r, f):
        nn = r['numeric'] or {}
        return {'dur': nn.get('duration_s'), 'cov': nn.get('coverage_ratio'), 'mot': nn.get('motion_ref_rad_s'),
                'rg': (r['semantic'].get('operation') or {}).get('regrasp_count'), 'sp': nn.get('n_accel_spikes'),
                'lp': B.lp_len(nn), 'ts': r.get('timeline_scale'), 'it': nn.get('idle_trail_s')}[f]
    cm = []
    for fi in fields:
        row = []
        for fj in fields:
            pr = [(fv(r, fi), fv(r, fj)) for r in rows if isinstance(fv(r, fi), (int, float)) and isinstance(fv(r, fj), (int, float))]
            row.append(B.pearson([a for a, _ in pr], [b_ for _, b_ in pr]))
        cm.append(row)
    b += corr(labels, cm)
    pts = [((r['numeric'] or {}).get('duration_s'), (r['numeric'] or {}).get('motion_ref_rad_s'), B.CLC[clmap.get(r['uid'], 4)])
           for r in rows if isinstance((r['numeric'] or {}).get('duration_s'), (int, float)) and isinstance((r['numeric'] or {}).get('motion_ref_rad_s'), (int, float))]
    b += scatter(pts, '片段时长（秒）', '速度参考（rad/s）· 着色=运动风格')
    pages.append(page(3, TOTAL, '关联', b))
    # P4
    b = '<h2>运动聚类（5 型）</h2>'
    for c in sorted(g['numeric_clusters'], key=lambda c: -c['n']):
        k = c['cluster']; cen = c['centroid']; oc = c.get('object') or {}; cc = c.get('completeness') or {}
        top = max(oc, key=oc.get) if oc else '—'
        b += '<div class="card" style="border-color:rgb(%d,%d,%d)"><span class="n">%d 条</span><span class="t">%s</span>' % (*B.CLC[k], c['n'], B.CL[k])
        b += '<div class="p">时长 %.0fs · 速度 %.2f · 急动 %.1f · 收尾空等 %.2fs · 重抓事件 %.1f</div>' % (cen['duration_s'], cen['motion_ref_rad_s'], cen['n_accel_spikes'], cen['idle_trail_s'], cen['n_gripper_events'])
        b += '<div class="p">物体倾向 %s %d%% · 完整完成 %d%%</div></div>' % (B.OBJ.get(top, top), round(100 * oc.get(top, 0) / c['n']), round(100 * cc.get('complete', 0) / c['n']))
    b += '<h3>高频特征组合 Top 8（人入镜=断言级）</h3><table>'
    combo = collections.Counter()
    for r in rows:
        h = B.V(dv[r['uid']], 'human_in_loop')
        hl = '是' if h is True else ('否' if h is False else '未知')
        combo[(r['object_category'], r['completeness'], r['camera_config'], hl)] += 1
    for (oc, cp, cm, hl), nn in combo.most_common(8):
        b += '<tr><td>%s · %s · %s · 人入镜%s</td><td>%d 条</td></tr>' % (B.OBJ.get(oc, oc), B.COMP.get(cp, cp), B.CAM.get(cm, cm), hl, nn)
    b += '</table>'
    cys = [B.CL[k] for k in range(5)]
    cmat = [[sum(1 for r in rows if clmap.get(r['uid']) == k and r['object_category'] == ok) for ok in oks] for k in range(5)]
    b += '<h3>运动风格 × 物体类别</h3>' + heatmap([B.OBJ[k] for k in oks], cys, cmat, rowmm=6)
    pages.append(page(4, TOTAL, '运动聚类', b))
    # P5
    b = '<h2>数据质量问题</h2>'
    qstats = {'wrist': Q['wrist'], 'noik': Q['noik'], 'short': Q['partial'] - Q['wrist'] - Q['noik'], 'zero': Q['zero']}
    qrows = [('记录标签与画面不一致', Q['label'], B.RP.fmt_quality(B.P, 'label', qstats)),
             ('动作-画面时间轴失配', Q['td'], B.RP.fmt_quality(B.P, 'td', qstats)),
             ('对齐覆盖率偏低', Q['lowcov'], B.RP.fmt_quality(B.P, 'lowcov', qstats)),
             ('结构残缺', Q['partial'], B.RP.fmt_quality(B.P, 'partial', qstats)),
             ('空片段 / 零运动', Q['degen'], B.RP.fmt_quality(B.P, 'degen', qstats)),
             ('人工触碰或接管', Q['phys'], B.RP.fmt_quality(B.P, 'phys', qstats)),
             ('顶视角严重遮挡', Q['topocc'], B.RP.fmt_quality(B.P, 'topocc', qstats)),
             ('需细查', Q['nr'], B.RP.fmt_quality(B.P, 'nr', qstats))]
    for t, v, d in qrows:
        b += '<div class="qrow"><span class="n">%d</span><span class="t">%s</span><div class="d">%s</div></div>' % (v, t, d)
    b += '<h3>异常事件（次数 / 涉及片段）</h3><table><tr><th>类型</th><th>次数</th><th>片段</th></tr>'
    for t in ['miss_grasp', 'slip', 'drop', 'collision', 'shake', 'retry', 'occlusion', 'truncation']:
        lab = B.ANO.get(t, t)
        b += '<tr><td>%s</td><td>%d</td><td>%d</td></tr>' % (lab, Q['ano_' + t], anoep[t])
    b += '</table>'
    b += '<p class="note">注：夹爪阈值开合事件 ≠ 抓取/释放时刻；人员入镜 %d 条属遥操作常态，真正物理介入仅 %d 条。</p>' % (hv.get('True', 0), Q['phys'])
    hks = ['False', 'True', 'unknown']; iks = ['none', 'visible_only', 'unknown', 'suspected', 'contact', 'takeover']
    hmat = [[sum(1 for r in rows if str(B.V(dv[r['uid']], 'human_in_loop')) == hk and B.V(dv[r['uid']], 'intervention_level') == ik) for ik in iks] for hk in hks]
    b += '<h3>人员入镜 × 介入等级</h3>' + heatmap([B.IL[k] for k in iks], [B.HV[k] for k in hks], hmat, rowmm=6)
    pages.append(page(5, TOTAL, '质量问题', b))
    # P6-8 examples
    byuid = {r['uid']: r for r in rows}
    for i, u in enumerate(ex):
        r = byuid[u]; sem = r['semantic']; nn = r['numeric'] or {}; op = sem.get('operation') or {}; tk = sem.get('task') or {}
        b = '<h2>示例 %d · %s</h2><p class="sub">%s · %s · %s</p>' % (i + 1, u, B.OBJ.get(r['object_category'], ''), B.COMP.get(r['completeness'], ''), B.CAM.get(r['camera_config'], ''))
        sp = os.path.join(WORK, 'sheets_flat', u + '.jpg')
        if os.path.exists(sp):
            b += '<div class="ex"><img src="data:image/jpeg;base64,%s"></div>' % base64.b64encode(open(sp, 'rb').read()).decode()
        b += '<p class="sub">抽帧总览：top 行 + wrist 行各 12 帧；时间戳为原始视频时刻。</p>'
        b += '<p><b>观察目标：</b>%s</p>' % B_esc(tk.get('observed_goal', ''))
        b += '<p><b>操作：</b>开门 %s · 抓取 %s · 提取 %s · 放置 %s · 重抓 %s</p>' % (B.DOOR.get(op.get('door_open_method'), '—'), B.GRASP.get(op.get('grasp_style'), '—'), B.EXT.get(B.V(dv[u], 'extract_strategy'), '—'), B.PLACE.get(op.get('placement_target'), '—'), op.get('regrasp_count', '—'))
        b += '<p><b>数值：</b>时长 %.1fs · 覆盖率 %.2f · 速度 %.2f · 介入 %s · 置信 %.2f</p>' % (nn.get('duration_s') or 0, nn.get('coverage_ratio') or 0, nn.get('motion_ref_rad_s') or 0, B.IL.get(B.V(dv[u], 'intervention_level'), '—'), sem.get('confidence') or 0)
        sc = sem.get('scene') or {}; ist = sem.get('initial_state') or {}
        b += '<p><b>场景/初始：</b>柜%s · 物初置%s · 门初%s · 臂%s · 爪%s</p>' % (
            '在位' if sc.get('cabinet_present') else '无', {'inside_cabinet': '柜内', 'on_table': '桌面'}.get(sc.get('object_initial_location'), '—'),
            {'closed': '关', 'ajar': '虚掩'}.get(sc.get('cabinet_door_initial'), '—'),
            {'folded_rest': '折叠静止', 'near_cabinet': '近柜'}.get(ist.get('arm_pose'), '—'),
            {'open': '开', 'closed': '合'}.get(ist.get('gripper_initial'), '—'))
        npres = len(tk.get('phases_present') or []); nmiss = len(tk.get('phases_missing') or [])
        b += '<p><b>阶段覆盖：</b>%d/%d</p>' % (npres, npres + nmiss)
        b += '<p><b>完成证据：</b>%s</p>' % B_esc((tk.get('completion_evidence') or '')[:150])
        b += '<h3>异常与发现</h3>'
        for a in (sem.get('anomalies') or [])[:4]:
            b += '<p class="sub">· [%s] %ss %s</p>' % (a.get('severity'), a.get('time_s'), B_esc((a.get('description') or '')[:70]))
        disc = sem.get('discoveries')
        if isinstance(disc, str): b += '<p class="sub">发现：%s</p>' % B_esc(disc[:140])
        pages.append(page(6 + i, TOTAL, '示例 %d' % (i + 1), b))
    # P9 methods + dictionary
    b = '<h2>方法与口径</h2><ul>'
    lp_max = max((B.lp_len(r['numeric'] or {}) for r in rows), default=0.0)
    mstats = {'n': n, 'n_phys': Q['phys'], 'hv_true': hv.get('True', 0), 'lp_max': '%.1f' % lp_max}
    for t in B.RP.fmt_methods(B.P, mstats):
        b += '<li>%s</li>' % t
    b += '</ul><h3>指标字典</h3><table><tr><th>指标</th><th>含义</th></tr>'
    for lab, mean in [('片段时长', '对齐主段持续时间（秒）'), ('对齐覆盖率', '有效帧/网格点，1=完整覆盖'), ('速度参考', '本条"运动中"速度中位（rad/s）'),
                      ('重抓次数', '画面判定的重新抓取次数'), ('急动次数', '加速度 MAD 离群尖峰数'), ('最长中途停顿', '单段最长内部空闲（秒）'),
                      ('画面/动作时长比', '相机跨度/网格跨度，>1.5 失配'), ('收尾空等', '末段空闲时长（秒）'), ('判读置信', 'Agent 语义判读自评置信')]:
        b += '<tr><td>%s</td><td>%s</td></tr>' % (lab, mean)
    b += '</table>'
    b += '<h3>类别取值字典</h3><table><tr><th>字段</th><th>取值 → 含义</th></tr>'
    for fld, mp in [('物体', B.OBJ), ('完整性', B.COMP), ('相机', B.CAM), ('介入', B.IL), ('开门', B.DOOR), ('提取', B.EXT), ('运动质量', B.MQ)]:
        b += '<tr><td>%s</td><td>%s</td></tr>' % (fld, '；'.join('%s→%s' % (k, v) for k, v in mp.items()))
    b += '</table>'
    pages.append(page(TOTAL, TOTAL, '方法与口径', b))
    html = '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>' % (CSS, ''.join(pages))
    src = os.path.join(WORK, '_print_native.html')
    open(src, 'w', encoding='utf-8').write(html)
    out = os.path.join(ROOT, B.P['out_pdf'])
    cmd = [EDGE, '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-crash-reporter', '--no-pdf-header-footer',
           '--virtual-time-budget=5000', '--user-data-dir=' + os.path.join(WORK, '_epPrint2'), '--print-to-pdf=' + out, src]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not os.path.exists(out):
        print('PRINT FAILED', p.returncode, p.stderr[-600:]); sys.exit(1)
    data = open(out, 'rb').read()
    print('PDF pages', len(re.findall(rb'/Type\s*/Page[^s]', data)), 'MB', round(len(data) / 1e6, 2))


if __name__ == '__main__':
    main()