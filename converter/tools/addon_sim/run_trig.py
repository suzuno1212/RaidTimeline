"""
v0.7.0（スレッド #10）：フェーズのきっかけ・同期点の新しい種類
  cast_end・buff_gain（self / party / ポジション / 敵のキー）・map_effect・entity_appear・entity_disappear（どれも nth）、
  同期点に targetable も

  python run_trig.py
    A：1 プルで p1〜p8 に順に入る・同期点で時計を合わせる（ドライランのログの phase_enter・sync）
    B：nth の数え方（cast_end は同じ contentid・アクションの何回目、ほかは条件に合った何回目）
    C：戦闘の前から付いているバフ・いる敵は数えない／戦闘の外のマップエフェクトは数えない
    D：書き間違いのきっかけはファイルを読まない・同期点に使えない種類は注意
    E：前の版の種類（cast_start・hp_below・targetable）だけのタイムラインは今までどおり（run_mist などで確認）
  v0.7.6（スレッド #11）：複合のきっかけ any・all
    F：any（どれか）・all（全部・within 秒の中で）のフェーズのきっかけと同期点、中の nth、hp_below・targetable・cast_start も中に
    G：書き間違い（of が空・入れ子・combat_start・within が数でない）、同期点の中の hp_below は注意して使わない
  スレッド #11：変換ツールとアドオンで同じ記録ログから同じ時刻に入るか → run_conv.py
  タイムライン・プランはこのスクリプトが一時フォルダに作る（mapid 9995）
"""
import os, sys, tempfile, shutil, csv
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(tempfile.gettempdir(), 'rtlsim_trig')
shutil.rmtree(WORK, ignore_errors=True)
TLDIR = os.path.join(WORK, 'timelines')
PLDIR = os.path.join(WORK, 'plans')
os.makedirs(TLDIR)
os.makedirs(os.path.join(PLDIR, '9995'))
os.environ['RTL_TIMELINES'] = TLDIR
os.environ['RTL_PLANS'] = PLDIR
os.environ.setdefault('RTL_LOGS', os.path.join(WORK, 'logs'))
sys.path.insert(0, HERE)
from sim import *     # noqa: E402

MAP, BOSS, ADD = 9995, 9200, 9201
BID = 7000
FAIL = []


def check(cond, msg):
    print(('  OK   ' if cond else '  NG   ') + msg)
    if not cond:
        FAIL.append(msg)


TL = '''return {
    format = 1,
    meta = { name = "きっかけの試験", mapid = 9995, version = 1 },
    entities = { boss = { name = "ボス", contentid = 9200 }, add = { name = "雑魚", contentid = 9201, select = { count = "all" } } },
    phases = {
        { id = "p1", trigger = { type = "combat_start" },
          events = { { id = "e1", t = 5.0, cast = 2.0, match = { entity = "boss", action = 200 } } },
          syncs = { { on = { type = "map_effect", a = 5, b = 1, c = 2 }, t = 12.0 } } },
        { id = "p2", trigger = { type = "buff_gain", buff = 500, on = "self" },
          events = { { id = "e2", t = 3.0, cast = 2.0, match = { entity = "boss", action = 201 } } },
          syncs = { { on = { type = "cast_end", entity = "boss", action = 301, nth = 2 }, t = 8.0 } } },
        { id = "p3", trigger = { type = "map_effect", a = 7, b = 1 },
          events = { { id = "e3", t = 2.0, cast = 2.0, match = { entity = "boss", action = 202 } } },
          syncs = { { on = { type = "buff_gain", buff = 600, on = "party", nth = 2 }, t = 6.0 } } },
        { id = "p4", trigger = { type = "cast_end", entity = "boss", action = { 300, 399 }, nth = 2 },
          events = { },
          syncs = { { on = { type = "entity_appear", entity = "add" }, t = 4.0 } } },
        { id = "p5", trigger = { type = "entity_appear", entity = "add", nth = 2 },
          events = { },
          syncs = { { on = { type = "targetable", entity = "boss", state = true }, t = 5.0 },
                    { on = { type = "hp_below", entity = "boss", percent = 10 }, t = 9.0 } } },
        { id = "p6", trigger = { type = "entity_disappear", entity = "add" }, events = { }, syncs = { } },
        { id = "p7", trigger = { type = "buff_gain", buff = { 700, 701 }, on = "D1" }, events = { }, syncs = { } },
        { id = "p8", trigger = { type = "buff_gain", buff = 800, on = "boss" }, events = { }, syncs = { } },
        { id = "p9", trigger = { type = "buff_gain", buff = 900, on = "self" }, events = { }, syncs = { } },
        { id = "p10", trigger = { type = "map_effect", a = 99 }, events = { }, syncs = { } },
    },
}
'''
PLAN = '''return {
    format = 1,
    meta = { mapid = 9995, timeline = "9995_trig", job = "PLD", position = "ANY" },
    entries = {
        { id = "x_e3", event = "e3", ref = "hit", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" } },
    },
}
'''
open(os.path.join(TLDIR, '9995_trig.lua'), 'wb').write(TL.replace('\n', '\r\n').encode('utf-8'))
open(os.path.join(PLDIR, '9995', 'PLD_ANY.lua'), 'wb').write(PLAN.replace('\n', '\r\n').encode('utf-8'))


