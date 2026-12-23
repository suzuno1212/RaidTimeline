"""
core/gamedata.py — ゲームのデータファイル（sqpack）からシートの文字を読む（スレッド #12）

インストール済みのゲームのフォルダ（…\\game）の sqpack\\ffxiv\\0a0000.win32.index / .dat* には、
シート（exd）が入っている。最新のパッチの分まで全部あるので、記録モードで見かけていない ID や、
ネットの解析データがまだ追いついていない新しいコンテンツでも名前が分かる。

  names = GameData(game_dir).names('Status', lang='ja')     # {ID: 名前}（空の名前は入れない）

作り（読むだけ。ゲームのファイルは書き換えない）
  index：SqPack の頭（+0x0C にその長さ）の後ろに索引の頭。+8 に表の位置、+12 に長さ。表は 16 B ずつ
         （u32 ファイル名のハッシュ, u32 フォルダ名のハッシュ, u32 場所, u32 0）。ハッシュは小文字の名前の CRC32 の反転（~crc32）。
         場所：(v >> 1) & 7 が dat の番号、(v & ~0xF) * 8 がその中の位置
  dat ：ファイルの頭（u32 頭の長さ, u32 種類（2＝ふつう）, u32 元の大きさ, u32 ?, u32 ?, u32 ブロック数）、
         ブロックの表（u32 位置, u16 圧縮の大きさ, u16 元の大きさ）。各ブロックは u32 頭の長さ(16), u32 ?, u32 圧縮の大きさ
         （32000＝圧縮なし）, u32 元の大きさ の後ろに raw deflate
  exh ：ビッグエンディアン。"EXHF", u16 版, u16 行の固定部分の長さ, u16 列の数, u16 ページの数, u16 言語の数, …, u32 行の数。
         +0x20 から列（u16 型, u16 位置）、ページ（u32 最初の ID, u32 行の数）、言語（u16）。型 0 が文字
  exd ：exd/<シート>_<最初の ID>_<言語>.exd。"EXDF", +8 u32 索引の長さ, 頭は 0x20。索引（u32 ID, u32 位置）。
         行：u32 長さ, u16 小行の数、その後ろに固定部分、文字はその後ろ（列の値＝固定部分の後ろからの位置。0 で終わる）
  文字の中の 0x02 … 0x03（色・改行などの指定）は取り除く
"""
from __future__ import annotations

import os
import struct
import zlib

LANGS = {'ja': 1, 'en': 2, 'de': 3, 'fr': 4}
STRING = 0


def _hash(s: str) -> int:
    return ~zlib.crc32(s.lower().encode('ascii')) & 0xFFFFFFFF


def find_game_dir(start: str | None = None) -> str | None:
    """…\\game（sqpack\\ffxiv\\0a0000.win32.index があるフォルダ）。start を見て、無ければよくある場所を探す"""
    cands = []
    if start:
        cands += [start, os.path.join(start, 'game')]
    for drv in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
        for base in (r'Program Files (x86)\SquareEnix\FINAL FANTASY XIV - A Realm Reborn',
                     r'Program Files\SquareEnix\FINAL FANTASY XIV - A Realm Reborn',
                     r'SquareEnix\FINAL FANTASY XIV - A Realm Reborn'):
            cands.append(os.path.join(drv + ':\\', base, 'game'))
    for c in cands:
        if c and os.path.isfile(os.path.join(c, 'sqpack', 'ffxiv', '0a0000.win32.index')):
            return c
    return None


