"""
v0.7.0（スレッド #10）：ポジション画面（味方の MT〜D4）と、プランの対象「ポジション指定の味方」（target.type = "position"）

  python run_pos.py
    A：自動提案（ロール → MT/ST・H1/H2・D1/D2・D3・D4。同じロールはパーティ一覧の順、あふれたら空き）
    B：自分の行＝ドライランの自分のポジション（どちらで変えても同じ）
    C：ポジションの表（v0.7.3）：ポジションごとに複数のジョブ・左ほど優先・ぶつかったら重複で提案・自分のポジションが先・
       party.lua（format 2）・v0.7.1 の形も読む・次回も同じ・同じジョブ 2 人・例の並び・全部はずす・ジョブ不明・壊れたファイル
    G：マウスのドラッグ（未割り当て→行・行の中で並べ替え・行→別の行・行→未割り当て・外で離す・Esc・右クリック）
    H：「表で自動」（v0.7.5）：今のジョブの表のポジションを自分のポジション（ドライラン）に・プランも・手で押すと手動・ジョブの変更・戦闘中は戦闘後
    D：実行：割り当てた味方に Cast する・戦闘不能・割り当てなし・近くにいない・自分に替えない・satisfiedBy.on がポジション
    E：プラン編集で対象に「味方 ST」を選ぶ → ファイルに target = { pos = "ST", type = "position" }
    F：画面（ポジションの窓）の Push / Pop の釣り合い・エラーなし
  使うタイムライン・プランはこのスクリプトが一時フォルダに作る（mapid 9996。PC のデータは使わない）
"""
import os, sys, tempfile, shutil, glob, csv
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(tempfile.gettempdir(), 'rtlsim_pos')
shutil.rmtree(WORK, ignore_errors=True)
TLDIR = os.path.join(WORK, 'timelines')
PLDIR = os.path.join(WORK, 'plans')
os.makedirs(TLDIR)
os.makedirs(os.path.join(PLDIR, '9996'))
os.environ['RTL_TIMELINES'] = TLDIR
os.environ['RTL_PLANS'] = PLDIR
os.environ.setdefault('RTL_LOGS', os.path.join(WORK, 'logs'))
sys.path.insert(0, HERE)
from sim import *     # noqa: E402（環境変数を決めてから読む）

MAP = 9996
BOSS = 9100
FAIL = []
POSWIN = 'RaidTimeline ポジション'
PEWIN = 'RaidTimeline プラン編集'


class EditSim(Sim):
    """run_edit.py の EditSim と同じもの（公開版でも動くように、ここに写した）"""

    def __init__(self, root, **kw):
        super().__init__(root, **kw)
        self.L.execute('FFXIVLib = { API = { ClassJob = { GetBaseClass = function(job) if job == 19 then return 1 end return job end } } }')
        self.L.execute('local rm = os.remove; os.remove = function(p) return rm(SIM_Path(p)) end')
        self.L.execute('''
local oldSB = GUI.SmallButton
function GUI:SmallButton(label)
    local t = SIM.ui.texts[SIM.ui.cur]
    if t then t[#t + 1] = (tostring(label):gsub("##.*$", "")) end
    return oldSB(self, label)
end''')

    def click(self, label, value=True, wait=100):
        self.SIM.clicks[label] = value
        self.advance(self.now + wait)
        left = self.SIM.clicks[label]
        if left is not None:
            print('    (クリックが使われませんでした: %s)' % label)
            self.SIM.clicks[label] = None
        return left is None

    def ev(self, code):
        return self.L.eval(code)

    def path(self, *p):
        return os.path.join(self.root, 'RaidTimeline', *p)

    def texts(self, win=PEWIN):
        return list((self.SIM.ui.texts[win] or self.L.table()).values())

    def plan_entry(self, eid):
        return self.L.eval('(function() for _, e in ipairs(RTL.tl.plan.entries) do if e.id == "%s" then return e end end end)()' % eid)

    def raw_index(self, eid):
        return self.L.eval('(function() for i, e in ipairs(RTL.pe.raw.entries) do if e.id == "%s" then return i end end end)()' % eid)

    def ui_errors(self):
        return list(self.SIM.ui.errors.values())


def check(cond, msg):
    print(('  OK   ' if cond else '  NG   ') + msg)
    if not cond:
        FAIL.append(msg)


TL = '''return {
    format = 1,
    meta = { name = "ポジションの試験", mapid = 9996, version = 1 },
    entities = { boss = { name = "ボス", contentid = 9100 } },
    phases = {
        { id = "p1", name = "前半", trigger = { type = "combat_start" },
          events = {
              { id = "e1", name = "技1", t = 5.0, cast = 2.0, match = { entity = "boss", action = 100 } },
              { id = "e2", name = "技2", t = 15.0, cast = 2.0, match = { entity = "boss", action = 101 } },
              { id = "e3", name = "技3", t = 25.0, cast = 2.0, match = { entity = "boss", action = 102 } },
          },
          syncs = { } },
    },
}
'''