def run_A():
    print('\n========== A〜C：1 プルで p1〜p8')
    s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_trig_A'), use_folderlist=False)
    s.set_map(MAP)
    s.g.SIM_PartySet(s.L.table_from([s.L.table_from(r) for r in [[ME, 'me', 19], [1001, 'W', 21], [1004, 'Drg', 22]]]), MAP)
    warn = list(s.L.eval('RTL.tl.tlWarn').values())
    print('   tlWarn:', warn)
    check(not any('対応していません' in w for w in warn), '対応していない種類の注意は出ない（v0.7.6 で all・any に対応）')
    check(any('p5.syncs[2]' in w and '同期点には使えない' in w for w in warn), 'hp_below の同期点は使えない（注意）')
    F = s.f
    F['SIM_Appear'](BID, BOSS, 'boss', 1000000, True)
    F['SIM_Buff'](ME, 900, ME, 60, True)            # 戦闘の前から付いているバフ（p9 には入らない）
    F['SIM_Appear'](6000, ADD, 'add0', 1000, False)   # 戦闘の前からいる雑魚（数えない）
    s.advance(s.now + 1000)
    s.g.SIM_MapEffect(99, 1, 2)                       # 戦闘の外のマップエフェクト（p10 には入らない）
    s.advance(s.now + 500)
    t0 = s.now
    F['SIM_Cast'](ME, 24, BID)
    s.g.Player.incombat = True
    F['SIM_HpDrop'](BID)

    def at(t, fn):
        s.advance(t0 + int(t * 1000))
        fn()
    at(5.0, lambda: F['SIM_Channel'](BID, 200, 0, 2.0))
    at(12.4, lambda: s.g.SIM_MapEffect(5, 1, 2))
    at(13.0, lambda: s.g.SIM_MapEffect(5, 1, 3))      # 状態2 が違う：同期しない
    at(20.0, lambda: F['SIM_Buff'](ME, 500, BID, 10, True))
    at(23.0, lambda: F['SIM_Channel'](BID, 201, 0, 2.0))
    at(25.0, lambda: F['SIM_Cast'](BID, 301))
    at(28.5, lambda: F['SIM_Cast'](BID, 301))
    at(30.0, lambda: s.g.SIM_MapEffect(7, 1, 9))
    at(32.0, lambda: F['SIM_Channel'](BID, 202, 0, 2.0))
    at(33.0, lambda: F['SIM_Buff'](1001, 600, BID, 10, True))
    at(35.0, lambda: F['SIM_Buff'](ME, 600, BID, 10, True))
    at(40.0, lambda: F['SIM_Cast'](BID, 300))
    at(40.5, lambda: F['SIM_Cast'](BID, 399))     # 399 の 1 回目（300 とは別に数える）
    at(41.0, lambda: F['SIM_Cast'](BID, 300))
    at(43.0, lambda: F['SIM_Appear'](6001, ADD, 'add1', 1000, False))
    at(45.0, lambda: F['SIM_Appear'](6002, ADD, 'add2', 1000, False))
    at(47.0, lambda: F['SIM_Tg'](BID, False))
    at(48.0, lambda: F['SIM_Tg'](BID, True))
    at(50.0, lambda: F['SIM_Remove'](6001))
    at(55.0, lambda: F['SIM_Buff'](1004, 701, BID, 10, True))
    at(58.0, lambda: F['SIM_Buff'](BID, 800, BID, 10, True))
    s.advance(t0 + 65000)
    s.g.Player.incombat = False
    s.advance(s.now + 3000)
    print('errors:', s.errors())
    rows = []
    for f in s.dryrun_files(MAP):
        rows += list(csv.DictReader(open(f, encoding='utf-8-sig')))
    show(s.dryrun_files(MAP)[0], kinds={'combat_start', 'phase_enter', 'sync', 'sync_skip', 'match', 'dryrun', 'end'})
    ent = {r['ref']: (float(r['t']), r['detail']) for r in rows if r['kind'] == 'phase_enter'}
    syn = {r['ref']: (float(r['t']), float(r['diff']), r['detail']) for r in rows if r['kind'] == 'sync'}

    def near(x, y, tol=0.15):
        return x is not None and abs(x - y) <= tol
    check(near(syn.get('p1#1', (None,))[0], 12.4) and near(syn['p1#1'][1], -0.4), 'p1：map_effect 5 1/2 で同期（-0.4 秒）')
    check(near(ent.get('p2', (None,))[0], 20.0, 0.3) and 'buff_gain 500 (self) #1' in ent['p2'][1], 'p2：自分にバフ 500（buff_gain self）')
    check(near(syn.get('p2#1', (None,))[0], 28.5) and near(syn['p2#1'][1], -0.5, 0.3), 'p2：cast_end 301 の 2 回目で同期')
    check(near(ent.get('p3', (None,))[0], 30.0) and 'map_effect 7 1/9 #1' in ent['p3'][1], 'p3：map_effect 7（b = 1、c は何でも）')
    check(near(syn.get('p3#1', (None,))[0], 35.0, 0.3), 'p3：party のバフ 600 の 2 回目（戦士 → 自分）で同期')
    check(near(ent.get('p4', (None,))[0], 41.0) and 'cast_end 300 #2' in ent['p4'][1], 'p4：cast_end 300 の 2 回目（399 は別に数える）: %s' % (ent.get('p4'),))
    check(near(syn.get('p4#1', (None,))[0], 43.0, 0.3), 'p4：雑魚が出た（entity_appear）で同期')
    check(near(ent.get('p5', (None,))[0], 45.0, 0.3) and 'entity_appear 9201' in ent['p5'][1], 'p5：雑魚の 2 体目（戦闘の前からいた雑魚は数えない）')
    check(near(syn.get('p5#1', (None,))[0], 48.0, 0.3) and 'targetable' in syn['p5#1'][2], 'p5：ボスがターゲット可に戻った（targetable）で同期')
    check(near(ent.get('p6', (None,))[0], 50.0, 0.3) and 'entity_disappear' in ent['p6'][1], 'p6：雑魚が消えた（entity_disappear）')
    check(near(ent.get('p7', (None,))[0], 55.0, 0.3) and '(D1)' in ent['p7'][1], 'p7：D1（竜騎士）にバフ 701')
    check(near(ent.get('p8', (None,))[0], 58.0, 0.3), 'p8：ボスにバフ 800（on = 敵のキー）')
    check('p9' not in ent, 'p9：戦闘の前から付いていたバフ 900 では入らない')
    check('p10' not in ent, 'p10：戦闘の外のマップエフェクトは数えない')
    m = {r['ref']: r for r in rows if r['kind'] == 'match'}
    check(all(k in m for k in ('e1', 'e2', 'e3')), 'どのフェーズでも詠唱を照合（e1・e2・e3）')
    d = [r for r in rows if r['kind'] == 'dryrun']
    check(len(d) == 1 and d[0]['ref'] == 'x_e3' and d[0]['phase'] == 'p3', 'p3 のエントリを判定: %s' % [(r['ref'], r['result']) for r in d])
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def run_D():
    print('\n========== D：書き間違い')
    s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_trig_D'), use_folderlist=False)
    prep = s.L.eval('function(src) local t, e = RTL_LT_ParseText(src) if not t then return e end local p, err = RTL_TL_Prepare(t, 9995) return err or "ok" end')
    base = 'return { format = 1, meta = { mapid = 9995 }, entities = { boss = { contentid = 1 } }, phases = { { id = "p1", trigger = %s } } }'
    cases = [('{ type = "buff_gain" }', 'buff'), ('{ type = "buff_gain", buff = 5, on = "x" }', 'on'),
             ('{ type = "map_effect" }', 'a'), ('{ type = "cast_end", entity = "boss" }', 'action'),
             ('{ type = "entity_appear" }', 'entity'), ('{ type = "cast_end", entity = "boss", action = 1, nth = "2" }', 'nth'),
             ('{ type = "buff_gain", buff = { 5, 6 }, on = "D3" }', 'ok'), ('{ type = "map_effect", a = 3, c = 2 }', 'ok')]
    for tr, want in cases:
        r = prep(base % tr)
        print('    %-70s -> %s' % (tr, r))
        check((r == 'ok') if want == 'ok' else (r != 'ok' and (want in r)), '%s → %s' % (tr, want))


