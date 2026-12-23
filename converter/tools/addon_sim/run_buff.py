"""
v0.7.7（スレッド #12）：デバフの分岐（自分に付くデバフ A / B / C … でアクションを変える）

  python run_buff.py
    A：3 プル。デバフ B が付く（付いた時・切れる時の基準、どれでも・複数の条件）／A が付く／
       予定＋許容の後に付く（＝なし）。2 つ目のイベントは何も付かない（なしの分岐は決まるまで待つ）
    B：音だけのエントリの onBuff（別の分岐は鳴らさない・なしの音）
    C：タイムライン表示（照合前「自分：A / B / C」→ 付いたデバフ → なし）
    D：書き間違い（match.buff と entity・on = party・onBuff を詠唱のイベントに・onBuff = "x"）
    E：プラン編集の書き出し（onBuff の数・"none"・配列）が読み直して同じ
    F：デバフの名前（v0.7.8：タイムラインの buffs が空・ID の数字だけなら names\\buffs.lua。
       v0.7.9：画面のフォントに無い α・Ⅱ・① などを画面に出すときだけ置き換える（ギリシャ文字は日本語の読み））
  タイムライン・プランはこのスクリプトが一時フォルダに作る（mapid 9993）
"""
import os, sys, tempfile, shutil, csv, struct
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(tempfile.gettempdir(), 'rtlsim_buff')
shutil.rmtree(WORK, ignore_errors=True)
TLDIR = os.path.join(WORK, 'timelines')
PLDIR = os.path.join(WORK, 'plans')
WAVDIR = os.path.join(WORK, 'wav')
os.makedirs(TLDIR)
os.makedirs(os.path.join(PLDIR, '9993'))
os.makedirs(WAVDIR)
os.environ['RTL_TIMELINES'] = TLDIR
os.environ['RTL_PLANS'] = PLDIR
os.environ['RTL_WAVS'] = WAVDIR
os.environ.setdefault('RTL_LOGS', os.path.join(WORK, 'logs'))
sys.path.insert(0, HERE)
from sim import *     # noqa: E402

MAP, BOSS, BID = 9993, 9400, 7100
A, B, C = 3410, 3411, 3412
FAIL = []


def check(cond, msg):
    print(('  OK   ' if cond else '  NG   ') + msg)
    if not cond:
        FAIL.append(msg)


def wav(name):
    # 0.1 秒の無音の wav
    n = 800
    data = b'\x00\x00' * n
    hdr = b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, 8000, 16000, 2, 16) + \
        b'data' + struct.pack('<I', len(data))
    open(os.path.join(WAVDIR, name), 'wb').write(hdr + data)


for w in ('snd_b.wav', 'snd_none.wav', 'snd_all.wav'):
    wav(w)

TL = '''return {
    format = 1,
    meta = { name = "デバフの分岐の試験", mapid = 9993, version = 1 },
    buffs = { [3410] = "雷A", [3411] = "雷B", [3412] = "雷C" },
    entities = { boss = { name = "ボス", contentid = 9400 } },
    phases = {
        { id = "p1", trigger = { type = "combat_start" },
          events = {
            { id = "e1", t = 5.0, cast = 2.0, match = { entity = "boss", action = 200 } },
            { id = "d1", name = "buff 3410/3411/3412 #1", t = 20.0, cast = 8.0, match = { buff = { 3410, 3411, 3412 }, on = "self" }, tolerance = 2.0 },
            { id = "d2", name = "雷の印", t = 60.0, cast = 8.0, match = { buff = { 3410, 3411 } }, tolerance = 2.0 },
          },
          syncs = { } },
    },
}
'''
PLAN = '''return {
    format = 1,
    meta = { mapid = 9993, timeline = "9993_buff", job = "PLD", position = "ANY" },
    entries = {
        { id = "a_A", event = "d1", ref = "hit", offset = -3.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = 3410 },
        { id = "a_B", event = "d1", ref = "start", offset = 1.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = 3411 },
        { id = "a_none", event = "d1", ref = "hit", offset = -5.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = "none" },
        { id = "a_any", event = "d1", ref = "start", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" } },
        { id = "a_multi", event = "d1", ref = "hit", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = { 3411, "none" } },
        { id = "d2_none", event = "d2", ref = "start", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = "none" },
        { id = "d2_A", event = "d2", ref = "start", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = 3410 },
        { id = "s_B", event = "d1", ref = "start", offset = 0.5, sound = "snd_b.wav", onBuff = 3411 },
        { id = "s_none", event = "d1", ref = "hit", offset = -5.0, sound = "snd_none.wav", onBuff = "none" },
        { id = "s_all", event = "d1", ref = "start", offset = 0.0, sound = { file = "snd_all.wav", byAction = { [3410] = "snd_b.wav" } } },
        { id = "bad_cast", event = "e1", ref = "hit", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = 3410 },
        { id = "bad_val", event = "d1", ref = "hit", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onBuff = "x" },
        { id = "bad_oa", event = "d2", ref = "hit", offset = 0.0, action = { id = 7531, type = 1 }, target = { type = "self" }, onAction = 3411 },
    },
}
'''
open(os.path.join(TLDIR, '9993_buff.lua'), 'wb').write(TL.replace('\n', '\r\n').encode('utf-8'))
open(os.path.join(PLDIR, '9993', 'PLD_ANY.lua'), 'wb').write(PLAN.replace('\n', '\r\n').encode('utf-8'))


