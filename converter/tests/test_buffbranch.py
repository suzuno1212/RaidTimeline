"""
スレッド #12：デバフの分岐（自分に付くデバフ A / B / C … でアクションを変える。アドオン v0.7.7 の match.buff・onBuff）
変換ツールの側（core/buffbranch.py・core/analyze.py・export/timeline_lua.py・ui/session.py・core/plan_migrate.py）。
データ（リプレイ・記録ログ）は要らない（記録ログはこのテストが作る）。アドオンの側は tools/addon_sim/run_buff.py
"""
import csv
import os

from core.recorder import RecordLog
from core.analyze import analyze, AnalyzeOptions
from core.buffbranch import find_buff_branches, NO_SOURCE
from core.luatable import parse_text
from core.plan_migrate import timeline_events, map_event
from export.timeline_lua import build_timeline, render_timeline
from ui.session import apply_edits, verify_text, _file_base

HEAD = ['t', 'kind', 'entity_id', 'contentid', 'base_id', 'max_hp', 'action_id', 'cast', 'target_id', 'v1', 'v2', 'name']
BOSS, BOSS_ID = 9200, 1073770001
PET, PET_ID = 9299, 1073770500          # 味方のペット（appear するが、詠唱も被弾もしない）
ME = 268435457
A, B, C, VULN, OWN = 4100, 4101, 4102, 4200, 4300


def make_log(path, picks, jit=0.0, end=200.0, extra=()):
    """1 プル。picks：{時刻: デバフ ID か None（付かない）}"""
    rows = [dict(t=-20.0, kind='appear', entity_id=BOSS_ID, contentid=BOSS, max_hp=1000000, v2=1, name='ボス'),
            dict(t=-20.0, kind='targetable', entity_id=BOSS_ID, contentid=BOSS, v1=1),
            dict(t=-10.0, kind='appear', entity_id=PET_ID, contentid=PET, v2=0, name='ペット'),
            dict(t=0.0, kind='combat_start', v1=9980),
            dict(t=0.0, kind='first_action', entity_id=ME, action_id=24, v1=1)]
    for i, ct in enumerate(range(5, 190, 15)):
        rows.append(dict(t=ct + jit, kind='cast_start', entity_id=BOSS_ID, contentid=BOSS, action_id=600 + i, cast=3.0))
    for t, bid in picks.items():
        if bid is not None:
            rows.append(dict(t=t + jit, kind='buff_gain', entity_id=ME, action_id=bid, v1=8.0, v2=NO_SOURCE,
                             name={A: '雷A', B: '雷B', C: '雷C'}.get(bid, 'デバフ%d' % bid)))
    rows += list(extra)
    for t in range(0, int(end), 2):
        rows.append(dict(t=float(t), kind='hp', entity_id=BOSS_ID, contentid=BOSS, max_hp=1000000,
                         v1=100 - t * 0.3, v2=1000000 - t * 3000))
    rows.append(dict(t=end, kind='wipe', v1=40))
    rows.sort(key=lambda r: r['t'])
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, HEAD)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in HEAD})
    return path


def logs(tmp_path, specs):
    out = []
    for i, (picks, kw) in enumerate(specs):
        out.append(RecordLog(make_log(str(tmp_path / ('2026111%d_200000.csv' % i)), picks, **kw)))
    return out


def test_branch_found_with_none_and_duration(tmp_path):
    # 60 秒：A / B / C（4 プル目は付かない）。120 秒：A か なし（候補）。150 秒：どのプルも A（分岐ではない）
    ls = logs(tmp_path, [({60: A, 120: A, 150: A}, dict(jit=0.0)), ({60: B, 120: None, 150: A}, dict(jit=0.3)),
                         ({60.6: C, 120: A, 150: A}, dict(jit=-0.2)), ({60: None, 120: None, 150: A}, dict(jit=0.1))])
    an = analyze(ls, AnalyzeOptions())
    bes = [b for ph in an.phases for b in ph.buff_events]
    by_t = {round(b['t']): b for b in bes}
    assert set(by_t) == {60, 120}, bes
    b60 = by_t[60]
    assert b60['buffs'] == [A, B, C] and b60['auto'] and b60['cast'] == 8.0
    assert b60['seen'] == 3 and b60['reached'] == 4 and b60['none'] == ['R4P1']
    assert b60['tolerance'] == round(max(1.5, b60['spread'] + 1.0), 1)
    assert b60['names'] == {A: '雷A', B: '雷B', C: '雷C'}
    assert by_t[120]['buffs'] == [A] and not by_t[120]['auto']


def test_sources_filtered(tmp_path):
    # ペット（味方）が付けたもの・戦闘開始のすぐ後・自分が付けたものは使わない。敵（ボス）が付けたものは使う
    ex = lambda t, bid, src: dict(t=t, kind='buff_gain', entity_id=ME, action_id=bid, v1=5, v2=src)
    specs = []
    for i, bid in enumerate([A, B, A]):
        specs.append(({}, dict(extra=[ex(80, VULN + i % 2, PET_ID), ex(1.0, A + i % 2, NO_SOURCE),
                                      ex(100, OWN + i % 2, ME), ex(130, bid, BOSS_ID)])))
    ls = logs(tmp_path, specs)
    an = analyze(ls, AnalyzeOptions())
    bes = [b for ph in an.phases for b in ph.buff_events]
    assert [(round(b['t']), b['buffs']) for b in bes] == [(130, [A, B])]


