"""Ultima IV PARTY.SAV (502 bytes): the eight characters and everything the party carries.

    0x000  4 bytes the game does not use              0x1D2  items: one bit each (objects.ITEMS)
    0x004  moves: one more every turn (4 bytes)        0x1D4  x, y: on the surface 0-255; in a dungeon 0-7
    0x008  the eight characters, 39 bytes each         0x1D6  stones, runes: one bit each (1 byte each)
    0x140  food, in hundredths (4 bytes)               0x1D8  how many characters are in the party
    0x144  gold                                        0x1DA  transport: the tile the party is drawn with
    0x146  karma of the eight virtues                  0x1DC  balloon: 1 while it flies (on the surface);
    0x156  torches, gems, keys, sextants                      light left from torches (in a dungeon)
    0x15E  how many of each armour (skin not counted)  0x1DE  Trammel's and Felucca's phases (0-7)
    0x16E  how many of each weapon (hands not counted) 0x1E2  the ship's hull (0-50, 99 with the Wheel)
    0x18E  how many of each reagent                    0x1E4  Lord British's welcome was heard
    0x19E  how many of each spell is mixed             0x1E6  when the party last camped, found reagents,
                                                              meditated, gave to a beggar (turns)
    0x1EE  the surface square the party left for a dungeon (and comes back to)
    0x1F0  facing in a dungeon (0 west, 1 north, 2 east, 3 south); 0x1F2 dungeon level (0xFFFF outside)
    0x1F4  location: 0 the surface, 17-24 the dungeons (the game saves nowhere else)

Every number is 2 bytes, little-endian, unless said otherwise. The game writes PARTY.SAV when the
party Q)uits on the surface or in a dungeon (in a town it says "Not Here!"), and when it enters or
leaves a dungeon. TITLE.EXE's Initiate New Game makes it from PARTY.NEW.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import objects as O
from .character import ITEM_LISTS, RECORDS, Record, SaveFormatError

PARTY_BYTES = 0x1F6
MAX_FILE = 0x4000               # anything bigger is not a party file


@dataclass(frozen=True)
class HeaderField:
    key: str
    label: str
    offset: int
    size: int = 2
    maximum: int = 0xFFFF
    group: str = ""
    tip: str = ""

    @property
    def raw_max(self) -> int:
        return (1 << (8 * self.size)) - 1


HEADER: dict[str, HeaderField] = {}


def _h(key, label, offset, **kw):
    HEADER[key] = HeaderField(key, label, offset, **kw)


def stock_key(kind: str, index: int) -> str:
    """The HEADER key of one stock count, e.g. ('weapon', 6) -> 'weapon_sword'."""
    return f"{kind}_{O.slug(STOCK_LISTS[kind][1][index])}"


STOCK_LISTS = {"armour": (0x15E, O.ARMOUR), "weapon": (0x16E, O.WEAPONS), "reagent": (0x18E, O.REAGENTS),
               "mixture": (0x19E, O.SPELLS)}
STOCK_TITLES = {"armour": "Armour", "weapon": "Weapons", "reagent": "Reagents", "mixture": "Mixtures"}
PLURAL = {"armour": "armour", "weapon": "weapons", "reagent": "reagents", "mixture": "mixtures"}
SUPPLIES = [("torches", "Torches", 0x156, "I)gnite lights one in a dungeon: 100 turns of light."),
            ("gems", "Gems", 0x158, "P)eer at a gem shows the map of where the party is."),
            ("keys", "Keys", 0x15A, "U)nlock opens a locked door and uses a key up."),
            ("sextants", "Sextants", 0x15C, "L)ocate shows where the party is (latitude and longitude).")]

_h("unused", "Unused", 0x000, size=4, group="party", tip="Four bytes the game neither reads nor writes.")
_h("moves", "Moves", 0x004, size=4, maximum=O.MOVES_MAX, group="party",
   tip="One more every turn. The camping, reagent, meditation and beggar timers count from it.")
_h("food", "Food (hundredths)", 0x140, size=4, maximum=O.FOOD_MAX, group="supplies",
   tip="The game shows food / 100. Each turn the party eats a hundredth a member; at 0 they starve.")
_h("gold", "Gold", 0x144, maximum=O.GOLD_MAX, group="supplies", tip="Chests and rewards stop adding at 9999.")
for _i, _v in enumerate(O.VIRTUES):
    _h(f"karma_{O.slug(_v)}", f"Karma: {_v}", 0x146 + 2 * _i, maximum=O.KARMA_MAX, group="karma",
       tip="1-99; 0 is partial Avatarhood in this virtue (an eighth).")
for _k, _label, _off, _tip in SUPPLIES:
    _h(_k, _label, _off, maximum=O.COUNT_MAX, group="supplies", tip=_tip)
for _kind, (_base, _names) in STOCK_LISTS.items():
    for _i in range(1 if _kind in ("weapon", "armour") else 0, len(_names)):     # hands and skin are free
        _h(stock_key(_kind, _i), _names[_i], _base + 2 * _i, maximum=O.COUNT_MAX, group=_kind + "s")
_h("items", "Items", 0x1D2, maximum=O.ITEM_BITS, group="quest",
   tip="One bit each: 0x01 Skull, 0x02 Skull destroyed, 0x04 Candle, 0x08 Book, 0x10 Bell, 0x20/0x40/0x80 "
       "the keys of Courage, Love and Truth, 0x100 Horn, 0x200 Wheel, 0x400 Candle lit, 0x800 Book read, "
       "0x1000 Bell rung.")
_h("x", "X", 0x1D4, size=1, maximum=O.MAP_W - 1, group="where",
   tip="Column: on the surface 0-255, in a dungeon 0-7.")
_h("y", "Y", 0x1D5, size=1, maximum=O.MAP_H - 1, group="where", tip="Row: on the surface 0-255, in a dungeon 0-7.")
_h("stones", "Stones", 0x1D6, size=1, maximum=0xFF, group="quest",
   tip="One bit each: 0x01 blue, 0x02 yellow, 0x04 red, 0x08 green, 0x10 orange, 0x20 purple, 0x40 white, "
       "0x80 black.")
_h("runes", "Runes", 0x1D7, size=1, maximum=0xFF, group="quest",
   tip="One bit each, 0x01 Honesty to 0x80 Humility.")
_h("members", "Members", 0x1D8, maximum=O.MEMBERS_MAX, group="party",
   tip="How many of the eight characters are in the party (the first records). 0: no game yet.")
_h("transport", "Transport (tile)", 0x1DA, maximum=0xFF, group="where",
   tip="The tile the party is drawn with: 0x1F on foot, 0x10-0x13 a ship facing west, north, east or south, "
       "0x14/0x15 a horse, 0x18 the balloon.")
_h("balloon", "Balloon flying / torch light", 0x1DC, maximum=O.TORCH_MAX, group="where",
   tip="On the surface 1 while the balloon flies (K)limb), 0 when it has landed (D)escend). In a dungeon the "
       "light left from torches: 100 a torch or Light spell, one less a turn.")
_h("trammel", "Trammel's phase", 0x1DE, maximum=O.MOON_PHASES - 1, group="where",
   tip="0-7. The open moongate is at this phase's square.")
_h("felucca", "Felucca's phase", 0x1E0, maximum=O.MOON_PHASES - 1, group="where",
   tip="0-7. The open moongate leads to this phase's square.")
_h("hull", "Ship's hull", 0x1E2, maximum=O.HULL_WHEEL, group="where",
   tip="Cannon fire and storms take 10 (at 0 the ship sinks). It mends a point now and then up to 50; the "
       "Wheel raises a full hull to 99. B)oarding a different ship makes it 50.")
_h("lb_intro", "Lord British's welcome heard", 0x1E4, maximum=1, group="party",
   tip="1 once Lord British has welcomed the avatar; until then he gives his welcome first.")
_h("last_camp", "Last camp (turn)", 0x1E6, group="party",
   tip="The moves counter when the party last camped.")
_h("last_reagent", "Last reagents found (turn)", 0x1E8, group="party",
   tip="The moves counter (rounded down to 16) when mandrake or nightshade was last found; S)earch finds "
       "them only once in 16 turns.")
_h("last_meditation", "Last meditation (turn)", 0x1EA, group="party",
   tip="The moves counter when the party last meditated at a shrine.")
_h("last_virtue", "Last gift to a beggar (turn / 16)", 0x1EC, group="party",
   tip="Moves / 16 when the party last gave a beggar gold; Compassion grows only once in 16 turns.")
_h("dng_x", "Surface X to return to", 0x1EE, size=1, maximum=O.MAP_W - 1, group="where",
   tip="Where the party stood when it went into a dungeon (or a town); it comes out there.")
_h("dng_y", "Surface Y to return to", 0x1EF, size=1, maximum=O.MAP_H - 1, group="where",
   tip="Where the party stood when it went into a dungeon (or a town); it comes out there.")
_h("orientation", "Facing (dungeon)", 0x1F0, maximum=3, group="where",
   tip="In a dungeon: 0 west, 1 north, 2 east, 3 south.")
_h("dng_level", "Dungeon level", 0x1F2, maximum=0xFFFF, group="where",
   tip="0-7 in a dungeon (level 1-8); 0xFFFF (65535) outside.")
_h("location", "Location", 0x1F4, maximum=len(O.PLACES), group="where",
   tip="0 the surface; 17-24 the dungeons Deceit to the Abyss. The game saves nowhere else.")

NO_LEVEL = 0xFFFF
KARMA_KEYS = [f"karma_{O.slug(v)}" for v in O.VIRTUES]


def _load(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read(MAX_FILE + 1)


class PartyFile:
    """PARTY.SAV: the characters and the party (any tail after 502 bytes is kept)."""

    def __init__(self, raw: bytes, name: str = "PARTY.SAV"):
        if len(raw) < PARTY_BYTES:
            raise SaveFormatError(f"{name} should hold {PARTY_BYTES} bytes; it has {len(raw)}")
        if len(raw) > MAX_FILE:
            raise SaveFormatError(f"{name} is {len(raw)} bytes, far bigger than a party file")
        self.name = name
        self.original = bytes(raw)
        self.data = bytearray(raw)
        self.records = [Record(self, i) for i in range(RECORDS)]

    @classmethod
    def load(cls, path: str, name: str = "PARTY.SAV") -> "PartyFile":
        return cls(_load(path), name)

    # -- fields ------------------------------------------------------------------------------
    def get(self, key: str) -> int:
        f = HEADER[key]
        return int.from_bytes(self.data[f.offset:f.offset + f.size], "little")

    def _put(self, key: str, value: int):
        f = HEADER[key]
        self.data[f.offset:f.offset + f.size] = int(value).to_bytes(f.size, "little")

    def set_raw(self, key: str, value: int):
        f = HEADER[key]
        value = int(value)
        if not 0 <= value <= f.raw_max:
            raise ValueError(f"{f.label} must be between 0 and {f.raw_max}")
        self._put(key, value)

    def set(self, key: str, value: int) -> list[str]:
        """Set a field to a value the game itself could hold; returns what else changed, as sentences."""
        f = HEADER[key]
        value = int(value)
        if not 0 <= value <= f.maximum:
            raise ValueError(f"{f.label} must be between 0 and {f.maximum}")
        if key == "items":
            return self.set_items(value)
        if key in KARMA_KEYS:
            return self.set_karma(KARMA_KEYS.index(key), value)
        if key == "runes":
            return self.set_runes(value)
        problem = self.problem(key, value)
        if problem:
            raise ValueError(problem)
        self._put(key, value)
        if key == "members":
            return self.fit_members()
        return []

    def problem(self, key: str, value: int) -> Optional[str]:
        if key == "hull" and value > O.HULL_FULL and not self.has_item(O.WHEEL):
            return "a hull mends only up to 50; only the Wheel raises it past (to 99)"
        if key == "members":
            if not 1 <= value <= O.MEMBERS_MAX:
                return f"a party has 1 to {O.MEMBERS_MAX} members"
            level = self.avatar.level
            if value > level:
                return (f"a party of {value} needs the avatar at level {value} ({value * 100} maximum hit "
                        f"points); the avatar is level {level}")
        if key == "transport" and value not in O.TRANSPORT_TILES:
            return "the party travels on foot (0x1F), by ship (0x10-0x13), on a horse (0x14, 0x15) or balloon (0x18)"
        if key == "location" and value and value not in O.DUNGEONS:
            return "the game saves only on the surface (0) and in the dungeons (17-24)"
        return None

    def to_bytes(self) -> bytes:
        return bytes(self.data)

    def is_modified(self) -> bool:
        return bytes(self.data) != self.original

    # -- the party -----------------------------------------------------------------------------
    @property
    def members(self) -> int:
        return self.get("members")

    @property
    def avatar(self) -> Record:
        return self.records[0]

    def party(self) -> list[Record]:
        return self.records[:min(self.members, RECORDS)]

    def waiting(self) -> list[Record]:
        """The companions who have not joined, in record order."""
        return self.records[min(self.members, RECORDS):]

    def started(self) -> bool:
        """Has a game been started (Initiate New Game makes the avatar the first member)?"""
        return self.members >= 1

    def companion_town(self, rec: Record) -> Optional[O.Place]:
        """The town where this character joins: the town of their class's virtue."""
        return O.place(5 + rec.cls) if 0 <= rec.cls < len(O.CLASSES) else None

    def join_problem(self, index: int) -> Optional[str]:
        """Why record ``index`` cannot join the party now (the game's own rules), or None."""
        m = self.members
        if not self.started():
            return "no game has been started"
        if index < m:
            return f"{self.records[index].name} is already in the party"
        if m >= O.MEMBERS_MAX:
            return "the party is full"
        rec = self.records[index]
        if rec.cls == self.avatar.cls:
            return f"{rec.name} is a {rec.class_name.lower()}, as the avatar is: 'I cannot join thee.'"
        if (m + 1) * O.HP_STEP > self.avatar.get("max_hp"):
            return (f"a party of {m + 1} needs the avatar at level {m + 1} ({(m + 1) * O.HP_STEP} maximum hit "
                    f"points); the avatar is level {self.avatar.level}: 'Thou art not experienced enough for me "
                    "to join thee.'")
        return None

    def karma_problem(self, index: int) -> Optional[str]:
        """The game's other rule for joining, which the editor only reports: karma 0 or at least 40."""
        rec = self.records[index]
        if not 0 <= rec.cls < len(O.VIRTUES):
            return None
        k = self.karma(rec.cls)
        if 0 < k < O.KARMA_JOIN:
            return (f"in the game {rec.name} joins only while {O.VIRTUES[rec.cls]} is 0 or at least "
                    f"{O.KARMA_JOIN} (it is {k}): 'Thou art not {O.VIRTUE_ADJECTIVES[rec.cls]} enough for me "
                    "to join thee.'")
        return None

    def join(self, index: int) -> int:
        """Record ``index`` joins as the game does it: it swaps places with the first record outside the
        party, and the party grows by one. Returns the new index."""
        problem = self.join_problem(index)
        if problem:
            raise ValueError(problem)
        m = self.members
        a, b = self.records[index], self.records[m]
        ra, rb = a.raw(), b.raw()
        a.put_raw(rb)
        b.put_raw(ra)
        self._put("members", m + 1)
        return m

    def leave(self, index: int) -> int:
        """A companion leaves (not something the game does, but a party it could have: they wait to join
        again). The others keep their order. Returns the companion's new index."""
        m = self.members
        if index == 0:
            raise ValueError("the avatar leads the party and cannot leave it")
        if not 1 <= index < m:
            raise ValueError("only a member can leave the party")
        raws = [r.raw() for r in self.records[:m]]
        leaving = raws.pop(index)
        for i, raw in enumerate(raws + [leaving]):
            self.records[i].put_raw(raw)
        self._put("members", m - 1)
        return m - 1

    def swap(self, i: int, j: int):
        """N)ew order: two members change places. The avatar always leads ('You must lead!')."""
        m = self.members
        if 0 in (i, j):
            raise ValueError(f"{self.avatar.name}, You must lead! (the avatar stays first)")
        if not (1 <= i < m and 1 <= j < m):
            raise ValueError("only members of the party change places")
        a, b = self.records[i], self.records[j]
        ra, rb = a.raw(), b.raw()
        a.put_raw(rb)
        b.put_raw(ra)

    def fit_members(self) -> list[str]:
        """Shrink the party to what the avatar's level allows (the last to join go first)."""
        m = self.members
        top = max(1, self.avatar.level)
        if not 1 <= m <= O.MEMBERS_MAX or m <= top:
            return []
        gone = [r.name for r in self.records[top:m]]
        self._put("members", top)
        return [f"{' and '.join(gone)} left the party: a party of {m} needs the avatar at level {m} ({m * 100} "
                "maximum hit points)."]

    def set_class(self, index: int, cls: int) -> list[str]:
        """Give record ``index`` another class. Each of the eight characters has a different class (the
        game finds a companion by class when they join), so the character who had it gets the old one.
        Arms the new class may not use go back into the stock, and magic points come down to what the
        class regains up to."""
        if not 0 <= cls < len(O.CLASSES):
            raise ValueError(f"the class is 0-{len(O.CLASSES) - 1}")
        rec = self.records[index]
        old = rec.cls
        if cls == old:
            return []
        other = next((r for r in self.records if r.index != index and r.cls == cls), None)
        rec._put("class", cls)
        notes = []
        if other is not None and 0 <= old < len(O.CLASSES):
            other._put("class", old)
            town = self.companion_town(other)
            where = (f" ({'they join' if not other.in_party else 'a companion of that class joins'} in "
                     f"{town.name})") if town and not other.is_avatar else ""
            notes.append(f"{other.name} is now the {O.CLASSES[old].lower()}: each of the eight has a different "
                         f"class{where}.")
            notes += self._fit_class(other)
        notes += self._fit_class(rec)
        return notes

    def _fit_class(self, rec: Record) -> list[str]:
        notes = []
        for kind in ("weapon", "armour"):
            i = rec.get(kind)
            if i < len(ITEM_LISTS[kind]) and not rec.allowed(kind, i):
                notes += self.unready(rec.index, kind)
        return notes + rec.fit_mp()

    # -- stock and arms ------------------------------------------------------------------------
    def count(self, kind: str, index: int) -> int:
        """How many of a weapon, armour, reagent or mixture the party has (hands and skin: 0)."""
        if kind in ("weapon", "armour") and index == 0:
            return 0
        return self.get(stock_key(kind, index))

    def set_count(self, kind: str, index: int, value: int) -> list[str]:
        if kind in ("weapon", "armour") and index == 0:
            raise ValueError(f"{STOCK_LISTS[kind][1][0]} cannot be counted")
        return self.set(stock_key(kind, index), value)

    def ready(self, index: int, kind: str, item: int) -> list[str]:
        """R)eady a weapon or W)ear armour as the game does: the class must allow it (hands and skin need
        nothing), the party must have one, the old one goes back into the stock (at most 99) and the new
        one comes out of it."""
        names = ITEM_LISTS[kind]
        rec = self.records[index]
        if not 0 <= item < len(names):
            raise ValueError(f"no such {kind}")
        if not rec.allowed(kind, item):
            raise ValueError(f"A {rec.class_name} may NOT use {names[item]}")
        old = rec.get(kind)
        if item == old:
            return []
        if item and self.count(kind, item) == 0:
            raise ValueError(f"None owned: the party has no {names[item]}")
        notes = self._put_back(kind, old)
        if item:
            self._put(stock_key(kind, item), self.count(kind, item) - 1)
        rec._put(kind, item)
        return notes

    def unready(self, index: int, kind: str) -> list[str]:
        """Put a character's weapon (armour) back into the stock; they fight with hands (skin)."""
        rec = self.records[index]
        old = rec.get(kind)
        if not old:
            return []
        notes = self._put_back(kind, old)
        rec._put(kind, 0)
        name = ITEM_LISTS[kind][old] if old < len(ITEM_LISTS[kind]) else f"{kind} {old}"
        why = f": a {rec.class_name.lower()} may not use it" if not rec.allowed(kind, old) else ""
        return [f"{rec.name} put the {name} back into the party's {PLURAL[kind]}{why}."] + notes

    def _put_back(self, kind: str, item: int) -> list[str]:
        if not 0 < item < len(ITEM_LISTS[kind]):
            return []
        have = self.count(kind, item)
        if have >= O.COUNT_MAX:
            return [f"The party already had {O.COUNT_MAX} {ITEM_LISTS[kind][item]}: the one put back is lost "
                    f"(the game keeps at most {O.COUNT_MAX})."]
        self._put(stock_key(kind, item), have + 1)
        return []

    def give_best(self, index: int) -> list[str]:
        """Ready the best weapon and armour the character's class may use, giving the party one of each
        first if it has none."""
        rec = self.records[index]
        notes = []
        for kind in ("weapon", "armour"):
            best = rec.best(kind)
            if rec.get(kind) == best:
                continue
            if best and self.count(kind, best) == 0:
                self._put(stock_key(kind, best), 1)
            notes += self.ready(index, kind, best)
        return notes

    # -- food ------------------------------------------------------------------------------------
    @property
    def food(self) -> int:
        """Food as the game shows it (whole units)."""
        return self.get("food") // 100

    def set_food(self, units: int) -> list[str]:
        """Set the food the game shows, keeping the hundredths."""
        if not 0 <= units <= O.FOOD_MAX // 100:
            raise ValueError(f"food must be between 0 and {O.FOOD_MAX // 100}")
        return self.set("food", min(units * 100 + self.get("food") % 100, O.FOOD_MAX))

    # -- karma, stones, runes and items -----------------------------------------------------------
    def karma(self, virtue: int) -> int:
        return self.get(KARMA_KEYS[virtue])

    def set_karma(self, virtue: int, value: int) -> list[str]:
        """Set a virtue's karma: 1-99, or 0 for partial Avatarhood in it (an eighth). Meditation at the
        virtue's shrine gives that only with its rune, so the rune comes with it."""
        key = KARMA_KEYS[virtue]
        if not 0 <= value <= HEADER[key].maximum:
            raise ValueError(f"{HEADER[key].label} must be between 0 and {HEADER[key].maximum}")
        notes = []
        if value == O.KARMA_EIGHTH and not self.has_bit("runes", 1 << virtue):
            self._put("runes", self.get("runes") | 1 << virtue)
            notes.append(f"Added the rune of {O.VIRTUES[virtue]}: partial Avatarhood is gained with it.")
        self._put(key, value)
        return notes

    def set_eighth(self, virtue: int, on: bool) -> list[str]:
        """Give partial Avatarhood in a virtue (karma 0), or take it away (karma 99, as before the
        meditation)."""
        if on == (self.karma(virtue) == O.KARMA_EIGHTH):
            return []
        return self.set_karma(virtue, O.KARMA_EIGHTH if on else O.KARMA_MAX)

    def set_runes(self, value: int) -> list[str]:
        """Set the rune bits; taking a rune away takes its eighth too (karma 99)."""
        if not 0 <= value <= 0xFF:
            raise ValueError("the runes are one byte")
        notes = []
        for v, virtue in enumerate(O.VIRTUES):
            if not value & 1 << v and self.karma(v) == O.KARMA_EIGHTH:
                self._put(KARMA_KEYS[v], O.KARMA_MAX)
                notes.append(f"Partial Avatarhood in {virtue} taken away too (its karma is 99 again): it needs "
                             "the rune.")
        self._put("runes", value)
        return notes

    def eighths(self) -> list[int]:
        """The virtues in which the avatar has reached partial Avatarhood (karma 0)."""
        return [v for v in range(len(O.VIRTUES)) if self.karma(v) == O.KARMA_EIGHTH]

    def has_bit(self, key: str, bit: int) -> bool:
        return bool(self.get(key) & bit)

    def set_bit(self, key: str, bit: int, on: bool) -> list[str]:
        v = self.get(key)
        return self.set(key, (v | bit) if on else (v & ~bit))

    def has_item(self, bit: int) -> bool:
        return self.has_bit("items", bit)

    def items_problem(self, value: int) -> Optional[str]:
        """Why the game could not have these item bits, or None."""
        if value & ~O.ITEM_BITS:
            return f"unknown item bits {value & ~O.ITEM_BITS:#06x}"
        if value & O.SKULL and value & O.SKULL_DESTROYED:
            return "the Skull of Mondain cannot be carried once it is destroyed"
        names = {b: n for b, n, _ in O.ITEMS}
        prev = None
        for item, used, what in O.ITEM_STEPS:
            if value & used:
                if not value & item:
                    return f"'{what}' needs the {names[item]}"
                if prev and not value & prev[1]:
                    return f"'{what}' needs '{prev[2]}' first"
            prev = (item, used, what)
        return None

    def set_items(self, value: int) -> list[str]:
        problem = self.items_problem(value)
        if problem:
            raise ValueError(problem)
        self._put("items", value)
        if not value & O.WHEEL and self.get("hull") > O.HULL_FULL:
            self._put("hull", O.HULL_FULL)
            return ["The hull lowered to 50: without the Wheel it mends only to 50."]
        return []

    def set_item(self, bit: int, on: bool) -> list[str]:
        """Give or take an item (or a step of the Bell, Book and Candle), keeping the rest in step: a
        step needs its item and the steps before it, and the Skull is either carried or destroyed."""
        v = self.get("items")
        notes = []
        names = {b: n for b, n, _ in O.ITEMS}
        used_bits = [u for _, u, _ in O.ITEM_STEPS]
        if on:
            v |= bit
            if bit == O.SKULL and v & O.SKULL_DESTROYED:
                v &= ~O.SKULL_DESTROYED
                notes.append("The Skull is carried again, so it is no longer destroyed.")
            elif bit == O.SKULL_DESTROYED and v & O.SKULL:
                v &= ~O.SKULL
                notes.append("The Skull is no longer carried: it was cast into the Abyss.")
            if bit in used_bits:
                for item2, used2, what2 in O.ITEM_STEPS[:used_bits.index(bit) + 1]:
                    if not v & item2:
                        v |= item2
                        notes.append(f"Added the {names[item2]}: '{what2}' needs it.")
                    if not v & used2:
                        v |= used2
                        notes.append(f"Also set: '{what2}' (it comes first).")
        else:
            v &= ~bit
            for n, (item, used, _) in enumerate(O.ITEM_STEPS):
                if bit in (item, used):
                    for _, used2, what2 in O.ITEM_STEPS[n:]:
                        if v & used2:
                            v &= ~used2
                            notes.append(f"Also cleared: '{what2}' (it needs what was taken away).")
                    break
        return notes + self.set_items(v)

    def skull_state(self) -> int:
        """0 not found, 1 carried, 2 destroyed (O.SKULL_STATES)."""
        if self.has_item(O.SKULL_DESTROYED):
            return 2
        return 1 if self.has_item(O.SKULL) else 0

    def set_skull_state(self, state: int) -> list[str]:
        v = self.get("items") & ~(O.SKULL | O.SKULL_DESTROYED)
        return self.set_items(v | (0, O.SKULL, O.SKULL_DESTROYED)[state])

    # -- where -----------------------------------------------------------------------------------
    @property
    def location(self) -> int:
        return self.get("location")

    @property
    def transport(self) -> int:
        return self.get("transport")

    @property
    def flying(self) -> bool:
        return self.transport == O.TILE_BALLOON and self.location == O.SURFACE and self.get("balloon") == 1

    def phases(self) -> tuple[int, int]:
        return self.get("trammel"), self.get("felucca")

    # -- validation -------------------------------------------------------------------------------
    def warnings(self) -> list[str]:
        """What in this file the game could not have made (positions are checked with the map, by
        SaveGame)."""
        w = []
        m = self.members
        if not self.started():
            return w
        if m > O.MEMBERS_MAX:
            w.append(f"The party has {m} members; there are only {O.MEMBERS_MAX} characters.")
            return w
        classes = [r.cls for r in self.records]
        twice = sorted({O.CLASSES[c] if 0 <= c < len(O.CLASSES) else str(c) for c in classes
                        if classes.count(c) > 1})
        if twice:
            w.append(f"More than one character is a {' and a '.join(twice).lower()}: the game finds a companion "
                     "by class when they join, so each of the eight must have a different one.")
        if m > max(1, self.avatar.level):
            w.append(f"A party of {m} needs the avatar at level {m}; the avatar is level {self.avatar.level}.")
        problem = self.items_problem(self.get("items"))
        if problem:
            w.append(f"Items: {problem}.")
        runeless = [O.VIRTUES[v] for v in self.eighths() if not self.has_bit("runes", 1 << v)]
        if runeless:
            w.append(f"Partial Avatarhood without the rune: {', '.join(runeless)}.")
        if self.get("hull") > O.HULL_FULL and not self.has_item(O.WHEEL):
            w.append("The hull is above 50 without the Wheel.")
        if self.get("hull") > O.HULL_WHEEL:
            w.append("The hull is above 99.")
        loc = self.location
        if loc and loc not in O.DUNGEONS:
            w.append(f"The party is in {O.location_name(loc)}, where the game never saves.")
        if self.transport not in O.TRANSPORT_TILES:
            w.append(f"The transport {self.transport:#04x} is none the game knows.")
        elif loc in O.DUNGEONS and self.transport != O.ON_FOOT:
            w.append("The party is in a dungeon, but not on foot.")
        if loc == O.SURFACE and self.get("balloon") > 1:
            w.append(f"The balloon field is {self.get('balloon')} on the surface (0 landed, 1 flying).")
        if loc == O.SURFACE and self.get("balloon") == 1 and self.transport != O.TILE_BALLOON:
            w.append("The balloon is flying, but the party is not in it.")
        if any(self.get(k) > O.MOON_PHASES - 1 for k in ("trammel", "felucca")):
            w.append("A moon's phase is above 7.")
        if self.get("food") > O.FOOD_MAX:
            w.append("Food is above 9999.")
        bad = [HEADER[k].label for k in HEADER if HEADER[k].group in ("supplies", "armours", "weapons",
                                                                         "reagents", "mixtures", "karma")
               and self.get(k) > HEADER[k].maximum]
        if bad:
            w.append(f"Above the most the game holds: {', '.join(bad)}.")
        return w
