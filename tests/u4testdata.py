"""Shared test data: a save and a game folder built from scratch, and where the real files are.

$U4_SAVES names the save folder (with GOG: cloud_saves; default: the folder above the project) and
$U4_GAME the game folder (default: found from the saves). The Makefile sets both from config.mk.
Real saves and game files are only ever read; tests that write work in temporary folders.
"""

import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

from u4save import objects as O                                          # noqa: E402
from u4save.character import RECORD_SIZE, RECORDS_AT                    # noqa: E402
from u4save.gamedata import EXE_NAME, SHAPES_NAME, GameData, discover, find_ci, probe_path   # noqa: E402
from u4save.party import PARTY_BYTES, PartyFile                          # noqa: E402
from u4save.savegame import find_save_root                               # noqa: E402
from u4save.world import MonsterTable, world_index                       # noqa: E402

SAVES_ROOT = os.environ.get("U4_SAVES") or os.path.dirname(PROJECT)

# -- PARTY.NEW, as GOG ships it (the tests compare it with the real file) ----------------------------
# hp, max hp, experience, str, dex, int, mp, unused, weapon, armour; the name field with what follows
# the NUL in the real file; sex.
COMPANIONS = [
    (200, 200, 125, 9, 12, 20, 20, 0, 1, 1, b"Mariah\x00%)\x04\r\x9b%\r\x1f%", O.FEMALE),
    (300, 300, 240, 16, 19, 13, 6, 0, 3, 1, b"Iolo\x00=0\x08\x90\x17 \x8d\x9d\x88p\x95", O.MALE),
    (300, 300, 205, 20, 15, 11, 0, 0, 5, 2, b"Geoffrey\x00\r\x00\x80-\x00\x80p", O.MALE),
    (200, 200, 175, 17, 16, 13, 3, 0, 2, 1, b"Jaana\x00\x0b\x08\x90\x07 \x8d\x9dhl\x85", O.FEMALE),
    (200, 200, 110, 15, 16, 12, 3, 1, 4, 2, b"Julia\x00\x9c\x08l\x00\x80\r\x04blo", O.FEMALE),
    (300, 300, 325, 17, 14, 17, 4, 0, 6, 3, b"Dupre\x00\r\x04bload as", O.MALE),
    (200, 200, 150, 16, 15, 15, 7, 0, 6, 2, b"Shamino\x00=v\x08\x90\x06 \x8d\x9d", O.MALE),
    (100, 100, 5, 11, 12, 10, 0, 6, 1, 1, b"Katrina\x00d asm.co", O.FEMALE),
]


def party_new() -> bytes:
    """PARTY.NEW: the eight companions (record i is class i) and the party of a game not yet begun."""
    raw = bytearray(PARTY_BYTES)
    for i, (*words, name, sex) in enumerate(COMPANIONS):
        base = RECORDS_AT + i * RECORD_SIZE
        struct.pack_into("<10H", raw, base, *words)
        raw[base + 0x14:base + 0x24] = name
        raw[base + 0x24:base + 0x27] = bytes([sex, i, ord("G")])
    struct.pack_into("<IH8H4H", raw, 0x140, 30099, 200, *[50] * 8, 2, 0, 0, 0)
    struct.pack_into("<8H", raw, 0x18E, 0, 3, 4, 0, 0, 0, 0, 0)
    raw[0x1D4:0x1D6] = bytes(O.LCB_START)
    struct.pack_into("<HHH", raw, 0x1D8, 0, O.ON_FOOT, 0)
    struct.pack_into("<H", raw, 0x1E2, O.HULL_FULL)
    raw[0x1EE:0x1F0] = bytes([156, 27])
    struct.pack_into("<HHH", raw, 0x1F0, O.FACING_EAST, 0xFFFF, 0)
    return bytes(raw)