PLAN = '''-- ポジションの試験（run_pos.py）
return {
    format = 1,
    meta = { mapid = 9996, timeline = "9996_pos", job = "PLD", position = "ANY" },
    entries = {
        { id = "st_cover", event = "e1", ref = "hit", offset = 0.0, window = 3.0,
          action = { id = 7382, type = 1 }, target = { type = "position", pos = "ST" } },
        { id = "h1_dead", event = "e1", ref = "hit", offset = 0.0, window = 3.0,
          action = { id = 7548, type = 1 }, target = { type = "position", pos = "H1" } },
        { id = "d4_none", event = "e2", ref = "hit", offset = 0.0, window = 3.0,
          action = { id = 7533, type = 1 }, target = { type = "position", pos = "D4" } },
        { id = "d1_away", event = "e2", ref = "hit", offset = 0.0, window = 3.0,
          action = { id = 3540, type = 1 }, target = { type = "position", pos = "D1" } },
        { id = "st_reprisal", event = "e3", ref = "hit", offset = 0.0, window = 1.0,
          action = { id = 7535, type = 1 }, target = { type = "position", pos = "ST" } },
        { id = "st_have", event = "e3", ref = "hit", offset = 0.0, window = 3.0,
          action = { id = 25746, type = 1 }, target = { type = "position", pos = "ST" },
          satisfiedBy = { buffs = { 777 }, on = "ST", owner = "any" } },
        { id = "mt_self", event = "e3", ref = "hit", offset = 1.0, window = 3.0,
          action = { id = 30, type = 1 }, target = { type = "position", pos = "MT" } },
    },
}
'''
open(os.path.join(TLDIR, '9996_pos.lua'), 'wb').write(TL.replace('\n', '\r\n').encode('utf-8'))
open(os.path.join(PLDIR, '9996', 'PLD_ANY.lua'), 'wb').write(PLAN.replace('\n', '\r\n').encode('utf-8'))

# パーティ：自分（ナイト）・戦士・白魔（戦闘不能）・学者・竜騎士（遠い）
PARTY5 = [(ME, 'me', 19), (1001, 'Tank Two', 21), (1002, 'White Mage', 24, True, False), (1003, 'Scholar', 28),
          (1004, 'Dragoon', 22, False)]


def party(s, rows):
    s.g.SIM_PartySet(s.L.table_from([s.L.table_from(list(r)) for r in rows]), MAP)


def members(s):
    s.L.execute('RTL_POS_Members(SIM.now, true)')
    out = {}
    for m in s.L.eval('RTL.pos.members').values():
        out[m.name] = (m.pos, m.src)
    return out


def new_sim(name, auto=False):
    s = EditSim(os.path.join(tempfile.gettempdir(), 'rtlsim_pos_' + name), use_folderlist=False)
    s.L.execute('RTL.pe.open = false; RTL.pos.open = true')
    if not auto:
        # A〜G は自分のポジションを直接決めて試すので「表で自動」（v0.7.5。既定オン）を切る。H で試す
        s.L.execute('RTL.settings.posAuto = false')
    s.set_map(MAP)
    return s