def pull(s, script, tv_at=None):
    """script：[(秒, 'buff', id, 残り秒) ...]。tv_at：タイムライン表示を見る秒の一覧 → {秒: rows}"""
    F = s.f
    F['SIM_Appear'](BID, BOSS, 'boss', 1000000, True)
    s.advance(s.now + 1000)
    t0 = s.now
    F['SIM_Cast'](ME, 24, BID)
    s.g.Player.incombat = True
    F['SIM_HpDrop'](BID)
    views = {}
    ev = sorted([(t, 'do', x) for t, *x in script] + [(t, 'tv', None) for t in (tv_at or [])], key=lambda z: z[0])
    for t, kind, x in ev:
        s.advance(t0 + int(t * 1000))
        if kind == 'tv':
            v = s.L.eval('function(n) return RTL_TV_Build(n) end')(s.now)
            rows = []
            if v and v['rows']:
                for r in v['rows'].values():
                    rows.append((r['label'], r['branch'], [(o['label'], o['badge']) for o in (r['own'] or {}).values()]))
            views[t] = rows
        elif x[0] == 'channel':
            F['SIM_Channel'](BID, x[1], 0, 2.0)
        elif x[0] == 'buff':
            F['SIM_Buff'](ME, x[1], BID, x[2], True)
        elif x[0] == 'unbuff':
            F['SIM_Buff'](ME, x[1], BID, 0, False)
    s.advance(t0 + 75000)
    s.g.Player.incombat = False
    s.advance(s.now + 3000)
    F['SIM_Remove'](BID)
    s.L.execute('for k in pairs(Player.buffs) do Player.buffs[k] = nil end')   # デバフは切れている（次のプルのため）
    s.advance(s.now + 1000)
    return views


def order(f):
    # 同じ秒に始まったプルは名前が _2 などになり、順が名前と合わないことがある：書いた順（プルの終わり）で並べる
    return os.path.getmtime(f)


def rows_of(s, i):
    f = sorted(s.dryrun_files(MAP), key=order)[i]
    return list(csv.DictReader(open(f, encoding='utf-8-sig')))


def dry(rows):
    return {r['ref']: r for r in rows if r['kind'] == 'dryrun'}


def snd(rows):
    return {r['ref']: r for r in rows if r['kind'] == 'sound'}


def near(x, y, tol=0.2):
    return x is not None and abs(float(x) - y) <= tol