# -- the made-up surface ---------------------------------------------------------------------------
# Grass, deep sea down the west edge with a strip of shallows, mountains, forest, a swamp, the Abyss in
# its lava and every place at its real square; the moongates stand on grass.
SEA_X = range(0, 10)
SHALLOWS_X = 10
MOUNTAINS = [(x, y) for x in range(120, 124) for y in range(120, 124)]
FOREST = [(x, y) for x in range(130, 134) for y in range(100, 104)]
SWAMP = (140, 100)
START = (86, 108)                        # the party's square: grass south of Lord British's castle
ORC = (90, 108)                          # creature slot 0
PIRATES = (5, 100)                       # creature slot 1, at sea
SHIP = (8, 108)                          # object slot 8, facing west
HORSE = (88, 112)                        # object slot 9
BALLOON = (92, 112)                      # object slot 10
MOONS = (2, 5)                           # the moongate near Jhelom is open and leads to Trinsic's


def synthetic_world() -> bytes:
    tiles = {}
    for y in range(O.MAP_H):
        for x in SEA_X:
            tiles[x, y] = O.TILE_DEEP_WATER
        tiles[SHALLOWS_X, y] = O.TILE_SHALLOWS
    for xy in MOUNTAINS:
        tiles[xy] = O.TILE_MOUNTAINS
    for xy in FOREST:
        tiles[xy] = O.TILE_FOREST
    tiles[SWAMP] = O.TILE_SWAMP
    ax, ay = O.PLACES[O.ABYSS - 1].x, O.PLACES[O.ABYSS - 1].y
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            tiles[ax + dx, ay + dy] = O.TILE_LAVA
    for p in O.PLACES:
        if p.location != O.SPIRITUALITY:
            tiles[p.x, p.y] = O.PLACE_TILES[p.kind][-1]
    tiles[85, 107], tiles[87, 107] = O.TILE_LCB_WEST, O.TILE_LCB_EAST
    raw = bytearray([O.TILE_GRASS]) * (O.MAP_W * O.MAP_H)
    for (x, y), t in tiles.items():
        raw[world_index(x, y)] = t
    return bytes(raw)


def synthetic_dungeon() -> bytes:
    """A .DNG: eight levels of corridors with a ladder up where E)nter puts the party (1, 1 on the first
    level), ladders down and up at 2, 1, a wall at 3, 3, a room at 5, 5 and a chest at 6, 6; then 16
    rooms of 256 bytes."""
    levels = bytearray(O.DUNGEON_MAP_BYTES)
    for z in range(8):
        base = z * 64
        levels[base + 1 * 8 + 2] = 0x20 if z < 7 else 0x00
        if z:
            levels[base + 1 * 8 + 2] = 0x30 if z < 7 else 0x10
        levels[base + 3 * 8 + 3] = 0xF0
        levels[base + 5 * 8 + 5] = 0xD0
        levels[base + 6 * 8 + 6] = 0x40
    levels[1 * 8 + 1] = 0x10
    return bytes(levels) + bytes(16 * 256)


# -- a game in progress -----------------------------------------------------------------------------
AVATAR = "Tester"
AVATAR_CLASS = 2                        # a fighter: Initiate New Game hands the avatar Geoffrey's record
AVATAR_STATS = {"str": 24, "dex": 16, "int": 17}
KARMA = [0, 60, 65, 50, 25, 55, 50, 50]  # an eighth in Honesty; Sacrifice too low for Julia to join


def synthetic_party() -> bytes:
    """A game TITLE.EXE started for a fighter called Tester and played a while: Iolo and Jaana have
    joined (the game's own swaps: the party is Tester, Iolo, Jaana; Mariah waits where Jaana was), and
    the party stands on foot south of Lord British's castle."""
    p = PartyFile(party_new())
    r = p.records
    a, b = r[AVATAR_CLASS].raw(), r[0].raw()             # Initiate New Game's swap
    r[0].put_raw(a)
    r[AVATAR_CLASS].put_raw(b)
    r[0].name = AVATAR
    for k, v in AVATAR_STATS.items():
        r[0]._put(k, v)
    p._put("members", 1)
    p._put("x", START[0])
    p._put("y", START[1])
    p.join(1)                                           # Iolo
    p.join(3)                                           # Jaana
    p._put("moves", 1234)
    p._put("food", 25000)
    p._put("gold", 400)
    for v, k in enumerate(KARMA):
        p._put(f"karma_{O.slug(O.VIRTUES[v])}", k)
    for key, value in (("torches", 5), ("gems", 2), ("keys", 1), ("weapon_sling", 1), ("weapon_mace", 2),
                       ("armour_cloth", 1), ("reagent_sulfur_ash", 3), ("mixture_cure", 2)):
        p._put(key, value)
    p._put("items", O.BELL | O.HORN)
    p._put("stones", 0x01)
    p._put("runes", 0x05)
    p._put("trammel", MOONS[0])
    p._put("felucca", MOONS[1])
    return p.to_bytes()