def run_A():
    print('\n========== A：自動提案')
    s = new_sim('A')
    party(s, [(ME, 'me', 19), (1001, 'W', 21), (1002, 'H', 24), (1003, 'S', 28), (1004, 'Drg', 22), (1005, 'Mnk', 20),
              (1006, 'Brd', 23), (1007, 'Blm', 25)])
    m = members(s)
    print('   ', m)
    check(m['me'] == ('MT', 'suggest') and m['W'] == ('ST', 'suggest'), 'タンク：一覧の順に MT・ST（自分も提案）')
    check(m['H'][0] == 'H1' and m['S'][0] == 'H2', 'ヒーラー：H1・H2')
    check(m['Drg'][0] == 'D1' and m['Mnk'][0] == 'D2', '近接：D1・D2')
    check(m['Brd'][0] == 'D3' and m['Blm'][0] == 'D4', '遠隔物理：D3・魔法：D4')
    # 近接 3・魔法 1（遠隔物理なし）／近接 2・魔法 2
    party(s, [(ME, 'me', 19), (1001, 'W', 21), (1002, 'H', 24), (1003, 'S', 28), (1004, 'Drg', 22), (1005, 'Mnk', 20),
              (1006, 'Sam', 34), (1007, 'Blm', 25)])
    m = members(s)
    check(m['Sam'][0] == 'D3' and m['Blm'][0] == 'D4', '近接 3 人：3 人目は D3、魔法は D4（%s・%s）' % (m['Sam'][0], m['Blm'][0]))
    party(s, [(ME, 'me', 19), (1001, 'W', 21), (1002, 'H', 24), (1003, 'S', 28), (1004, 'Drg', 22), (1005, 'Mnk', 20),
              (1006, 'Rdm', 35), (1007, 'Blm', 25)])
    m = members(s)
    check(m['Rdm'][0] == 'D4' and m['Blm'][0] == 'D3', '魔法 2 人：一覧の先が D4、次が D3（%s・%s）' % (m['Rdm'][0], m['Blm'][0]))
    # タンク 3 人（あふれ）→ 空いている D
    party(s, [(ME, 'me', 19), (1001, 'W', 21), (1002, 'G', 37), (1003, 'S', 28)])
    m = members(s)
    check(m['G'][0] == 'D1', 'タンク 3 人目は空いている D1（%s）' % m['G'][0])
    # ソロ（一覧が空）でも自分の行は出る
    s.L.execute('EntityList.myparty = {}')
    m = members(s)
    check(list(m.keys()) == ['me'], 'ソロ：自分だけ（%s）' % list(m.keys()))
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def run_B():
    print('\n========== B：自分の行＝ドライランの自分のポジション')
    s = new_sim('B')
    party(s, PARTY5)
    s.L.execute('RTL.settings.position = "ST"')
    m = members(s)
    check(m['me'] == ('ST', 'self') and m['Tank Two'][0] == 'MT', '自分 ST（ドライラン）→ 戦士は MT（%s・%s）' % (m['me'], m['Tank Two']))
    s.advance(s.now + 300)
    # ポジションの窓の自分の行（1 行目）で H1 を押す → ドライランの自分のポジションも H1、プランを読み直す
    check(s.click('H1##posself_3'), '自分の行の H1 を押す')
    check(s.ev('RTL.settings.position') == 'H1', 'ドライランの自分のポジション = %s' % s.ev('RTL.settings.position'))
    m = members(s)
    check(m['me'] == ('H1', 'self') and m['White Mage'][0] == 'H2', '白魔は H2 に（%s）' % (m['White Mage'],))
    check(s.click('H1##posself_3'), 'もう一度押すと外れる')
    check(s.ev('RTL.settings.position') is None, 'ドライランの自分のポジション = %s' % s.ev('RTL.settings.position'))
    # ドライランの画面のボタン（pos）で変えても同じ
    s.L.execute('RTL.window2.open = true')
    check(s.click('D4##pos8'), 'ドライランの画面の D4 を押す')
    m = members(s)
    check(m['me'] == ('D4', 'self'), 'ポジションの窓でも自分は D4（%s）' % (m['me'],))
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def slots(s):
    out = {}
    for pos in ('MT', 'ST', 'H1', 'H2', 'D1', 'D2', 'D3', 'D4'):
        l = s.L.eval('RTL.pos.slots["%s"]' % pos)
        out[pos] = list(l.values()) if l else []
    return out


