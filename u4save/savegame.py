"""The save folder: PARTY.SAV, MONSTERS.SAV, OUTMONST.SAV and DNGMAP.SAV.

With GOG the game runs with cloud_saves mounted over its own folder: whatever it writes lands in
cloud_saves, and a file missing there is read from the game folder (GOG's game folder holds the
files of a game not yet started). The editor works the same way: it reads each file from the save
folder when the game has saved one there and otherwise from the game folder, and it only ever writes
into the save folder.

The game saves when the party Q)uits on the surface or in a dungeon, and when it enters or leaves a
dungeon: PARTY.SAV always, MONSTERS.SAV (the monsters where the party is), OUTMONST.SAV (the surface's
monsters while the party is away from the surface) and DNGMAP.SAV (the dungeon it is in). Saving
writes the ones that changed; before every save all of them in the save folder are copied into
u4editor-backups/<date-time>, so any save can be undone.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import shutil
from dataclasses import dataclass
from typing import Callable, Optional

from . import objects as O
from .character import Record, SaveFormatError
from .gamedata import discover, find_ci
from .party import NO_LEVEL, PartyFile
from .world import (CREATURE_SLOTS, DungeonMap, MonsterTable, WorldMap, dungeon_can_stand, dungeon_kind)

PARTY_FILE = "PARTY.SAV"
MONSTERS_FILE = "MONSTERS.SAV"
OUTMONST_FILE = "OUTMONST.SAV"
DUNGEON_FILE = "DNGMAP.SAV"
WORLD_FILE = "WORLD.MAP"
SAVE_NAMES = (PARTY_FILE, MONSTERS_FILE, OUTMONST_FILE, DUNGEON_FILE)
SAVE_DIR_NAME = "cloud_saves"
BACKUP_DIR_NAME = "u4editor-backups"
KEEP_BACKUPS = 25
MANIFEST = "u4editor-snapshot.txt"
SAVE_FILE_RE = re.compile(r"^(PARTY|MONSTERS|OUTMONST|DNGMAP)\.SAV$", re.IGNORECASE)
LOADERS: dict[str, Callable] = {PARTY_FILE: PartyFile, MONSTERS_FILE: MonsterTable, OUTMONST_FILE: MonsterTable,
                                DUNGEON_FILE: DungeonMap}


def _atomic_write(path: str, data: bytes):
    tmp = path + ".tmp-u4editor"
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def is_save_root(folder: Optional[str]) -> bool:
    """A folder the game saves into: one that holds PARTY.SAV, or GOG's cloud_saves above a game folder
    that does (cloud_saves stays empty until the game first saves)."""
    if not folder or not os.path.isdir(folder):
        return False
    if find_ci(folder, PARTY_FILE):
        return True
    return os.path.basename(folder).lower() == SAVE_DIR_NAME and find_ci(os.path.dirname(folder),
                                                                       PARTY_FILE) is not None


def find_save_root(path: Optional[str]) -> Optional[str]:
    """Given the save folder, a save file, the game folder or a folder inside the save folder, find the
    folder the game saves into. With GOG that is cloud_saves, which wins over the game folder it is
    mounted on."""
    if not path:
        return None
    path = os.path.abspath(path)
    if os.path.isfile(path):
        path = os.path.dirname(path)
    candidates = []
    for base in (path, os.path.dirname(path)):
        cloud = find_ci(base, SAVE_DIR_NAME)
        if cloud and os.path.isdir(cloud):
            candidates.append(cloud)
        candidates.append(base)
    for cand in candidates:
        if is_save_root(cand):
            return cand
    return None


def save_files(folder: str) -> list[str]:
    """Names of the game's save files (PARTY.SAV, MONSTERS.SAV, OUTMONST.SAV, DNGMAP.SAV) in ``folder``."""
    try:
        entries = os.listdir(folder)
    except OSError:
        return []
    return sorted(e for e in entries if SAVE_FILE_RE.match(e) and os.path.isfile(os.path.join(folder, e)))


def check_file(name: str, data: bytes):
    """Refuse data that cannot be the named save file."""
    loader = LOADERS.get(name.upper())
    if loader:
        loader(data, name)


