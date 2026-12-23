"""
スレッド #12：ゲームのデータファイル（sqpack）からシートの名前を読む（core/gamedata.py・core/names.py）。
本物のゲームのファイルは使わない（このテストが小さな sqpack を作る）
"""
import os
import struct
import zlib

from core.gamedata import GameData, find_game_dir, _hash, _plain
from core.names import NameBook


def _exh(fixed, ncol_types, pages, langs, rows):
    d = b'EXHF' + struct.pack('>HHHHHHBBHI', 3, fixed, len(ncol_types), len(pages), len(langs), 0, 0, 1, 0, rows)
    d += b'\0' * (0x20 - len(d))
    for t, off in ncol_types:
        d += struct.pack('>HH', t, off)
    for st, n in pages:
        d += struct.pack('>II', st, n)
    for lg in langs:
        d += struct.pack('<H', lg)
    return d


def _exd(rows: dict, fixed=8):
    body, idx = b'', []
    base = 0x20 + 8 * len(rows)
    for rid, name in sorted(rows.items()):
        s = name + b'\0'
        fix = struct.pack('>I', 0) + b'\0' * (fixed - 4)          # 列 0（文字）は文字の場所 0
        row = struct.pack('>IH', len(fix) + len(s), 1) + fix + s
        idx.append((rid, base + len(body)))
        body += row
    head = b'EXDF' + struct.pack('>HHII', 2, 0, 8 * len(rows), len(body))
    head += b'\0' * (0x20 - len(head))
    return head + b''.join(struct.pack('>II', r, o) for r, o in idx) + body


def make_sqpack(game_dir, files: dict):
    sq = os.path.join(game_dir, 'sqpack', 'ffxiv')
    os.makedirs(sq)
    dat, ents = bytearray(b'\0' * 0x800), []
    for path, raw in files.items():
        while len(dat) % 128:
            dat += b'\0'
        pos = len(dat)
        comp = zlib.compressobj(9, zlib.DEFLATED, -15)
        c = comp.compress(raw) + comp.flush()
        blk = struct.pack('<4I', 16, 0, len(c), len(raw)) + c
        hlen = 128
        head = struct.pack('<6I', hlen, 2, len(raw), 0, 0, 1) + struct.pack('<IHH', 0, len(blk), len(raw))
        dat += head + b'\0' * (hlen - len(head)) + blk
        folder, _, name = path.rpartition('/')
        ents.append(struct.pack('<IIII', _hash(name), _hash(folder), (pos // 8) | (0 << 1), 0))
    idx = bytearray(b'SqPack\0\0' + b'\0' * 4 + struct.pack('<I', 0x400))
    idx += b'\0' * (0x400 - len(idx))
    idx += struct.pack('<IIII', 0x400, 1, 0x800, 16 * len(ents))
    idx += b'\0' * (0x800 - len(idx))
    idx += b''.join(ents)
    open(os.path.join(sq, '0a0000.win32.index'), 'wb').write(bytes(idx))
    open(os.path.join(sq, '0a0000.win32.dat0'), 'wb').write(bytes(dat))
    open(os.path.join(game_dir, 'ffxivgame.ver'), 'w').write('2099.01.01.0000.0000')


def test_read_status_names(tmp_path):
    g = str(tmp_path / 'game')
    colored = b'\x02\x48\x04\xf2\x01\xf8\x03' + '雷'.encode() + b'\x02\x48\x02\x01\x03' + 'の印'.encode()
    make_sqpack(g, {
        'exd/status.exh': _exh(8, [(0, 0), (7, 4)], [(0, 10), (5000, 3)], [1, 2], 13),
        'exd/status_0_ja.exd': _exd({1: '戦闘不能'.encode(), 2: b''}),
        'exd/status_5000_ja.exd': _exd({5000: colored, 5001: '新しいデバフ'.encode()}),
        'exd/status_0_en.exd': _exd({1: b'Weakness'}),
        'exd/status_5000_en.exd': _exd({5001: b'New Debuff'}),
    })
    assert find_game_dir(g) == g and find_game_dir(str(tmp_path)) == g
    gd = GameData(g)
    assert gd.version == '2099.01.01.0000.0000'
    assert gd.names('Status') == {1: '戦闘不能', 5000: '雷の印', 5001: '新しいデバフ'}     # 空は入れない・指定は取り除く
    assert gd.names('Status', 'en') == {1: 'Weakness', 5001: 'New Debuff'}
    # 名前辞書：names フォルダが先、足りないところをゲームのデータで
    nd = tmp_path / 'names'
    nd.mkdir()
    (nd / 'buffs.lua').write_bytes('return {\r\n    [1] = "自分で付けた名前",\r\n}\r\n'.encode())
    nb = NameBook(str(nd), game_dir=g)
    assert nb.buffs[1] == '自分で付けた名前' and nb.buffs[5001] == '新しいデバフ'
    s = nb.summary()
    assert s['game']['ok'] and s['game']['buffs'] == 3 and 'Action' in s['game']['error']   # 無いシートは書く
    assert nb.game['actions'] == 0 and nb.game['npcs'] == 0        # このテストのゲームのフォルダには無い


def test_broken_game_dir(tmp_path):
    g = str(tmp_path / 'game')
    make_sqpack(g, {'exd/other.exh': b'x'})
    nb = NameBook(None, game_dir=g)
    assert not nb.game['ok'] and 'Status' in nb.game['error'] and 'Action' in nb.game['error']
    assert nb.buffs == {}


def test_no_game_files(tmp_path):
    nb = NameBook(None, game_dir=str(tmp_path))
    assert not nb.game['ok'] and nb.game['error']


def test_plain():
    assert _plain(b'abc') == 'abc'
    assert _plain(b'\x02\x10\x01\x03x') == 'x'