def run_C():
    print('\n========== C：ポジションの表（ポジションごとに複数のジョブ）・保存・次回')
    s = new_sim('C')
    party(s, PARTY5)      # 自分 PLD・戦士・白魔・学者・竜騎士
    s.advance(s.now + 300)
    s.L.execute('RTL_POS_Move("WAR", "MT")')
    m = members(s)
    check(m['Tank Two'] == ('MT', 'table') and m['me'] == ('ST', 'suggest'), '戦士を MT に置く → 戦士 MT（表）・自分は提案で ST（%s・%s）' % (m['Tank Two'], m['me']))
    path = s.path('party.lua')
    check(not os.path.exists(path), '0.7 秒たつまでは書かない')
    s.advance(s.now + 900)
    text = open(path, 'rb').read().decode('utf-8') if os.path.exists(path) else ''
    print('   ', text.replace('\r\n', ' | ')[:300])
    check('format = 2' in text and 'MT = { "WAR" },' in text and 'ST = {  },' in text and '\r\n' in text, 'party.lua（format 2・CRLF）')
    check('Tank Two' not in text and 'name' not in text, '名前は書かない')
    # 例の並び（2 回押す）
    check(s.click('例の並びにする##pospreset'), '「例の並びにする」1 回目')
    check(s.click('本当に置き換える##pospreset'), '2 回目')
    sl = slots(s)
    check(sl['ST'] == ['PLD', 'WAR', 'GNB'] and sl['D4'] == ['BLM', 'SMN', 'RDM', 'PCT'] and sl['MT'] == ['DRK'], '例の並び: %s' % sl)
    m = members(s)
    print('   ', m)
    check(m['me'] == ('ST', 'table'), '自分（PLD）は ST（PLD が左）: %s' % (m['me'],))
    check(m['Tank Two'] == ('MT', 'suggest'), '戦士（ST と重複）は提案で MT: %s' % (m['Tank Two'],))
    check(s.ev('(function() for _, x in ipairs(RTL.pos.members) do if x.name == "Tank Two" then return x.dup end end end)()') == 'ST', '戦士は「ST と重複」')
    check(m['White Mage'] == ('H1', 'table') and m['Scholar'] == ('H2', 'table') and m['Dragoon'] == ('D1', 'table'), 'WHM H1・SCH H2・DRG D1（表）')
    # 並べ替え：WAR を ST の先頭へ → 戦士が ST、自分は重複で MT
    s.L.execute('RTL_POS_Move("WAR", "ST", 1)')
    check(slots(s)['ST'] == ['WAR', 'PLD', 'GNB'], 'ST = WAR・PLD・GNB: %s' % slots(s)['ST'])
    m = members(s)
    check(m['Tank Two'] == ('ST', 'table') and m['me'] == ('MT', 'suggest'), '戦士 ST（表）・自分は提案で MT')
    # 同じ行の後ろへ：WAR を 4 番目（最後）へ → PLD・GNB・WAR
    s.L.execute('RTL_POS_Move("WAR", "ST", 4)')
    check(slots(s)['ST'] == ['PLD', 'GNB', 'WAR'], '同じ行の後ろへ: %s' % slots(s)['ST'])
    # 自分のポジション（ドライラン）が表より先
    s.L.execute('RTL.settings.position = "H1"')
    m = members(s)
    check(m['me'] == ('H1', 'self') and m['White Mage'][1] == 'suggest', '自分 H1（ドライラン）が先、白魔は提案（%s）' % (m['White Mage'],))
    s.L.execute('RTL.settings.position = nil')
    # 外す（未割り当てへ）
    s.L.execute('RTL_POS_Move("DRG", nil)')
    m = members(s)
    check(s.ev('RTL.pos.of["DRG"]') is None and 'DRG' not in slots(s)['D1'] and m['Dragoon'][1] == 'suggest', '竜騎士を外す → 提案')
    # 1 つのジョブは 1 つのポジションだけ（別の行へ動かすと元から消える）
    s.L.execute('RTL_POS_Move("SCH", "D4", 1)')
    sl = slots(s)
    check(sl['H2'] == ['SGE'] and sl['D4'][0] == 'SCH', '学者を D4 へ（H2 から消える）: H2=%s D4=%s' % (sl['H2'], sl['D4']))
    s.advance(s.now + 900)
    text = open(path, 'rb').read().decode('utf-8')
    check('D4 = { "SCH", "BLM", "SMN", "RDM", "PCT" },' in text and 'H2 = { "SGE" },' in text, 'party.lua に並びの順で')
    # 次回：新しい環境で、並びも名前も違う同じジョブ
    s2 = new_sim('C2')
    shutil.copy(path, s2.path('party.lua'))
    s2.L.execute('RTL_POS_Load()')
    party(s2, [(ME, 'me', 19), (1002, 'Other Whm', 24), (1001, 'Other War', 21), (1003, 'Other Sch', 28), (1004, 'Other Drg', 22)])
    m2 = members(s2)
    print('   ', m2)
    check(m2['me'] == ('ST', 'table') and m2['Other Whm'] == ('H1', 'table') and m2['Other Sch'] == ('D4', 'table'),
          '次回も同じ（名前・並びが違っても、ジョブで）')
    # 同じジョブが 2 人（対応しない）：一覧の先の戦士だけ表、後の戦士は重複
    s2.L.execute('RTL_POS_Move("PLD", nil)')   # 自分（PLD）を表から外して、ST を戦士だけに
    party(s2, [(ME, 'me', 19), (1001, 'War A', 21), (1005, 'War B', 21), (1003, 'Sch', 28)])
    m3 = members(s2)
    check(m3['War A'] == ('ST', 'table') and m3['War B'][1] == 'suggest', '同じジョブ 2 人：先の人だけ表（%s・%s）' % (m3['War A'], m3['War B']))
    s2.L.execute('RTL_POS_Move("PLD", "ST", 1)')
    # v0.7.1 の party.lua（members）も読める
    s3 = new_sim('C3')
    open(s3.path('party.lua'), 'wb').write(('return { format = 1, members = {\r\n'
        '  { job = "WAR", pos = "MT", t = 100 }, { job = "PLD", pos = "ST", t = 300 }, { job = "GNB", pos = "ST", t = 200 },\r\n'
        '  { job = "SCH", pos = "H1", t = 50 }, { job = "SCH", pos = "H2", t = 10 }, { job = "XXX", pos = "ZZ", t = 1 },\r\n} }\r\n').encode('utf-8'))
    s3.L.execute('RTL_POS_Load()')
    sl = slots(s3)
    check(sl['MT'] == ['WAR'] and sl['ST'] == ['PLD', 'GNB'] and sl['H1'] == ['SCH'] and sl['H2'] == [] and s3.ev('RTL.pos.loadErr') is None,
          'v0.7.1 の形を読む（新しい方が左・同じジョブは最初だけ）: %s' % sl)
    # 全部はずす（2 回押す）
    party(s2, PARTY5)
    s2.advance(s2.now + 300)
    check(s2.click('全部はずす##posclear'), '「全部はずす」1 回目')
    check(s2.click('本当に全部はずす##posclear'), '2 回目')
    m2 = members(s2)
    check(all(v[1] == 'suggest' for v in m2.values()), '全部提案に戻った')
    # ジョブの分からないメンバーは提案
    party(s2, [(ME, 'me', 19), (1001, 'Tank Two', 21), (1009, 'Unknown', 0)])
    s2.L.execute('RTL_POS_SetPreset()')
    m2 = members(s2)
    check(m2['Unknown'][1] == 'suggest', 'ジョブ不明は提案（%s）' % (m2['Unknown'],))
    s2.advance(s2.now + 300)
    check('ジョブ不明' in s2.texts(POSWIN), '画面に「ジョブ不明」')
    # 壊れた party.lua は読まない（画面にエラー）
    open(s2.path('party.lua'), 'wb').write(b'return { members = { { job = x } } }')
    s2.L.execute('RTL_POS_Load()')
    check(s2.ev('RTL.pos.loadErr') is not None, '読めない party.lua はエラーを出す: %s' % s2.ev('RTL.pos.loadErr'))
    check(s.errors() == (None, []) and s2.errors() == (None, []) and s3.errors() == (None, []), 'エラーなし')