def run_A():
    print('\n========== A〜C：3 プル')
    s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_buff_A'), use_folderlist=False)
    s.set_map(MAP)
    warn = list(s.L.eval('RTL.tl.planWarn').values())
    print('   tlErr:', s.L.eval('RTL.tl.tlErr'), ' tlWarn:', list(s.L.eval('RTL.tl.tlWarn').values()))
    print('   planWarn:', warn)
    check(s.L.eval('RTL.tl.buffEvents') is True, 'タイムラインを読む（デバフの分岐のイベントあり）')
    check(any('bad_cast' in w and 'match.buff' in w for w in warn), 'onBuff を詠唱のイベントに付けたら注意（使わない）')
    check(any('bad_val' in w and 'none' in w for w in warn), 'onBuff = "x" は注意（使わない）')
    check(any('bad_oa' in w and 'onBuff' in w for w in warn), 'デバフのイベントの onAction は onBuff として使う（注意）')

    # プル 1：20.4 秒に雷B（残り 7.5 秒）。60 秒のイベントには何も付かない
    v1 = pull(s, [(5.0, 'channel', 200), (20.4, 'buff', B, 7.5), (21.0, 'buff', 999, 30)], tv_at=[15.0, 21.0, 63.0])
    # プル 2：19.0 秒に雷A（残り 8.0 秒）。59.5 秒に雷B
    pull(s, [(5.0, 'channel', 200), (19.0, 'buff', A, 8.0), (59.5, 'buff', B, 8.0)])
    # プル 3：23.0 秒に雷C（予定 20 ＋ 許容 2 の後 ＝ なし）
    pull(s, [(5.0, 'channel', 200), (23.0, 'buff', C, 8.0)])
    print('errors:', s.errors())
    files = s.dryrun_files(MAP)
    check(len(files) == 3, 'ドライランのログ 3 プル: %d' % len(files))
    for f in sorted(files, key=order):
        show(f, kinds={'match', 'nomatch', 'dryrun', 'sound', 'cast', 'end'})

    r1 = rows_of(s, 0)
    d = dry(r1)
    m = {r['ref']: r for r in r1 if r['kind'] == 'match'}
    check('d1' in m and m['d1']['action'] == str(B) and near(m['d1']['diff'], 0.45) and '雷B' in m['d1']['detail'],
          'プル 1：d1 を雷B で照合（+0.4〜0.5 秒。走査は 0.1 秒ごと）')
    check(d['a_B']['result'].startswith('実行') and near(d['a_B']['planned'], 21.45), 'プル 1：a_B（雷B・付いた時 +1.0）を 21.4 秒: %s %s' % (d['a_B']['planned'], d['a_B']['result']))
    check(d['a_A']['result'] == '対象外（別の分岐）' and '雷B' in d['a_A']['detail'], 'プル 1：a_A（雷A）は対象外')
    check(d['a_none']['result'] == '対象外（別の分岐）', 'プル 1：a_none は対象外')
    check(d['a_any']['result'].startswith('実行') and near(d['a_any']['planned'], 20.0), 'プル 1：a_any（条件なし）は照合を待たずに予定の 20.0 秒')
    check(d['a_multi']['result'].startswith('実行') and near(d['a_multi']['planned'], 27.95),
          'プル 1：a_multi（雷B かなし・切れる時）は 20.4 ＋ 残り 7.5 ＝ 27.9 秒: %s' % d['a_multi']['planned'])
    nm = {r['ref']: r for r in r1 if r['kind'] == 'nomatch'}
    check('d2' in nm and nm['d2']['result'] == 'なし' and near(nm['d2']['t'], 62.0, 0.2), 'プル 1：d2 はどれも付かなかった（62 秒に「なし」）')
    check(d['d2_none']['result'].startswith('実行') and near(d['d2_none']['actual'], 62.0, 0.2) and '待った（2.0 秒）' in d['d2_none']['detail'],
          'プル 1：d2_none（なし・付いた時）は「なし」が決まる 62 秒まで待って実行: %s' % d['d2_none']['detail'])
    check(d['d2_A']['result'] == '対象外（別の分岐）' and 'どれも付かなかった' in d['d2_A']['detail'], 'プル 1：d2_A は対象外（どれも付かなかった）')
    check('bad_cast' not in d and 'bad_val' not in d, '書き間違いのエントリは使わない')
    check(d['bad_oa']['result'] == '対象外（別の分岐）', 'bad_oa（onAction → onBuff 3411）：d2 は「なし」なので対象外')
    end = [r for r in r1 if r['kind'] == 'end'][0]
    print('   end:', end['detail'])
    check(not any(r['kind'] == 'nomatch' and r['ref'] == 'd2' and r['result'] != 'なし' for r in r1), '「なし」は未照合に数えない')
    cst = [r for r in r1 if r['kind'] == 'cast' and r['action'] == '999']
    check(not cst, '関係のないバフ（999）はログに出さない')
    sd = snd(r1)
    check(sd.get('s_B', {}).get('result', '').startswith('鳴らした') and near(sd['s_B']['actual'], 20.95), 'プル 1：音 s_B（雷B）を 20.9 秒に鳴らした: %s' % sd.get('s_B'))
    check(sd.get('s_none', {}).get('result', '') == '鳴らさない（別の分岐）', 'プル 1：音 s_none は鳴らさない')
    check(sd.get('s_all', {}).get('result', '').startswith('鳴らした') and 'snd_all' in sd['s_all']['detail'], 'プル 1：音 s_all は共通の音（byAction に雷B が無い）: %s' % sd.get('s_all', {}).get('detail'))

    r2 = rows_of(s, 1)
    d = dry(r2)
    check(d['a_A']['result'].startswith('実行') and near(d['a_A']['planned'], 24.0), 'プル 2：a_A（雷A・切れる時 −3）を 19.0 ＋ 8.0 − 3 ＝ 24.0 秒: %s' % d['a_A']['planned'])
    check(d['a_B']['result'] == '対象外（別の分岐）' and d['a_multi']['result'] == '対象外（別の分岐）', 'プル 2：a_B・a_multi は対象外')
    check(d['d2_A']['result'] == '対象外（別の分岐）' and d['d2_none']['result'] == '対象外（別の分岐）', 'プル 2：d2 は雷B（d2_A・d2_none は対象外）')
    check(d['bad_oa']['result'].startswith('実行'), 'プル 2：bad_oa（onBuff 3411）は d2 の雷B で実行')
    sd = snd(r2)
    check(sd.get('s_all', {}).get('result', '').startswith('鳴らした') and 'snd_b' in sd['s_all']['detail'], 'プル 2：音 s_all は byAction の雷A の音: %s' % sd.get('s_all', {}).get('detail'))

    r3 = rows_of(s, 2)
    d = dry(r3)
    nm = {r['ref']: r for r in r3 if r['kind'] == 'nomatch'}
    check('d1' in nm and nm['d1']['result'] == 'なし', 'プル 3：d1 は 22 秒に「なし」（雷C は 23 秒で許容の外）')
    check(any(r['kind'] == 'cast' and r['action'] == str(C) and '照合するイベントなし' in r['detail'] for r in r3), 'プル 3：遅れた雷C は「照合するイベントなし」')
    check(d['a_none']['result'].startswith('実行') and near(d['a_none']['planned'], 23.0) and near(d['a_none']['actual'], 23.0, 0.2),
          'プル 3：a_none（なし・切れる時 −5）は予定 23.0 秒（「なし」は 22 秒に決まっているので待たない）')
    check(d['a_multi']['result'].startswith('実行') and near(d['a_multi']['planned'], 28.0), 'プル 3：a_multi（なし・切れる時）は予定の 28.0 秒')
    check(d['a_any']['result'].startswith('実行') and near(d['a_any']['planned'], 20.0), 'プル 3：a_any は予定の 20.0 秒')
    sd = snd(r3)
    check(sd.get('s_none', {}).get('result', '').startswith('鳴らした'), 'プル 3：音 s_none を鳴らした')
    check(sd.get('s_B', {}).get('result', '') == '鳴らさない（別の分岐）', 'プル 3：音 s_B は鳴らさない')

    print('\n   タイムライン表示（プル 1）:')
    for t, rows in v1.items():
        print('   %5.1f' % t, rows[:3])
    lab15 = [r for r in v1[15.0] if '自分' in r[0]]
    check(lab15 and lab15[0][0] == '自分：雷A / 雷B / 雷C' and lab15[0][1] is True, '15 秒：照合前は「自分：雷A / 雷B / 雷C」（分岐）')
    lab21 = [r for r in v1[21.0] if '自分' in r[0]]
    check(lab21 and lab21[0][0] == '自分：雷B' and lab21[0][1] is False, '21 秒：付いたら「自分：雷B」')
    lab63 = [r for r in v1[63.0] if '雷の印' in r[0]]
    check(lab63 and lab63[0][0] == '雷の印（なし）', '63 秒：役割名のイベントは「雷の印（なし）」: %s' % lab63)
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def run_D():
    print('\n========== D：書き間違い')
    s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_buff_D'), use_folderlist=False)
    prep = s.L.eval('function(src) local t, e = RTL_LT_ParseText(src) if not t then return e end local p, err = RTL_TL_Prepare(t, 9993) return err or "ok" end')
    base = 'return { format = 1, meta = { mapid = 9993 }, entities = { boss = { contentid = 1 } }, phases = { { id = "p1", trigger = { type = "combat_start" }, events = { { id = "x", t = 1, match = %s } } } } }'
    cases = [('{ buff = { 1, 2 } }', 'ok'), ('{ buff = 5, on = "self" }', 'ok'),
             ('{ buff = { 1, 2 }, on = "party" }', 'self'), ('{ buff = { 1 }, entity = "boss", action = 3 }', '一緒'),
             ('{ buff = "a" }', 'buff'), ('{ entity = "boss", action = 3 }', 'ok')]
    for m, want in cases:
        r = prep(base % m)
        print('    %-55s -> %s' % (m, r))
        check((r == 'ok') if want == 'ok' else (r != 'ok' and (want in r)), '%s → %s' % (m, want))


