#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render a print-friendly multi-page A4 PDF portrait of the 314-episode dataset.

Pure Pillow (no browser, no extra deps). Reuses the explorer's paper/ink/brick
visual language and objective content (features, distributions, relationships,
motion clusters, quality issues, worked examples). Does NOT touch the interactive
HTML. Output: 数据特征报告-314.pdf (repo root + lerobot-clean copy).
"""
import json, os, math, collections
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')
DPI = 200
W, H = int(210 / 25.4 * DPI), int(297 / 25.4 * DPI)   # A4 @200dpi
M = 110
CW = W - 2 * M
PAPER = (244, 241, 232); INK = (21, 21, 21); ACC = (194, 65, 12)
RULE = (214, 208, 194); MUT = (122, 118, 108); FAINT = (232, 228, 216)
def _pick(cands):
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[0]
FONT = _pick(['C:/Windows/Fonts/simhei.ttf', 'C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/simsun.ttc',
              '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/System/Library/Fonts/PingFang.ttc'])
MONO = _pick(['C:/Windows/Fonts/consola.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
              '/System/Library/Fonts/Menlo.ttc'])

def F(sz): return ImageFont.truetype(FONT, sz)
def FM(sz):
    try: return ImageFont.truetype(MONO, sz)
    except Exception: return F(sz)

OBJ = {'paper_takeout_bag': '纸质外卖袋', 'green_takeout_bag': '绿色外卖袋',
       'plastic_bag_other': '其他塑料袋', 'other': '其他物体', 'unknown': '未知'}
COMP = {'complete': '完整完成', 'aborted': '中途放弃', 'partial': '部分完成',
        'unclear': '无法判定', 'failed': '失败'}
CAM = {'dual': '双相机', 'wrist_only': '仅腕部相机'}
IL = {'none': '无人工', 'visible_only': '仅人员入镜', 'unknown': '不确定',
      'suspected': '疑似触碰', 'contact': '人手触碰', 'takeover': '人工接管'}
HV = {'True': '有人员入镜', 'False': '无人员入镜', 'unknown': '不确定'}
DOOR = {'edge_pull': '拉门边', 'pull_handle': '拉把手', 'none': '无开门', 'unknown': '未知'}
GRASP = {'handle_hook': '勾提手', 'side_pinch': '侧捏', 'top_grasp': '顶抓', 'none': '无抓取', 'unknown': '未知'}
EXT = {'lift': '提举取出', 'drag': '拖拽取出', 'none': '无', 'unknown': '未记录'}
PLACE = {'table': '桌面', 'none': '无放置', 'unknown': '未知'}
MQ = {'smooth': '流畅', 'moderate': '中等', 'hesitant': '犹豫', 'jerky': '急动',
      'many_pauses': '多停顿', 'unknown': '未知'}
CL = {0: '慢速·多次重抓型', 1: '长时·多停顿型', 2: '短片段型', 3: '收尾空等型', 4: '流畅·干净型'}
CLC = {0: (247, 120, 186), 1: (255, 166, 87), 2: (121, 192, 255), 3: (210, 168, 255), 4: (86, 211, 100)}
TAG = {'cab_takeout_A': '外卖柜批次A', 'cab_takeout_B': '外卖柜批次B', 'cab_takeout_C_v2': '外卖柜批次C(v2)',
       'cab_green': '绿袋批次', 'loose': '散放批次', 'pick_delivery_bag': '取袋批次', 'pick_place_close': '取放关门批次'}


def load():
    rows = [json.loads(l) for l in open(os.path.join(WORK, 'dataset.jsonl'), encoding='utf-8') if l.strip()]
    dv = {}
    for l in open(os.path.join(WORK, 'features_v11.jsonl'), encoding='utf-8'):
        if l.strip():
            r = json.loads(l); dv[r['uid']] = r['derived']
    g = json.load(open(os.path.join(WORK, 'groups.json'), encoding='utf-8'))
    return rows, dv, g


def V(d, k):
    x = d.get(k); return x.get('v') if isinstance(x, dict) else x


def lp_len(n):
    v = n.get('longest_pause_s')
    if isinstance(v, (list, tuple)) and len(v) == 2: return float(v[1]) - float(v[0])
    if isinstance(v, (int, float)): return float(v)
    return 0.0


class Page:
    def __init__(self, idx, total, section):
        self.im = Image.new('RGB', (W, H), PAPER)
        self.d = ImageDraw.Draw(self.im)
        self.y = M
        self.idx = idx; self.total = total; self.section = section
        # header rule + running head
        self.d.line([(M, 70), (W - M, 70)], fill=INK, width=3)
        self.d.text((M, 34), '314 条示教片段 · 客观特征与质量画像', font=F(22), fill=MUT)
        self.d.text((W - M, 34), section, font=F(22), fill=MUT, anchor='ra')
    def footer(self):
        self.d.line([(M, H - 70), (W - M, H - 70)], fill=RULE, width=2)
        self.d.text((M, H - 56), 'lerobot-clean · 数据客观画像（训练决策见训练集筛选方案）', font=F(19), fill=MUT)
        self.d.text((W - M, H - 56), '%d / %d' % (self.idx, self.total), font=F(19), fill=MUT, anchor='ra')
    def title(self, t, sub=None):
        self.d.text((M, self.y), t, font=F(46), fill=INK); self.y += 62
        if sub:
            self.d.text((M, self.y), sub, font=F(24), fill=MUT); self.y += 40
        self.d.line([(M, self.y), (W - M, self.y)], fill=INK, width=2); self.y += 26
    def h2(self, t):
        self.d.text((M, self.y), t, font=F(30), fill=INK); self.y += 44
    def text(self, t, sz=24, fill=INK, gap=8, indent=0):
        self.d.text((M + indent, self.y), t, font=F(sz), fill=fill); self.y += sz + gap
    def bars(self, counts, mapping=None, colw=None, maxn=None):
        items = sorted(counts.items(), key=lambda kv: -kv[1])
        mx = maxn or max(counts.values())
        colw = colw or CW
        lw = 250; nw = 70
        bw = colw - lw - nw - 20
        for k, v in items:
            lab = (mapping or {}).get(k, k)
            self.d.text((M, self.y + 2), lab, font=F(22), fill=INK)
            x0 = M + lw
            self.d.rectangle([x0, self.y, x0 + bw, self.y + 22], fill=FAINT)
            self.d.rectangle([x0, self.y, x0 + int(bw * v / mx), self.y + 22], fill=INK)
            self.d.text((M + colw - nw, self.y + 2), str(v), font=F(22), fill=MUT)
            self.y += 32
        self.y += 10
    def hist(self, vals, bins, label, colw=None):
        colw = colw or CW
        cnt = [0] * len(bins)
        for v in vals:
            for i in range(len(bins) - 1):
                if bins[i] <= v < bins[i + 1]: cnt[i] += 1; break
            else:
                if v >= bins[-1]: cnt[-1] += 1
        mx = max(1, max(cnt))
        hh = 150; bw = (colw - 20) / len(cnt)
        self.d.text((M, self.y), label, font=F(22), fill=MUT); self.y += 30
        base = self.y + hh
        for i, c in enumerate(cnt):
            x = M + i * bw
            hgt = int(hh * c / mx)
            self.d.rectangle([x + 2, base - hgt, x + bw - 4, base], fill=INK)
            if c: self.d.text((x + bw / 2, base - hgt - 24), str(c), font=F(18), fill=MUT, anchor='ma')
        self.d.line([(M, base), (M + colw, base)], fill=RULE, width=2)
        for i in range(len(bins)):
            if i % 2 == 0:
                self.d.text((M + i * bw, base + 6), str(bins[i]), font=F(17), fill=MUT)
        self.y = base + 34
    def heatmap(self, xs, ys, matrix, xlab, ylab):
        lw = 200; ch = 40
        cw = (CW - lw) / len(xs)
        mx = max(1, max(max(r) for r in matrix))
        self.d.text((M, self.y), ylab + ' × ' + xlab, font=F(22), fill=MUT); self.y += 32
        for j, x in enumerate(xs):
            self.d.text((M + lw + j * cw + cw / 2, self.y), x, font=F(19), fill=MUT, anchor='ma')
        self.y += 28
        for i, y in enumerate(ys):
            self.d.text((M, self.y + 8), y, font=F(20), fill=INK)
            for j in range(len(xs)):
                v = matrix[i][j]
                t = (v / mx) ** 0.6
                col = tuple(int(PAPER[k] + (INK[k] - PAPER[k]) * t) for k in range(3))
                x0 = M + lw + j * cw
                self.d.rectangle([x0, self.y, x0 + cw - 3, self.y + ch - 3], fill=col)
                if v:
                    tc = PAPER if t > 0.5 else INK
                    self.d.text((x0 + cw / 2, self.y + 8), str(v), font=F(19), fill=tc, anchor='ma')
            self.y += ch
        self.y += 16
    def corr(self, fields, labels, mat):
        n = len(fields); lw = 120
        cw = min(60, (CW - lw) / n)
        self.d.text((M, self.y), '数值相关矩阵（Pearson r）', font=F(22), fill=MUT); self.y += 32
        for j, l in enumerate(labels):
            self.d.text((M + lw + j * cw + cw / 2, self.y), l, font=F(18), fill=MUT, anchor='ma')
        self.y += 26
        for i in range(n):
            self.d.text((M, self.y + 8), labels[i], font=F(18), fill=INK)
            for j in range(n):
                r = mat[i][j]
                if r is not None and abs(r) < 0.005: r = 0.0
                if r is None:
                    col = FAINT; txt = '—'
                else:
                    a = abs(r) * 0.85 + 0.1
                    col = tuple(int(PAPER[k] + ((86, 211, 100)[k] if r > 0 else (194, 65, 12)[k] - PAPER[k]) * a) for k in range(3))
                    txt = '%.2f' % r
                x0 = M + lw + j * cw
                self.d.rectangle([x0, self.y, x0 + cw - 3, self.y + cw - 3], fill=col)
                self.d.text((x0 + cw / 2, self.y + cw / 2 - 10), txt, font=F(17), fill=INK, anchor='ma')
            self.y += cw
        self.y += 16
    def scatter(self, pts, xlab, ylab, colorkey):
        hh = 420; pad = 60
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        x0, x1 = min(xs), max(xs); y0, y1 = min(ys), max(ys)
        if x1 == x0: x1 = x0 + 1
        if y1 == y0: y1 = y0 + 1
        ox, oy = M + pad, self.y + hh
        pw, ph = CW - pad - 20, hh - 30
        self.d.text((M, self.y), ylab + '  vs  ' + xlab, font=F(22), fill=MUT); self.y += 30
        oy = self.y + hh - 30
        for i in range(5):
            gx = x0 + (x1 - x0) * i / 4; gy = y0 + (y1 - y0) * i / 4
            px = ox + pw * i / 4; py = oy - ph * i / 4
            self.d.line([(px, oy), (px, oy - ph)], fill=RULE, width=1)
            self.d.line([(ox, py), (ox + pw, py)], fill=RULE, width=1)
            self.d.text((px, oy + 8), '%.1f' % gx, font=F(17), fill=MUT, anchor='ma')
            self.d.text((ox - 8, py - 8), '%.2f' % gy, font=F(17), fill=MUT, anchor='ra')
        for x, y, c in pts:
            px = ox + pw * (x - x0) / (x1 - x0); py = oy - ph * (y - y0) / (y1 - y0)
            self.d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=c)
        self.d.text((M + CW / 2, oy + 34), xlab, font=F(20), fill=MUT, anchor='ma')
        self.y = oy + 64


def pearson(a, b):
    n = len(a)
    if n < 3: return None
    ma = sum(a) / n; mb = sum(b) / n
    sa = sum((x - ma) ** 2 for x in a); sb = sum((x - mb) ** 2 for x in b)
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return sab / math.sqrt(sa * sb) if sa and sb else None


def main():
    rows, dv, g = load()
    n = len(rows)
    def cnt(f):
        c = collections.Counter()
        for r in rows: c[f(r)] += 1
        return dict(c)
    obj = cnt(lambda r: r['object_category']); comp = cnt(lambda r: r['completeness'])
    cam = cnt(lambda r: r['camera_config']); il = cnt(lambda r: V(dv[r['uid']], 'intervention_level'))
    hv = cnt(lambda r: str(V(dv[r['uid']], 'human_in_loop')))
    door = cnt(lambda r: (r['semantic'].get('operation') or {}).get('door_open_method'))
    grasp = cnt(lambda r: (r['semantic'].get('operation') or {}).get('grasp_style'))
    ext = cnt(lambda r: V(dv[r['uid']], 'extract_strategy'))
    place = cnt(lambda r: (r['semantic'].get('operation') or {}).get('placement_target'))
    mq = cnt(lambda r: r['semantic'].get('motion_quality_visual'))
    tag = cnt(lambda r: r['tag'])
    cl = cnt(lambda r: 'C%d' % next(c['cluster'] for c in g['numeric_clusters'] if r['uid'] in c['uids']))
    durs = [(r['numeric'] or {}).get('duration_s') or 0 for r in rows]
    covs = [(r['numeric'] or {}).get('coverage_ratio') or 0 for r in rows]
    # quality
    Q = collections.Counter()
    for r in rows:
        nn = r['numeric'] or {}; sem = r['semantic'] or {}
        if r.get('matches_outcome_label') is False: Q['label'] += 1
        if r.get('timeline_divergent'): Q['td'] += 1
        if (nn.get('coverage_ratio') or 1) < 0.8: Q['lowcov'] += 1
        if r.get('partial'): Q['partial'] += 1
        if r.get('camera_config') == 'wrist_only': Q['wrist'] += 1
        if not r.get('has_ik'): Q['noik'] += 1
        if (nn.get('duration_s') or 0) < 5 or (nn.get('motion_ref_rad_s') or 0) < 0.05 or (nn.get('n_frames') or 0) < 50: Q['degen'] += 1
        if (nn.get('motion_ref_rad_s') or 0) == 0: Q['zero'] += 1
        if V(dv[r['uid']], 'top_occluded') == 'significant': Q['topocc'] += 1
        if V(dv[r['uid']], 'intervention_level') in ('contact', 'takeover', 'suspected'): Q['phys'] += 1
        if r.get('needs_refine'): Q['nr'] += 1
        for a in (sem.get('anomalies') or []):
            t = a.get('type')
            if t in ('miss_grasp', 'slip', 'drop', 'collision'): Q['ano_' + t] += 1
    pages = []
    TOTAL = 9
    # ---- P1 overview ----
    p = Page(1, TOTAL, '概览'); pages.append(p)
    p.d.text((M, p.y), '314 条示教片段', font=F(72), fill=INK); p.y += 92
    p.d.text((M, p.y), '客观特征 · 分布 · 关联 · 运动聚类 · 数据质量', font=F(34), fill=ACC); p.y += 56
    p.d.text((M, p.y), '外卖柜取袋任务 · 双相机 · 10 Hz · 稳定 uid（录制时间戳）', font=F(24), fill=MUT); p.y += 60
    p.d.line([(M, p.y), (W - M, p.y)], fill=INK, width=3); p.y += 34
    kpis = [('示教片段', n), ('完整完成', comp.get('complete', 0)), ('双相机', cam.get('dual', 0)),
            ('人工介入', Q['phys']), ('标签错位', Q['label']), ('时间轴失配', Q['td']),
            ('结构残缺', Q['partial']), ('需细查', Q['nr'])]
    kw = CW / 4
    for i, (lab, v) in enumerate(kpis):
        x = M + (i % 4) * kw; y = p.y + (i // 4) * 130
        p.d.text((x, y), str(v), font=F(56), fill=INK)
        p.d.text((x, y + 66), lab, font=F(22), fill=MUT)
    p.y += 2 * 130 + 20
    p.h2('物体类别'); p.bars(obj, OBJ)
    p.h2('任务完整性'); p.bars(comp, COMP)
    p.h2('相机'); p.bars(cam, CAM)
    p.h2('人工介入等级'); p.bars(il, IL)
    p.h2('人员入镜'); p.bars(hv, HV)
    p.footer()
    # ---- P2 distributions ----
    p = Page(2, TOTAL, '分布'); pages.append(p)
    p.title('特征分布', '类别构成与数值分布（客观计数）')
    half = (CW - 40) / 2
    def two(colA, colB):
        ya = p.y
        for lab, c, mp in colA:
            p.h2(lab); p.bars(c, mp, colw=half)
        yb = p.y
        p.y = ya
        # right column: draw manually offset
        for lab, c, mp in colB:
            p.d.text((M + half + 40, p.y), lab, font=F(30), fill=INK); p.y += 44
            items = sorted(c.items(), key=lambda kv: -kv[1]); mx = max(c.values())
            lw = 150; nw = 50; bw = half - lw - nw - 10
            for k, v in items:
                p.d.text((M + half + 40, p.y + 2), mp.get(k, k), font=F(20), fill=INK)
                x0 = M + half + 40 + lw
                p.d.rectangle([x0, p.y, x0 + bw, p.y + 20], fill=FAINT)
                p.d.rectangle([x0, p.y, x0 + int(bw * v / mx), p.y + 20], fill=INK)
                p.d.text((M + half + 40 + half - nw, p.y + 2), str(v), font=F(20), fill=MUT)
                p.y += 29
            p.y += 10
        p.y = max(yb, p.y)
    two([('开门方式', door, DOOR), ('提取策略', ext, EXT), ('运动质量', mq, MQ)],
        [('抓取', grasp, GRASP), ('放置', place, PLACE), ('来源批次', tag, TAG)])
    p.hist(durs, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90], '片段时长（秒）')
    p.hist(covs, [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0, 1.01], '动作-画面对齐覆盖率')
    p.footer()
    # ---- P3 relationships ----
    p = Page(3, TOTAL, '关联'); pages.append(p)
    p.title('特征关联', '交叉热图 · 相关矩阵 · 散点')
    xs = [OBJ[k] for k in ['paper_takeout_bag', 'green_takeout_bag', 'plastic_bag_other', 'other', 'unknown']]
    ys = [COMP[k] for k in ['complete', 'aborted', 'partial', 'unclear', 'failed']]
    mat = [[sum(1 for r in rows if r['object_category'] == ok and r['completeness'] == ck)
            for ok in ['paper_takeout_bag', 'green_takeout_bag', 'plastic_bag_other', 'other', 'unknown']]
           for ck in ['complete', 'aborted', 'partial', 'unclear', 'failed']]
    p.heatmap(xs, ys, mat, '物体类别', '完整性')
    fields = ['dur', 'cov', 'mot', 'rg', 'sp', 'lp', 'ts', 'it']
    labels = ['时长', '覆盖率', '速度', '重抓', '急动', '停顿', '时长比', '空等']
    def fv(r, f):
        nn = r['numeric'] or {}
        if f == 'dur': return nn.get('duration_s')
        if f == 'cov': return nn.get('coverage_ratio')
        if f == 'mot': return nn.get('motion_ref_rad_s')
        if f == 'rg': return (r['semantic'].get('operation') or {}).get('regrasp_count')
        if f == 'sp': return nn.get('n_accel_spikes')
        if f == 'lp': return lp_len(nn)
        if f == 'ts': return r.get('timeline_scale')
        if f == 'it': return nn.get('idle_trail_s')
    cols = {f: [fv(r, f) for r in rows if isinstance(fv(r, f), (int, float))] for f in fields}
    # pairwise on common episodes
    cm = []
    for i, fi in enumerate(fields):
        row = []
        for j, fj in enumerate(fields):
            pairs = [(fv(r, fi), fv(r, fj)) for r in rows if isinstance(fv(r, fi), (int, float)) and isinstance(fv(r, fj), (int, float))]
            row.append(pearson([a for a, b in pairs], [b for a, b in pairs]))
        cm.append(row)
    p.corr(fields, labels, cm)
    clmap = {u: c['cluster'] for c in g['numeric_clusters'] for u in c['uids']}
    pts = [((r['numeric'] or {}).get('duration_s'), (r['numeric'] or {}).get('motion_ref_rad_s'), CLC[clmap.get(r['uid'], 4)])
           for r in rows if isinstance((r['numeric'] or {}).get('duration_s'), (int, float)) and isinstance((r['numeric'] or {}).get('motion_ref_rad_s'), (int, float))]
    p.scatter(pts, '片段时长（秒）', '运动速度参考（rad/s）', 'cluster')
    p.text('着色 = 运动风格（见下页）。点 = 单条示教片段。', sz=20, fill=MUT)
    p.footer()
    # ---- P4 clusters ----
    p = Page(4, TOTAL, '运动聚类'); pages.append(p)
    p.title('运动聚类（5 型）', '对主段数值特征标准化后 k-means；每型给质心剖面与构成')
    for c in sorted(g['numeric_clusters'], key=lambda c: -c['n']):
        k = c['cluster']; cen = c['centroid']
        p.d.rectangle([M, p.y, M + 14, p.y + 96], fill=CLC[k])
        p.d.text((M + 30, p.y), CL[k], font=F(32), fill=INK)
        p.d.text((W - M, p.y), '%d 条' % c['n'], font=F(32), fill=INK, anchor='ra')
        p.y += 44
        prof = '时长 %.0fs · 速度 %.2f · 急动 %.1f · 收尾空等 %.2fs · 重抓事件 %.1f' % (
            cen['duration_s'], cen['motion_ref_rad_s'], cen['n_accel_spikes'], cen['idle_trail_s'], cen['n_gripper_events'])
        p.d.text((M + 30, p.y), prof, font=F(21), fill=MUT); p.y += 30
        oc = c.get('object') or {}; cc = c.get('completeness') or {}
        top_obj = max(oc, key=oc.get) if oc else '—'
        p.d.text((M + 30, p.y), '物体倾向 %s %d%% · 完整完成 %d%%' % (OBJ.get(top_obj, top_obj), round(100 * oc.get(top_obj, 0) / c['n']), round(100 * cc.get('complete', 0) / c['n'])), font=F(21), fill=MUT)
        p.y += 40
        p.d.line([(M, p.y), (W - M, p.y)], fill=RULE, width=1); p.y += 18
    p.h2('高频特征组合（规则组 Top 8）')
    for grp in sorted(g['rule_groups'], key=lambda x: -x['n'])[:8]:
        kk = grp['group_key']
        hl = '是' if kk['human_in_loop'] is True else ('否' if kk['human_in_loop'] is False else '未知')
        s = '%s · %s · %s · 人入镜%s' % (OBJ.get(kk['object_category'], kk['object_category']), COMP.get(kk['completeness'], kk['completeness']), CAM.get(kk['camera_config'], kk['camera_config']), hl)
        p.d.text((M, p.y), s, font=F(21), fill=INK)
        p.d.text((W - M, p.y), '%d 条' % grp['n'], font=F(21), fill=MUT, anchor='ra')
        p.y += 32
    p.footer()
    # ---- P5 quality ----
    p = Page(5, TOTAL, '质量问题'); pages.append(p)
    p.title('数据质量问题', '客观缺陷清单（条数 = 涉及片段；异常类另给事件次数）')
    qrows = [
        ('记录标签与画面不一致', Q['label'], 'outcome 标 goal_reached 但画面零运动/门未关/人手取袋'),
        ('动作-画面时间轴失配', Q['td'], '相机跨度与对齐网格跨度比 >1.5，事件时刻不可对齐'),
        ('对齐覆盖率偏低', Q['lowcov'], '有效帧/网格点 <0.8，数值未覆盖完整动作'),
        ('结构残缺', Q['partial'], '仅腕部相机 %d / 缺控制流 %d / 过短 %d' % (Q['wrist'], Q['noik'], Q['partial'] - Q['wrist'] - Q['noik'])),
        ('空片段 / 零运动', Q['degen'], '时长<5s 或速度≈0 或帧数<50；其中严格零运动 %d' % Q['zero']),
        ('人工触碰或接管', Q['phys'], '人手移动物体/柜体或接管收尾，污染动作标签'),
        ('顶视角严重遮挡', Q['topocc'], 'top 画面被人体/设备长时间遮挡，证据不足'),
        ('抓空', Q['ano_miss_grasp'], '夹爪对位后未形成抓取（事件次数）'),
        ('滑脱', Q['ano_slip'], '提手摩擦受力滑脱风险（事件次数）'),
        ('掉落', Q['ano_drop'], '物体脱离夹爪掉落（事件次数）'),
        ('碰撞', Q['ano_collision'], '夹爪/臂身与物体或柜体接触碰撞（事件次数）'),
        ('需细查', Q['nr'], '12 帧总览不足以判定，建议事件锚定细查'),
    ]
    for name, v, desc in qrows:
        p.d.text((M, p.y), name, font=F(26), fill=INK)
        p.d.text((W - M, p.y), str(v), font=F(26), fill=ACC, anchor='ra')
        p.y += 34
        p.d.text((M + 20, p.y), desc, font=F(20), fill=MUT); p.y += 30
        p.d.line([(M, p.y), (W - M, p.y)], fill=RULE, width=1); p.y += 12
    p.y += 8
    p.text('注：夹爪阈值开合事件 ≠ 抓取/释放时刻（死区漏检、滞后、首对常为开门）。', sz=21, fill=ACC)
    p.text('注：人员入镜 %d 条属遥操作采集常态，不等于人工介入；真正物理介入仅 %d 条。' % (hv.get('True', 0), Q['phys']), sz=21, fill=ACC)
    p.footer()
    # ---- P6-8 examples ----
    ex_uids = ['20261125T121706688545Z']
    paper = next(r['uid'] for r in rows if r['object_category'] == 'paper_takeout_bag' and r['completeness'] == 'complete' and r['camera_config'] == 'dual' and V(dv[r['uid']], 'intervention_level') == 'none')
    bad = next(r['uid'] for r in rows if r.get('matches_outcome_label') is False)
    ex_uids += [paper, bad]
    byuid = {r['uid']: r for r in rows}
    for i, u in enumerate(ex_uids):
        p = Page(6 + i, TOTAL, '示例 %d' % (i + 1)); pages.append(p)
        r = byuid[u]; sem = r['semantic']; nn = r['numeric'] or {}
        p.title('示例 %d · %s' % (i + 1, u), '%s · %s · %s' % (OBJ.get(r['object_category'], ''), COMP.get(r['completeness'], ''), CAM.get(r['camera_config'], '')))
        sp = os.path.join(WORK, 'sheets_flat', u + '.jpg')
        if os.path.exists(sp):
            im = Image.open(sp).convert('RGB')
            tw = CW; th = int(im.height * tw / im.width)
            if th > 900: th = 900; tw = int(im.width * th / im.height)
            im = im.resize((tw, th))
            p.im.paste(im, (M, p.y)); p.y += th + 16
        p.text('抽帧总览：top 行 + wrist 行，各 12 帧；时间戳为原始视频时刻。', sz=19, fill=MUT)
        op = sem.get('operation') or {}
        p.text('观察目标：%s' % sem.get('task', {}).get('observed_goal', '—'), sz=22)
        p.text('操作：开门 %s · 抓取 %s · 提取 %s · 放置 %s · 重抓 %s' % (
            DOOR.get(op.get('door_open_method'), '—'), GRASP.get(op.get('grasp_style'), '—'),
            EXT.get(V(dv[u], 'extract_strategy'), '—'), PLACE.get(op.get('placement_target'), '—'), op.get('regrasp_count', '—')), sz=22)
        p.text('数值：时长 %.1fs · 覆盖率 %.2f · 速度 %.2f · 介入 %s' % (
            nn.get('duration_s') or 0, nn.get('coverage_ratio') or 0, nn.get('motion_ref_rad_s') or 0, IL.get(V(dv[u], 'intervention_level'), '—')), sz=22)
        tk = sem.get('task') or {}
        p.text('完成证据：%s' % (tk.get('completion_evidence') or '—')[:110], sz=20, fill=MUT)
        npres = len(tk.get('phases_present') or []); nmiss = len(tk.get('phases_missing') or [])
        p.text('阶段覆盖 %d/%d · 判读置信 %.2f' % (npres, npres + nmiss, sem.get('confidence') or 0), sz=20, fill=MUT)
        ano = sem.get('anomalies') or []
        p.h2('异常与发现')
        for a in ano[:4]:
            p.text('· [%s] %ss %s' % (a.get('severity'), a.get('time_s'), (a.get('description') or '')[:60]), sz=20, fill=MUT)
        disc = sem.get('discoveries')
        if isinstance(disc, str): p.text('发现：%s' % disc[:110], sz=20, fill=MUT)
        p.footer()
    # ---- P9 methods ----
    p = Page(9, TOTAL, '方法与口径'); pages.append(p)
    p.title('方法与口径', '可复现、可审计的数据画像')
    for t in [
        '稳定标识：uid = 文件名录制时间戳，目录路径仅作可变元数据；按 uid 断点续扫。',
        '原始与语义分离：确定性数值/HDF5 attrs 存 raw_features；Agent 视觉推断存 semantic，互不覆盖。',
        '只读：源录制不移动、不修改；所有产物为旁路分析文件。',
        '数值口径：10 Hz 对齐网格；主段取最大帧数段；覆盖率=有效帧/网格点；时长比=相机跨度/网格跨度。',
        '最长中途停顿：null=无中途停顿；[起,止] 区间，长度=止−起（全数据最大 1.6s）。',
        '人工介入按断言级判定：否定句/建议句/遥操作入镜不计；物理介入仅 %d 条。' % Q['phys'],
        '运动聚类：主段数值标准化后 k-means(k=5)；规则组=物体×完整性×相机×人入镜。',
        '展示口径：自然中文见 docs/display_glossary.md；训练决策（分层/入选条件/划分/对照池）仅见训练集筛选方案，不在本画像。',
        '代码与交互版：github.com/ruali-dev/lerobot-clean（Scripts + Skill，无服务/无模型API）。',
    ]:
        p.text('· ' + t, sz=22, gap=14)
    p.footer()
    out1 = os.path.join(ROOT, '数据特征报告-314.pdf')
    out2 = os.path.join(os.path.dirname(ROOT), '数据特征报告-314.pdf')
    ims = [pg.im for pg in pages]
    if os.environ.get('PDF_DEBUG'):
        os.makedirs(os.path.join(WORK, '_pdfpages'), exist_ok=True)
        for i, pg in enumerate(pages):
            pg.im.save(os.path.join(WORK, '_pdfpages', 'p%d.png' % (i + 1)))
    ims[0].save(out1, save_all=True, append_images=ims[1:], resolution=DPI)
    ims[0].save(out2, save_all=True, append_images=ims[1:], resolution=DPI)
    print('PDF pages', len(ims), '->', out2, 'MB', round(os.path.getsize(out2) / 1e6, 2))


if __name__ == '__main__':
    main()