# マウスの模擬（ドラッグの試験だけで使う）
MOUSE = """
SIM.mouse = { x = 0, y = 0, down = false, right = false, esc = false }
SIM.btn = {}
local last = nil
function GUI:InvisibleButton(id, w, h)
    local x, y = SIM.ui.cx or 0, SIM.ui.cy or 0
    SIM.btn[id] = { x, y, x + w, y + h }
    last = id
    return false
end
local function on(id)
    local r = SIM.btn[id]
    local m = SIM.mouse
    return r and m.x >= r[1] and m.x <= r[3] and m.y >= r[2] and m.y <= r[4]
end
function GUI:IsItemHovered() return on(last) == true end
function GUI:IsItemActive() return SIM.mouse.down and SIM.mouse.press == last end
function GUI:IsItemClicked(b) return b == 1 and SIM.mouse.right and on(last) == true end
function GUI:IsMouseDragging(b) return SIM.mouse.down and SIM.mouse.moved == true end
function GUI:IsMouseDown(b) return SIM.mouse.down == true end
function GUI:GetMousePos() return SIM.mouse.x, SIM.mouse.y end
function GUI:IsKeyPressed(k) return k == 27 and SIM.mouse.esc == true end
SIM.zone = {}
local origEnd = RTL_POS_DragEnd
RTL_POS_DragEnd = function(zones)
    for _, z in ipairs(zones) do SIM.zone[z.pos or "pool"] = z.rect end
    return origEnd(zones)
end
"""


def btn(s, bid):
    r = s.L.eval('SIM.btn["%s"]' % bid)
    return (r[1] + r[3]) / 2, (r[2] + r[4]) / 2


def drag(s, bid, to, esc=False):
    """bid のアイコンを押して、to（(x, y)）まで動かして離す"""
    x, y = btn(s, bid)
    s.L.execute('SIM.mouse.x, SIM.mouse.y, SIM.mouse.down, SIM.mouse.press, SIM.mouse.moved = %f, %f, true, "%s", false' % (x, y, bid))
    s.advance(s.now + 50)
    s.L.execute('SIM.mouse.moved = true')
    s.advance(s.now + 50)
    s.L.execute('SIM.mouse.x, SIM.mouse.y = %f, %f' % to)
    s.advance(s.now + 50)
    if esc:
        s.L.execute('SIM.mouse.esc = true')
        s.advance(s.now + 50)
        s.L.execute('SIM.mouse.esc = false')
    s.L.execute('SIM.mouse.down, SIM.mouse.press, SIM.mouse.moved = false, nil, false')
    s.advance(s.now + 50)
    s.advance(s.now + 50)


def zone(s, pos):
    return s.L.eval('SIM.zone["%s"]' % pos)


