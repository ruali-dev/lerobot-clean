#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Curated training-set selection over the 314-episode feature table.

Read-only. Inputs : work/dataset.jsonl, work/features_v11.jsonl, work/groups.json,
                    work/metrics_flat/<uid>.json
Outputs: work/selection.json, work/selection_summary.json, 训练集筛选方案.md
"""
import json, os, collections, statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')


def load():
    rows = [json.loads(l) for l in open(os.path.join(WORK, 'dataset.jsonl'), encoding='utf-8') if l.strip()]
    dv = {}
    for l in open(os.path.join(WORK, 'features_v11.jsonl'), encoding='utf-8'):
        if l.strip():
            r = json.loads(l)
            dv[r['uid']] = r['derived']
    g = json.load(open(os.path.join(WORK, 'groups.json'), encoding='utf-8'))
    cl = {}
    for c in g['numeric_clusters']:
        for u in c['uids']:
            cl[u] = c['cluster']
    rg = {}
    for grp in g['rule_groups']:
        for u in grp['uids']:
            rg[u] = grp['group_key']
    return rows, dv, cl, rg


def V(d, k):
    x = d.get(k)
    return x.get('v') if isinstance(x, dict) else x


def structural(uid):
    p = os.path.join(WORK, 'metrics_flat', uid + '.json')
    if not os.path.exists(p):
        return {}
    m = json.load(open(p, encoding='utf-8'))
    return {'excluded': m.get('excluded'), 'eligibility': m.get('eligibility'),
            'recording_valid': m.get('recording_valid'), 'n_segments': len(m.get('segments') or [])}


def gates(r, d):
    """Return list of failed gate ids (empty == passes all hard gates)."""
    n = r.get('numeric') or {}
    sem = r.get('semantic') or {}
    sc = sem.get('scene') or {}
    op = sem.get('operation') or {}
    f = []
    cov = n.get('coverage_ratio')
    dur = n.get('duration_s') or 0
    mot = n.get('motion_ref_rad_s') or 0
    nf = n.get('n_frames') or 0
    if r.get('completeness') != 'complete':
        f.append('G1_completeness')
    if r.get('matches_outcome_label') is False:
        f.append('G2_label_mismatch')
    if r.get('partial') or not r.get('has_ik') or r.get('camera_config') != 'dual':
        f.append('G3_structure')
    if r.get('timeline_divergent') or (cov is not None and cov < 0.80) or (n.get('n_segments') or 1) > 2:
        f.append('G4_timeline')
    if dur < 5 or mot < 0.05 or nf < 50:
        f.append('G5_degenerate')
    if V(d, 'intervention_level') in ('contact', 'takeover', 'suspected'):
        f.append('G6_intervention')
    if sc.get('cabinet_present') is not True or sc.get('object_initial_location') != 'inside_cabinet' or sc.get('cabinet_door_initial') != 'closed':
        f.append('G7_scene')
    if r.get('object_category') not in ('paper_takeout_bag', 'green_takeout_bag', 'plastic_bag_other', 'other'):
        f.append('G8_object')
    if op.get('grasp_style') != 'handle_hook' or op.get('placement_target') != 'table' \
       or op.get('door_open_method') not in ('edge_pull', 'pull_handle') or V(d, 'extract_strategy') == 'drag':
        f.append('G9_strategy')
    if V(d, 'top_occluded') == 'significant':
        f.append('G10_top_occluded')
    if (r.get('confidence') or 0) < 0.6:
        f.append('G11_low_confidence')
    return f


def quality(r, d):
    n = r.get('numeric') or {}
    sem = r.get('semantic') or {}
    op = sem.get('operation') or {}
    rg = op.get('regrasp_count')
    rg = rg if isinstance(rg, int) else 99
    mq = sem.get('motion_quality_visual')
    cov = n.get('coverage_ratio') or 0
    lp = n.get('longest_pause_s')
    # longest_pause_s is null (no interior pause) or [start_s, end_s].
    # Use the pause DURATION (end - start); null => no mid-episode pause => 0.
    if isinstance(lp, (list, tuple)) and len(lp) == 2:
        lp = float(lp[1]) - float(lp[0])
    elif isinstance(lp, (int, float)):
        lp = float(lp)
    else:
        lp = 0.0
    it = n.get('idle_trail_s') or 0
    t1 = (mq in ('smooth', 'moderate') and rg <= 2 and cov >= 0.95
          and r.get('object_category') in ('paper_takeout_bag', 'green_takeout_bag')
          and V(d, 'intervention_level') in ('none', 'visible_only')
          and it <= 0.3 and lp <= 8)
    t2 = (rg <= 4 and mq != 'jerky')
    return {'t1': t1, 't2': t2, 'regrasp': rg, 'mq': mq, 'cov': cov, 'longest_pause': lp, 'idle_trail': it}


def dist(uids, rows, dv, cl, keys):
    idx = {r['uid']: r for r in rows}
    out = {}
    for k in keys:
        c = collections.Counter()
        for u in uids:
            r = idx[u]
            if k == 'cluster':
                c[str(cl.get(u))] += 1
            elif k == 'intervention':
                c[str(V(dv[u], 'intervention_level'))] += 1
            elif k == 'door_open_method':
                c[str(((r.get('semantic') or {}).get('operation') or {}).get('door_open_method'))] += 1
            elif k == 'motion_quality':
                c[str((r.get('semantic') or {}).get('motion_quality_visual'))] += 1
            elif k == 'extract_strategy':
                c[str(V(dv[u], 'extract_strategy'))] += 1
            elif k == 'regrasp_bin':
                rg = ((r.get('semantic') or {}).get('operation') or {}).get('regrasp_count')
                rg = rg if isinstance(rg, int) else -1
                c['0' if rg == 0 else '1-2' if rg <= 2 else '3-4' if rg <= 4 else '5+' if rg >= 5 else 'unknown'] += 1
            elif k == 'duration_bin':
                ds = (r.get('numeric') or {}).get('duration_s') or 0
                c['<20' if ds < 20 else '20-30' if ds < 30 else '30-40' if ds < 40 else '40-50' if ds < 50 else '50+'] += 1
            elif k == 'human_visible':
                c[str(V(dv[u], 'human_in_loop'))] += 1
            else:
                c[str(r.get(k))] += 1
        out[k] = dict(c.most_common())
    return out


def numstats(uids, rows):
    idx = {r['uid']: r for r in rows}
    res = {}
    for k in ['duration_s', 'coverage_ratio', 'motion_ref_rad_s', 'n_accel_spikes']:
        v = sorted((idx[u].get('numeric') or {}).get(k) for u in uids if isinstance((idx[u].get('numeric') or {}).get(k), (int, float)))
        if v:
            res[k] = {'n': len(v), 'min': round(v[0], 3), 'med': round(v[len(v) // 2], 3),
                      'mean': round(st.mean(v), 3), 'max': round(v[-1], 3)}
    return res


def main():
    rows, dv, cl, rg = load()
    idx = {r['uid']: r for r in rows}
    fail = collections.Counter()
    fail_combo = collections.Counter()
    pool, excluded = [], []
    qmap = {}
    for r in rows:
        u = r['uid']
        d = dv[u]
        f = gates(r, d)
        q = quality(r, d)
        qmap[u] = q
        for x in f:
            fail[x] += 1
        if f:
            fail_combo['+'.join(f)] += 1
            excluded.append({'uid': u, 'failed': f, 'tag': r['tag'], 'completeness': r['completeness'],
                             'object': r['object_category'], 'camera': r['camera_config'],
                             'intervention': V(d, 'intervention_level'), 'cluster': cl.get(u)})
        else:
            pool.append(u)
    t1 = [u for u in pool if qmap[u]['t1']]
    t2 = [u for u in pool if not qmap[u]['t1'] and qmap[u]['t2']]
    t3 = [u for u in pool if not qmap[u]['t1'] and not qmap[u]['t2']]

    # experiment pools (from excluded + special slices)
    ep = {}
    ep['E1_wrist_only'] = [r['uid'] for r in rows if r.get('camera_config') == 'wrist_only']
    ep['E2_drag_strategy'] = [u for u in idx if V(dv[u], 'extract_strategy') == 'drag']
    ep['E3_failure_recovery'] = [r['uid'] for r in rows if r.get('completeness') in ('aborted', 'failed', 'partial')]
    ep['E4_timeline_repair'] = [r['uid'] for r in rows if r.get('timeline_divergent') or ((r.get('numeric') or {}).get('coverage_ratio') or 1) < 0.8]
    ep['E5_scene_variant'] = [r['uid'] for r in rows if ((r.get('semantic') or {}).get('scene') or {}).get('cabinet_present') is not True or ((r.get('semantic') or {}).get('scene') or {}).get('object_initial_location') != 'inside_cabinet']
    ep['E6_label_fix'] = [r['uid'] for r in rows if r.get('matches_outcome_label') is False]
    ep['E7_physical_intervention'] = [u for u in idx if V(dv[u], 'intervention_level') in ('contact', 'takeover', 'suspected')]
    ep['E8_no_ik'] = [r['uid'] for r in rows if not r.get('has_ik')]
    # human contrast inside T1+T2
    train_all = t1 + t2
    ep['H_none'] = [u for u in train_all if V(dv[u], 'intervention_level') == 'none']
    ep['H_visible'] = [u for u in train_all if V(dv[u], 'intervention_level') == 'visible_only']

    # stratified split 90/10 over T1+T2 by object x door_method x cluster
    strata = collections.defaultdict(list)
    for u in train_all:
        r = idx[u]
        dm = ((r.get('semantic') or {}).get('operation') or {}).get('door_open_method')
        strata[(r['object_category'], dm, cl.get(u))].append(u)
    val = []
    for k, us in sorted(strata.items(), key=lambda x: str(x[0])):
        us = sorted(us)
        nv = max(1, round(len(us) * 0.10)) if len(us) >= 5 else 0
        val += us[::max(1, len(us) // nv)][:nv] if nv else []
    val = sorted(set(val))
    train = [u for u in train_all if u not in set(val)]

    keys = ['object_category', 'tag', 'completeness', 'camera_config', 'door_open_method', 'motion_quality',
            'extract_strategy', 'intervention', 'human_visible', 'cluster', 'regrasp_bin', 'duration_bin']
    summary = {
        'n_total': len(rows),
        'gate_failures': dict(fail.most_common()),
        'gate_fail_combos_top': dict(fail_combo.most_common(15)),
        'n_pool': len(pool), 'n_excluded': len(excluded),
        'tiers': {'T1_core': len(t1), 'T2_extended': len(t2), 'T3_review': len(t3)},
        'split': {'train': len(train), 'val': len(val)},
        'dist': {
            'T1': dist(t1, rows, dv, cl, keys),
            'T2': dist(t2, rows, dv, cl, keys),
            'T1+T2': dist(train_all, rows, dv, cl, keys),
            'pool': dist(pool, rows, dv, cl, keys),
            'all314': dist([r['uid'] for r in rows], rows, dv, cl, keys),
        },
        'numstats': {'T1': numstats(t1, rows), 'T2': numstats(t2, rows), 'T1+T2': numstats(train_all, rows)},
        'experiment_pools': {k: len(v) for k, v in ep.items()},
    }
    sel = {'tiers': {'T1_core': t1, 'T2_extended': t2, 'T3_review': t3},
           'split': {'train': train, 'val': val},
           'excluded': excluded, 'experiment_pools': ep,
           'per_episode': {u: {'failed': gates(idx[u], dv[u]), 'quality': qmap[u],
                               'intervention': V(dv[u], 'intervention_level'),
                               'human_in_loop': V(dv[u], 'human_in_loop'),
                               'human_hand_on_object': V(dv[u], 'human_hand_on_object'),
                               'extract_strategy': V(dv[u], 'extract_strategy'),
                               'door_stay_open': V(dv[u], 'door_stay_open'),
                               'placement_upright': V(dv[u], 'placement_upright'),
                               'top_occluded': V(dv[u], 'top_occluded'),
                               'cluster': cl.get(u), 'rule_group': rg.get(u)} for u in idx}}
    json.dump(sel, open(os.path.join(WORK, 'selection.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(summary, open(os.path.join(WORK, 'selection_summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: summary[k] for k in ['n_total', 'gate_failures', 'n_pool', 'n_excluded', 'tiers', 'split', 'experiment_pools']}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()