"""
スレッド #11：新しい種類のきっかけ（cast_end・buff_gain・map_effect・entity_appear・entity_disappear）と any・all の
変換ツールの側（core/triggers.py・core/analyze.py・export/timeline_lua.py・ui/session.py）。データ（リプレイ・記録ログ）は要らない
（記録ログはこのテストが作る）。アドオンと同じ時刻に入るかは tools/addon_sim/run_trig.py・run_conv.py
"""
import csv
import os

import pytest

from core.recorder import RecordLog
from core.analyze import analyze, AnalyzeOptions
from core.triggers import find_candidates, split_times, SELF_CAUTION, MAX_MOMENTS
from core.luatable import parse_text
from export.timeline_lua import build_timeline, render_timeline, trigger_entity_keys
from ui.session import apply_edits, strip_private, _same_content

HEAD = ['t', 'kind', 'entity_id', 'contentid', 'base_id', 'max_hp', 'action_id', 'cast', 'target_id', 'v1', 'v2', 'name']
BOSS, BOSS_ID = 9100, 1073760001
ADD, ADD_ID = 9101, 1073760100           # 途中で出る雑魚（攻撃される）
OBJ = 9199                               # 味方の設置物のようなもの（詠唱も被弾もしない）
ME = 268435457


def make_log(path, jit=0.0, mapid=9990, extra=(), end=200.0):
    """1 プル。jit：プルごとのずれ（秒）"""
    rows = [dict(t=-20.0, kind='appear', entity_id=BOSS_ID, contentid=BOSS, max_hp=1000000, v2=1, name='ボス'),
            dict(t=-20.0, kind='targetable', entity_id=BOSS_ID, contentid=BOSS, v1=1),
            dict(t=0.0, kind='combat_start', v1=mapid),
            dict(t=0.0, kind='first_action', entity_id=ME, action_id=24, v1=1)]
    for i, ct in enumerate([5, 20, 40, 60, 80, 100, 120, 140, 160, 180]):
        rows.append(dict(t=ct + jit, kind='cast_start', entity_id=BOSS_ID, contentid=BOSS, action_id=500 + i, cast=3.0))
    # マップエフェクト（2 回出る：nth）
    rows += [dict(t=30.0 + jit, kind='map_effect', v1=4, v2='16/32'), dict(t=110.0 + jit, kind='map_effect', v1=4, v2='16/32'),
             dict(t=70.0 + jit * 3, kind='map_effect', v1=9, v2='1/2')]       # プルでばらばら（jit × 3）
    # 敵が自分に付けたデバフ・敵が敵に付けたバフ・自分が付けたバフ（候補にしない）
    rows += [dict(t=50.0 + jit, kind='buff_gain', entity_id=ME, action_id=3000, v1=10, v2=BOSS_ID, name='デバフ'),
             dict(t=90.0 + jit, kind='buff_gain', entity_id=BOSS_ID, contentid=BOSS, action_id=3100, v1=20, v2=BOSS_ID),
             dict(t=95.0 + jit, kind='buff_gain', entity_id=ME, action_id=1191, v1=20, v2=ME)]
    # 詠唱の無い技（cast_end だけ）と、詠唱のある技の cast_end（候補にしない）
    rows += [dict(t=45.0 + jit, kind='cast_end', entity_id=BOSS_ID, contentid=BOSS, action_id=700),
             dict(t=8.0 + jit, kind='cast_end', entity_id=BOSS_ID, contentid=BOSS, action_id=500, cast=3.0)]
    # 雑魚が出て消える（攻撃される＝本物の敵）
    rows += [dict(t=125.0 + jit, kind='appear', entity_id=ADD_ID, contentid=ADD, max_hp=50000, v2=1),
             dict(t=150.0 + jit, kind='disappear', entity_id=ADD_ID, contentid=ADD)]
    for k in range(12):
        rows.append(dict(t=126.0 + jit + k, kind='hp', entity_id=ADD_ID, contentid=ADD, max_hp=50000,
                         v1=round(100 - 8 * k, 1), v2=50000 - 4000 * k))
    # 味方の設置物（ID は敵と同じ範囲。詠唱も被弾もしない）：候補にしない
    rows += [dict(t=35.0 + jit, kind='appear', entity_id=1073760200, contentid=OBJ, max_hp=1),
             dict(t=36.0 + jit, kind='cast_end', entity_id=1073760200, contentid=OBJ, action_id=25863)]
    hp = 1000000
    tt = 1.0
    while tt < end:
        hp -= 2000
        rows.append(dict(t=round(tt, 1), kind='hp', entity_id=BOSS_ID, contentid=BOSS, max_hp=1000000,
                         v1=round(hp / 10000, 1), v2=hp))
        tt += 1.0
    rows += list(extra)
    rows.append(dict(t=end, kind='wipe', entity_id=BOSS_ID, contentid=BOSS, v1=50))
    rows.sort(key=lambda r: r['t'])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, HEAD)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in HEAD})
    return path