@dataclass
class Place:
    name: str
    tile: int
    x: int
    y: int
    note: str = ""
    location: int = 0           # the place's location number, or 0 for a moongate


@dataclass(frozen=True)
class Entry:
    """A character as the editor lists it: record ``index`` of PARTY.SAV, a party member when
    ``member`` is set (their place in the marching order, 0 for the avatar)."""
    index: int
    record: Record
    member: Optional[int]

    @property
    def label(self) -> str:
        if self.member == 0:
            return "The avatar · leads the party"
        if self.member is not None:
            return f"Party {self.member + 1}"
        return "Not in the party"


class SaveGame:
    def __init__(self, root: str, game_dir: Optional[str] = None):
        """``root`` is the save folder. ``game_dir`` is the game's own folder, for the files the save folder
        lacks (and WORLD.MAP); by default it is looked for above the save folder and in the usual places,
        and "" means there is none."""
        self.root = os.path.abspath(root)
        self.game_dir = discover(self.root) if game_dir is None else (game_dir or None)
        self.reload()

    def reload(self):
        self._seen: dict[str, Optional[float]] = {}   # file -> its mtime in the save folder (None: absent)
        raw, _ = self._read(PARTY_FILE)
        if raw is None:
            raise SaveFormatError(f"No {PARTY_FILE} in {self.root}"
                                  + (f" or in the game folder {self.game_dir}" if self.game_dir else ""))
        self.party = PartyFile(raw, PARTY_FILE)
        self.monsters = self._table(MONSTERS_FILE)
        self.outmonst = self._table(OUTMONST_FILE)
        raw, _ = self._read(DUNGEON_FILE)
        self.dungeon = DungeonMap(raw, DUNGEON_FILE) if raw is not None else DungeonMap(bytes(512), DUNGEON_FILE)
        self._load_world()

    def _table(self, name: str) -> MonsterTable:
        raw, _ = self._read(name)
        return MonsterTable(raw, name) if raw is not None else MonsterTable.blank(name)

    def _load_world(self):
        self.world: Optional[WorldMap] = None
        self.map_problem = ""
        path = find_ci(self.game_dir, WORLD_FILE) if self.game_dir else None
        if not path:
            self.map_problem = (f"No {WORLD_FILE}: the game folder was not found, so the surface is not "
                                "checked." if not self.game_dir else f"No {WORLD_FILE} in the game folder.")
            return
        try:
            self.world = WorldMap.load(path)
        except (OSError, SaveFormatError) as e:
            self.map_problem = str(e)

    def set_game_dir(self, folder: Optional[str]):
        """Use another game folder for WORLD.MAP and the dungeons. Edits are kept."""
        self.game_dir = folder or None
        self._load_world()

    # -- files -----------------------------------------------------------------------------
    def _read(self, name: str) -> tuple[Optional[bytes], Optional[str]]:
        """A file's bytes from the save folder, or else the game folder (as DOSBox sees them)."""
        own = find_ci(self.root, name)
        self._seen[name] = os.path.getmtime(own) if own and os.path.isfile(own) else None
        for path in (own, find_ci(self.game_dir, name) if self.game_dir else None):
            if path and os.path.isfile(path):
                with open(path, "rb") as fh:
                    return fh.read(), path
        return None, None

    def source_of(self, name: str) -> str:
        """Where a file is read from: 'save folder', 'game folder' or '' (nowhere)."""
        if find_ci(self.root, name):
            return "save folder"
        if self.game_dir and find_ci(self.game_dir, name):
            return "game folder"
        return ""

    def game_file(self, name: str) -> Optional[bytes]:
        path = find_ci(self.game_dir, name) if self.game_dir else None
        if not path:
            return None
        with open(path, "rb") as fh:
            return fh.read()

    def files(self):
        return [self.party, self.monsters, self.outmonst, self.dungeon]

    def pending(self) -> list[tuple[str, bytes]]:
        """(file name, bytes) of every file a save would write."""
        return [(f.name, f.to_bytes()) for f in self.files() if f.is_modified()]

    @property
    def modified(self) -> bool:
        return bool(self.pending())

    def changed_on_disk(self) -> bool:
        """Has the game (or anything else) written the save since it was read?"""
        for name, mtime in self._seen.items():
            own = find_ci(self.root, name)
            now = os.path.getmtime(own) if own and os.path.isfile(own) else None
            if now != mtime:
                return True
        return False

    def looks_valid(self) -> bool:
        """Does every character in PARTY.SAV look like an Ultima IV character?"""
        return all(r.looks_valid() for r in self.party.records)

    # -- characters ----------------------------------------------------------------------------
    def entries(self) -> list[Entry]:
        """The party's members in their order, then the companions who have not joined."""
        m = self.party.members if self.party.started() else 0
        return [Entry(i, r, i if i < m else None) for i, r in enumerate(self.party.records)]

    def entry(self, index: int) -> Optional[Entry]:
        return self.entries()[index] if 0 <= index < len(self.party.records) else None

    # -- where the party is ---------------------------------------------------------------------
    @property
    def location(self) -> int:
        return self.party.location

    @property
    def in_dungeon(self) -> bool:
        return O.is_dungeon(self.location)

    @property
    def position(self) -> tuple[int, int]:
        return self.party.get("x"), self.party.get("y")

    @property
    def surface_position(self) -> tuple[int, int]:
        """Where the party is on the surface, or where it comes out when it leaves its dungeon."""
        return (self.party.get("dng_x"), self.party.get("dng_y")) if self.in_dungeon else self.position

    @property
    def surface(self) -> MonsterTable:
        """The surface's monster table: MONSTERS.SAV on the surface, OUTMONST.SAV while the party is
        in a dungeon (the game reads it back when the party comes out)."""
        return self.outmonst if self.in_dungeon else self.monsters

    def where(self) -> str:
        if self.in_dungeon:
            x, y = self.position
            return (f"in {O.location_name(self.location)}, level {self.party.get('dng_level') + 1}, at {x}, {y}, "
                    f"facing {O.DIRECTIONS[self.party.get('orientation') & 3]}")
        if self.location:
            return f"in {O.location_name(self.location)}"
        x, y = self.position
        return f"on the surface at {x}, {y}"

    def tile_at(self, x: int, y: int) -> Optional[int]:
        if self.world is None or not (0 <= x < O.MAP_W and 0 <= y < O.MAP_H):
            return None
        return self.world.tile_at(x, y)

    def place_at(self, x: int, y: int) -> Optional[O.Place]:
        for p in O.PLACES:
            if (p.x, p.y) == (x, y) and p.location != O.SPIRITUALITY:
                return p
        return None

    def gate_square(self) -> tuple[int, int]:
        """Where the open moongate stands: the square of Trammel's phase."""
        return O.GATES[self.party.get("trammel") & 7]

    def gate_target(self) -> str:
        t, f = (p & 7 for p in self.party.phases())
        if (t, f) == O.SPIRITUALITY_PHASES:
            return "the Shrine of Spirituality"
        x, y = O.GATES[f]
        return f"{x}, {y} (near {O.GATE_NEAR[f]})"

    def describe_square(self, x: int, y: int) -> str:
        tile = self.tile_at(x, y)
        if tile is None:
            return ""
        place = self.place_at(x, y)
        if place is not None:
            return f"{place.name} ({O.tile_name(tile).lower()})"
        m = self.surface.at(x, y)
        if m is not None:
            what = f"{m.name}, {'object' if m.is_vehicle else 'creature'} slot {m.slot}"
            return f"{what} (on {O.tile_name(tile).lower()})"
        if (x, y) in O.GATES:
            i = O.GATES.index((x, y))
            state = "open now" if (x, y) == self.gate_square() else "closed now"
            return f"Moongate (Trammel's phase {i}, {state}) on {O.tile_name(tile).lower()}"
        return O.tile_name(tile)

    # -- moving on the surface ---------------------------------------------------------------------
    def check_move(self, x: int, y: int, transport: Optional[int] = None,
                   flying: Optional[bool] = None) -> tuple[bool, str]:
        """Could the party (on foot, on a horse, by ship or balloon; default: as it is now) be at (x, y) on
        the surface? Returns (allowed, why not); when allowed the second part is a warning or ""."""
        if not (0 <= x < O.MAP_W and 0 <= y < O.MAP_H):
            return False, "outside the map"
        t = self.party.transport if transport is None else transport
        if t not in O.TRANSPORT_TILES:
            return False, f"the party's transport ({t:#04x}) is not one the game knows"
        fly = (self.party.flying if transport is None else False) if flying is None else flying
        m = self.surface.at(x, y)
        if m is not None and m.is_creature:
            return False, f"{O.a_name(m.kind)} is there"
        if m is not None and t != O.ON_FOOT and not self._same_vehicle(m.kind, t):
            return False, f"{O.a_name(m.kind)} stands there"
        if self.world is None:
            return True, "terrain not checked: WORLD.MAP was not found"
        return O.can_stand(self.world.tile_at(x, y), t, fly)

    @staticmethod
    def _same_vehicle(kind: int, transport: int) -> bool:
        return ((O.is_ship(kind) and O.is_ship(transport)) or (O.is_horse(kind) and O.is_horse(transport))
                or kind == transport == O.TILE_BALLOON)

    def nearest_free(self, x: int, y: int, radius: int = 4, transport: Optional[int] = None,
                     avoid: tuple = ()) -> Optional[tuple[int, int]]:
        """The closest square to (x, y) the party may be on, or None."""
        best = None
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                nx, ny = x + dx, y + dy
                d = dx * dx + dy * dy
                if (best is not None and d >= best[0]) or (nx, ny) in avoid:
                    continue
                if self.check_move(nx, ny, transport)[0]:
                    best = (d, nx, ny)
        return (best[1], best[2]) if best else None

    def arrival(self, place: Place, transport: Optional[int] = None) -> Optional[tuple[int, int]]:
        """Where the party goes for a place: onto it (a town, castle, dungeon or shrine is E)ntered from its
        own square), or beside it for a moongate (stepping in would carry the party away)."""
        if place.location and self.check_move(place.x, place.y, transport)[0]:
            return place.x, place.y
        return self.nearest_free(place.x, place.y, radius=3, transport=transport, avoid=((place.x, place.y),))

    def move_party(self, x: int, y: int, transport: Optional[int] = None,
                   flying: Optional[bool] = None) -> list[str]:
        """Put the party at (x, y) on the surface, on foot, on a horse, by ship or balloon (default: as it
        is). Arriving by ship, horse or balloon where one stands boards it, as B)oard does (a different
        ship's hull is 50). A party in a dungeon leaves it first. Whether the party may be there is for
        the caller to check (check_move). Returns what else changed."""
        if not (0 <= x < O.MAP_W and 0 <= y < O.MAP_H):
            raise ValueError(f"the map is {O.MAP_W} x {O.MAP_H} squares; {x}, {y} is outside it")
        t = self.party.transport if transport is None else transport
        if t not in O.TRANSPORT_TILES:
            raise ValueError(f"{t:#04x} is not a way to travel")
        notes = []
        if self.in_dungeon:
            notes += self.leave_dungeon()
        elif self.location:
            raise ValueError(f"the party is in {O.location_name(self.location)}, where the game never saves")
        m = self.surface.at(x, y)
        if t == O.TILE_BALLOON and self.party.transport != O.TILE_BALLOON and not (m and m.kind == O.TILE_BALLOON):
            other = next((b for b in self.surface.vehicles() if b.kind == O.TILE_BALLOON), None)
            if other is not None:                       # there is only one balloon
                self.surface.remove(other.slot)
                notes.append(f"The balloon came over from {other.x}, {other.y}: there is only one.")
        if m is not None and m.is_vehicle and self._same_vehicle(m.kind, t):
            self.surface.remove(m.slot)
            if O.is_ship(t):
                t = m.tile if O.is_ship(m.tile) else m.kind
                if (x, y) != self.position:             # not the ship the party just left
                    self.party._put("hull", O.HULL_FULL)
            notes.append(f"The party boarded the {O.tile_name(m.kind).lower()} there.")
        fly = (self.party.flying if transport is None else False) if flying is None else flying
        self.party.set("x", x)
        self.party.set("y", y)
        self.party.set("transport", t)
        self.party._put("balloon", 1 if (t == O.TILE_BALLOON and fly) else 0)
        return notes

    def can_exit(self) -> tuple[bool, str]:
        """May the party X-it its ship, horse or balloon where it is (leaving it there)?"""
        t = self.party.transport
        if self.location != O.SURFACE:
            return False, "the party is not on the surface"
        if t == O.ON_FOOT:
            return False, "the party is on foot"
        if t == O.TILE_BALLOON and self.party.flying:
            return False, "the balloon is flying: it must D)escend (land) first"
        if not any(not self.surface.slot(i).live for i in range(CREATURE_SLOTS, 32)):
            return False, "all 24 object slots are in use"
        tile = self.tile_at(*self.position)
        if tile is None:
            return False, "WORLD.MAP was not found"
        return O.can_leave(tile, t)

    def exit_vehicle(self) -> list[str]:
        """X-it: leave the ship, horse or balloon on the party's square and go on foot."""
        ok, why = self.can_exit()
        if not ok:
            raise ValueError(why)
        t = self.party.transport
        kind = O.TILE_SHIP if O.is_ship(t) else O.TILE_HORSE if O.is_horse(t) else O.TILE_BALLOON
        self.surface.add_object(kind, *self.position, tile=t)
        self.party.set("transport", O.ON_FOOT)
        self.party._put("balloon", 0)
        return []

    def check_vehicle(self, x: int, y: int, kind: int) -> tuple[bool, str]:
        """Could a ship, horse or balloon be left at (x, y) on the surface?"""
        if not (0 <= x < O.MAP_W and 0 <= y < O.MAP_H):
            return False, "outside the map"
        if self.surface.at(x, y) is not None:
            return False, f"{O.a_name(self.surface.at(x, y).kind)} is there"
        if not any(not self.surface.slot(i).live for i in range(CREATURE_SLOTS, 32)):
            return False, "all 24 object slots are in use"
        tile = self.tile_at(x, y)
        if tile is None:
            return False, "WORLD.MAP was not found"
        return O.can_leave(tile, kind)

    def put_vehicle(self, x: int, y: int, kind: int) -> int:
        """Leave a ship (facing west), horse or balloon on the surface. Returns its slot."""
        if kind not in (O.TILE_SHIP, O.TILE_HORSE, O.TILE_BALLOON):
            raise ValueError(f"{kind:#04x} is not a ship, horse or balloon")
        ok, why = self.check_vehicle(x, y, kind)
        if not ok:
            raise ValueError(why)
        return self.surface.add_object(kind, x, y).slot

    def remove_object(self, slot: int):
        self.surface.remove(slot)

    def remove_creatures(self) -> int:
        return self.surface.remove_creatures()

    def set_moons(self, trammel: int, felucca: int):
        if not (0 <= trammel < O.MOON_PHASES and 0 <= felucca < O.MOON_PHASES):
            raise ValueError("a moon's phase is 0-7")
        self.party.set("trammel", trammel)
        self.party.set("felucca", felucca)

    def places(self) -> list[Place]:
        """The castles, townes, villages, dungeons and shrines of Britannia, and the eight moongates."""
        out = []
        for p in O.PLACES:
            if p.location == O.SPIRITUALITY:
                continue
            tile = self.tile_at(p.x, p.y)
            tile = tile if tile is not None else O.PLACE_TILES[p.kind][0]
            note = " ".join(s for s in (f"{p.file}." if p.file else "", p.note) if s)
            out.append(Place(p.name, tile, p.x, p.y, note, p.location))
        for i, (x, y) in enumerate(O.GATES):
            out.append(Place(f"Moongate near {O.GATE_NEAR[i]}", O.TILE_MOONGATE, x, y,
                             f"Open while Trammel is at phase {i}."))
        return out

    # -- dungeons -------------------------------------------------------------------------------
    def check_dungeon_move(self, level: int, x: int, y: int) -> tuple[bool, str]:
        n = O.DUNGEON_SIZE
        if not (0 <= level < n and 0 <= x < n and 0 <= y < n):
            return False, f"a dungeon has {n} levels of {n} x {n} squares"
        return dungeon_can_stand(self.dungeon.at(level, x, y))

    def move_in_dungeon(self, level: int, x: int, y: int, facing: Optional[int] = None):
        if not self.in_dungeon:
            raise ValueError("the party is not in a dungeon")
        ok, why = self.check_dungeon_move(level, x, y)
        if not ok:
            raise ValueError(why)
        self.party.set("dng_level", level)
        self.party.set("x", x)
        self.party.set("y", y)
        if facing is not None:
            self.party.set("orientation", facing)

    def leave_dungeon(self) -> list[str]:
        """Come out of the dungeon the way the game does: back on the surface where the party went in,
        on foot, with the surface's monsters (OUTMONST.SAV) as they were."""
        if not self.in_dungeon:
            raise ValueError("the party is not in a dungeon")
        name = O.location_name(self.location)
        self.party.set("location", O.SURFACE)
        self.party.set("x", self.party.get("dng_x"))
        self.party.set("y", self.party.get("dng_y"))
        self.party._put("dng_level", NO_LEVEL)
        self.party._put("balloon", 0)
        self.monsters.data[:256] = self.outmonst.data[:256]
        return [f"The party left {name}."]

    def enter_problem(self, location: int) -> Optional[str]:
        p = O.place(location)
        if not O.is_dungeon(location) or p is None:
            return "only the dungeons can be entered here"
        if self.in_dungeon:
            return "the party is in a dungeon already"
        if self.location != O.SURFACE:
            return "the party is not on the surface"
        if self.party.transport != O.ON_FOOT:
            return "the party must be on foot (X-it first)"
        if location == O.ABYSS and not self.party.has_item(O.CANDLE_USED):
            return "the Abyss opens only once the Bell is rung, the Book read and the Candle lit at its entrance"
        raw = self.game_file(p.file)
        if raw is None or len(raw) < O.DUNGEON_MAP_BYTES:
            return f"{p.file} was not found in the game folder"
        return None

    def enter_dungeon(self, location: int) -> list[str]:
        """E)nter a dungeon the way the game does: the party stands on its entrance and comes out there
        again; the surface's monsters are kept in OUTMONST.SAV, the dungeon's map is copied from its
        .DNG file, and the party starts on the first level at 1, 1 facing east."""
        problem = self.enter_problem(location)
        if problem:
            raise ValueError(problem)
        p = O.place(location)
        self.party.set("dng_x", p.x)
        self.party.set("dng_y", p.y)
        self.outmonst.data[:256] = self.monsters.data[:256]
        for i in range(32):                             # the game empties the table (its kind column)
            self.monsters.data[0x60 + i] = 0
        self.dungeon.data[:O.DUNGEON_MAP_BYTES] = self.game_file(p.file)[:O.DUNGEON_MAP_BYTES]
        self.party.set("location", location)
        self.party.set("dng_level", 0)
        self.party.set("x", O.DUNGEON_START[0])
        self.party.set("y", O.DUNGEON_START[1])
        self.party.set("orientation", O.FACING_EAST)
        self.party._put("balloon", 0)
        return [f"The party entered {p.name}."]

    # -- checks ---------------------------------------------------------------------------------------
    def warnings(self) -> list[str]:
        """What looks wrong with the save as a whole (each character has its own warnings)."""
        party = self.party
        if not party.started():
            return []
        w = list(party.warnings())
        if self.in_dungeon:
            if self.dungeon.is_blank():
                w.append(f"{DUNGEON_FILE} is empty, though the party is in a dungeon.")
            else:
                level = party.get("dng_level")
                x, y = self.position
                ok, why = self.check_dungeon_move(level, x, y)
                if not ok:
                    w.append(f"The party is where it could not be in the dungeon: {why}.")
            ok, why = self._check_return()
            if not ok:
                w.append(f"The party would come out of the dungeon where it could not be: {why}.")
        elif party.location == O.SURFACE:
            if self.world is None:
                w.append(self.map_problem)
            else:
                ok, why = self.check_move(*self.position)
                if not ok:
                    w.append(f"The party is where it could not be: {why}.")
        for m in self.surface.monsters():
            if m.slot < CREATURE_SLOTS and m.is_vehicle:
                w.append(f"A {m.name.lower()} is in creature slot {m.slot}: the game keeps ships, horses and the "
                         "balloon in slots 8-31.")
            elif m.slot >= CREATURE_SLOTS and not m.is_vehicle:
                w.append(f"{O.a_name(m.kind)[0].upper()}{O.a_name(m.kind)[1:]} is in object slot {m.slot}: the "
                         "game keeps creatures in slots 0-7.")
        return w

    def _check_return(self) -> tuple[bool, str]:
        x, y = self.party.get("dng_x"), self.party.get("dng_y")
        tile = self.tile_at(x, y)
        if tile is None:
            return True, ""
        return O.can_stand(tile, O.ON_FOOT)

    # -- backups -----------------------------------------------------------------------------------
    @property
    def backup_root(self) -> str:
        return os.path.join(self.root, BACKUP_DIR_NAME)

    def backup(self) -> str:
        """Copy every save file in the save folder into a new backup folder."""
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(self.backup_root, stamp)
        n = 1
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(self.backup_root, f"{stamp}-{n}")
        os.makedirs(dest)
        names = save_files(self.root)
        for name in names:
            shutil.copy2(os.path.join(self.root, name), os.path.join(dest, name))
        with open(os.path.join(dest, MANIFEST), "w", encoding="utf-8") as fh:
            fh.write("".join(f"{name}\n" for name in names))
        self._prune_backups()
        return dest

    def _prune_backups(self):
        for old in self.list_backups()[KEEP_BACKUPS:]:
            shutil.rmtree(old, ignore_errors=True)

    def list_backups(self) -> list[str]:
        """Backup folders, newest first."""
        try:
            entries = [os.path.join(self.backup_root, e) for e in os.listdir(self.backup_root)]
        except OSError:
            return []
        return sorted((e for e in entries if os.path.isdir(e)), reverse=True)

    def restore(self, backup_dir: str):
        """Put a backup back (after backing up the current files). Save files written since the backup was
        made are removed, so the game loads the state of that moment (a backup made before the game ever
        saved holds no files: restoring it goes back to the game folder's)."""
        full = os.path.isfile(os.path.join(backup_dir, MANIFEST))
        names = save_files(backup_dir)
        if not names and not full:
            raise OSError(f"{backup_dir} holds no Ultima IV save files")
        files = {}
        for name in names:
            with open(os.path.join(backup_dir, name), "rb") as fh:
                files[name] = fh.read()
            check_file(name, files[name])           # refuse anything that is not a save
        self.backup()
        for name, data in files.items():
            _atomic_write(find_ci(self.root, name) or os.path.join(self.root, name), data)
        if full:
            keep = {n.upper() for n in files}
            for name in save_files(self.root):
                if name.upper() not in keep:
                    os.remove(os.path.join(self.root, name))
        self.reload()

    # -- saving ------------------------------------------------------------------------------------
    def save(self, make_backup: bool = True) -> Optional[str]:
        """Write every changed file. Returns the backup folder, if one was made."""
        writes = self.pending()
        for name, data in writes:                   # re-read what is about to be written
            check_file(name, data)
            if LOADERS[name.upper()](data, name).to_bytes() != data:
                raise RuntimeError(f"internal error: {name} does not read back identically")
        if not writes:
            return None
        backup = self.backup() if make_backup else None
        for name, data in writes:
            _atomic_write(find_ci(self.root, name) or os.path.join(self.root, name), data)
        self.reload()
        return backup


__all__ = ["SaveGame", "Entry", "Place", "find_save_root", "is_save_root", "save_files", "check_file",
           "dungeon_kind"]
