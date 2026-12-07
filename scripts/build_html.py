#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a single standalone HTML explorer for the dataset feature table.

Embeds compact per-episode JSON + WebP base64 frame sheets. No external deps.
Dataset-specific display content (titles, labels, colours) comes from the report
profile (config/report_profile.json); the visual template stays generic.
Inputs : work/dataset.jsonl, work/features_v11.jsonl, work/groups.json,
         work/selection.json, work/selection_summary.json, work/sheets_flat/<uid>.jpg
Output : <profile.out_html> in the repo root.
"""
import json, os, io, base64, sys
import report_profile as RP
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')
TPL = os.path.join(ROOT, 'templates', 'viz_template.html')
WEBP_W, WEBP_Q = 1000, 42
P = RP.load()


def jload(p):
    return json.load(open(p, encoding='utf-8'))


def S(x, n=None):
    if x is None:
        return ''
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    return s[:n] if n else s


def V(d, k):
    x = d.get(k)
    return x.get('v') if isinstance(x, dict) else x


def main():
    rows = [json.loads(l) for l in open(os.path.join(WORK, 'dataset.jsonl'), encoding='utf-8') if l.strip()]
    dv = {}
    for l in open(os.path.join(WORK, 'features_v11.jsonl'), encoding='utf-8'):
        if l.strip():
            r = json.loads(l)
            dv[r['uid']] = r['derived']
    sel = jload(os.path.join(WORK, 'selection.json'))
    summ = jload(os.path.join(WORK, 'selection_summary.json'))
    g = jload(os.path.join(WORK, 'groups.json'))
    cl = {}
    for c in g['numeric_clusters']:
        for u in c['uids']:
            cl[u] = c['cluster']
    rg = {}
    for grp in g['rule_groups']:
        for u in grp['uids']:
            rg[u] = grp['group_key']
    tier = {}
    for t, us in sel['tiers'].items():
        for u in us:
            tier[u] = {'T1_core': 'T1', 'T2_extended': 'T2', 'T3_review': 'T3'}[t]
    for e in sel['excluded']:
        tier[e['uid']] = 'X'
    split = {}
    for u in sel['split']['train']:
        split[u] = 'train'
    for u in sel['split']['val']:
        split[u] = 'val'
    failed = {e['uid']: e['failed'] for e in sel['excluded']}

    eps = []
    for r in rows:
        u = r['uid']
        n = r.get('numeric') or {}
        sem = r.get('semantic') or {}
        op = sem.get('operation') or {}
        ob = sem.get('object') or {}
        tk = sem.get('task') or {}
        d = dv[u]
        rgc = op.get('regrasp_count')
        ano = [{'type': a.get('type'), 'sev': a.get('severity'), 'time': a.get('time_s'),
                'desc': S(a.get('description'), 220)} for a in (sem.get('anomalies') or []) if isinstance(a, dict)]
        eps.append({
            'u': u, 'tag': r.get('tag'), 'dir': r.get('dir'),
            'tier': tier.get(u, 'X'), 'split': split.get(u), 'cl': cl.get(u, -1), 'rule_group': rg.get(u),
            'object_category': r.get('object_category'), 'completeness': r.get('completeness'),
            'outcome': r.get('outcome_label'), 'ml': r.get('matches_outcome_label'),
            'cam': r.get('camera_config'), 'ik': r.get('has_ik'), 'p': r.get('partial'),
            'ts': r.get('timeline_scale'), 'td': r.get('timeline_divergent'),
            'cov': n.get('coverage_ratio'), 'dur': n.get('duration_s'), 'nf': n.get('n_frames'),
            'mot': n.get('motion_ref_rad_s'), 'sp': n.get('n_accel_spikes'),
            'lp': n.get('longest_pause_s'), 'it': n.get('idle_trail_s'),
            'door_open_method': op.get('door_open_method'), 'grasp_style': op.get('grasp_style'),
            'es': V(d, 'extract_strategy'), 'placement_target': op.get('placement_target'),
            'rg': rgc if isinstance(rgc, int) else None,
            'motion_quality_visual': sem.get('motion_quality_visual'),
            'il': V(d, 'intervention_level'), 'hv': V(d, 'human_in_loop'), 'hh': V(d, 'human_hand_on_object'),
            'to': V(d, 'top_occluded'), 'dso': V(d, 'door_stay_open'), 'pu': V(d, 'placement_upright'),
            'cf': r.get('confidence'), 'nr': r.get('needs_refine'), 'fg': failed.get(u, []),
            'sem': {'color': ob.get('color'), 'brand': S(ob.get('brand_text'), 40),
                    'goal': S(tk.get('observed_goal'), 200), 'anomalies': ano,
                    'disc': S(sem.get('discoveries'), 500)},
        })

    presets = {'pool': [e['u'] for e in eps if e['tier'] != 'X'],
               'T1T2': sel['tiers']['T1_core'] + sel['tiers']['T2_extended'],
               'train': sel['split']['train'], 'val': sel['split']['val']}
    presets.update(sel['experiment_pools'])
    n_phys = sum(1 for e in eps if e['il'] in ('contact', 'takeover', 'suspected'))
    meta = {'n': len(eps), 'n_pool': summ['n_pool'], 'n_excluded': summ['n_excluded'],
            'split': {'train': len(sel['split']['train']), 'val': len(sel['split']['val'])},
            'n_phys': n_phys, 'gate_failures': summ['gate_failures'], 'presets': presets}

    # images
    imgs = {}
    miss = []
    for i, r in enumerate(rows):
        u = r['uid']
        p = os.path.join(WORK, 'sheets_flat', u + '.jpg')
        if not os.path.exists(p):
            miss.append(u)
            continue
        im = Image.open(p).convert('RGB')
        im.thumbnail((WEBP_W, 100000))
        b = io.BytesIO()
        im.save(b, 'WEBP', quality=WEBP_Q, method=5)
        imgs[u] = base64.b64encode(b.getvalue()).decode('ascii')
        if (i + 1) % 60 == 0:
            print('img', i + 1, flush=True)
    print('images', len(imgs), 'missing', len(miss), flush=True)

    tpl = open(TPL, encoding='utf-8').read()
    data_json = json.dumps({'meta': meta, 'episodes': eps}, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    imgs_json = json.dumps(imgs, separators=(',', ':'))
    prof = {k: P[k] for k in ('title', 'subtitle', 'task_line', 'html_title', 'labels', 'object_colors', 'cluster_colors')}
    profile_json = json.dumps(prof, ensure_ascii=False, separators=(',', ':')).replace('</', '<' + chr(92) + '/')
    html = (tpl.replace('__DATA_JSON__', data_json).replace('__IMAGES_JSON__', imgs_json)
            .replace('__PROFILE_JSON__', profile_json).replace('__HTML_TITLE__', P['html_title']))
    out = os.path.join(ROOT, P['out_html'])
    with open(out, 'w', encoding='utf-8') as f:
        f.write(html)
    print('HTML MB', round(len(html.encode('utf-8')) / 1e6, 2), '->', out, flush=True)


if __name__ == '__main__':
    main()