def run_G():
    print('\n========== G：マウスのドラッグ')
    s = new_sim('G')
    s.L.execute(MOUSE)
    party(s, PARTY5)
    s.advance(s.now + 300)
    z = zone(s, 'D2')
    print('    D2 の行:', list(z.values()), ' 未割り当て:', list(zone(s, 'pool').values()))
    # 未割り当ての PLD（1 番目）→ D2 の行
    check(s.ev('SIM.btn["##pp1"] ~= nil'), '未割り当てのアイコンが並ぶ')
    drag(s, '##pp1', (z[1] + 20, (z[2] + z[4]) / 2))
    check(slots(s)['D2'] == ['PLD'], '未割り当ての PLD を D2 へ: %s' % slots(s)['D2'])
    m = members(s)
    check(m['me'] == ('D2', 'table'), '自分（PLD）は D2（表）: %s' % (m['me'],))
    # 未割り当ての 1 番目は WAR になった → D2 の PLD の左へ
    s.advance(s.now + 100)
    x, y = btn(s, '##pjD2_1')
    drag(s, '##pp1', (x - 10, y))
    check(slots(s)['D2'] == ['WAR', 'PLD'], 'WAR を PLD の左へ: %s' % slots(s)['D2'])
    # 行の中で並べ替え：PLD（2 番目）を WAR の左へ
    x, y = btn(s, '##pjD2_1')
    drag(s, '##pjD2_2', (x - 10, y))
    check(slots(s)['D2'] == ['PLD', 'WAR'], '行の中で並べ替え: %s' % slots(s)['D2'])
    # 行 → 別の行（MT）
    zm = zone(s, 'MT')
    drag(s, '##pjD2_2', (zm[3] - 5, (zm[2] + zm[4]) / 2))
    check(slots(s)['MT'] == ['WAR'] and slots(s)['D2'] == ['PLD'], 'WAR を MT へ: MT=%s D2=%s' % (slots(s)['MT'], slots(s)['D2']))
    # 行 → 未割り当て
    zp = zone(s, 'pool')
    drag(s, '##pjMT_1', (zp[1] + 5, zp[2] + 5))
    check(slots(s)['MT'] == [] and s.ev('RTL.pos.of["WAR"]') is None, 'WAR を未割り当てへ')
    # どこでもない所で離す → 変わらない
    drag(s, '##pjD2_1', (-500, -500))
    check(slots(s)['D2'] == ['PLD'], '外で離すと変わらない')
    # Esc でやめる
    z1 = zone(s, 'D1')
    drag(s, '##pjD2_1', (z1[1] + 20, (z1[2] + z1[4]) / 2), esc=True)
    check(slots(s)['D2'] == ['PLD'] and slots(s)['D1'] == [], 'Esc でやめる')
    # 右クリックで外す
    x, y = btn(s, '##pjD2_1')
    s.L.execute('SIM.mouse.x, SIM.mouse.y, SIM.mouse.right = %f, %f, true' % (x, y))
    s.advance(s.now + 50)
    s.L.execute('SIM.mouse.right = false')
    check(slots(s)['D2'] == [] and s.ev('RTL.pos.of["PLD"]') is None, '右クリックで外す')
    s.advance(s.now + 900)
    check(os.path.exists(s.path('party.lua')), 'party.lua に保存')
    check(s.ui_errors() == [], '画面の Push / Pop の釣り合い: %s' % s.ui_errors())
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def boss_pull(s, execute=True, st_buff=False):
    """ボス（9100）と戦う：0 秒 戦闘開始、詠唱 100（5 秒）・101（15 秒）・102（25 秒）"""
    s.L.execute('RTL.settings.execute = %s' % ('true' if execute else 'false'))
    F = s.f
    F['SIM_Appear'](5000, BOSS, 'boss', 1000000, True)
    s.advance(s.now + 1000)
    t0 = s.now
    F['SIM_Cast'](ME, 24, 5000)
    s.g.Player.incombat = True
    F['SIM_HpDrop'](5000)
    if st_buff:
        F['SIM_Buff'](1001, 777, 1003, 30, True)
    for t, a in ((5.0, 100), (15.0, 101), (25.0, 102)):
        s.advance(t0 + int(t * 1000))
        F['SIM_Channel'](5000, a, 0, 2.0)
        F['SIM_HpDrop'](5000)
    s.advance(t0 + 35000)
    s.g.Player.incombat = False
    s.advance(s.now + 3000)
    F['SIM_Remove'](5000)
    rows = []
    for f in s.dryrun_files(MAP):
        rows += list(csv.DictReader(open(f, encoding='utf-8-sig')))
    return {r['ref']: r for r in rows if r['kind'] == 'dryrun'}, rows


def run_D():
    print('\n========== D：実行（対象 position）')
    s = new_sim('D')
    party(s, PARTY5)
    s.SIM.acr = False
    print('   planWarn:', list(s.L.eval('RTL.tl.planWarn').values()))
    res, rows = boss_pull(s, st_buff=True)
    for k in ('st_cover', 'h1_dead', 'd4_none', 'd1_away', 'st_reprisal', 'st_have', 'mt_self'):
        r = res.get(k)
        print('    %-12s %s | %s' % (k, r and r['result'], r and r['detail'][:120]))
    casts = [(c.id, c.tid) for c in s.SIM.casts.values()]
    print('    casts:', casts)
    check(res['st_cover']['result'].startswith('実行（成功'), 'ST（戦士）に使った: %s' % res['st_cover']['result'])
    check((7382, 1001) in casts, 'Cast の対象は戦士（1001）')
    check(res['h1_dead']['result'] == '未実行：対象が戦闘不能' and 'H1' in res['h1_dead']['detail'], 'H1（白魔・戦闘不能）')
    check(res['d4_none']['result'] == '未実行：対象なし' and '割り当てなし' in res['d4_none']['detail'], 'D4（割り当てなし）')
    check(res['d1_away']['result'] == '未実行：対象なし' and '近くにいない' in res['d1_away']['detail'], 'D1（竜騎士・近くにいない）')
    check(res['st_reprisal']['result'] == '未実行：使えない' and not any(c == (7535, ME) for c in casts),
          'ST に使えないアクション（リプライザル）を自分に替えない: %s' % res['st_reprisal']['result'])
    check(res['st_have']['result'] == '同等効果あり', 'satisfiedBy.on = "ST"：戦士に効果があるので使わない: %s' % res['st_have']['result'])
    check(res['mt_self']['result'].startswith('実行（成功') and (30, ME) in casts, 'MT（自分・提案）には自分に使う')
    # ドライランだけ（実行 OFF）でも同じ判定
    s2 = new_sim('D2')
    party(s2, PARTY5)
    res2, _ = boss_pull(s2, execute=False)
    check(res2['st_cover']['result'] == '実行（ドライラン）' and res2['h1_dead']['result'] == '未実行：対象が戦闘不能',
          '実行 OFF：ドライランの判定（%s・%s）' % (res2['st_cover']['result'], res2['h1_dead']['result']))
    # 戦闘中に割り当てを変える：e2 の前に竜騎士を近くに・D4 に学者を（手）
    s3 = new_sim('D3')
    party(s3, PARTY5)
    s3.L.execute('''
        local ME = Player.id
        local orig = RTL_TL_Tick
        RTL_TL_Tick = function()
            if (RTL.tl.pull and not SIM.moved and RTL.tl.pull.t0Ms and SIM.now - RTL.tl.pull.t0Ms > 10000) then
                SIM.moved = true
                SIM_PartySet({ {ME, "me", 19}, {1001, "Tank Two", 21}, {1002, "White Mage", 24, true, false},
                               {1003, "Scholar", 28}, {1004, "Dragoon", 22} }, 9996)
                RTL_POS_Move("SCH", "D4")
                RTL_POS_Members(SIM.now, true)
            end
            return orig()
        end''')
    res3, _ = boss_pull(s3, execute=False)
    check(res3['d1_away']['result'] == '実行（ドライラン）', '戦闘中に近くに来た竜騎士（D1）: %s' % res3['d1_away']['result'])
    check(res3['d4_none']['result'] == '実行（ドライラン）', '戦闘中に D4 を学者に: %s' % res3['d4_none']['result'])
    check(s.errors() == (None, []) and s2.errors() == (None, []) and s3.errors() == (None, []), 'エラーなし')


