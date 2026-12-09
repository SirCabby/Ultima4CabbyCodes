"""What the editor reads from the player's own copy of Ultima IV.

WORLD.MAP    the surface: 256 x 256 tiles (world.WorldMap). The game never changes it.
SHAPES.EGA   the pictures: 256 tiles of 16 x 16 pixels, 4 bits a pixel (the 16 EGA colours),
             128 bytes each, row by row, the left pixel of each pair in the high four bits.
AVATAR.EXE   the game, packed with EXEPACK. Its tables (names, places, moongates, the class
             rules) are what objects.py copies; the tests unpack it and read them from here.
TITLE.EXE    the title program, which makes a new game; the tests read its starting squares.
PARTY.NEW    the eight characters a new game starts with.
*.DNG        the dungeons: their first 512 bytes are the eight levels' maps.

The game folder also holds a PARTY.SAV, MONSTERS.SAV, OUTMONST.SAV and DNGMAP.SAV: the state
before any game was started, which GOG's cloud_saves folder covers once the game saves.

Without these the editor still works: the map is then not drawn and moves are not checked.
"""

from __future__ import annotations

import glob
import os
import struct
from typing import Optional

from . import objects as O
from .world import WorldMap

EXE_NAME = "AVATAR.EXE"
TITLE_NAME = "TITLE.EXE"
SHAPES_NAME = "SHAPES.EGA"
WORLD_NAME = "WORLD.MAP"
PARTY_NEW_NAME = "PARTY.NEW"
SHAPE_BYTES = 128
DS_BASE = 0xF0D0                # AVATAR.EXE's data segment in the unpacked image


def find_ci(folder: Optional[str], name: str) -> Optional[str]:
    """Path of ``name`` inside ``folder`` regardless of letter case (DOS names), or None."""
    if not folder:
        return None
    exact = os.path.join(folder, name)
    if os.path.exists(exact):
        return exact
    try:
        entries = os.listdir(folder)
    except OSError:
        return None
    low = name.lower()
    for e in entries:
        if e.lower() == low:
            return os.path.join(folder, e)
    return None


def is_game_dir(path: Optional[str]) -> bool:
    """True for a folder holding Ultima IV (the game program and the map of the surface)."""
    if not path or not os.path.isdir(path):
        return False
    return find_ci(path, EXE_NAME) is not None and find_ci(path, WORLD_NAME) is not None


def probe_path(path: Optional[str]) -> Optional[str]:
    """The Ultima IV folder for ``path``: that folder, the folder of a file in it, the game folder
    above a save folder (GOG's cloud_saves), or above an editor installed inside it."""
    if not path:
        return None
    path = os.path.abspath(path)
    if os.path.isfile(path):
        path = os.path.dirname(path)
    for cand in (path, os.path.dirname(path), os.path.dirname(os.path.dirname(path))):
        if is_game_dir(cand):
            return cand
    return None


def install_globs() -> list[str]:
    """Usual places for a GOG copy of Ultima IV (Heroic, Galaxy, the offline installer)."""
    home = os.path.expanduser("~")
    names = ("Ultima 4*", "Ultima IV*", "Ultima4*")
    out = []
    for name in names:
        out += [os.path.join(home, "Games", "Heroic", name),
                os.path.join(home, "Games", name),
                os.path.join(home, "GOG Games", name),
                f"C:/GOG Games/{name}",
                f"C:/Program Files (x86)/GOG Galaxy/Games/{name}",
                f"C:/Program Files/GOG Galaxy/Games/{name}"]
    return out


def discover(search_from: Optional[str] = None) -> Optional[str]:
    if search_from:
        found = probe_path(search_from)
        if found:
            return found
    for pat in install_globs():
        for cand in sorted(glob.glob(pat)):
            if is_game_dir(cand):
                return cand
    return None