TL_F = '''return {
    format = 1,
    meta = { name = "any・all の試験", mapid = 9994, version = 1 },
    entities = { boss = { name = "ボス", contentid = 9300 } },
    phases = {
        { id = "p1", trigger = { type = "combat_start" }, events = { },
          syncs = { { on = { type = "any", of = { { type = "map_effect", a = 60 }, { type = "cast_end", entity = "boss", action = 600 } } }, t = 10.0 } } },
        { id = "p2", trigger = { type = "all", of = { { type = "map_effect", a = 61 }, { type = "buff_gain", buff = 960, on = "boss" } }, within = 3.0 },
          events = { },
          syncs = { { on = { type = "all", of = { { type = "cast_end", entity = "boss", action = 610 }, { type = "map_effect", a = 62, nth = 2 } } }, t = 6.0 } } },
        { id = "p3", trigger = { type = "any", of = { { type = "cast_start", entity = "boss", action = 700, nth = 2 }, { type = "targetable", entity = "boss", state = false } } },
          events = { }, syncs = { } },
        { id = "p4", trigger = { type = "all", of = { { type = "hp_below", entity = "boss", percent = 50 }, { type = "cast_end", entity = "boss", action = 701 } } },
          events = { },
          syncs = { { on = { type = "all", of = { { type = "hp_below", entity = "boss", percent = 10 }, { type = "map_effect", a = 63 } } }, t = 3.0 } } },
    },
}
'''