def run_E():
    print('\n========== E：プラン編集の書き出し')
    s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_buff_E'), use_folderlist=False)
    s.set_map(MAP)
    src = open(os.path.join(PLDIR, '9993', 'PLD_ANY.lua'), encoding='utf-8').read()
    f = s.L.eval('''function(src)
        local t = RTL_LT_ParseText(src)
        local text = RTL_PE_Serialize(t, {})
        local u = RTL_LT_ParseText(text)
        local out = {}
        for i, e in ipairs(u.entries) do
            local v = e.onBuff
            if type(v) == "table" then
                local l = {}
                for _, x in ipairs(v) do l[#l + 1] = tostring(x) end
                v = "{" .. table.concat(l, ",") .. "}"
            end
            out[#out + 1] = e.id .. "=" .. tostring(v)
        end
        return table.concat(out, " "), text
    end''')
    got, text = f(src)
    print('   ', got)
    for ln in text.split('\r\n'):
        if 'onBuff' in ln:
            print('     ', ln)
    check('a_A=3410' in got and 'a_none=none' in got and 'a_multi={3411,none}' in got and 'a_any=nil' in got,
          '書き出して読み直しても onBuff が同じ')
    # 分岐の行の選択肢
    f2 = s.L.eval('''function()
        local tl = RTL.tl.timeline
        local ev = RTL.tl.events["d1"].ev
        local l = RTL_PE_EventBuffs(ev)
        local names = {}
        for _, b in ipairs(l) do names[#names + 1] = RTL_PE_BuffName(tl, b) end
        local e = { onBuff = { 3411, "none" } }
        return table.concat(names, ","), RTL_PE_OnBuffText(e, tl), RTL_PE_EventBuffs(RTL.tl.events["e1"].ev) == nil
    end''')
    a, b, c = f2()
    print('   ', a, b, c)
    check(a == '雷A,雷B,雷C' and b == '雷B/なし' and c is True, 'プラン編集：デバフの選択肢・表示')