def run_E():
    print('\n========== E：プラン編集で対象に「味方」')
    s = new_sim('E')
    party(s, PARTY5)
    s.L.execute('RTL.pe.open = true')
    s.advance(s.now + 500)
    i = s.raw_index('st_cover')
    check(s.click('Action7382##pesel%d' % i), 'エントリを選ぶ')
    tx = s.texts()
    check('味方' in tx and 'D4' in tx, '編集欄に「味方」の行（MT〜D4）')
    check(s.click('D2##petgp6'), '味方 D2 を押す')
    s.advance(s.now + 900)
    text = open(s.path('plans', str(MAP), 'PLD_ANY.lua'), 'rb').read().decode('utf-8')
    check('id = "st_cover"' in text and 'target = { pos = "D2", type = "position" }' in text,
          'ファイルに target = { pos = "D2", type = "position" }')
    e = s.plan_entry('st_cover')
    check(e.target.type == 'position' and e.target.pos == 'D2', 'ドライランのプランも D2')
    check(s.click('自分##petgt1'), '対象を「自分」に戻す')
    s.advance(s.now + 900)
    text = open(s.path('plans', str(MAP), 'PLD_ANY.lua'), 'rb').read().decode('utf-8')
    check('action = { id = 7382, type = 1 }, target = { type = "self" }' in text, 'ファイルは自分に戻った')
    check(s.ui_errors() == [], '画面の Push / Pop の釣り合い: %s' % s.ui_errors())
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def run_F():
    print('\n========== F：ポジションの窓')
    s = new_sim('F')
    party(s, PARTY5)
    s.advance(s.now + 500)
    tx = s.texts(POSWIN)
    print('   ', [t for t in tx][:24])
    check('味方のポジション' in tx and 'Tank Two' in tx and '提案' in tx, '見出し・名前・「提案」')
    check('戦闘不能' in tx and '近くにいない' in tx, '戦闘不能・近くにいない')
    check('未割り当て' in tx and '（ここへドラッグ）' in tx and 'MT' in tx, '表（MT〜D4）・未割り当て')
    check(s.ui_errors() == [], '画面の Push / Pop の釣り合い: %s' % s.ui_errors())
    check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))


