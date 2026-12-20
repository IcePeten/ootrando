"""A small fix to the game's program, shipped with every mod as an .ips file in its exefs folder.

The map shows the icons of a dungeon floor by floor: each chest, door, sign and Piece of Heart is drawn only on its own
floor (the map's other drawers test the floor of each icon against the floor it shows). Our check markers are the kind of
icon the game uses for shops and minigames, and that drawer has no such test, as the game never puts one of those inside
a dungeon. So every marker of a dungeon showed on all of its floors. The patch sends each marker through the same test
the chests get.

An .ips patch belongs to one build of the game, named by its file name. An emulator applies it only to that build, so on
any other version of the game this file does nothing and the markers behave as before.
"""
import struct

BUILD = "E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348"
PATH = f"exefs/{BUILD}.ips"

# Where things are in the program (offsets from its start), from the decompile (sub_202CF0 draws these icons; sub_209700
# draws the chests and shows how the map tests a floor).
JUMP_AT = 0x202EE0  # `b.ne DRAW` right after `cmp w8, #0x26`: the icon type, in w8, isn't 38
DRAW = 0x203238     # shows icon number w24, at its place
HIDE = 0x2030A0     # hides it
NEXT = 0x202EE4     # the game's own path for icon types 35 to 38 (the Gerudo carpenters)
# The end of the program's last page, after its code. The game doesn't use it; the co-op test patch (coop/looks.py)
# uses the start of it and the middle, and this stays clear of both.
CAVE = 0x3C46F00

# The map, in x19 there.
ICON_COUNT_ROOM = 0x1E0  # how many icons its list has room for
ICONS = 0x1E8            # the list; an icon number past its room means the first icon, as in the game's own code
ICON_SIZE = 0xC0
ICON_FLOOR = 0x14        # the floor an icon was listed under: the map's lowest floor + the floor's place in the list
BY_FLOOR = 0x458         # 1 when this map is drawn floor by floor
SHOWN_FLOOR = 0x388      # the floor it shows

W8, W9, X9, X19, W24 = 8, 9, 9, 19, 24
EQ, NE, LS = 0, 1, 9


def _b(at, to):
    return 0x14000000 | ((to - at) >> 2) & 0x3FFFFFF


def _b_if(cond, at, to):
    return 0x54000000 | (((to - at) >> 2) & 0x7FFFF) << 5 | cond


def _ldrb(rt, rn, offset):
    return 0x39400000 | offset << 10 | rn << 5 | rt


def _ldr_w(rt, rn, offset):
    return 0xB9400000 | (offset >> 2) << 10 | rn << 5 | rt


def _ldr_x(rt, rn, offset):
    return 0xF9400000 | (offset >> 3) << 10 | rn << 5 | rt


def _cmp_imm(rn, value):
    return 0x7100001F | value << 10 | rn << 5


def _cmp(rn, rm):
    return 0x6B00001F | rm << 16 | rn << 5


def _mov(rd, value):
    return 0x52800000 | value << 5 | rd


def _smaddl(rd, rn, rm, ra):
    return 0x9B200000 | rm << 16 | ra << 10 | rn << 5 | rd


def _floor_test():
    """The code at CAVE. It may change w8, w9 and the condition flags: every place it goes on to sets those first."""
    at = lambda n: CAVE + 4 * n
    to_draw, to_next, to_hide = at(14), at(15), at(16)
    words = [
        _b_if(EQ, at(0), to_next),                 # icon type 38: as before
        _ldrb(W8, X19, BY_FLOOR),
        _cmp_imm(W8, 1),
        _b_if(NE, at(3), to_draw),                 # a map without floors: as before
        _ldr_w(W8, X19, ICON_COUNT_ROOM),
        _ldr_x(X9, X19, ICONS),
        _cmp(W8, W24),
        _b_if(LS, at(7), at(10)),                  # past the list's room: the first icon
        _mov(W8, ICON_SIZE),
        _smaddl(X9, W24, W8, X9),                  # x9 = the icon
        _ldr_w(W8, X9, ICON_FLOOR),
        _ldr_w(W9, X19, SHOWN_FLOOR),
        _cmp(W8, W9),
        _b_if(NE, at(13), to_hide),                # another floor: hidden
        _b(to_draw, DRAW),
        _b(to_next, NEXT),
        _b(to_hide, HIDE),
    ]
    return b"".join(struct.pack("<I", w) for w in words)


def changes():
    """offset -> new bytes"""
    return {JUMP_AT: struct.pack("<I", _b(JUMP_AT, CAVE)), CAVE: _floor_test()}


def ips():
    """The .ips file. Its offsets count from the start of the program file, which is 0x100 before the program."""
    return b"IPS32" + b"".join(struct.pack(">IH", at + 0x100, len(data)) + data
                               for at, data in sorted(changes().items())) + b"EEOF"


def files():
    """The mod's files outside romfs, by their path in the mod's folder."""
    return {PATH: ips()}