def test_together_split_and_spread(tmp_path):
    # 70 秒：A か B と一緒に、いつも VULN も付く → A/B の分岐と、VULN（どのプルも＝出さない）に分かれる
    # 160 秒：A / B だが、付く時刻が 1.8 秒ばらつく（BUFF_SPREAD より大きい）→ 出さない
    ls = logs(tmp_path, [({70: A, 70.5: VULN, 160: A}, {}), ({70.2: B, 70.4: VULN, 160: B}, dict()),
                         ({70.1: A, 70.6: VULN, 161.8: A}, {})])
    an = analyze(ls, AnalyzeOptions())
    bes = [b for ph in an.phases for b in ph.buff_events]
    assert [(round(b['t']), b['buffs']) for b in bes] == [(70, [A, B])]


def test_export_and_edits(tmp_path):
    ls = logs(tmp_path, [({60: A, 120: A}, {}), ({60: B, 120: None}, {}), ({60: C, 120: A}, {})])
    an = analyze(ls, AnalyzeOptions())
    tl = build_timeline(an, source='recorder')
    evs = [ev for ph in tl['phases'] for ev in ph['events'] if 'buff' in ev['match']]
    assert len(evs) == 1
    ev = evs[0]
    assert ev['match'] == dict(buff=[A, B, C], on='self') and ev['name'] == 'buff %d/%d/%d #1' % (A, B, C)
    assert tl['buffs'] == {A: '雷A', B: '雷B', C: '雷C'}
    cand = [c for ph in tl['phases'] for c in ph['_buff_cands']]
    assert len(cand) == 1 and cand[0]['match'] == dict(buff=A, on='self')
    # 書き出し：Lua として読めて、buffs・イベントがある（候補は書かない）
    text = render_timeline(an, tl=tl)
    back = parse_text(text)
    assert back['buffs'] == {A: '雷A', B: '雷B', C: '雷C'}
    got = [e for ph in back['phases'] for e in ph['events'] if 'buff' in e['match']]
    assert [e['id'] for e in got] == [ev['id']] and got[0]['tolerance'] >= 1.5
    # 画面の直し：候補をオン・分岐のデバフの組を直す・名前
    edits = dict(events={cand[0]['id']: dict(off=False), ev['id']: dict(buffs=[A, B], name='雷の印')},
                 buffs={str(A): '雷のしるしA'})
    out = apply_edits(tl, edits, {}, kind='record')
    evs2 = {e['id']: e for ph in out['phases'] for e in ph['events'] if 'buff' in e['match']}
    assert evs2[ev['id']]['match']['buff'] == [A, B] and evs2[ev['id']]['name'] == '雷の印'
    assert cand[0]['id'] in evs2
    assert out['buffs'] == {A: '雷のしるしA', B: '雷B'}
    assert list(out).index('buffs') == list(out).index('actions') + 1 if 'actions' in out else True
    text2 = render_timeline(tl=out, header=['-- t'])
    assert verify_text(text2, out)['ok']
    # 外す
    out3 = apply_edits(tl, dict(events={ev['id']: dict(off=True)}), {}, kind='record')
    assert not any('buff' in e['match'] for ph in out3['phases'] for e in ph['events'])
    assert 'buffs' not in out3


def test_open_file_and_plan_migrate():
    src = '''return { format = 1, meta = { mapid = 1 }, buffs = { [4100] = "雷A" },
      entities = { boss = { contentid = 5 } },
      phases = { { id = "p1", trigger = { type = "combat_start" }, events = {
        { id = "p1_x", t = 10, match = { entity = "boss", action = 7 } },
        { id = "p1_buff4100or4101_1", t = 60, cast = 8, match = { buff = { 4100, 4101 }, on = "self" }, tolerance = 2 } },
        syncs = {} } } }'''
    tl = _file_base(parse_text(src))
    ev = tl['phases'][0]['events'][1]
    assert ev['_info']['kind'] == 'buff' and ev['_info']['buffs'] == [4100, 4101] and not ev['_info']['sync_ok']
    assert ev['_info']['buff_names'] == {4100: '雷A'}
    # プランの付け替え：デバフの組が増えて ID が変わっても、重なる組のイベントに付け替える
    old = timeline_events(parse_text(src))
    new_src = src.replace('p1_buff4100or4101_1', 'p1_buff4100or4101or4102_1').replace('{ 4100, 4101 }', '{ 4100, 4101, 4102 }')
    new = timeline_events(parse_text(new_src))
    kind, nid, _ = map_event(old['p1_buff4100or4101_1'], new)
    assert kind == 'moved' and nid == 'p1_buff4100or4101or4102_1'
    assert map_event(old['p1_x'], new)[0] == 'same'


def test_find_requires_two_pulls(tmp_path):
    ls = logs(tmp_path, [({60: A}, {}), ({}, {})])
    an = analyze(ls, AnalyzeOptions())
    assert find_buff_branches(ls, an.pulls) == []


def test_names_not_ids():
    # 名前の分からないデバフは ID の数字を名前にしない。開いたファイルの数字だけの名前も使わず、画面の名前（名前辞書）を使う
    src = '''return { format = 1, meta = { mapid = 1 }, buffs = { [4100] = "4100", [4101] = "雷B" },
      entities = { boss = { contentid = 5 } },
      phases = { { id = "p1", trigger = { type = "combat_start" }, events = {
        { id = "p1_buff4100or4101_1", t = 60, cast = 8, match = { buff = { 4100, 4101 }, on = "self" }, tolerance = 2 } },
        syncs = {} } } }'''
    fb = _file_base(parse_text(src))
    assert fb['phases'][0]['events'][0]['_info']['buff_names'] == {4101: '雷B'}
    out = apply_edits(fb, dict(events={}), {}, kind='file')
    assert out['buffs'] == {4101: '雷B'}
    out = apply_edits(fb, dict(events={}), {}, kind='file', buff_names={4100: '雷A', 4101: '4101'})
    assert out['buffs'] == {4100: '雷A', 4101: '雷B'}
