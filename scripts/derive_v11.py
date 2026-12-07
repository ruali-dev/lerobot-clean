#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Derive schema-v1.1 structured features from existing semantic records (text only).

Read-only on raw data. Inputs: work/dataset.jsonl (raw+semantic joint).
Outputs: work/features_v11.jsonl, work/derivation_stats.json

Every derived field carries a source tag:
  token   = worker wrote an explicit key=value pseudo-structured tag (authoritative)
  text    = deterministic Chinese/English evidence pattern (heuristic)
  none    = no evidence found -> unknown
"""
import json, re, os, collections, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')

TRUE = {'true', 'yes', 'y', '1'}
FALSE = {'false', 'no', 'n', '0'}
UNK = {'unknown', 'uncertain', 'n/a', 'na', 'none', 'unclear', '?'}


def S(x):
    if x is None:
        return ''
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


def norm_bool(v):
    if v is None:
        return None
    v = str(v).strip().lower()
    if v in TRUE:
        return True
    if v in FALSE:
        return False
    return None


def corpus(sem):
    """Return list of (field, text) so we can keep provenance."""
    out = []
    for k in ['discoveries', 'refine_reason', '_evidence_limits', 'timeline_mismatch']:
        out.append((k, S(sem.get(k))))
    for sub in ['object', 'scene', 'initial_state', 'task', 'operation']:
        d = sem.get(sub) or {}
        if isinstance(d, dict):
            for kk, vv in d.items():
                out.append((sub + '.' + kk, S(vv)))
    for i, a in enumerate(sem.get('anomalies') or []):
        if isinstance(a, dict):
            out.append(('anomalies[%d].%s' % (i, a.get('type', '?')), S(a.get('description'))))
    return [(f, t) for f, t in out if t]


TOKEN_RX = re.compile(r'([A-Za-z_][A-Za-z0-9_]{2,})\s*[=:]\s*([A-Za-z0-9_./+\-]{1,28})')
SKIP_KEYS = {'schema_version', 'uid', 'time_s', 'severity', 'type', 'duration_s', 'motion_ref_rad_s',
             'end_motion_ratio', 'n_idle_spans', 'outcome_label', 'tag', 'camera_config', 'partial',
             'contents', 'accel_spike_threshold', 'n_frames', 'coverage_ratio'}


def tokens(cor):
    """key -> (value, field). First explicit occurrence wins; later ones kept as alternates."""
    got = {}
    for f, t in cor:
        for k, v in TOKEN_RX.findall(t):
            if k in SKIP_KEYS:
                continue
            if k not in got:
                got[k] = (v, f)
    return got


# --- evidence patterns -------------------------------------------------------
NEG_HUMAN = re.compile(r'(未见|无|没有|未出现|不曾|全程无)[^。；|]{0,12}(人手|人体|操作员|操作者|人工介入|人入镜)'
                       r'|human_in_loop\s*[=:]\s*(no|false)'
                       r'|(未见|无)[^。；|]{0,8}(手|人)[^。；|]{0,6}入镜')
# Strong = asserted physical contact / takeover. Weak = speculative or setup-only.
STRONG_CONTACT = re.compile(r'人工(取走|拿走|取出|接管|放置|搬走|完成|收尾)|人手(取走|拿走|提起|扶住|按住|压在|压住|托住|接管)'
                            r'|伸手接管|人手与机器人同时接触|(手掌|人手|手)(扶住|按住|压在|压住|托住)'
                            r'|(末段|最后|随后)[^。；|]{0,6}用手|操作员伸手(取|拿|提)|用手(取走|拿走|提起|扶住|按住)'
                            r'|替代了机器人|由人(完成|取走|拿走)')
WEAK_CONTACT = re.compile(r'人工(纠偏|调整|布景|布置|干预|摆放|介入)|人手入镜|最后有人手|人手接触|人工取|人工放')
NEG_GUARD = re.compile(r'(没有|未见|无|不曾|未出现|是否|可能|疑|若|如果|难以|不足以|无法|并非|不是)')
SUGGEST = re.compile(r'(建议|可作为|新特征|候选|后续|未来|应作为|值得|特征样本|检测特征|独立的强特征)')
VISIBLE = re.compile(r'(操作员|操作者|人手|人体|工作人员|操作者的|人)[^。；|]{0,20}(入镜|入画|出现|身影|身体|俯身|脚部|手部|手机|录像|拍照|站在)'
                     r'|手持[^。；|]{0,8}(示教|遥控|设备|器)'
                     r'|(示教器|遥控器|手持器|teach\s*pendant)'
                     r'|(手|人体|脚)[^。；|]{0,8}(入镜|入画)'
                     r'|human_in_loop\s*[=:]\s*(yes|true)')
TAKEOVER = re.compile(r'人工接管|伸手接管|人工取走|人手取走|替代了机器人|人工完成|由人(完成|取走|拿走)|人工收尾|操作员伸手(取|拿)')


def asserted(rx, full):
    """Return first match that is an assertion (not negated / not a feature suggestion)."""
    for m in rx.finditer(full):
        pre = full[max(0, m.start() - 16):m.start()]
        if NEG_GUARD.search(pre):
            continue
        s0 = max(full.rfind(c, 0, m.start()) for c in '。；|')
        s1 = full.find('。', m.end())
        sent = full[s0 + 1: s1 if s1 > 0 else len(full)]
        if SUGGEST.search(sent):
            continue
        return m
    return None


def derive(sem, flags):
    cor = corpus(sem)
    tk = tokens(cor)
    full = ' | '.join(t for _, t in cor)
    d = {}

    def put(name, val, src, ev=None):
        d[name] = {'v': val, 'src': src}
        if ev:
            d[name]['ev'] = ev[:160]

    # human_in_loop
    if 'human_in_loop' in tk:
        v, f = tk['human_in_loop']
        b = norm_bool(v)
        put('human_in_loop', b if b is not None else 'unknown', 'token', f + '=' + v)
    else:
        pos = asserted(VISIBLE, full)
        neg = NEG_HUMAN.search(full)
        if pos:
            put('human_in_loop', True, 'text', pos.group(0))
        elif neg:
            put('human_in_loop', False, 'text', neg.group(0))
        elif flags.get('human_in_loop') is True:
            put('human_in_loop', 'unknown', 'flag_only', 'aggregate flag only, no asserted evidence')
        else:
            put('human_in_loop', False, 'none', 'no human evidence in record')

    # human_hand_on_object
    if 'human_hand_on_object' in tk:
        v, f = tk['human_hand_on_object']
        b = norm_bool(v)
        put('human_hand_on_object', b if b is not None else 'unknown', 'token', f + '=' + v)
    else:
        m = asserted(STRONG_CONTACT, full)
        w = asserted(WEAK_CONTACT, full)
        if m:
            put('human_hand_on_object', True, 'text', m.group(0))
        elif w:
            put('human_hand_on_object', 'suspected', 'text_weak', w.group(0))
        elif re.search(r'human_hand_on_object\s*[=:]\s*(no|false)', full) or NEG_HUMAN.search(full):
            put('human_hand_on_object', False, 'text', 'negated / no contact evidence')
        else:
            put('human_hand_on_object', False, 'none', 'no contact evidence in record')

    # intervention level (explicit token overrides text inference)
    hh = d['human_hand_on_object']['v']
    hil = d['human_in_loop']['v']
    hsrc = d['human_hand_on_object']['src']
    if hh is True and hsrc == 'token':
        lvl = 'takeover' if asserted(TAKEOVER, full) else 'contact'
    elif hh is True:
        lvl = 'takeover' if asserted(TAKEOVER, full) else 'contact'
    elif hh == 'suspected':
        lvl = 'suspected'
    elif hh is False and hsrc == 'token':
        lvl = 'visible_only' if hil is True else ('unknown' if hil == 'unknown' else 'none')
    elif hil is True:
        lvl = 'visible_only'
    elif hil == 'unknown':
        lvl = 'unknown'
    else:
        lvl = 'none'
    put('intervention_level', lvl, 'derived', '')

    # extract strategy
    es = tk.get('extract_strategy', (None, None))[0]
    if es:
        e = es.lower()
        if 'drag' in e:
            val = 'drag'
        elif 'lift' in e or 'pull' in e or 'hook' in e:
            val = 'lift'
        elif e in ('none', 'n/a'):
            val = 'none'
        else:
            val = 'other'
        put('extract_strategy', val, 'token', es)
    else:
        fv = flags.get('extract_strategy')
        if fv in ('lift', 'drag'):
            put('extract_strategy', fv, 'flag', fv)
        else:
            put('extract_strategy', 'unknown', 'none', '')

    for name in ['door_stay_open', 'placement_upright']:
        if name in tk:
            v, f = tk[name]
            b = norm_bool(v)
            put(name, b if b is not None else 'unknown', 'token', f + '=' + v)
        else:
            put(name, 'unknown', 'none', '')

    if 'top_occluded' in tk:
        v, f = tk['top_occluded']
        lv = v.lower()
        if lv in ('significant', 'severe', 'true', 'yes'):
            val = 'significant' if lv in ('significant', 'severe') else 'partial'
        elif lv in ('partial', 'minor'):
            val = lv
        elif lv in FALSE or lv in ('n/a', 'na'):
            val = 'none'
        else:
            val = 'unknown'
        put('top_occluded', val, 'token', f + '=' + v)
    else:
        put('top_occluded', 'significant' if flags.get('top_occluded') else 'none', 'flag', '')

    if 'door_reopen_count' in tk:
        try:
            put('door_reopen_count', int(tk['door_reopen_count'][0]), 'token', '')
        except ValueError:
            put('door_reopen_count', 'unknown', 'token', tk['door_reopen_count'][0])
    else:
        put('door_reopen_count', 'unknown', 'none', '')

    op = sem.get('operation') or {}
    put('grasp_style', op.get('grasp_style') or 'unknown', 'semantic', '')
    put('door_open_method', op.get('door_open_method') or 'unknown', 'semantic', '')
    put('placement_target', op.get('placement_target') or 'unknown', 'semantic', '')
    put('regrasp_count', op.get('regrasp_count') if isinstance(op.get('regrasp_count'), int) else 'unknown', 'semantic', '')
    return d


def main():
    rows = [json.loads(l) for l in open(os.path.join(WORK, 'dataset.jsonl'), encoding='utf-8') if l.strip()]
    out = []
    stats = collections.defaultdict(collections.Counter)
    for r in rows:
        sem = r.get('semantic') or {}
        d = derive(sem, r.get('flags') or {})
        rec = {'uid': r['uid'], 'derived': d}
        out.append(rec)
        for k, v in d.items():
            stats[k][str(v['v'])] += 1
            stats[k + '.src'][v['src']] += 1
    with open(os.path.join(WORK, 'features_v11.jsonl'), 'w', encoding='utf-8') as f:
        for rec in out:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    json.dump({k: dict(v.most_common()) for k, v in stats.items()},
              open(os.path.join(WORK, 'derivation_stats.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('derived', len(out))


if __name__ == '__main__':
    main()