@pytest.fixture
def logs(tmp_path):
    d = str(tmp_path / 'logs' / '9990')
    return [RecordLog(make_log(os.path.join(d, '20261116_10%d000.csv' % i), jit)) for i, jit in enumerate((0.0, 0.3, -0.2))]


def cands_by_id(an):
    return {c.id: c for c in an.trigger_candidates}


def test_recorder_trigger_events(logs):
    evs = logs[0].trigger_events()
    kinds = {e.type for e in evs}
    assert kinds == {'cast_end', 'buff_gain', 'map_effect', 'entity_appear', 'entity_disappear'}
    me = [e for e in evs if e.type == 'map_effect']
    assert me[0].key == (4, 16, 32)
    sb = next(e for e in evs if e.type == 'buff_gain' and e.key == ('self', 3000))
    assert sb.source_id == BOSS_ID


def test_candidates_kinds_and_filters(logs):
    an = analyze(logs)
    c = cands_by_id(an)
    # マップエフェクト：2 回出る → nth を書く
    m1, m2 = c['map_effect:4:16:32:1'], c['map_effect:4:16:32:2']
    assert m1.trigger == {'type': 'map_effect', 'a': 4, 'b': 16, 'c': 32, 'nth': 1}
    assert abs(m1.median - 30.0) <= 0.3 and abs(m2.median - 110.0) <= 0.3 and m1.spread <= 1.0
    # ばらつき 1 秒より大きい（9 1/2）は候補にしない
    assert not any(k.startswith('map_effect:9:') for k in c)
    # 自分のデバフ（敵が付けた）：注意付き。自分が付けたバフ（1191）は候補にしない
    s = c['buff_gain:self:3000:1']
    assert s.trigger == {'type': 'buff_gain', 'buff': 3000, 'on': 'self'} and SELF_CAUTION in s.caution
    assert 'buff_gain:self:1191:1' not in c
    # 敵が敵に付けたバフ
    assert c['buff_gain:%d:3100:1' % BOSS].trigger == {'type': 'buff_gain', 'buff': 3100, 'on': 'boss'}
    # 詠唱の無い技だけ（500 は詠唱があるので候補にしない）
    assert c['cast_end:%d:700:1' % BOSS].trigger == {'type': 'cast_end', 'entity': 'boss', 'action': 700}
    assert 'cast_end:%d:500:1' % BOSS not in c
    # 出現・消滅（本物の雑魚）。味方の設置物（詠唱も被弾もしない）は候補にしない
    ap = c['entity_appear:%d:1' % ADD]
    assert ap.trigger['type'] == 'entity_appear' and abs(ap.median - 125.0) <= 0.3
    assert 'entity_disappear:%d:1' % ADD in c
    assert not any(str(OBJ) in k for k in c)


def test_candidates_need_two_pulls_and_reached(tmp_path):
    d = str(tmp_path / 'logs' / '9990')
    a = RecordLog(make_log(os.path.join(d, '20261116_100000.csv'), 0.0, end=200.0))
    b = RecordLog(make_log(os.path.join(d, '20261116_101000.csv'), 0.2, end=100.0))    # 100 秒で全滅
    an = analyze([a, b])
    c = cands_by_id(an)
    assert 'map_effect:4:16:32:1' in c                    # 30 秒：両方に届いた
    assert 'entity_appear:%d:1' % ADD not in c            # 125 秒：1 プルしか届いていない（ばらつきが分からない）