def decode_shapes(raw: bytes) -> list[bytes]:
    """SHAPES.EGA as one 256-byte list of colour numbers (0-15) per tile, row by row."""
    out = []
    for i in range(len(raw) // SHAPE_BYTES):
        rec = raw[i * SHAPE_BYTES:(i + 1) * SHAPE_BYTES]
        px = bytearray(256)
        for j, b in enumerate(rec):
            px[2 * j] = b >> 4
            px[2 * j + 1] = b & 15
        out.append(bytes(px))
    return out


# -- EXEPACK -------------------------------------------------------------------------------------
def _exepack_unpack(img: bytes, seg: int) -> bytes:
    """Undo EXEPACK for the 18-byte header at ``seg`` of the load image: the packed bytes are read
    backwards from the end, as runs (0xB0: one byte repeated) and copies (0xB2), the last with bit 0."""
    _ip, _cs, _mem, _size, _sp, _ss, dest_len, skip_len = struct.unpack_from("<8H", img, seg)
    buf = bytearray(max(dest_len * 16, seg))
    buf[:seg] = img[:seg]
    src = (seg // 16 - skip_len) * 16 + 15
    n = 0
    while n < 16 and buf[src] == 0xFF:      # padding after the last command
        src -= 1
        n += 1
    dst = dest_len * 16 - 1
    while True:
        cmd = buf[src]
        length = buf[src - 2] | buf[src - 1] << 8
        src -= 3
        if cmd & 0xFE == 0xB0:
            fill = buf[src]
            src -= 1
            buf[dst - length + 1:dst + 1] = bytes([fill]) * length
            dst -= length
        elif cmd & 0xFE == 0xB2:
            buf[dst - length + 1:dst + 1] = buf[src - length + 1:src + 1]
            dst -= length
            src -= length
        else:
            raise ValueError(f"not EXEPACK data (command {cmd:#04x})")
        if cmd & 1:
            break
        if src < 0 or dst < 0:
            raise ValueError("EXEPACK data runs past the start")
    return bytes(buf[:dest_len * 16])


def unpack_exe(raw: bytes) -> bytes:
    """The load image of an MZ program, unpacked when it is EXEPACKed (as AVATAR.EXE is)."""
    if raw[:2] not in (b"MZ", b"ZM") or len(raw) < 0x40:
        raise ValueError("not a DOS program")
    img = raw[struct.unpack_from("<H", raw, 8)[0] * 16:]
    pos = img.find(b"RB")
    while pos >= 0:
        seg = pos - 16
        if seg >= 0 and seg % 16 == 0:
            try:
                return _exepack_unpack(img, seg)
            except (ValueError, IndexError, struct.error):
                pass
        pos = img.find(b"RB", pos + 1)
    return img


class AvatarImage:
    """AVATAR.EXE unpacked; DS addresses as the game uses them."""

    def __init__(self, raw: bytes):
        self.image = unpack_exe(raw)
        if len(self.image) < DS_BASE + 0x9000:        # the data runs up to DS:9140
            raise ValueError(f"{EXE_NAME} is too short to be the game")

    def at(self, addr: int, n: int) -> bytes:
        return self.image[DS_BASE + addr:DS_BASE + addr + n]

    def word(self, addr: int) -> int:
        return int.from_bytes(self.at(addr, 2), "little")

    def cstr(self, addr: int, limit: int = 80) -> str:
        return self.at(addr, limit).split(b"\0")[0].decode("latin-1")

    def string(self, i: int) -> str:
        """Entry ``i`` of the game's table of words (DS:1E98)."""
        return self.cstr(self.word(O.STRING_TABLE + 2 * i))

    def strings(self, first: int, count: int) -> list[str]:
        return [self.string(first + i) for i in range(count)]

    def looks_right(self) -> bool:
        try:
            return self.string(O.STRINGS_WEAPONS) == "Hands" and self.string(O.STRINGS_CLASSES) == "Mage"
        except (UnicodeDecodeError, IndexError):
            return False

    def masks(self) -> tuple[list[int], list[int]]:
        return (list(self.at(O.WEAPON_MASK_OFFSET, len(O.WEAPONS))),
                list(self.at(O.ARMOUR_MASK_OFFSET, len(O.ARMOUR))))

    def gates(self) -> list[tuple[int, int]]:
        return list(zip(self.at(O.GATE_X_TABLE, O.MOON_PHASES), self.at(O.GATE_Y_TABLE, O.MOON_PHASES)))

    def place_squares(self) -> list[tuple[int, int]]:
        n = len(O.PLACES)
        return list(zip(self.at(O.PLACE_X_TABLE, n), self.at(O.PLACE_Y_TABLE, n)))

    def town_file(self, location: int) -> str:
        return self.cstr(self.word(O.ULT_NAME_TABLE + 2 * location))

    def dungeon_file(self, location: int) -> str:
        return self.cstr(self.word(O.DNG_NAME_TABLE + 2 * location))

    def walkable(self) -> list[int]:
        raw = self.at(O.WALKABLE_OFFSET, 64)
        return list(raw[:raw.index(0)])

    def karma_offsets(self) -> list[int]:
        """The PARTY.SAV offset of the karma each virtue's companion checks before joining."""
        return [self.word(O.KARMA_POINTERS + 2 * v) - 0x9144 for v in range(len(O.VIRTUES))]


class TitleImage:
    """TITLE.EXE (not packed)."""

    def __init__(self, raw: bytes):
        self.image = unpack_exe(raw)

    def at(self, addr: int, n: int) -> bytes:
        return self.image[O.TITLE_DS + addr:O.TITLE_DS + addr + n]

    def class_starts(self) -> list[tuple[int, int]]:
        n = len(O.CLASSES)
        return list(zip(self.at(O.CLASS_START_X_OFFSET, n), self.at(O.CLASS_START_Y_OFFSET, n)))


class GameData:
    def __init__(self, folder: Optional[str] = None):
        self.folder = folder
        self.tiles: Optional[list[bytes]] = None
        self.world: Optional[WorldMap] = None
        self.problems: list[str] = []
        self._exe: Optional[AvatarImage] = None
        self._exe_read = False
        if folder:
            self._read()

    def _read(self):
        path = find_ci(self.folder, SHAPES_NAME)
        if path:
            raw = self._bytes(path)
            if len(raw) >= O.NUM_TILES * SHAPE_BYTES:
                self.tiles = decode_shapes(raw[:O.NUM_TILES * SHAPE_BYTES])
            else:
                self.problems.append(f"{SHAPES_NAME} is not the size the editor knows; the map is drawn in "
                                     "plain colours.")
        path = find_ci(self.folder, WORLD_NAME)
        if path:
            try:
                self.world = WorldMap(self._bytes(path))
            except ValueError as e:
                self.problems.append(str(e))

    def _bytes(self, path: str) -> bytes:
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError as e:
            self.problems.append(str(e))
            return b""

    @property
    def exe(self) -> Optional[AvatarImage]:
        """AVATAR.EXE, unpacked when first asked for (only the tests and the checks need it)."""
        if not self._exe_read:
            self._exe_read = True
            path = find_ci(self.folder, EXE_NAME)
            if path:
                try:
                    self._exe = AvatarImage(self._bytes(path))
                except ValueError as e:
                    self.problems.append(str(e))
                else:
                    if not self._exe.looks_right():
                        self.problems.append(f"{EXE_NAME} is not the version the editor knows (GOG's).")
        return self._exe

    def title(self) -> Optional[TitleImage]:
        path = find_ci(self.folder, TITLE_NAME)
        return TitleImage(self._bytes(path)) if path else None

    def file_bytes(self, name: str) -> Optional[bytes]:
        """A file of the game folder (PARTY.NEW, DECEIT.DNG, ...), or None."""
        path = find_ci(self.folder, name)
        if not path:
            return None
        raw = self._bytes(path)
        return raw or None

    @classmethod
    def load(cls, path: Optional[str] = None, search_from: Optional[str] = None) -> "GameData":
        folder = probe_path(path) if path else None
        folder = folder or discover(search_from)
        return cls(folder)

    @property
    def has_tiles(self) -> bool:
        return self.tiles is not None

    @property
    def has_map(self) -> bool:
        return self.world is not None

    @property
    def has_game_files(self) -> bool:
        return self.folder is not None

    @property
    def source(self) -> str:
        return self.folder or ""

    def original_path(self, name: str) -> Optional[str]:
        return find_ci(self.folder, name) if self.folder else None
