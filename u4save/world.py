"""Ultima IV's surface and dungeons: WORLD.MAP, the monster tables and DNGMAP.SAV.

WORLD.MAP (65536 bytes, in the game folder; the game never writes it) is the surface: 256 x 256
squares, a tile number each, stored as 8 x 8 chunks of 32 x 32 squares - chunk by chunk, each row
by row.

MONSTERS.SAV and OUTMONST.SAV (256 bytes each) are monster tables: eight arrays of 32 bytes, one entry
per slot:

    0x00  the tile shown (a creature's pose, a ship's heading)    0x80  x a turn ago
    0x20  x                                                       0xA0  y a turn ago
    0x40  y                                                       0xC0  in towns: how it moves
    0x60  what it is (its first tile; 0: the slot is empty)       0xE0  in towns: whom it talks as

On the surface the first eight slots are creatures and the other 24 objects: the ships, horses and the
balloon the party left there. MONSTERS.SAV is the table of where the party is (the surface or its
dungeon); OUTMONST.SAV keeps the surface's while the party is in a town or dungeon, and the game reads
it back when the party comes out. Initiate New Game empties them.

DNGMAP.SAV (512 bytes) is the dungeon the party is in, as it is now: eight levels of 8 x 8 squares, a
byte each, row by row; the high four bits are the kind (0x00 corridor ... 0xF0 wall). Entering a
dungeon copies the first 512 bytes of its .DNG file there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Optional

from . import objects as O
from .character import SaveFormatError

WORLD_BYTES = O.MAP_W * O.MAP_H
MONSTER_BYTES = 256
MON_SLOTS = 32
CREATURE_SLOTS = 8              # on the surface: 0-7 creatures, 8-31 objects
COLUMNS = ("tile", "x", "y", "kind", "prev_x", "prev_y", "move", "talk")
DUNGEON_BYTES = O.DUNGEON_MAP_BYTES
MAX_FILE = 0x4000


def world_index(x: int, y: int) -> int:
    """Where square x, y is in WORLD.MAP."""
    return ((y // O.CHUNK) * (O.MAP_W // O.CHUNK) + x // O.CHUNK) * O.CHUNK * O.CHUNK + (y % O.CHUNK) * O.CHUNK \
        + x % O.CHUNK


class WorldMap:
    """WORLD.MAP: the surface, from the game folder."""

    def __init__(self, raw: bytes):
        if len(raw) != WORLD_BYTES:
            raise SaveFormatError(f"WORLD.MAP should hold {WORLD_BYTES} bytes; it has {len(raw)}")
        rows = bytearray(WORLD_BYTES)
        for y in range(O.MAP_H):
            for cx in range(O.MAP_W // O.CHUNK):
                start = world_index(cx * O.CHUNK, y)
                rows[y * O.MAP_W + cx * O.CHUNK:y * O.MAP_W + (cx + 1) * O.CHUNK] = raw[start:start + O.CHUNK]
        self.raw = bytes(raw)
        self.rows = bytes(rows)             # row by row, for drawing

    @classmethod
    def load(cls, path: str) -> "WorldMap":
        with open(path, "rb") as fh:
            return cls(fh.read(WORLD_BYTES + 1))

    def tile_at(self, x: int, y: int) -> int:
        if not (0 <= x < O.MAP_W and 0 <= y < O.MAP_H):
            raise ValueError(f"the map is {O.MAP_W} x {O.MAP_H} squares; {x}, {y} is outside it")
        return self.rows[y * O.MAP_W + x]

    def tiles(self) -> bytes:
        return self.rows

    def find(self, *tiles: int) -> Iterator[tuple[int, int, int]]:
        """(x, y, tile) of every square holding one of ``tiles``."""
        want = set(tiles)
        for i, t in enumerate(self.rows):
            if t in want:
                yield i % O.MAP_W, i // O.MAP_W, t


@dataclass
class Monster:
    slot: int
    tile: int                   # the tile shown
    x: int
    y: int
    kind: int                   # what it is; 0: an empty slot
    prev_x: int = 0
    prev_y: int = 0
    move: int = 0
    talk: int = 0

    @property
    def live(self) -> bool:
        return self.kind != 0

    @property
    def name(self) -> str:
        return O.tile_name(self.kind)

    @property
    def is_vehicle(self) -> bool:
        return O.is_vehicle(self.kind)

    @property
    def is_creature(self) -> bool:
        return self.live and not self.is_vehicle


class MonsterTable:
    """MONSTERS.SAV or OUTMONST.SAV (any tail after 256 bytes is kept)."""

    def __init__(self, raw: bytes, name: str = "MONSTERS.SAV"):
        if len(raw) < MONSTER_BYTES:
            raise SaveFormatError(f"{name} should hold {MONSTER_BYTES} bytes; it has {len(raw)}")
        if len(raw) > MAX_FILE:
            raise SaveFormatError(f"{name} is {len(raw)} bytes, far bigger than a monster table")
        self.name = name
        self.original = bytes(raw)
        self.data = bytearray(raw)

    @classmethod
    def blank(cls, name: str = "MONSTERS.SAV") -> "MonsterTable":
        return cls(bytes(MONSTER_BYTES), name)

    @classmethod
    def load(cls, path: str, name: str = "MONSTERS.SAV") -> "MonsterTable":
        with open(path, "rb") as fh:
            return cls(fh.read(MAX_FILE + 1), name)

    def slot(self, i: int) -> Monster:
        if not 0 <= i < MON_SLOTS:
            raise IndexError(i)
        return Monster(i, *(self.data[0x20 * k + i] for k in range(len(COLUMNS))))

    def set_slot(self, m: Monster):
        if not 0 <= m.slot < MON_SLOTS:
            raise IndexError(m.slot)
        for k, column in enumerate(COLUMNS):
            v = getattr(m, column)
            if not 0 <= v <= 0xFF:
                raise ValueError(f"{column} must be 0-255")
            self.data[0x20 * k + m.slot] = v

    def monsters(self) -> list[Monster]:
        """The slots in use."""
        return [m for m in (self.slot(i) for i in range(MON_SLOTS)) if m.live]

    def creatures(self) -> list[Monster]:
        return [m for m in self.monsters() if m.is_creature]

    def vehicles(self) -> list[Monster]:
        return [m for m in self.monsters() if m.is_vehicle]

    def at(self, x: int, y: int) -> Optional[Monster]:
        for m in self.monsters():
            if (m.x, m.y) == (x, y):
                return m
        return None

    def remove(self, i: int):
        """Empty a slot (every column, as Initiate New Game leaves them)."""
        self.set_slot(Monster(i, 0, 0, 0, 0))

    def remove_creatures(self) -> int:
        n = 0
        for m in self.creatures():
            self.remove(m.slot)
            n += 1
        return n

    def add_object(self, kind: int, x: int, y: int, tile: Optional[int] = None) -> Monster:
        """Leave a ship, horse or balloon on the surface in the first free object slot."""
        free = [i for i in range(CREATURE_SLOTS, MON_SLOTS) if not self.slot(i).live]
        if not free:
            raise ValueError("all 24 object slots are in use")
        m = Monster(free[0], kind if tile is None else tile, x, y, kind, x, y)
        self.set_slot(m)
        return m

    def to_bytes(self) -> bytes:
        return bytes(self.data)

    def is_modified(self) -> bool:
        return bytes(self.data) != self.original


DUNGEON_KINDS = {0x00: "Corridor", 0x10: "Ladder up", 0x20: "Ladder down", 0x30: "Ladder up and down",
                 0x40: "Chest", 0x50: "Hole in the ceiling", 0x60: "Hole in the floor", 0x70: "Magic orb",
                 0x80: "Trap", 0x90: "Fountain", 0xA0: "Field", 0xB0: "Altar", 0xC0: "Door", 0xD0: "Room",
                 0xE0: "Secret door", 0xF0: "Wall"}
DUNGEON_COLOURS = {0x00: (70, 70, 80), 0x10: (90, 170, 90), 0x20: (170, 140, 60), 0x30: (140, 170, 80),
                   0x40: (200, 170, 40), 0x50: (60, 60, 120), 0x60: (20, 20, 40), 0x70: (90, 140, 230),
                   0x80: (180, 60, 60), 0x90: (60, 140, 200), 0xA0: (200, 90, 200), 0xB0: (230, 230, 230),
                   0xC0: (150, 100, 60), 0xD0: (120, 90, 150), 0xE0: (100, 90, 80), 0xF0: (25, 25, 30)}


def dungeon_kind(byte: int) -> str:
    return DUNGEON_KINDS[byte & 0xF0]


def dungeon_can_stand(byte: int) -> tuple[bool, str]:
    """May the party stand on a dungeon square holding this byte? Not in a wall, nor in a room (stepping
    into one starts a fight in its own map)."""
    kind = byte & 0xF0
    if kind == 0xF0:
        return False, "a wall"
    if kind == 0xD0:
        return False, "a room: stepping in starts a fight there"
    return True, ""


class DungeonMap:
    """DNGMAP.SAV, or the head of a .DNG file (any tail after 512 bytes is kept)."""

    def __init__(self, raw: bytes, name: str = "DNGMAP.SAV"):
        if len(raw) < DUNGEON_BYTES:
            raise SaveFormatError(f"{name} should hold {DUNGEON_BYTES} bytes; it has {len(raw)}")
        if len(raw) > MAX_FILE:
            raise SaveFormatError(f"{name} is {len(raw)} bytes, far bigger than a dungeon map")
        self.name = name
        self.original = bytes(raw)
        self.data = bytearray(raw)

    @classmethod
    def load(cls, path: str, name: str = "DNGMAP.SAV") -> "DungeonMap":
        with open(path, "rb") as fh:
            return cls(fh.read(MAX_FILE + 1), name)

    def at(self, level: int, x: int, y: int) -> int:
        n = O.DUNGEON_SIZE
        if not (0 <= level < n and 0 <= x < n and 0 <= y < n):
            raise ValueError(f"a dungeon is {n} levels of {n} x {n} squares")
        return self.data[level * n * n + y * n + x]

    def level(self, level: int) -> bytes:
        n = O.DUNGEON_SIZE
        return bytes(self.data[level * n * n:(level + 1) * n * n])

    def is_blank(self) -> bool:
        return not any(self.data[:DUNGEON_BYTES])

    def to_bytes(self) -> bytes:
        return bytes(self.data)

    def is_modified(self) -> bool:
        return bytes(self.data) != self.original