def test_split_by_new_kind_and_syncs(logs):
    an0 = analyze(logs)
    m2 = cands_by_id(an0)['map_effect:4:16:32:2']
    sp = dict(type='map_effect', key=list(m2.key), nth=2, at=m2.median)
    an = analyze(logs, AnalyzeOptions(phase_splits=[sp]))
    p2 = an.phases[1]
    assert p2.trigger == {'type': 'map_effect', 'a': 4, 'b': 16, 'c': 32, 'nth': 2}
    for lg_i, lbl in enumerate(an.pull_labels()):
        assert abs(p2.starts[lbl] / 1000 - (110.0 + (0.0, 0.3, -0.2)[lg_i])) < 0.01
    # p2 の同期点の候補：雑魚の出現（125 秒 → フェーズの 15 秒）
    ts = {x['id']: x for x in p2.trig_syncs}
    assert abs(ts['entity_appear:%d:1' % ADD]['t'] - 15.0) < 0.05
    # フェーズの区切りに使ったもの自身は同期点の候補にしない
    assert 'map_effect:4:16:32:2' not in ts


def test_split_any_all(logs):
    an0 = analyze(logs)
    c = cands_by_id(an0)
    s_ap = dict(type='entity_appear', key=list(c['entity_appear:%d:1' % ADD].key), at=125.0)
    s_me = dict(type='map_effect', key=[4, 16, 32], nth=2, at=110.0)
    an = analyze(logs, AnalyzeOptions(phase_splits=[dict(type='any', of=[s_ap, s_me], at=110.0)]))
    p2 = an.phases[1]
    assert p2.trigger['type'] == 'any' and len(p2.trigger['of']) == 2
    assert abs(p2.starts[an.pull_labels()[0]] / 1000 - 110.0) < 0.01           # 早い方
    an = analyze(logs, AnalyzeOptions(phase_splits=[dict(type='all', of=[s_ap, s_me], within=20, at=125.0)]))
    p2 = an.phases[1]
    assert p2.trigger == {'type': 'all', 'of': p2.trigger['of'], 'within': 20.0}
    assert abs(p2.starts[an.pull_labels()[0]] / 1000 - 125.0) < 0.01           # 遅い方
    # within の外（15 秒差 > 10 秒）：どのプルにも来ない
    an = analyze(logs, AnalyzeOptions(phase_splits=[dict(type='all', of=[s_ap, s_me], within=10, at=125.0)]))
    assert len(an.phases) == 1 and any('どのプルにもありません' in w for w in an.warnings)


def test_split_times_nth(logs):
    an = analyze(logs)
    times, nth, w = split_times(logs, an.pulls, 'map_effect', (4, 16, 32), None, 100000)
    assert nth == 2 and not w and all(abs(v - 110000) <= 300 for v in times.values())
    times, nth, w = split_times(logs, an.pulls, 'map_effect', (4, None, None), 1)
    assert nth == 1 and all(abs(v - 30000) <= 300 for v in times.values())


def test_export_and_edits(logs):
    an0 = analyze(logs)
    c = cands_by_id(an0)
    sp = dict(type='entity_appear', key=[ADD], at=125.0)
    an = analyze(logs, AnalyzeOptions(phase_splits=[sp], max_sync_gap=10.0))
    tl = build_timeline(an, name='t')
    p2 = tl['phases'][1]
    assert p2['trigger'] == {'type': 'entity_appear', 'entity': 'boss2'}
    assert 'boss2' in tl['entities']                       # きっかけの敵は entities に書く
    # 自動の同期点（詠唱の同期点が max_sync_gap より空くところ）
    auto = [s for ph in tl['phases'] for s in ph['syncs'] if s.get('_trig')]
    assert auto and all(not s['on'].get('on') == 'self' for s in auto)   # 自分のデバフは自動で選ばない
    text = render_timeline(an, tl=tl)
    back = parse_text(text)
    assert back['phases'][1]['trigger'] == {'type': 'entity_appear', 'entity': 'boss2'}
    # 画面の直し：自動の同期点を外す・候補の同期点（自分のデバフ）を足す
    cid_self = 'buff_gain:self:3000:1'
    assert any(x['id'] == cid_self for x in tl['phases'][0]['_trig_cands'])
    off = {s['_trig']: False for s in auto}
    out = apply_edits(tl, dict(syncs=dict(off, **{cid_self: True})))
    syn = [s for ph in out['phases'] for s in ph['syncs']]
    assert not any(s.get('_trig') in off for s in syn)
    me = [s for s in syn if s.get('_trig') == cid_self]
    assert me and me[0]['on'] == {'type': 'buff_gain', 'buff': 3000, 'on': 'self'} and abs(me[0]['t'] - 50.0) < 0.3
    assert parse_text(render_timeline(tl=out, header=[]))['format'] == 1


