"""Ultima IV character records.

PARTY.SAV holds all eight characters, 39 bytes each from offset 8: the avatar first, then the
companions. The first `members` records are the party in its marching order; the rest wait in
their towns until they join. Numbers are little-endian. No checksum, no encryption. The layout
(AVATAR.EXE keeps record i at DS:914C + 39 i):

    0x00  hit points                  0x10  weapon readied (0-15)
    0x02  maximum hit points          0x12  armour worn (0-7)
    0x04  experience                  0x14  name, NUL-terminated (16 bytes; TITLE takes 11)
    0x06  strength                    0x24  sex: 0x0B male, 0x0C female (the signs the game draws)
    0x08  dexterity                   0x25  class: 0 mage ... 7 shepherd
    0x0A  intelligence                0x26  status: G(ood) P(oisoned) S(leeping) D(ead)
    0x0C  magic points
    0x0E  two bytes the game does not use (PARTY.NEW leaves odd values there; they are kept)

What is readied and worn is not counted in the party's stock: R)eady and W)ear put the old item
back (one more, at most 99) and take the new one out (one less).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import objects as O

RECORD_SIZE = 39
RECORDS_AT = 0x08
RECORDS = 8
NAME_OFF = 0x14
NAME_FIELD = 16                 # up to 15 characters and the NUL
NAME_LEN = O.NAME_MAX
NAME_CHARS = "".join(chr(c) for c in range(0x20, 0x7F))     # what TITLE.EXE accepts


class SaveFormatError(ValueError):
    pass


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    offset: int
    size: int = 2
    maximum: int = 0xFFFF       # largest value the editor writes
    choices: tuple = ()         # a field that holds one of these values only
    group: str = ""
    tip: str = ""

    @property
    def raw_max(self) -> int:
        """Largest value the field's bytes can hold."""
        return (1 << (8 * self.size)) - 1


FIELDS: dict[str, Field] = {}


def _f(key, label, offset, **kw) -> Field:
    f = Field(key, label, offset, **kw)
    FIELDS[key] = f
    return f


_f("hp", "Hit points", 0x00, maximum=O.HP_GAME_MAX, group="character",
   tip="At 0 the character dies. Healing stops at the maximum, never past it.")
_f("max_hp", "Maximum hit points", 0x02, maximum=O.HP_GAME_MAX, group="character", tip=O.HP_NOTE)
_f("xp", "Experience", 0x04, maximum=O.XP_MAX, group="character",
   tip="Kills add to it, up to 9999. Lord British raises the level when it reaches 100, 200, 400, 800, "
       "1600, 3200 and 6400.")
_f("str", "Strength", 0x06, maximum=O.ATTR_MAX, group="character",
   tip="Adds to the damage of every blow. At most 50.")
_f("dex", "Dexterity", 0x08, maximum=O.ATTR_MAX, group="character",
   tip="Decides who hits and who is hit. At most 50.")
_f("int", "Intelligence", 0x0A, maximum=O.ATTR_MAX, group="character",
   tip="Decides how many magic points the class regains up to. At most 50.")
_f("mp", "Magic points", 0x0C, maximum=O.MP_MAX, group="character",
   tip="Spells use them up; they come back a point a turn up to what the class and intelligence allow.")
_f("unused", "Unused", 0x0E, group="character",
   tip="Two bytes the game neither reads nor writes; PARTY.NEW leaves 1 for Julia and 6 for Katrina.")
_f("weapon", "Weapon readied", 0x10, maximum=len(O.WEAPONS) - 1, group="equipment",
   tip="0 is hands. Not counted in the party's weapons: R)eady puts the old one back and takes the new.")
_f("armour", "Armour worn", 0x12, maximum=len(O.ARMOUR) - 1, group="equipment",
   tip="0 is skin. Not counted in the party's armour: W)ear puts the old one back and takes the new.")
_f("sex", "Sex", 0x24, size=1, maximum=0xFF, choices=tuple(O.SEXES), group="character",
   tip="0x0B (male) or 0x0C (female): the signs the game draws.")
_f("class", "Class", 0x25, size=1, maximum=len(O.CLASSES) - 1, group="character",
   tip="Each of the eight characters has a different class, and the game finds a companion by class when "
       "they join; changing one swaps classes with the character who had it.")
_f("status", "Status", 0x26, size=1, maximum=0xFF, choices=tuple(O.STATUSES), group="character",
   tip="G(ood), P(oisoned: 2 damage a turn), S(leeping: wakes 1 time in 8) or D(ead: 0 hit points).")

