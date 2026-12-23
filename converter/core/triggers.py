"""
core/triggers.py — きっかけの種類の表（スレッド #11。アドオン v0.7.0 の種類を、変換ツールが区切り・同期点の候補にする）

アドオンの RTL.TL_TRIG と同じ考え方で、種類ごとに次のものを 1 か所に持つ。新しい種類は KINDS に 1 つ足す。
  - 材料（記録ログ・リプレイ）から拾った出来事（TrigEvent）の「条件」（key）
  - 条件を、タイムラインのきっかけ（trigger / syncs[].on）の形に書く（trigger）
  - 自動の候補にしてよい出来事か（eligible）。手の区切りでは使わない
  - 画面・コメントの文（text）

数え方（ファイル形式 2.4「v1.1 の種類の nth」・「戦闘の前から」。アドオンと同じにする）
  - nth は戦闘開始（t = 0）から、その条件に合った何回目か（cast_end は同じ contentid・アクションの何回目。
    アドオンはエンティティごとに 1 回ずつ数えるので、同じ瞬間に 3 体が使えば 3 回）
  - 戦闘の前（t < 0）の出来事は数えない
  - 条件（key）は、きっかけに書く項目と 1 対 1。map_effect は a・b・c を全部書く。buff_gain は on と buff

材料が持つもの（無ければその種類の候補は出ない）
  src.trigger_events() -> [TrigEvent]   … ms は src の時計（詠唱・ターゲット可否と同じ）
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from .replay import ENEMY_ID_MIN

TRIG_SPREAD = 1.0        # 候補にする：同じ回数目のプル間のばらつき（秒）がこれ以下（ユーザーの決定 2026-12-03）
SYNC_AUTO_SPREAD = 0.5   # 同期点に自動で選ぶ：ばらつきがこれ以下（詠唱の同期点の anchor_spread と同じ）
CLUSTER_MS = 1000        # 同じ条件がこの幅の中で続いたら 1 つの「瞬間」（候補は瞬間の最初だけ）
MAX_MOMENTS = 30        # 1 プルに瞬間がこれより多い条件は候補にしない（自動攻撃のような連発。1323 の 46085 は 61 回）
EARLY_MS = (-1000, 1500)  # 戦闘開始のこの幅に出る条件は、アドオンとの数え方がずれるかもしれないので候補にしない


@dataclass
class TrigEvent:
    ms: int                 # 材料の時計
    type: str               # アドオンの種類名（cast_end / buff_gain / map_effect / entity_appear / entity_disappear）
    key: tuple              # 条件（種類ごと。下の KINDS の説明）
    entity_id: int = 0      # 出来事の主（詠唱者・バフの付いた人・出た敵）
    contentid: int = 0
    source_id: int = 0      # バフを付けた人（buff_gain）
    pet: bool = False       # ペット・召喚獣（リプレイの所有者で分かるとき）
    src: str = 'log'        # 'log'（記録ログ）／'replay'（リプレイ）
    dur: float = 0.0        # バフの残り秒数（buff_gain。記録ログの v1・リプレイのバフの秒数。スレッド #12：デバフの分岐の cast）


# ====================================================================== 種類

class TrigKind:
    type = ''
    label = ''
    caution = ''            # 候補に添える注意

    def eligible(self, ev: TrigEvent, ctx: dict) -> bool:
        return True

    def trigger(self, key: tuple, key_of: callable) -> dict:
        raise NotImplementedError

    def text(self, key: tuple, names: dict) -> str:
        return str(key)

    def entity_cids(self, key: tuple) -> list:
        """きっかけが entities に要る敵の contentid"""
        return []


def _enemy(cid, ctx) -> bool:
    """
    敵だと分かる contentid か（本物の敵・詠唱（cast_start）する敵）。ctx に enemy_cids が無ければ全部。
    記録ログには所有者が無いので、白魔道士のリタージー・オブ・ベル（10349）のような味方の設置物も
    0x40000000 以上の ID で出る。詠唱も被弾もしないものは候補にしない
    """
    cids = ctx.get('enemy_cids')
    return cids is None or cid in cids


def _nm(names, kind, i):
    n = (names or {}).get(kind, {}).get(i)
    return '%s（%s）' % (n, i) if n else str(i)


class CastEnd(TrigKind):
    """key = (contentid, アクション ID)。自動の候補は、詠唱（cast_start）の無い技だけ（詠唱のある技は cast_start で足りる）"""
    type, label = 'cast_end', '技の発動（詠唱の無い技）'

    def eligible(self, ev, ctx):
        return (ev.entity_id >= ENEMY_ID_MIN and not ev.pet and ev.key not in ctx.get('cast_keys', ())
                and _enemy(ev.key[0], ctx))

    def trigger(self, key, key_of):
        return dict(type='cast_end', entity=key_of(key[0]), action=key[1])

    def text(self, key, names):
        return '%s が %s を使った' % (_nm(names, 'npcs', key[0]), _nm(names, 'actions', key[1]))

    def entity_cids(self, key):
        return [key[0]]


class BuffGain(TrigKind):
    """key = (付いた人, バフ ID)。付いた人は 'self'（記録した人＝自分）か敵の contentid。自動の候補は、敵が付けたものだけ"""
    type, label = 'buff_gain', 'バフ・デバフが付いた'

    def eligible(self, ev, ctx):
        return ev.source_id >= ENEMY_ID_MIN and (ev.key[0] == 'self' or _enemy(ev.key[0], ctx))

    def trigger(self, key, key_of):
        on = 'self' if key[0] == 'self' else key_of(key[0])
        return dict(type='buff_gain', buff=key[1], on=on)

    def text(self, key, names):
        who = '自分' if key[0] == 'self' else _nm(names, 'npcs', key[0])
        return '%s に %s が付いた' % (who, _nm(names, 'buffs', key[1]))

    def entity_cids(self, key):
        return [] if key[0] == 'self' else [key[0]]


SELF_CAUTION = '自分に付くデバフです。ロールやランダムで付く人が変わるなら、別のジョブ・プルでは入りません'
REPLAY_BUFF_CAUTION = 'リプレイから読んだバフです（記録ログより取りこぼし・重なりがあります）。記録ログでも確かめてください'


class MapEffect(TrigKind):
    """key = (a, b, c)。Argus.registerOnMapEffect の 3 つの数（記録ログの v1 と v2「b/c」）"""
    type, label = 'map_effect', 'マップエフェクト'

    def trigger(self, key, key_of):
        return dict(type='map_effect', a=key[0], b=key[1], c=key[2])

    def text(self, key, names):
        return 'マップエフェクト %s（%s/%s）' % key


class EntityAppear(TrigKind):
    """key = (contentid,)。戦闘中に新しく出た敵（ペットは除く）"""
    type, label = 'entity_appear', '敵が出た'

    def eligible(self, ev, ctx):
        return ev.entity_id >= ENEMY_ID_MIN and not ev.pet and _enemy(ev.key[0], ctx)

    def trigger(self, key, key_of):
        return dict(type='entity_appear', entity=key_of(key[0]))

    def text(self, key, names):
        return '%s が出た' % _nm(names, 'npcs', key[0])

    def entity_cids(self, key):
        return [key[0]]


class EntityDisappear(EntityAppear):
    type, label = 'entity_disappear', '敵が消えた'

    def trigger(self, key, key_of):
        return dict(type='entity_disappear', entity=key_of(key[0]))

    def text(self, key, names):
        return '%s が消えた' % _nm(names, 'npcs', key[0])


KINDS: dict[str, TrigKind] = {k.type: k for k in (CastEnd(), BuffGain(), MapEffect(), EntityAppear(), EntityDisappear())}


def key_of_trigger(tr: dict, cid_of: dict) -> tuple | None:
    """
    タイムラインのきっかけ（dict）を、出来事の key に戻す（手の区切りで、各プルのどこに来たかを探すため）。
    cid_of：entities のキー → contentid。buff・action が配列のときは None（候補からは配列を作らない）
    """
    t = tr.get('type')
    try:
        if t == 'cast_end':
            return (cid_of[tr['entity']], int(tr['action']))
        if t == 'buff_gain':
            on = tr.get('on') or 'self'
            return ('self' if on == 'self' else cid_of[on], int(tr['buff']))
        if t == 'map_effect':
            return (int(tr['a']), tr.get('b'), tr.get('c'))
        if t in ('entity_appear', 'entity_disappear'):
            return (cid_of[tr['entity']],)
    except (KeyError, TypeError, ValueError):
        return None
    return None


def event_matches(tr_key: tuple, t: str, ev: TrigEvent) -> bool:
    """出来事がきっかけの条件に合うか（map_effect の b・c は None なら何でも。アドオンの RTL_TL_TrigBase と同じ）"""
    if ev.type != t:
        return False
    if t == 'map_effect':
        a, b, c = tr_key
        return ev.key[0] == a and (b is None or ev.key[1] == b) and (c is None or ev.key[2] == c)
    return ev.key == tr_key


# ====================================================================== 候補

@dataclass
class TrigCandidate:
    id: str                         # 画面の直し（edits）で使う：'<種類>:<key>:<nth>'
    type: str
    key: tuple
    nth: int                        # 戦闘開始から何回目か
    write_nth: bool                 # nth を書くか（どのプルでも 1 回だけなら書かない）
    trigger: dict                   # タイムラインに書く形（nth 込み）
    times: dict = field(default_factory=dict)   # プルのラベル -> 戦闘開始からの秒数
    ms: dict = field(default_factory=dict)      # プルのラベル -> 戦闘開始からのミリ秒
    count: dict = field(default_factory=dict)   # プルのラベル -> その条件がプルで何回出たか
    caution: str = ''
    text: str = ''

    @property
    def median(self) -> float:
        return round(statistics.median(self.times.values()), 1)

    @property
    def spread(self) -> float:
        v = list(self.times.values())
        return round(max(v) - min(v), 2) if len(v) > 1 else 0.0

    def to_dict(self) -> dict:
        return dict(id=self.id, type=self.type, key=list(self.key), nth=self.nth, write_nth=self.write_nth,
                    trigger=self.trigger, times=self.times,
                    median=self.median, spread=self.spread, count=self.count, caution=self.caution,
                    text=self.text, label=KINDS[self.type].label)


def pull_events(src, pr) -> list:
    """そのプルの出来事（戦闘の前は除く）を時刻の順に。[(戦闘開始からの ms, TrigEvent)]"""
    fn = getattr(src, 'trigger_events', None)
    if fn is None:
        return []
    out = []
    for ev in fn():
        if pr.start_ms <= ev.ms <= pr.end_ms:
            out.append((ev.ms - pr.t0_ms, ev))
    out.sort(key=lambda x: x[0])
    return out


def find_candidates(srcs, pulls, key_of, ctx: dict, names: dict | None = None,
                    reach_margin: float = 5.0) -> list[TrigCandidate]:
    """
    どのプルでも同じ回数目が TRIG_SPREAD 秒以内に来る出来事を、きっかけの候補にする。
      - 届いたプル（そのプルの戦闘が候補の時刻＋reach_margin より長い）の全部に出ていること
      - 瞬間（CLUSTER_MS 以内に続くもの）の最初であること
      - 1 プルに瞬間が MAX_MOMENTS より多い条件・戦闘開始のすぐ近く（EARLY_MS）に出る条件は使わない
    key_of(contentid) -> entities のキー
    """
    per_pull = {}         # ラベル -> {(種類, key): [(rel_ms, 瞬間の最初か)]}
    bad = set()
    from_replay = set()   # リプレイから読んだ出来事がある条件（バフは注意を付ける）
    for pr in pulls:
        evs = {}
        for rel, ev in pull_events(srcs[pr.replay], pr):
            kd = KINDS.get(ev.type)
            if kd is None:
                continue
            k = (ev.type, ev.key)
            if rel < 0:
                if rel >= EARLY_MS[0]:
                    bad.add(k)
                continue
            if rel <= EARLY_MS[1]:
                bad.add(k)
            if not kd.eligible(ev, ctx):
                bad.add(k)
            if ev.src == 'replay':
                from_replay.add(k)
            lst = evs.setdefault(k, [])
            first = not lst or rel - lst[-1][0] > CLUSTER_MS
            # 瞬間の最初かは、直前の同じ条件から見る（同じ瞬間の 2 つ目以降は False）
            lst.append((rel, first))
        for k, lst in evs.items():
            if sum(1 for _, f in lst if f) > MAX_MOMENTS:
                bad.add(k)
        per_pull[pr.label] = evs
    fight = {pr.label: pr.fight_sec for pr in pulls}
    keys = set()
    for evs in per_pull.values():
        keys.update(evs)
    out = []
    for k in keys:
        if k in bad:
            continue
        typ, key = k
        kd = KINDS[typ]
        counts = {lbl: len(evs.get(k, [])) for lbl, evs in per_pull.items()}
        once = all(c <= 1 for c in counts.values())
        maxn = max(counts.values())
        for n in range(1, maxn + 1):
            times, firsts = {}, True
            for lbl, evs in per_pull.items():
                lst = evs.get(k, [])
                if len(lst) >= n:
                    times[lbl] = lst[n - 1][0]
                    firsts = firsts and lst[n - 1][1]
            if not times or not firsts:
                continue
            med = statistics.median(times.values()) / 1000
            reached = [lbl for lbl in per_pull if fight[lbl] >= med + reach_margin or lbl in times]
            if len(times) < len(reached) or len(times) < min(2, len(per_pull)):
                continue        # 2 プル以上あるのに 1 プルにしか届かなかった時刻は、ばらつきが分からないので使わない
            if (max(times.values()) - min(times.values())) / 1000 > TRIG_SPREAD:
                continue
            tr = kd.trigger(key, key_of)
            if not once:
                tr['nth'] = n
            cid = '%s:%s:%d' % (typ, ':'.join(str(x) for x in key), n)
            caution = [SELF_CAUTION] if (typ == 'buff_gain' and key[0] == 'self') else ([kd.caution] if kd.caution else [])
            if typ == 'buff_gain' and k in from_replay:
                caution.append(REPLAY_BUFF_CAUTION)
            c = TrigCandidate(cid, typ, key, n, not once, tr,
                              times={lbl: round(v / 1000, 1) for lbl, v in times.items()},
                              ms=dict(times), count=counts, caution='／'.join(caution),
                              text=kd.text(key, names or {}))
            out.append(c)
    out.sort(key=lambda c: (c.median, c.type, str(c.key), c.nth))
    return out


def split_times(srcs, pulls, typ: str, key: tuple, want: int | None = None, at_ms: float | None = None,
                before_ms: float = 3000, after_ms: float = 30000) -> tuple[dict, int | None, list]:
    """
    手の区切り（新しい種類）：各プルで、条件 (typ, key) のきっかけが入る時刻（戦闘開始からの ms）を探す。
      want（nth）があれば、戦闘開始から want 回目（アドオンと同じ数え方。秒数に関係なく）
      無ければ、at_ms の before〜after の中の最初のもの（そこで nth を決める。プルで違えば注意）
    返り値 (times, nth（書くべき数。どのプルでも 1 回しか出ないなら None）, 注意の list)
    """
    warns = []
    times, nths, again = {}, set(), False
    for pr in pulls:
        k = 0
        for rel, ev in pull_events(srcs[pr.replay], pr):
            if rel < 0 or not event_matches(key, typ, ev):
                continue
            k += 1
            if pr.label in times:
                continue
            hit = (k == want) if want else (at_ms is None or at_ms - before_ms <= rel <= at_ms + after_ms)
            if hit:
                times[pr.label] = rel
                nths.add(k)
        if k > 1:
            again = True
    nth = None
    if want:
        nth = int(want) if again or int(want) > 1 else None
    elif again and len(nths) == 1:
        nth = nths.pop()
    elif again and len(nths) > 1:
        warns.append('きっかけ（%s）は何度も出るのに、何回目かがプルによって違います' % KINDS[typ].text(key, {}))
    return times, nth, warns


def spec_key(sp: dict) -> tuple | None:
    """手の区切り（画面から）の key（JSON の list）を tuple に。'self' はそのまま、数は int"""
    k = sp.get('key')
    if not isinstance(k, (list, tuple)) or not k:
        return None
    out = []
    for x in k:
        if x is None or x == 'self':
            out.append(x)
        else:
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                return None
    return tuple(out)