def test_trigger_entity_keys():
    assert trigger_entity_keys({'type': 'buff_gain', 'buff': 1, 'on': 'boss2'}) == {'boss2'}
    assert trigger_entity_keys({'type': 'buff_gain', 'buff': 1, 'on': 'D3'}) == set()
    assert trigger_entity_keys({'type': 'any', 'of': [{'type': 'cast_end', 'entity': 'a', 'action': 1},
                                                      {'type': 'entity_appear', 'entity': 'b'}]}) == {'a', 'b'}


def test_same_content_drops_other_map(tmp_path):
    a = [RecordLog(make_log(str(tmp_path / 'logs' / '9990' / ('20261116_10%d000.csv' % i)), 0.0)) for i in range(2)]
    b = RecordLog(make_log(str(tmp_path / 'logs' / '9991' / '20261116_110000.csv'), 0.0, mapid=9991))
    keep, errs = _same_content(a + [b], [], '記録ログ')
    assert keep == a and len(errs) == 1 and '9991' in errs[0] and '20261116_110000.csv' in errs[0]


def test_many_moments_are_not_candidates(tmp_path):
    d = str(tmp_path / 'logs' / '9990')
    spam = [dict(t=10.0 + 3 * k, kind='cast_end', entity_id=BOSS_ID, contentid=BOSS, action_id=870)
            for k in range(MAX_MOMENTS + 5)]
    logs = [RecordLog(make_log(os.path.join(d, '20261116_10%d000.csv' % i), 0.0, extra=spam)) for i in range(2)]
    an = analyze(logs)
    assert not any(k.startswith('cast_end:%d:870:' % BOSS) for k in cands_by_id(an))


def test_session_flow(tmp_path):
    """画面の流れ：記録ログを開く → 候補で分ける・any → 同期点を足す → 書き出す（読み戻して同じ）"""
    import json
    from ui.session import Session
    d = str(tmp_path / 'logs' / '9990')
    paths = [make_log(os.path.join(d, '20261116_10%d000.csv' % i), jit) for i, jit in enumerate((0.0, 0.3, -0.2))]
    other = make_log(str(tmp_path / 'logs' / '9991' / '20261116_110000.csv'), 0.0, mapid=9991)
    lm = tmp_path / 'RaidTimeline'
    (lm / 'timelines').mkdir(parents=True)
    s = Session(settings_file=None)
    s.set_settings(luamods=str(lm), author='test')
    v = s.open_logs(paths + [other])
    json.dumps(v)
    assert any('9991' in w for w in v['warnings']) and len(v['pull_labels']) == 3
    tc = {c['id']: c for c in v['trig_candidates']}
    c1, c2 = tc['map_effect:4:16:32:2'], tc['entity_appear:%d:1' % ADD]
    spec = lambda c: dict(type=c['type'], key=c['key'], nth=c['nth'] if c['write_nth'] else None, at=c['median'], text=c['text'])
    v = s.reanalyze(v['id'], dict(splits=[dict(type='any', of=[spec(c1), spec(c2)], at=c1['median'])]))
    json.dumps(v)
    assert v['tl']['phases'][1]['trigger']['type'] == 'any'
    cand = v['tl']['phases'][1]['_trig_cands']
    edits = dict(syncs={cand[0]['id']: True})
    r = s.export(v['id'], edits, fname='trig')
    text = open(r['path'], encoding='utf-8').read()
    back = parse_text(text)
    assert back['phases'][1]['trigger']['type'] == 'any'
    assert any(sy['on']['type'] == cand[0]['on']['type'] for sy in back['phases'][1]['syncs'])