CHOICE_NAMES = {"sex": O.SEXES, "status": O.STATUSES, "class": dict(enumerate(O.CLASSES))}
ITEM_LISTS = {"weapon": O.WEAPONS, "armour": O.ARMOUR}
MASKS = {"weapon": O.WEAPON_MASKS, "armour": O.ARMOUR_MASKS}


class Record:
    """One character record inside a PARTY.SAV image (a view: what is set here goes straight into the
    file's bytes). The owner (a PartyFile) holds .data and .original, and decides what depends on the
    whole party: class swaps and the party's size."""

    def __init__(self, owner, index: int):
        self.owner = owner
        self.index = index
        self.base = RECORDS_AT + index * RECORD_SIZE
        self.where = f"PARTY.SAV record {index + 1}"

    # -- raw access ------------------------------------------------------------------------
    def raw(self) -> bytes:
        return bytes(self.owner.data[self.base:self.base + RECORD_SIZE])

    def original_raw(self) -> bytes:
        return bytes(self.owner.original[self.base:self.base + RECORD_SIZE])

    def put_raw(self, raw: bytes):
        if len(raw) != RECORD_SIZE:
            raise ValueError(f"a character record is {RECORD_SIZE} bytes")
        self.owner.data[self.base:self.base + RECORD_SIZE] = raw

    def is_modified(self) -> bool:
        return self.raw() != self.original_raw()

    def byte(self, offset: int) -> int:
        return self.owner.data[self.base + offset]

    def get(self, key: str) -> int:
        f = FIELDS[key]
        return int.from_bytes(self.owner.data[self.base + f.offset:self.base + f.offset + f.size], "little")

    def _put(self, key: str, value: int):
        f = FIELDS[key]
        self.owner.data[self.base + f.offset:self.base + f.offset + f.size] = int(value).to_bytes(f.size, "little")

    def set_raw(self, key: str, value: int):
        """Write a field exactly as given (anything its bytes can hold), with no side effects."""
        f = FIELDS[key]
        value = int(value)
        if not 0 <= value <= f.raw_max:
            raise ValueError(f"{f.label} must be between 0 and {f.raw_max}")
        self._put(key, value)

    def set(self, key: str, value: int) -> list[str]:
        """Set a field to a value the game itself could hold, and keep what depends on it in step:
        lowering the experience lowers maximum hit points to what is left (and the avatar's party to
        what that allows), lowering the maximum lowers hit points, lowering intelligence lowers magic
        points, and a death takes the hit points. Returns what else changed, as sentences."""
        f = FIELDS[key]
        value = int(value)
        if f.choices:
            if value not in f.choices:
                names = CHOICE_NAMES[key]
                raise ValueError(f"{f.label} is one of: " + ", ".join(f"{names[c]} ({c:#04x})" for c in f.choices))
        elif not 0 <= value <= f.maximum:
            raise ValueError(f"{f.label} must be between 0 and {f.maximum}")
        if key == "class":
            return self.owner.set_class(self.index, value)
        problem = self.problem(key, value)
        if problem:
            raise ValueError(problem)
        self._put(key, value)
        notes = []
        if key == "xp":
            notes += self._fit_max_hp()
        elif key == "max_hp":
            notes += self._fit_hp() + self.owner.fit_members()
        elif key == "int":
            notes += self.fit_mp()
        elif key == "status" and value == O.DEAD and self.get("hp"):
            self._put("hp", 0)
            notes.append("Hit points set to 0: the dead have none.")
        return notes

    def problem(self, key: str, value: int) -> Optional[str]:
        """Why the game could not hold this value here, or None if it could."""
        if key == "max_hp":
            return self.max_hp_problem(value)
        if key == "hp":
            if value > self.get("max_hp"):
                return f"hit points can be at most the maximum, {self.get('max_hp')} (healing stops there)"
            if value and self.get("status") == O.DEAD:
                return "a dead character has no hit points: change the status (or Heal) first"
        if key == "mp" and value > self.max_mp():
            return (f"magic points come back only up to {self.max_mp()} for a {self.class_name.lower()} with "
                    f"{self.get('int')} intelligence ({O.MP_RULES[self.cls]})")
        if key in MASKS and not self.allowed(key, value):
            return f"a {self.class_name.lower()} may not use {ITEM_LISTS[key][value]} (the game says 'NOT use')"
        return None

    # -- choices -------------------------------------------------------------------------------
    def choice_name(self, key: str) -> str:
        v = self.get(key)
        names = CHOICE_NAMES[key]
        return names.get(v, f"{v:#04x}") if isinstance(names, dict) else names[v]

    @property
    def cls(self) -> int:
        return self.get("class")

    @property
    def class_name(self) -> str:
        c = self.cls
        return O.CLASSES[c] if 0 <= c < len(O.CLASSES) else f"Class {c}"

    @property
    def is_avatar(self) -> bool:
        return self.index == 0

    @property
    def in_party(self) -> bool:
        return self.index < self.owner.members

    def alive(self) -> bool:
        return self.get("status") != O.DEAD

    # -- name --------------------------------------------------------------------------------
    @property
    def name(self) -> str:
        raw = bytes(self.owner.data[self.base + NAME_OFF:self.base + NAME_OFF + NAME_FIELD])
        return raw.split(b"\0")[0].decode("latin-1")

    @name.setter
    def name(self, value: str):
        value = value.strip()
        if not value:
            raise ValueError("the name cannot be empty")
        if len(value) > NAME_LEN:
            raise ValueError(f"the name can be at most {NAME_LEN} characters (the most the game takes)")
        bad = sorted(set(c for c in value if c not in NAME_CHARS))
        if bad:
            raise ValueError(f"the name cannot hold {''.join(bad)!r}: use letters, digits, spaces and "
                             "punctuation")
        enc = value.encode("ascii")
        start = self.base + NAME_OFF
        cur = bytes(self.owner.data[start:start + NAME_FIELD])
        new = bytearray(cur)
        new[:len(enc)] = enc
        new[len(enc)] = 0
        if len(enc) < len(cur.split(b"\0")[0]):         # no old letters may show through
            new[len(enc):] = bytes(NAME_FIELD - len(enc))
        self.owner.data[start:start + NAME_FIELD] = new

    # -- arms --------------------------------------------------------------------------------------
    def allowed(self, kind: str, index: int) -> bool:
        """May this character's class ready (wear) it? Hands and skin always."""
        return index == 0 or O.may_use(MASKS[kind], index, self.cls)

    def best(self, kind: str) -> int:
        """The best weapon (armour) the class may use: the last one its mask allows."""
        return max(i for i in range(len(ITEM_LISTS[kind])) if self.allowed(kind, i))

    # -- levels, hit points and magic -------------------------------------------------------------
    @property
    def level(self) -> int:
        """The level the game shows (Z)tats 'LV:'): maximum hit points / 100."""
        return self.get("max_hp") // O.HP_STEP

    def xp_level(self) -> int:
        """The level Lord British raises this character to."""
        return O.level_for_xp(self.get("xp"))

    def max_hp_top(self) -> int:
        return O.max_hp_top(self.get("xp"))

    def max_hp_floor(self) -> int:
        """The least maximum hit points: 100, and for the avatar 100 a member of the party (a companion
        joins only while the party is smaller than the avatar's level)."""
        return max(O.HP_MIN, self.owner.members * O.HP_STEP) if self.is_avatar else O.HP_MIN

    def max_hp_problem(self, value: int) -> Optional[str]:
        """Why the game could not give this character these maximum hit points, or None if it could."""
        if not O.is_game_max_hp(value):
            return (f"maximum hit points are the level × 100: 100, 200, ... {O.HP_GAME_MAX}; {value} cannot "
                    "come about in the game")
        top = self.max_hp_top()
        if value > top:
            return (f"maximum hit points can be at most {top} with {self.get('xp')} experience (Lord British "
                    f"gives level {top // 100 + 1} at {O.LEVEL_XP[top // 100]})"
                    if top < O.HP_GAME_MAX else f"maximum hit points can be at most {top}")
        floor = self.max_hp_floor()
        if value < floor:
            return (f"the avatar leads a party of {self.owner.members}, so needs at least {floor} maximum hit "
                    f"points (level {floor // 100}); let companions leave first")
        return None

    def set_level(self, level: int) -> list[str]:
        """Make the character level ``level`` (maximum hit points level × 100), as Lord British would: the
        experience comes up to the least that level needs, if it is lower."""
        if not 1 <= level <= O.LEVEL_MAX:
            raise ValueError(f"the level is 1-{O.LEVEL_MAX}")
        value = level * O.HP_STEP
        if value < self.max_hp_floor():
            raise ValueError(self.max_hp_problem(value))
        notes = []
        need = O.LEVEL_XP[level - 1]
        if self.get("xp") < need:
            self._put("xp", need)
            notes.append(f"Experience raised to {need}, the least for level {level}.")
        return notes + self.set("max_hp", value)

    def nearest_max_hp(self, value: int) -> int:
        """The maximum the game allows this character that is nearest to ``value``."""
        steps = int(value / O.HP_STEP + 0.5)
        return min(max(steps * O.HP_STEP, self.max_hp_floor(), O.HP_MIN), max(self.max_hp_top(),
                                                                              self.max_hp_floor()))

    def _fit_max_hp(self) -> list[str]:
        """Lower maximum hit points to what the experience allows, and hit points with them."""
        top = self.max_hp_top()
        if self.get("max_hp") <= top:
            return []
        self._put("max_hp", top)
        notes = [f"Maximum hit points lowered to {top}, the most with {self.get('xp')} experience."]
        return notes + self._fit_hp() + self.owner.fit_members()

    def _fit_hp(self) -> list[str]:
        top = self.get("max_hp")
        if self.get("hp") <= top:
            return []
        self._put("hp", top)
        return [f"Hit points lowered to {top}, the maximum."]

    def max_mp(self) -> int:
        return O.max_mp(self.cls, self.get("int"))

    def fit_mp(self) -> list[str]:
        top = self.max_mp()
        if self.get("mp") <= top:
            return []
        self._put("mp", top)
        return [f"{self.name}'s magic points lowered to {top}, the most for a {self.class_name.lower()} with "
                f"{self.get('int')} intelligence."]

    def heal(self) -> None:
        """What Lord British does for the party: life, good health and every hit point."""
        self._put("status", O.GOOD)
        self._put("hp", self.get("max_hp"))

    # -- validation --------------------------------------------------------------------------------
    def looks_valid(self) -> bool:
        """Does this look like an Ultima IV character?"""
        name = bytes(self.owner.data[self.base + NAME_OFF:self.base + NAME_OFF + NAME_FIELD]).split(b"\0")
        return (len(name) > 1 and all(32 <= c < 127 for c in name[0])
                and self.get("sex") in O.SEXES and self.get("status") in O.STATUSES
                and 0 <= self.cls < len(O.CLASSES)
                and self.get("weapon") < len(O.WEAPONS) and self.get("armour") < len(O.ARMOUR))

    def warnings(self) -> list[str]:
        w = []
        if not self.name:
            w.append("The name is empty.")
        if not 0 <= self.cls < len(O.CLASSES):
            w.append(f"The class is {self.cls}, which is none of the eight.")
        if self.get("sex") not in O.SEXES:
            w.append(f"The sex is {self.get('sex'):#04x}, which is neither 0x0B nor 0x0C.")
        if self.get("status") not in O.STATUSES:
            w.append(f"The status is {self.get('status'):#04x}, which is none of G, P, S and D.")
        for kind, names in ITEM_LISTS.items():
            i = self.get(kind)
            if i >= len(names):
                w.append(f"{FIELDS[kind].label} is {i}, which is not a known {kind}.")
            elif 0 <= self.cls < len(O.CLASSES) and not self.allowed(kind, i):
                w.append(f"{FIELDS[kind].label}: {names[i]}, which a {self.class_name.lower()} may not use.")
        if self.get("hp") > self.get("max_hp"):
            w.append("Hit points are above the maximum.")
        if self.get("status") == O.DEAD and self.get("hp"):
            w.append("Dead, but with hit points.")
        problem = self.max_hp_problem(self.get("max_hp"))
        if problem:
            w.append(f"{problem[:1].upper()}{problem[1:]}.")
        if 0 <= self.cls < len(O.CLASSES) and self.get("mp") > self.max_mp():
            w.append(f"Magic points are above the {self.max_mp()} a {self.class_name.lower()} with "
                     f"{self.get('int')} intelligence regains up to.")
        high = [label for key, label in O.ATTRIBUTES if self.get(key) > O.ATTR_MAX]
        if high:
            w.append(f"Above {O.ATTR_MAX}, which the game never goes past: {', '.join(high).lower()}.")
        return w

    # -- output ------------------------------------------------------------------------------------
    def describe(self) -> str:
        return f"Level {self.level} {self.class_name}"

    def summary(self) -> str:
        status = self.choice_name("status").lower()
        return (f"{self.name}, {self.describe().lower()}, {status}, {self.get('hp')}/{self.get('max_hp')} "
                "hit points")
