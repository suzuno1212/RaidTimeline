"""
core/buffbranch.py — デバフの分岐（スレッド #12。アドオン v0.7.7 の match.buff）

同じ時刻ごろに、プルによって自分に違うデバフ（A / B / C …）が付く・付かないところを見つけ、
タイムラインの「デバフの分岐のイベント」（match = { buff = { A, B, C }, on = "self" }）にする。
プランのエントリは onBuff（A・{ A, B }・"none"）で、付いたデバフごとにアクションを変えられる。

見つけ方（ユーザーの決定 2026-12-15：自動で見つけて書く・自分だけ・付いた時と切れる時・「なし」も）
  1. 材料（記録ログ・リプレイ）の、自分に付いたバフ（buff_gain の key = ('self', ID)）。
     付けたのが敵（敵だと分かる contentid）か、付けた人の無いもの（0xE0000000。ギミックのデバフはふつうこれ）だけ。
     味方・ペットが付けたもの、戦闘開始の近く（EARLY_MS）、1 プルに MAX_MOMENTS より多く付くものは使わない
  2. 全部のプルの「付いた」を時刻の順に並べ、最初のものから GROUP_MS の中を 1 つの組にする
  3. 組の中で、同じプルに一緒に付くことがあるデバフは別のイベントにする（分岐ではなく、両方付くもの）
  4. 2 プル以上に付き、付いた時刻のばらつきが BUFF_SPREAD 以内のものを候補にする。
     届いたプル（戦闘がその時刻＋reach_margin より長い）で付かなかったプルは「なし」
       - デバフが 2 種類以上：分岐（auto。書き出す）
       - 1 種類で、付かないプルがある：「A かなし」（候補だけ。画面でオンにしたら書く。
         失敗で付くデバフ（被ダメージ増加など）のこともあるため）
       - 1 種類で、どのプルにも付く：分岐ではないので出さない
  5. cast（着弾＝切れる時の予定）は残り秒数の中央値、tolerance は ばらつき ＋ 1 秒（1.5 秒より短くしない）。
     「なし」はアドオンが予定＋tolerance を過ぎてから決めるので、tolerance は短めにする
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from .replay import ENEMY_ID_MIN
from .triggers import CLUSTER_MS, MAX_MOMENTS, EARLY_MS, pull_events

NO_SOURCE = 0xE0000000    # 付けた人が無い（ギミックのデバフ）
GROUP_MS = 2000           # 1 つの組にする幅（最初の「付いた」から）
BUFF_SPREAD = 1.5         # 候補にする：付いた時刻のプル間のばらつき（秒）
MIN_TOL = 1.5             # tolerance の最小（秒）


@dataclass
class BuffBranch:
    ids: list                                       # デバフ ID（小さい順）
    have: dict = field(default_factory=dict)        # プルのラベル -> (戦闘開始からの ms, ID, 残り秒数)
    none: list = field(default_factory=list)        # 届いたのに付かなかったプル
    auto: bool = True                               # 書き出す（2 種類以上）／候補だけ（1 種類かなし）

    @property
    def ms(self) -> dict:
        return {p: v[0] for p, v in self.have.items()}

    @property
    def median_ms(self) -> float:
        return statistics.median(self.ms.values())

    @property
    def spread(self) -> float:
        v = list(self.ms.values())
        return round((max(v) - min(v)) / 1000, 2) if len(v) > 1 else 0.0

    @property
    def dur(self) -> float:
        d = [v[2] for v in self.have.values() if v[2] and v[2] > 0]
        return round(statistics.median(d), 1) if d else 0.0

    @property
    def tolerance(self) -> float:
        return round(max(MIN_TOL, self.spread + 1.0), 1)


def _source_ok(src, ev, enemy_cids) -> bool:
    """付けたのが敵か、付けた人が無いか（味方・ペット・設置物は外す）"""
    s = ev.source_id or 0
    if s == NO_SOURCE:
        return True
    if s < ENEMY_ID_MIN:
        return False
    e = (getattr(src, 'entities', None) or {}).get(s)
    if e is None or getattr(e, 'is_pet', False):
        return False
    return enemy_cids is None or e.contentid in enemy_cids


def find_buff_branches(srcs, pulls, enemy_cids=None, reach_margin: float = 5.0) -> list[BuffBranch]:
    # 1. プルごとの「付いた」（同じデバフが CLUSTER_MS 以内に続いたら最初だけ）
    per = {}            # ラベル -> [(rel_ms, ID, 残り秒数)]
    for pr in pulls:
        src = srcs[pr.replay]
        lst, last, cnt = [], {}, {}
        for rel, ev in pull_events(src, pr):
            if ev.type != 'buff_gain' or ev.key[0] != 'self':
                continue
            bid = ev.key[1]
            if rel < EARLY_MS[1] or not _source_ok(src, ev, enemy_cids):
                continue
            if bid in last and rel - last[bid] <= CLUSTER_MS:
                last[bid] = rel
                continue
            last[bid] = rel
            cnt[bid] = cnt.get(bid, 0) + 1
            lst.append((rel, bid, float(getattr(ev, 'dur', 0.0) or 0.0)))
        many = {b for b, n in cnt.items() if n > MAX_MOMENTS}
        per[pr.label] = [x for x in lst if x[1] not in many]
    fight = {pr.label: pr.fight_sec for pr in pulls}
    # 2. 組
    allx = sorted((rel, lbl, bid, dur) for lbl, lst in per.items() for rel, bid, dur in lst)
    groups, cur = [], None
    for x in allx:
        if cur is None or x[0] - cur[0][0] > GROUP_MS:
            cur = [x]
            groups.append(cur)
        else:
            cur.append(x)
    out = []
    for g in groups:
        by_pull = {}
        for rel, lbl, bid, dur in g:
            by_pull.setdefault(lbl, {})
            by_pull[lbl].setdefault(bid, (rel, bid, dur))      # 同じデバフは最初だけ
        # 3. 一緒に付くデバフは別のイベントに（多く付く順に、一緒に付かないものを同じ組へ）
        count = {}
        for d in by_pull.values():
            for b in d:
                count[b] = count.get(b, 0) + 1
        fams = []
        for b in sorted(count, key=lambda b: (-count[b], b)):
            for fam in fams:
                if not any(b in d and (set(d) & fam) for d in by_pull.values()):
                    fam.add(b)
                    break
            else:
                fams.append({b})
        # 4. 候補
        for fam in fams:
            have = {}
            for lbl, d in by_pull.items():
                xs = sorted(v for b, v in d.items() if b in fam)
                if xs:
                    have[lbl] = xs[0]
            if len(have) < 2:
                continue
            br = BuffBranch(ids=sorted({v[1] for v in have.values()}), have=have)
            if br.spread > BUFF_SPREAD:
                continue
            med = br.median_ms / 1000
            br.none = [lbl for lbl in per if lbl not in have and fight[lbl] >= med + br.tolerance + reach_margin]
            if len(br.ids) == 1 and not br.none:
                continue
            br.auto = len(br.ids) >= 2
            out.append(br)
    out.sort(key=lambda b: b.median_ms)
    return out
