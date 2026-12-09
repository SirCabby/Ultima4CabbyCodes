"""Ultima IV tables: names, map tiles, places, moongates and the game's rules.

Every name here is the game's own (the tables in AVATAR.EXE and TITLE.EXE), and the rules - what
each class may ready and wear, how far the game lets each number go, when Lord British raises
maximum hit points, who may join the party, where the moongates lead - come from disassembling those
programs. The tests check them against the game. AVATAR.EXE is packed with EXEPACK; unpacked, its
data segment is at paragraph 0x0F0D of the load image, so DS:x below is image offset 0xF0D0 + x.
The game keeps PARTY.SAV at DS:9144, so save offset n is DS:9144 + n.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Optional

MAP_W = MAP_H = 256
CHUNK = 32                      # WORLD.MAP is 8 x 8 chunks of 32 x 32 squares
NUM_TILES = 256
NAME_MAX = 11                   # TITLE.EXE takes up to 11 characters for the avatar's name
MEMBERS_MAX = 8
XP_MAX = 9999
GOLD_MAX = 9999
FOOD_MAX = 999900               # food is kept in hundredths: 9999 food
COUNT_MAX = 99                  # torches, gems, keys, sextants, arms, reagents, mixtures
ATTR_MAX = 50                   # strength, dexterity, intelligence
MP_MAX = 99
KARMA_MAX = 99
HULL_FULL = 50                  # a ship's hull mends to 50 ...
HULL_WHEEL = 99                 # ... and the Wheel raises a full hull to 99
HP_STEP = 100                   # maximum hit points are always a multiple of 100 ...
HP_MIN = 100
HP_GAME_MAX = 800               # ... from 100 to 800: the level is maximum hit points / 100
LEVEL_MAX = HP_GAME_MAX // HP_STEP
MOVES_MAX = 99_999_999          # the counter holds 4 bytes; the editor stops at eight digits
TORCH_MAX = 9_900               # light left in a dungeon: 100 a torch, 99 torches' worth
TORCH_LIGHT = 100

# -- how far the game lets each number go -------------------------------------------------------
LIMITS = [                      # (what, the most it holds, what the game does there)
    ("Gold", GOLD_MAX, "Chests and rewards stop adding at 9999."),
    ("Experience", XP_MAX, "Kills stop adding at 9999 (AVATAR.EXE 0x097D)."),
    ("Food", FOOD_MAX // 100, "Grocers and rewards stop adding at 9999. Each turn the party eats one "
                              "hundredth a member; at 0 everybody starves."),
    ("Torches, gems, keys, sextants", COUNT_MAX, "The game stops adding at 99."),
    ("Weapons, armour, reagents, mixtures", COUNT_MAX, "The game stops adding at 99; taking a weapon or "
                                                       "armour off adds one back, also at most 99."),
    ("Strength, dexterity, intelligence", ATTR_MAX, "Only Lord British (1-8 on a visit that raises the level) and the "
                                                    "dungeon orbs (5 a touch) raise them, never past 50."),
    ("Magic points", MP_MAX, "Come back a point a turn up to the class's maximum, never past 99."),
    ("Karma", KARMA_MAX, "Virtuous deeds stop adding at 99. 0 means partial Avatarhood in that virtue "
                         "(see the Virtues tab)."),
]
LIMITS_INTRO = ("Ultima IV checks before it adds, so nothing wraps round: every number stops at the most "
                "below, and the editor lets it go exactly as high.")
HP_NOTE = ("A character's level is maximum hit points / 100. Only Lord British raises it: as experience "
           "reaches 100, 200, 400, 800, 1600, 3200 and 6400 he raises it to 2, 3, 4, 5, 6, 7 and 8 (and heals "
           "and adds 1-8 to strength, dexterity and intelligence). So maximum hit points are always 100, "
           "200, ... 800, at most what the experience allows, and the editor keeps them there: lowering the "
           "experience lowers them too. Hit points never go above the maximum.")

# -- the character ---------------------------------------------------------------------------------
CLASSES = ["Mage", "Bard", "Fighter", "Druid", "Tinker", "Paladin", "Ranger", "Shepherd"]
VIRTUES = ["Honesty", "Compassion", "Valor", "Justice", "Sacrifice", "Honor", "Spirituality", "Humility"]
VIRTUE_ADJECTIVES = ["honest", "compassionate", "valiant", "just", "sacrificial", "honorable", "spiritual",
                     "humble"]          # "Thou art not <adjective> enough for me to join thee."
# The eight companions as PARTY.NEW has them: record i is class i. The avatar takes the record of
# their own class, so that companion is never met.
COMPANIONS = ["Mariah", "Iolo", "Geoffrey", "Jaana", "Julia", "Dupre", "Shamino", "Katrina"]
# The sex byte holds the character the game draws: 0x0B is the male sign, 0x0C the female sign.
SEXES = {0x0B: "Male", 0x0C: "Female"}
MALE, FEMALE = 0x0B, 0x0C
STATUSES = {ord("G"): "Good", ord("P"): "Poisoned", ord("S"): "Sleeping", ord("D"): "Dead"}
GOOD, POISONED, SLEEPING, DEAD = (ord(c) for c in "GPSD")
STATUS_TIPS = {
    GOOD: "",
    POISONED: "Poison does 2 damage a turn until cured (the Cure spell, a healer, or Lord British).",
    SLEEPING: "Wakes up with a chance of 1 in 8 every turn.",
    DEAD: "A dead character has 0 hit points. Resurrect (or a healer, or Lord British after the party "
          "dies) brings them back.",
}
ATTRIBUTES = [("str", "Strength"), ("dex", "Dexterity"), ("int", "Intelligence")]


def max_mp(cls: int, intelligence: int) -> int:
    """The magic points a class regains up to, a point a turn (AVATAR.EXE 0x13B6)."""
    mp = {0: intelligence * 2, 1: intelligence, 2: 0, 3: intelligence + intelligence // 2,
          4: intelligence // 2, 5: intelligence, 6: intelligence, 7: 0}.get(cls, 0)
    return min(mp, MP_MAX)


MP_RULES = ["twice the intelligence", "the intelligence", "none: a fighter casts no spells",
            "one and a half times the intelligence", "half the intelligence", "the intelligence",
            "the intelligence", "none: a shepherd casts no spells"]

# -- weapons and armour -----------------------------------------------------------------------------
WEAPONS = ["Hands", "Staff", "Dagger", "Sling", "Mace", "Axe", "Sword", "Bow", "Crossbow", "Flaming Oil",
           "Halberd", "Magic Axe", "Magic Sword", "Magic Bow", "Magic Wand", "Mystic Sword"]
WEAPON_ABBREVIATIONS = ["HND", "STF", "DAG", "SLN", "MAC", "AXE", "SWD", "BOW", "XBO", "OIL", "HAL", "+AX",
                        "+SW", "+BO", "WND", "^SW"]
ARMOUR = ["Skin", "Cloth", "Leather", "Chain Mail", "Plate Mail", "Magic Chain", "Magic Plate",
          "Mystic Robe"]
HANDS = SKIN = 0
MYSTIC_SWORD = 15
MYSTIC_ROBE = 7
FLAMING_OIL = 9
# What each class may ready and wear (AVATAR.EXE DS:2334 for the weapons, DS:2344 for the armour): a
# byte per item, the class may when bit 0x80 >> class is set ("A <class> may NOT use <item>").
WEAPON_MASKS = [0xFF, 0xFF, 0xFF, 0xFF, 0x7F, 0x6F, 0x6F, 0x7E, 0x7E, 0xFF, 0x2C, 0x0C, 0x2E, 0x5E, 0xD0, 0xFF]
ARMOUR_MASKS = [0xFF, 0xFF, 0x7F, 0x2C, 0x2C, 0x24, 0x04, 0xFF]
WEAPON_MASK_OFFSET = 0x2334
ARMOUR_MASK_OFFSET = 0x2344


def may_use(masks: list[int], index: int, cls: int) -> bool:
    return 0 <= index < len(masks) and 0 <= cls < len(CLASSES) and bool(masks[index] & (0x80 >> cls))


# -- reagents and spells --------------------------------------------------------------------------
REAGENTS = ["Sulfur Ash", "Ginseng", "Garlic", "Spider Silk", "Blood Moss", "Black Pearl", "Nightshade",
            "Mandrake"]
SPELLS = ["Awaken", "Blink", "Cure", "Dispell", "Energy", "Fireball", "Gate", "Heal", "Iceball", "Jinx", "Kill",
          "Light", "Magic Misl", "Negate", "Open", "Protection", "Quickness", "Resurrect", "Sleep", "Tremor",
          "Undead", "View", "Winds", "X-it", "Y-up", "Z-down"]

# -- the game's own words (AVATAR.EXE DS:1E98: 160 pointers to strings) ----------------------------
STRING_TABLE = 0x1E98
STRINGS_MONSTERS = 1            # 36 monster names
STRINGS_WEAPONS = 37
STRINGS_ARMOUR = 53
STRINGS_WEAPON_ABBREVIATIONS = 61
STRINGS_CLASSES = 77
STRINGS_PEOPLE = 85             # the townsfolk tiles 80, 82, ... 94
STRINGS_REAGENTS = 93
STRINGS_SPELLS = 101
STRINGS_PLACES = 127            # locations 1-24
STRINGS_VIRTUES = 151

# -- karma ------------------------------------------------------------------------------------------
# A virtuous deed adds to the karma of its virtue, stopping at 99 (AVATAR.EXE 0x09F8); a bad one
# takes away (0x0A17), never below 1. Meditating at a virtue's shrine with its rune and 99 karma
# brings partial Avatarhood in it ("an eighth"): the karma becomes 0. From then on deeds no longer
# add to it, and a bad one costs the eighth ("Thou hast lost an Eighth!"): the karma goes back to 99
# before the loss is taken off.
KARMA_EIGHTH = 0
KARMA_JOIN = 40                 # a companion joins only while their virtue's karma is 0 or at least 40
KARMA_NOTE = ("A virtuous deed adds to a virtue's karma, up to 99; a bad one takes some away, never below 1. "
              "With 99 karma, the virtue's rune and meditation at its shrine bring partial Avatarhood in it "
              "(an eighth): its karma is then 0, deeds no longer add to it, and a bad deed costs the eighth "
              "again (karma 99, less the loss: 'Thou hast lost an Eighth!').")
KARMA_POINTERS = 0x07FA         # DS: a pointer to each virtue's karma (for the join check)

# -- stones, runes and the other items ---------------------------------------------------------------
STONES = ["Blue", "Yellow", "Red", "Green", "Orange", "Purple", "White", "Black"]     # bit i, "BYRGOPWB"
STONE_INITIALS = "BYRGOPWB"
RUNE_INITIALS = "HCVJSHSH"
# The items word (PARTY.SAV 0x1D2): (bit, name, what it does), the order Z)tats lists them in.
SKULL, SKULL_DESTROYED, CANDLE, BOOK, BELL = 0x01, 0x02, 0x04, 0x08, 0x10
KEY_C, KEY_L, KEY_T, HORN, WHEEL = 0x20, 0x40, 0x80, 0x100, 0x200
CANDLE_USED, BOOK_USED, BELL_USED = 0x400, 0x800, 0x1000
ITEMS = [
    (BELL, "Bell of Courage", "U)se at the entrance of the Abyss (233, 233) rings it: 'The Bell rings on and "
                              "on!'"),
    (BOOK, "Book of Truth", "U)se there, once the Bell rings, reads it: 'The words resonate with the "
                            "ringing!'"),
    (CANDLE, "Candle of Love", "U)se there, once the Book is read, lights it: 'As you light the Candle the "
                               "Earth Trembles!' and the Abyss opens."),
    (KEY_T, "Key of Truth", "One part of the Three Part Key, found at a dungeon altar; the Abyss's last "
                            "door wants all three."),
    (KEY_L, "Key of Love", "One part of the Three Part Key."),
    (KEY_C, "Key of Courage", "One part of the Three Part Key."),
    (HORN, "Silver Horn", "U)se on the surface: an eerie tone that lasts ten turns."),
    (WHEEL, "Wheel of H.M.S. Cape", "U)se aboard ship with the hull at 50: the hull becomes 99."),
    (SKULL, "Skull of Mondain", "Found by S)earching at sea while both moons are new. U)sed at the entrance "
                                "of the Abyss it is destroyed; used anywhere else it slays every creature "
                                "around and costs karma in every virtue."),
]
ITEM_STEPS = [(BELL, BELL_USED, "Bell rung"), (BOOK, BOOK_USED, "Book read"), (CANDLE, CANDLE_USED, "Candle lit")]
ALL_ITEMS = BELL | BOOK | CANDLE | KEY_T | KEY_L | KEY_C | HORN | WHEEL | SKULL
ITEM_BITS = ALL_ITEMS | SKULL_DESTROYED | CANDLE_USED | BOOK_USED | BELL_USED
SKULL_STATES = ["Not found", "Carried", "Destroyed in the Abyss"]

# -- map tiles ------------------------------------------------------------------------------------
(TILE_DEEP_WATER, TILE_WATER, TILE_SHALLOWS, TILE_SWAMP, TILE_GRASS, TILE_SCRUB, TILE_FOREST, TILE_HILLS,
 TILE_MOUNTAINS, TILE_DUNGEON, TILE_TOWNE, TILE_CASTLE, TILE_VILLAGE, TILE_LCB_WEST, TILE_LCB_ENTRANCE,
 TILE_LCB_EAST) = range(16)
TILE_SHIP = 0x10                # 0x10-0x13: a ship facing west, north, east, south
TILE_HORSE = 0x14               # 0x14, 0x15: a horse facing west, east
TILE_FLOOR, TILE_BRIDGE, TILE_BALLOON = 22, 23, 24
TILE_RUINS, TILE_SHRINE, TILE_AVATAR = 29, 30, 31
TILE_ANKH = 61
TILE_MOONGATE = 0x43            # 0x40-0x43: a moongate opening; 0x43 open
TILE_FIRE_FIELD, TILE_LAVA = 70, 76
TILE_PIRATE = 0x80              # 0x80-0x83: a pirate ship facing west, north, east, south
ON_FOOT = 0x1F
SHIP_TILES = range(TILE_SHIP, TILE_SHIP + 4)
HORSE_TILES = range(TILE_HORSE, TILE_HORSE + 2)
SHIP_FACING = ["west", "north", "east", "south"]

MONSTER_NAMES = ["Pirate", "Pirate", "Nixie", "Squid", "Serpent", "Seahorse", "Whirlpool", "Twister", "Rat", "Bat",
                 "Spider", "Ghost", "Slime", "Troll", "Gremlin", "Mimic", "Reaper", "Insects", "Gazer", "Phantom",
                 "Orc", "Skeleton", "Rogue", "Python", "Ettin", "Headless", "Cyclops", "Wisp", "Mage", "Liche",
                 "Lava Lizard", "Zorn", "Daemon", "Hydra", "Dragon", "Balron"]
PEOPLE = ["Guard", "Merchant", "Bard", "Jester", "Beggar", "Child", "Bull", "Lord British"]


def monster_index(tile: int) -> Optional[int]:
    """The game's monster number (0-35, MONSTER_NAMES) for a creature's tile: tiles 0x80-0x8F are the
    sea creatures, two tiles each; from 0x90 the others, four tiles each."""
    if 0x80 <= tile < 0x90:
        return (tile - 0x80) // 2
    if 0x90 <= tile <= 0xFF:
        return (tile - 0x90) // 4 + 8
    return None


TILE_NAMES = (["Deep water", "Water", "Shallow water", "Swamp", "Grass", "Scrub", "Forest", "Hills", "Mountains",
               "Dungeon", "Towne", "Castle", "Village", "Castle wall", "Lord British's castle", "Castle wall"]
              + ["Ship"] * 4 + ["Horse"] * 2
              + ["Floor", "Bridge", "Balloon", "Bridge", "Bridge", "Ladder up", "Ladder down", "Ruins", "Shrine",
                 "Avatar"]
              + [c for c in CLASSES for _ in (0, 1)]
              + ["Column", "Wall corner", "Wall corner", "Wall corner", "Wall corner", "Mast", "Ship's wheel",
                 "Rocks", "Lying down", "Stone wall", "Locked door", "Door", "Chest", "Ankh", "Brick floor",
                 "Wooden floor"]
              + ["Moongate"] * 4
              + ["Poison field", "Energy field", "Fire field", "Sleep field", "Solid", "Secret door", "Altar",
                 "Roast", "Lava", "Miss", "Magic", "Hit"]
              + [p for p in PEOPLE for _ in (0, 1)]
              + [f"Letter {chr(65 + i)}" for i in range(26)]
              + ["Letter space", "Sign", "Sign", "Sign", "Blank", "Brick wall"]
              + [MONSTER_NAMES[monster_index(t)] for t in range(128, 256)])
assert len(TILE_NAMES) == NUM_TILES


def tile_name(tile: int) -> str:
    if tile == TILE_PIRATE or 0x80 <= tile < 0x84:
        return "Pirate ship"
    return TILE_NAMES[tile] if 0 <= tile < NUM_TILES else f"Tile {tile}"


def a_name(tile: int) -> str:
    """'an orc', 'a pirate ship', 'Lord British'."""
    name = tile_name(tile)
    if name == "Lord British":
        return name
    name = name.lower()
    return f"{'an' if name[0] in 'aeiou' else 'a'} {name}"


def is_ship(tile: int) -> bool:
    return tile in SHIP_TILES


def is_horse(tile: int) -> bool:
    return tile in HORSE_TILES


def is_vehicle(tile: int) -> bool:
    return is_ship(tile) or is_horse(tile) or tile == TILE_BALLOON


def transport_name(tile: int) -> str:
    if tile == ON_FOOT:
        return "On foot"
    if is_ship(tile):
        return f"Ship (facing {SHIP_FACING[tile - TILE_SHIP]})"
    if is_horse(tile):
        return "Horse"
    if tile == TILE_BALLOON:
        return "Balloon"
    return f"Tile {tile:#04x}"


TRANSPORTS = [ON_FOOT, TILE_HORSE, TILE_SHIP, TILE_BALLOON]
TRANSPORT_TILES = frozenset([ON_FOOT, TILE_BALLOON, *SHIP_TILES, *HORSE_TILES])

# -- where the party may be (AVATAR.EXE's movement check) ------------------------------------------
# Walking (and riding) is allowed onto the tiles listed at DS:0904; Lord British's castle entrance
# only from the south. A ship sails on deep and ordinary water only. The balloon drifts over anything
# while it flies, and lands only on grass.
WALKABLE_OFFSET = 0x0904
WALKABLE = frozenset([3, 4, 5, 6, 7, 9, 10, 11, 12] + list(range(16, 31)) + [60, 62, 63, 67, 68, 70, 71, 73, 74,
                                                                              76, 142, 143])
SAILABLE = frozenset({TILE_DEEP_WATER, TILE_WATER})
BURNS = {TILE_LAVA: "lava: every step on it burns", TILE_FIRE_FIELD: "a fire field: it burns"}


def can_stand(tile: int, transport: int = ON_FOOT, flying: bool = False) -> tuple[bool, str]:
    """May the party be on a square of the surface with this tile? The game's own rules (above).
    Returns (allowed, why not); when allowed, the second part is a warning or "" (lava and fire
    fields are allowed - the way into the Abyss crosses them - but burn)."""
    if is_ship(transport):
        if tile in SAILABLE:
            return True, ""
        return False, ("a ship needs deeper water" if tile == TILE_SHALLOWS else "a ship sails only on water")
    if transport == TILE_BALLOON:
        if flying or tile == TILE_GRASS:
            return True, ""
        return False, "the balloon lands only on grass"
    if tile == TILE_LCB_ENTRANCE:
        return True, ""
    if tile in WALKABLE:
        return True, BURNS.get(tile, "")
    if tile in (TILE_DEEP_WATER, TILE_WATER, TILE_SHALLOWS):
        return False, "water"
    if tile == TILE_MOUNTAINS:
        return False, "mountains"
    return False, f"{tile_name(tile).lower()} is in the way"


def can_leave(tile: int, vehicle: int) -> tuple[bool, str]:
    """Can a ship, horse or balloon be left (X-it) on a square of this tile?"""
    if is_ship(vehicle):
        return can_stand(tile, vehicle)
    if vehicle == TILE_BALLOON:
        return (True, "") if tile == TILE_GRASS else (False, "the balloon lands only on grass")
    return can_stand(tile, ON_FOOT)


# -- places (AVATAR.EXE DS:0844 and DS:0864: the squares of locations 1-32) ------------------------
class Place(NamedTuple):
    location: int
    name: str
    x: int
    y: int
    kind: str                   # castle, towne, village, ruins, dungeon, abyss, shrine
    file: str = ""
    note: str = ""


PLACE_X_TABLE = 0x0844
PLACE_Y_TABLE = 0x0864
ULT_NAME_TABLE = 0x0822         # DS: a pointer to each town's file name, by location
DNG_NAME_TABLE = 0x0872         # DS: a pointer to each dungeon's file name, by location
PLACES = [
    Place(1, "Britannia", 86, 107, "castle", "LCB_1.ULT", "Lord British's castle: E)nter from the south."),
    Place(2, "The Lycaeum", 218, 107, "castle", "LYCAEUM.ULT"),
    Place(3, "Empath Abbey", 28, 50, "castle", "EMPATH.ULT"),
    Place(4, "Serpents Hold", 146, 241, "castle", "SERPENT.ULT"),
    Place(5, "Moonglow", 232, 135, "towne", "MOONGLOW.ULT", "Mariah the mage joins here (Honesty)."),
    Place(6, "Britain", 82, 106, "towne", "BRITAIN.ULT", "Iolo the bard joins here (Compassion)."),
    Place(7, "Jhelom", 36, 222, "towne", "JHELOM.ULT", "Geoffrey the fighter joins here (Valor)."),
    Place(8, "Yew", 58, 43, "towne", "YEW.ULT", "Jaana the druid joins here (Justice)."),
    Place(9, "Minoc", 159, 20, "towne", "MINOC.ULT", "Julia the tinker joins here (Sacrifice)."),
    Place(10, "Trinsic", 106, 184, "towne", "TRINSIC.ULT", "Dupre the paladin joins here (Honor)."),
    Place(11, "Skara Brae", 22, 128, "towne", "SKARA.ULT", "Shamino the ranger joins here (Spirituality)."),
    Place(12, "Magincia", 187, 169, "ruins", "MAGINCIA.ULT", "Katrina the shepherd joins here (Humility)."),
    Place(13, "Paws", 98, 145, "village", "PAWS.ULT"),
    Place(14, "Buccaneers Den", 136, 158, "village", "DEN.ULT"),
    Place(15, "Vesper", 201, 59, "village", "VESPER.ULT"),
    Place(16, "Cove", 136, 90, "village", "COVE.ULT"),
    Place(17, "Deceit", 240, 73, "dungeon", "DECEIT.DNG"),
    Place(18, "Despise", 91, 67, "dungeon", "DESPISE.DNG"),
    Place(19, "Destard", 72, 168, "dungeon", "DESTARD.DNG"),
    Place(20, "Wrong", 126, 20, "dungeon", "WRONG.DNG"),
    Place(21, "Covetous", 156, 27, "dungeon", "COVETOUS.DNG"),
    Place(22, "Shame", 58, 102, "dungeon", "SHAME.DNG"),
    Place(23, "Hythloth", 239, 240, "dungeon", "HYTHLOTH.DNG", "Also reached by the ladder down in Lord "
                                                              "British's castle."),
    Place(24, "The Great Stygian Abyss", 233, 233, "abyss", "ABYSS.DNG", "Opens once the Bell, Book and "
                                                                       "Candle are used here."),
    Place(25, "Shrine of Honesty", 233, 66, "shrine"),
    Place(26, "Shrine of Compassion", 128, 92, "shrine"),
    Place(27, "Shrine of Valor", 36, 229, "shrine"),
    Place(28, "Shrine of Justice", 73, 11, "shrine"),
    Place(29, "Shrine of Sacrifice", 205, 45, "shrine"),
    Place(30, "Shrine of Honor", 81, 207, "shrine"),
    Place(31, "Shrine of Spirituality", 231, 216, "shrine", "", "Not on the map: a moongate leads there "
                                                                "when both moons are at phase 4."),
    Place(32, "Shrine of Humility", 231, 216, "shrine"),
]
PLACE_TILES = {"castle": (TILE_CASTLE, TILE_LCB_ENTRANCE), "towne": (TILE_TOWNE,), "village": (TILE_VILLAGE,),
               "ruins": (TILE_RUINS,), "dungeon": (TILE_DUNGEON,), "abyss": (TILE_FIRE_FIELD,),
               "shrine": (TILE_SHRINE,)}
SURFACE = 0
DUNGEONS = range(17, 25)        # the locations the game saves in, besides the surface
ABYSS = 24
SPIRITUALITY = 31
VIRTUE_TOWNS = range(5, 13)     # location 5 + class: the town where that class's companion joins
LCB_START = (86, 108)           # where a new game, and a party Lord British raises from death, stands


def place(location: int) -> Optional[Place]:
    return PLACES[location - 1] if 1 <= location <= len(PLACES) else None


def location_name(location: int) -> str:
    if location == SURFACE:
        return "Britannia (the surface)"
    p = place(location)
    return p.name if p else f"Location {location}"


def is_dungeon(location: int) -> bool:
    return location in DUNGEONS


# -- the moons and their gates ------------------------------------------------------------------------
# Trammel and Felucca each go through eight phases, Felucca three times as fast. The open moongate is
# at the square of Trammel's phase; stepping in carries the party to the square of Felucca's
# (AVATAR.EXE 0x2A91) - or, when both moons are at phase 4, to the Shrine of Spirituality.
GATES = [(224, 133), (96, 102), (38, 224), (50, 37), (166, 19), (104, 194), (23, 126), (187, 167)]
GATE_X_TABLE = 0x0814
GATE_Y_TABLE = 0x081C
GATE_NEAR = ["Moonglow", "Britain", "Jhelom", "Yew", "Minoc", "Trinsic", "Skara Brae", "Magincia"]
MOON_PHASES = 8
PHASE_NAMES = ["new", "waxing crescent", "first quarter", "waxing gibbous", "full", "waning gibbous", "last quarter",
               "waning crescent"]
SPIRITUALITY_PHASES = (4, 4)
NEW_MOONS = (0, 0)              # S)earching finds the Skull of Mondain, mandrake and nightshade only then

# Where TITLE.EXE puts a new avatar, by class (TITLE.EXE, not packed, its DS at image offset 0x3FD0:
# DS:30DC x, DS:30E4 y), beside the town where that class's companion lives.
TITLE_DS = 0x3FD0
CLASS_START_X_OFFSET = 0x30DC
CLASS_START_Y_OFFSET = 0x30E4
CLASS_START_X = [231, 83, 35, 59, 158, 105, 23, 186]
CLASS_START_Y = [136, 105, 221, 44, 21, 183, 129, 171]

# -- the dungeons ---------------------------------------------------------------------------------
DUNGEON_SIZE = 8                # eight levels of 8 x 8 squares
DUNGEON_MAP_BYTES = 512         # DNGMAP.SAV and the head of every .DNG file
DUNGEON_START = (1, 1)          # E)nter puts the party here, on the first level, facing east
DIRECTIONS = ["west", "north", "east", "south"]
FACING_EAST = 2

# -- levels and maximum hit points ---------------------------------------------------------------------
# Lord British (AVATAR.EXE 0xE4C3): the level's hit points start at 100 and grow by 100 for every
# doubling of experience from 100 (100, 200, 400 ... 6400). If that is more than the character's
# maximum, the maximum and the hit points become it, the status Good, and strength, dexterity and
# intelligence grow by 1-8 each (at most 50). Nothing else changes maximum hit points, experience only
# grows, and every character starts with a multiple of 100 that their experience allows (PARTY.NEW).
LEVEL_XP = [0, 100, 200, 400, 800, 1600, 3200, 6400]      # the experience each level needs


def level_for_xp(xp: int) -> int:
    """The level (1-8) Lord British raises a character with this much experience to."""
    return max(i + 1 for i, need in enumerate(LEVEL_XP) if max(xp, 0) >= need)


def max_hp_top(xp: int) -> int:
    """The most maximum hit points a character with this experience can have."""
    return level_for_xp(xp) * HP_STEP


def is_game_max_hp(value: int) -> bool:
    """Is this one of the maximums the game gives: 100, 200, ... 800?"""
    return HP_MIN <= value <= HP_GAME_MAX and value % HP_STEP == 0


# -- colours (EGA; stand-ins when SHAPES.EGA is not found) ------------------------------------------
EGA_PALETTE = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170), (170, 0, 0), (170, 0, 170), (170, 85, 0),
               (170, 170, 170), (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255), (255, 85, 85),
               (255, 85, 255), (255, 255, 85), (255, 255, 255)]
TILE_COLOURS = {
    TILE_DEEP_WATER: (20, 30, 110), TILE_WATER: (40, 60, 160), TILE_SHALLOWS: (70, 110, 200),
    TILE_SWAMP: (60, 90, 60), TILE_GRASS: (50, 140, 50), TILE_SCRUB: (90, 140, 60), TILE_FOREST: (20, 90, 30),
    TILE_HILLS: (130, 120, 90), TILE_MOUNTAINS: (150, 150, 150), TILE_BRIDGE: (140, 100, 50),
    TILE_LAVA: (200, 60, 30), TILE_FIRE_FIELD: (230, 90, 30), TILE_SHRINE: (230, 230, 230),
    TILE_ANKH: (240, 240, 240),
}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("+", "plus")).strip("_")