def run_H():
    print('\n========== H：「表で自動」：今のジョブの表のポジションを自分のポジション（ドライラン）に入れ、プランも選ぶ（v0.7.5）')
    st = os.path.join(PLDIR, '9996', 'PLD_ST.lua')
    open(st, 'wb').write(PLAN.replace('position = "ANY"', 'position = "ST"').replace('\n', '\r\n').encode('utf-8'))
    try:
        s = new_sim('H', auto=True)
        ev = s.ev
        check(ev('RTL.settings.posAuto') is True, '既定は「表で自動」オン')
        s.L.execute('RTL.settings.position = "MT"')     # 前に手で MT にしていた（ユーザーの画面の例）
        party(s, PARTY5)          # 自分 PLD
        s.advance(s.now + 600)
        check(ev('RTL.settings.position') is None and ev('RTL.tl.planFile') == 'PLD_ANY.lua', '表に PLD が無い：自分のポジションなし・PLD_ANY（%s）' % ev('RTL.settings.position'))
        s.L.execute('RTL_POS_Move("PLD", "ST")')
        s.advance(s.now + 600)
        check(ev('RTL.settings.position') == 'ST' and ev('RTL.tl.planFile') == 'PLD_ST.lua', '表で PLD が ST：ドライランの自分のポジション ST・PLD_ST（%s・%s）' % (ev('RTL.settings.position'), ev('RTL.tl.planFile')))
        check(ev('SIM.saved and SIM.saved.position') == 'ST' and ev('SIM.saved.posAuto') is True, 'settings.lua（FileSave）に position = ST・posAuto')
        m = members(s)
        check(m['me'] == ('ST', 'self'), 'ポジションの画面でも自分は ST（%s）' % (m['me'],))
        # 同じ行の左に WAR を置いても、自分が先（戦士が重複）
        s.L.execute('RTL_POS_Move("WAR", "ST", 1)')
        s.advance(s.now + 600)
        m = members(s)
        check(ev('RTL.settings.position') == 'ST' and m['Tank Two'][1] == 'suggest', '自分が先・戦士は提案（%s）' % (m['Tank Two'],))
        # 手でボタンを押すと手動（自動が切れる）
        s.L.execute('RTL.window2.open = true')
        check(s.click('MT##pos1'), 'ドライランの MT を手で押す')
        s.advance(s.now + 600)
        check(ev('RTL.settings.posAuto') is False and ev('RTL.settings.position') == 'MT' and ev('RTL.tl.planFile') == 'PLD_ANY.lua',
              '手動 MT（自動は切れた。PLD_MT が無いので ANY）')
        s.L.execute('RTL_POS_Move("PLD", "D1")')
        s.advance(s.now + 600)
        check(ev('RTL.settings.position') == 'MT', '手動の間は表を変えても MT のまま')
        # 「表で自動」をもう一度オン → D1
        check(s.click('表で自動##posautodry'), 'ドライランの「表で自動」をオン')
        s.advance(s.now + 300)
        check(ev('RTL.settings.posAuto') is True and ev('RTL.settings.position') == 'D1', '表の D1 に戻る（%s）' % ev('RTL.settings.position'))
        s.L.execute('RTL_POS_Move("PLD", "ST", 1)')
        s.advance(s.now + 600)
        check(ev('RTL.tl.planFile') == 'PLD_ST.lua', 'PLD を ST へ：PLD_ST')
        # ジョブを変える（WHM。表の H1）
        s.g.Player.job = 24
        s.L.execute('RTL_POS_Move("WHM", "H1")')
        s.advance(s.now + 600)
        check(ev('RTL.settings.position') == 'H1', 'ジョブを白魔に：H1（%s）' % ev('RTL.settings.position'))
        s.g.Player.job = 19
        s.advance(s.now + 600)
        check(ev('RTL.settings.position') == 'ST', 'ナイトに戻す：ST')
        # 戦闘中は変えない（終わってから）
        s.L.execute('''
            local orig = RTL_TL_Tick
            RTL_TL_Tick = function()
                if (RTL.tl.pull and not SIM.hmoved and RTL.tl.pull.t0Ms and SIM.now - RTL.tl.pull.t0Ms > 10000) then
                    SIM.hmoved = true
                    RTL_POS_Move("PLD", "D2")
                end
                if (SIM.hmoved and RTL.tl.pull and SIM.now - RTL.tl.pull.t0Ms > 12000 and not SIM.hseen) then
                    SIM.hseen = { pos = RTL.settings.position, file = RTL.tl.planFile, wait = RTL.pos.planWait }
                end
                return orig()
            end''')
        boss_pull(s, execute=False)
        seen = ev('SIM.hseen')
        check(seen is not None and seen.pos == 'ST' and seen.file == 'PLD_ST.lua' and seen.wait == 'D2',
              '戦闘中はそのまま（%s・%s・戦闘後に %s）' % (seen and seen.pos, seen and seen.file, seen and seen.wait))
        s.advance(s.now + 600)
        check(ev('RTL.settings.position') == 'D2' and ev('RTL.pos.planWait') is None, '戦闘後に D2')
        s.L.execute('RTL.pos.open = true')
        s.advance(s.now + 300)
        tx = s.texts(POSWIN)
        check('表で D2' in tx and any(t.startswith('プラン: ') for t in tx), 'ポジションの画面に「表で D2」とプラン')
        check(s.click('表で自動##posautopos'), 'ポジションの画面の「表で自動」をオフ')
        check(ev('RTL.settings.posAuto') is False, 'オフになった')
        s.advance(s.now + 900)
        check(ev('SIM.saved and SIM.saved.posAuto') is False, 'settings.lua（FileSave）に posAuto = false')
        check(s.ui_errors() == [], '画面の Push / Pop の釣り合い: %s' % s.ui_errors())
        check(s.errors() == (None, []), 'エラーなし: %s' % str(s.errors()))
    finally:
        os.remove(st)


if __name__ == '__main__':
    which = sys.argv[1:] or ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']
    for w in which:
        globals()['run_' + w]()
    print('\n結果: NG %d 件' % len(FAIL))
    for f in FAIL:
        print('  NG', f)
    sys.exit(1 if FAIL else 0)      # スレッド #11：自動テスト（workflow）で NG を失敗にする