def run_F():
    print('\n========== F：名前（v0.7.8。タイムラインの buffs が ID の数字だけなら名前辞書）')
    s = Sim(os.path.join(tempfile.gettempdir(), 'rtlsim_buff_F'), use_folderlist=False)
    s.set_map(MAP)
    f = s.L.eval('''function()
        RTL.tl.timeline.buffs[3410] = "3410"
        RTL.tl.timeline.buffs[3412] = ""
        RTL.names.buffs = RTL.names.buffs or {}
        RTL.names.buffs[3410] = "辞書A"
        return RTL_TL_BuffName(3410), RTL_TL_BuffName(3411), RTL_TL_BuffName(3412), RTL_PE_BuffName(RTL.tl.timeline, 3410)
    end''')
    a, b, c, d = f()
    print('   ', a, b, c, d)
    check(a == '辞書A' and b == '雷B' and c == '#3412' and d == '辞書A', '数字だけ・空の名前は使わず、名前辞書 → #ID')
    # v0.7.9：画面のフォントに無い文字は、画面に出すときだけ置き換える（ログ・ファイルはそのまま）
    g = s.L.eval('''function()
        return RTL_UI_S("変異細胞α/変異細胞β"), RTL_UI_S("ⅡとⅫ・②・Ω→"), RTL_UI_S("ふつうの文字［強］・…"), RTL_UI_S(123)
    end''')
    x, y, z, w = g()
    print('   ', x, y, z, w)
    check(x == '変異細胞アルファ/変異細胞ベータ' and y == 'IIとXII・(2)・オメガ->' and z == 'ふつうの文字［強］・…' and w == '123',
          '画面の文字の置き換え（α→アルファ・Ω→オメガ・Ⅱ→II・②→(2)。ほかの文字はそのまま）')
    g2 = s.L.eval('function() return RTL_UI_S("γδεζηθικλμνξοπρστυφχψως"), RTL_UI_S("ΓΔΣ") end')
    a2, b2 = g2()
    print('   ', a2, b2)
    check(a2 == 'ガンマデルタイプシロンゼータイータシータイオタカッパラムダミューニュークサイオミクロンパイローシグマタウウプシロンファイカイプサイオメガシグマ'
          and b2 == 'ガンマデルタシグマ', 'ギリシャ文字 24 字（大文字も）の読み')


if __name__ == '__main__':
    run_A()
    run_D()
    run_E()
    run_F()
    print('\n結果：', 'NG %d 件' % len(FAIL) if FAIL else 'すべて OK')
    for x in FAIL:
        print('   NG', x)
    sys.exit(1 if FAIL else 0)