class GameData:
    def __init__(self, game_dir: str):
        self.dir = os.path.join(game_dir, 'sqpack', 'ffxiv')
        self.base = os.path.join(self.dir, '0a0000.win32')
        self.version = ''
        try:
            with open(os.path.join(game_dir, 'ffxivgame.ver'), encoding='ascii') as f:
                self.version = f.read().strip()
        except OSError:
            pass
        self._index = self._read_index()

    # ---------------------------------------------------------------- sqpack
    def _read_index(self) -> dict:
        with open(self.base + '.index', 'rb') as f:
            d = f.read()
        hdr = struct.unpack_from('<I', d, 0x0C)[0]
        off, size = struct.unpack_from('<II', d, hdr + 8)
        out = {}
        for p in range(off, off + size, 16):
            fh, dh, v = struct.unpack_from('<III', d, p)
            out[(dh, fh)] = v
        return out

    def read_file(self, path: str) -> bytes | None:
        folder, _, name = path.lower().rpartition('/')
        v = self._index.get((_hash(folder), _hash(name)))
        if v is None:
            return None
        dat, pos = (v >> 1) & 7, (v & ~0xF) * 8
        with open('%s.dat%d' % (self.base, dat), 'rb') as f:
            f.seek(pos)
            head = f.read(24)
            hlen, kind, raw_size, _, _, nblk = struct.unpack('<6I', head)
            if kind != 2:
                raise ValueError('%s: ふつうのファイルではない（種類 %d）' % (path, kind))
            f.seek(pos + 24)
            blocks = [struct.unpack('<IHH', f.read(8)) for _ in range(nblk)]
            out = bytearray()
            for boff, _, _ in blocks:
                f.seek(pos + hlen + boff)
                bh, _, csize, usize = struct.unpack('<4I', f.read(16))
                if csize == 32000:
                    out += f.read(usize)
                else:
                    out += zlib.decompress(f.read(csize), -15)
        return bytes(out[:raw_size])

    # ---------------------------------------------------------------- シート
    def sheet_header(self, sheet: str) -> dict:
        d = self.read_file('exd/%s.exh' % sheet.lower())
        if d is None or d[:4] != b'EXHF':
            raise FileNotFoundError('シート %s がありません' % sheet)
        fixed, ncol, npage, nlang = struct.unpack_from('>HHHH', d, 6)
        p = 0x20
        cols = [struct.unpack_from('>HH', d, p + 4 * i) for i in range(ncol)]
        p += 4 * ncol
        pages = [struct.unpack_from('>II', d, p + 8 * i) for i in range(npage)]
        p += 8 * npage
        langs = [struct.unpack_from('<H', d, p + 2 * i)[0] for i in range(nlang)]   # 言語は 1 バイト＋埋め（小さい順）
        return dict(fixed=fixed, cols=cols, pages=pages, langs=langs)

    def strings(self, sheet: str, column: int = 0, lang: str = 'ja') -> dict:
        """{ID: 文字}（その列の文字。空は入れない）。column は文字の列の番号（0＝最初の列）"""
        h = self.sheet_header(sheet)
        typ, coff = h['cols'][column]
        if typ != STRING:
            raise ValueError('%s の列 %d は文字ではない' % (sheet, column))
        suffix = ('_' + lang) if LANGS.get(lang, 0) in h['langs'] and LANGS.get(lang) else ''
        out = {}
        for start, _ in h['pages']:
            d = self.read_file('exd/%s_%d%s.exd' % (sheet.lower(), start, suffix))
            if d is None or d[:4] != b'EXDF':
                continue
            isize = struct.unpack_from('>I', d, 8)[0]
            for i in range(0x20, 0x20 + isize, 8):
                rid, roff = struct.unpack_from('>II', d, i)
                body = roff + 6
                soff = struct.unpack_from('>I', d, body + coff)[0]
                sp = body + h['fixed'] + soff
                end = d.index(b'\x00', sp)
                s = _plain(d[sp:end])
                if s:
                    out[rid] = s
        return out

    def names(self, sheet: str = 'Status', lang: str = 'ja') -> dict:
        return self.strings(sheet, 0, lang)


def _plain(b: bytes) -> str:
    """0x02 種類 長さ … 0x03（指定）を取り除いて文字にする"""
    out = bytearray()
    i = 0
    while i < len(b):
        c = b[i]
        if c == 0x02 and i + 2 < len(b):
            i += 2
            n = b[i]
            # 長さ：0xF0 未満はそのまま−1、0xF0〜は続くバイトで表す
            if n < 0xF0:
                ln, i = n - 1, i + 1
            else:
                k = {0xF0: 1, 0xF1: 1, 0xF2: 2, 0xFA: 3, 0xFE: 4}.get(n, 1)
                ln = int.from_bytes(b[i + 1:i + 1 + k], 'big')
                i += 1 + k
            i += ln + 1           # 中身と 0x03
            continue
        out.append(c)
        i += 1
    return out.decode('utf-8', 'replace').strip()