def synthetic_monsters() -> bytes:
    t = MonsterTable.blank()
    for slot, (x, y), tile, kind in ((0, ORC, 0xC1, 0xC0), (1, PIRATES, 0x80, 0x80), (8, SHIP, 0x10, 0x10),
                                     (9, HORSE, 0x14, 0x14), (10, BALLOON, 0x18, 0x18)):
        for k, v in enumerate((tile, x, y, kind, x, y)):
            t.data[0x20 * k + slot] = v
    return t.to_bytes()


IN_DUNGEON = 18                         # Despise


def dungeon_party() -> bytes:
    """The same party, gone down into Despise: the game's E)nter, then a few steps on the first level."""
    p = PartyFile(synthetic_party())
    place = O.place(IN_DUNGEON)
    p._put("dng_x", place.x)
    p._put("dng_y", place.y)
    p._put("location", IN_DUNGEON)
    p._put("dng_level", 0)
    p._put("x", 2)
    p._put("y", 1)
    p._put("orientation", 3)
    p._put("balloon", 150)                              # torchlight left
    return p.to_bytes()


def dungeon_monsters() -> bytes:
    t = MonsterTable(synthetic_monsters())
    for i in range(32):
        t.data[0x60 + i] = 0
    return t.to_bytes()


def write(path: str, data: bytes):
    with open(path, "wb") as fh:
        fh.write(data)


def read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def real_save_root():
    return find_save_root(SAVES_ROOT)


_GD = None


def game_dir():
    game = os.environ.get("U4_GAME")
    return probe_path(game) if game else discover(SAVES_ROOT)


def gamedata():
    """The real game data, or None when the game files cannot be found."""
    global _GD
    if _GD is None:
        folder = game_dir()
        _GD = GameData(folder) if folder else False
    return _GD or None


def make_game(tmp: str, real_files: bool = True, in_dungeon: bool = False, saved: bool = True) -> tuple:
    """A made-up Ultima IV folder in ``tmp``: 'Ultima 4' with the program, the pictures, the made-up map
    and dungeons and GOG's files of a game not yet begun, and 'Ultima 4/cloud_saves' with a game in
    progress (``saved``; else empty, as before the game first saved). The real AVATAR.EXE and
    SHAPES.EGA are copied in when found. Returns (game folder, save folder)."""
    game = os.path.join(tmp, "Ultima 4")
    saves = os.path.join(game, "cloud_saves")
    os.makedirs(saves)
    real = game_dir() if real_files else None
    for name, fake in ((EXE_NAME, b"MZ" + bytes(0x100)), (SHAPES_NAME, bytes(O.NUM_TILES * 128))):
        found = find_ci(real, name) if real else None
        if found:
            shutil.copy(found, os.path.join(game, name))
        else:
            write(os.path.join(game, name), fake)
    write(os.path.join(game, "WORLD.MAP"), synthetic_world())
    for p in O.PLACES:
        if O.is_dungeon(p.location):
            write(os.path.join(game, p.file), synthetic_dungeon())
    write(os.path.join(game, "PARTY.NEW"), party_new())
    write(os.path.join(game, "PARTY.SAV"), party_new())
    for name in ("MONSTERS.SAV", "OUTMONST.SAV"):
        write(os.path.join(game, name), bytes(256))
    write(os.path.join(game, "DNGMAP.SAV"), bytes(512))
    if saved:
        if in_dungeon:
            write(os.path.join(saves, "PARTY.SAV"), dungeon_party())
            write(os.path.join(saves, "MONSTERS.SAV"), dungeon_monsters())
            write(os.path.join(saves, "OUTMONST.SAV"), synthetic_monsters())
            write(os.path.join(saves, "DNGMAP.SAV"), synthetic_dungeon()[:512])
        else:
            write(os.path.join(saves, "PARTY.SAV"), synthetic_party())
            write(os.path.join(saves, "MONSTERS.SAV"), synthetic_monsters())
    return game, saves