def run_F():
    print('\n========== F・G：any・all（v0.7.6）')
    tl_dir = os.path.join(WORK, 'timelines_F')
    os.makedirs(tl_dir, exist_ok=True)
    open(os.path.join(tl_dir, '9994_comp.lua'), 'wb').write(TL_F.replace('\n', '\r\n').encode('utf-8'))
    os.makedirs(os.path.join(PLDIR, '9994'), exist_ok=True)
    os.environ['RTL_TIMELINES'] = tl_dir
    import sim as simmod
    old = simmod.TIMELINES
    simmod.TIMELINES = tl_dir
    try:
        s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_trig_F'), use_folderlist=False)
    finally:
        simmod.TIMELINES = old
    s.set_map(9994)
    warn = list(s.L.eval('RTL.tl.tlWarn').values())
    print('   tlWarn:', warn)
    check(any('p4.syncs[1]' in w and 'hp_below' in w and '使いません' in w for w in warn), 'G：同期点の all の中の hp_below は注意して使わない')
    F = s.f
    B = 7100
    F['SIM_Appear'](B, 9300, 'boss', 1000000, True)
    s.advance(s.now + 1500)
    t0 = s.now
    F['SIM_Cast'](ME, 24, B)
    s.g.Player.incombat = True
    F['SIM_HpDrop'](B)

    def at(t, fn):
        s.advance(t0 + int(t * 1000))
        fn()
    at(9.5, lambda: F['SIM_Cast'](B, 600))                 # p1 の同期点（any の 2 つ目）
    at(11.0, lambda: s.g.SIM_MapEffect(60, 1, 2))          # any はもう合わせた：何もしない
    at(20.0, lambda: s.g.SIM_MapEffect(61, 1, 2))
    at(25.0, lambda: F['SIM_Buff'](B, 960, B, 10, True))   # 5 秒後：within 3 の外（入らない）
    at(26.0, lambda: F['SIM_Buff'](B, 960, B, 10, False))
    at(30.0, lambda: s.g.SIM_MapEffect(61, 1, 2))
    at(31.0, lambda: F['SIM_Buff'](B, 960, B, 10, True))   # p2 に 31.0 で入る
    at(33.0, lambda: s.g.SIM_MapEffect(62, 1, 2))          # 62 の 1 回目（nth = 2 ではない）
    at(35.0, lambda: F['SIM_Cast'](B, 610))
    at(36.5, lambda: s.g.SIM_MapEffect(62, 1, 2))          # 62 の 2 回目：all がそろう → 同期（予定 6.0、実際 5.5）
    at(38.0, lambda: F['SIM_Channel'](B, 700, 0, 2.0))     # 700 の 1 回目（nth = 2 ではない）
    at(40.0, lambda: F['SIM_Tg'](B, False))                # any：ターゲット不可で p3
    at(41.0, lambda: F['SIM_Tg'](B, True))
    at(42.0, lambda: F['SIM_Channel'](B, 700, 0, 2.0))     # 700 の 2 回目：p3 はもう入った
    at(50.0, lambda: F['SIM_Hp'](B, 400000, 40.0))
    at(52.0, lambda: F['SIM_Cast'](B, 701))                # all：HP 50% 以下 ＋ 701 → p4 に 52.0
    at(55.0, lambda: F['SIM_Hp'](B, 50000, 5.0))
    at(56.0, lambda: s.g.SIM_MapEffect(63, 1, 2))          # 同期点（使わない）
    s.advance(t0 + 60000)
    s.g.Player.incombat = False
    s.advance(s.now + 3000)
    rows = []
    for f in s.dryrun_files(9994):
        rows += list(csv.DictReader(open(f, encoding='utf-8-sig')))
    show(s.dryrun_files(9994)[0], kinds={'combat_start', 'phase_enter', 'sync', 'sync_skip', 'end'})
    ent = {r['ref']: (float(r['t']), r['detail']) for r in rows if r['kind'] == 'phase_enter'}
    syn = [(r['ref'], float(r['t']), float(r['diff'])) for r in rows if r['kind'] == 'sync']

    def near(x, y, tol=0.15):
        return x is not None and abs(x - y) <= tol
    p1 = [x for x in syn if x[0] == 'p1#1']
    check(len(p1) == 1 and near(p1[0][1], 9.5) and near(p1[0][2], 0.5), 'F：p1 の any（cast_end 600）で同期 1 回: %s' % p1)
    check(near(ent.get('p2', (None,))[0], 31.0, 0.2) and 'all:' in ent['p2'][1], 'F：p2 の all は within 3 秒の中でそろった 31.0 秒で入る: %s' % (ent.get('p2'),))
    p2 = [x for x in syn if x[0] == 'p2#1']
    check(len(p2) == 1 and near(p2[0][1], 36.5) and near(p2[0][2], 0.5, 0.25), 'F：p2 の all（cast_end ＋ map_effect の 2 回目）で同期: %s' % p2)
    check(near(ent.get('p3', (None,))[0], 40.0, 0.2) and 'any: targetable' in ent['p3'][1], 'F：p3 の any（ターゲット不可）で 40.0 秒: %s' % (ent.get('p3'),))
    check(near(ent.get('p4', (None,))[0], 52.0, 0.2), 'F：p4 の all（HP 50%% 以下 ＋ cast_end 701）で 52.0 秒: %s' % (ent.get('p4'),))
    check(not [x for x in syn if x[0].startswith('p4')], 'G：p4 の同期点（中に hp_below）は使わない')
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))

    print('\n  G：書き間違い')
    prep = s.L.eval('function(src) local t, e = RTL_LT_ParseText(src) if not t then return e end local p, err = RTL_TL_Prepare(t, 9994) return err or "ok" end')
    base = 'return { format = 1, meta = { mapid = 9994 }, entities = { boss = { contentid = 1 } }, phases = { { id = "p1", trigger = %s } } }'
    cases = [('{ type = "any" }', 'of'), ('{ type = "all", of = { } }', 'of'),
             ('{ type = "any", of = { { type = "all", of = { { type = "map_effect", a = 1 } } } } }', '入れられません'),
             ('{ type = "any", of = { { type = "combat_start" } } }', 'combat_start'),
             ('{ type = "all", of = { { type = "map_effect", a = 1 } }, within = "3" }', 'within'),
             ('{ type = "any", of = { { type = "map_effect" } } }', 'of[1]'),
             ('{ type = "all", of = { { type = "map_effect", a = 1 }, { type = "hp_below", entity = "boss", percent = 5 } }, within = 2.5 }', 'ok')]
    for tr, want in cases:
        r = prep(base % tr)
        print('    %-100s -> %s' % (tr, r))
        check((r == 'ok') if want == 'ok' else (r != 'ok' and (want in r)), '%s → %s' % (tr, want))


if __name__ == '__main__':
    run_A()
    run_D()
    run_F()
    print('\n結果: NG %d 件' % len(FAIL))
    for f in FAIL:
        print('  NG', f)
    sys.exit(1 if FAIL else 0)      # スレッド #11：自動テスト（workflow）で NG を失敗にする
