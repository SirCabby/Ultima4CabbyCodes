"""Core-library tests. Run:  python3 -m unittest discover -s tests

Most tests use a save and a game folder built from scratch (u4testdata.make_game), so they need nothing
from the game. Others read the real saves in $U4_SAVES and the game files in $U4_GAME (see u4testdata);
those are skipped when the files are missing.
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from u4testdata import (AVATAR, AVATAR_STATS, BALLOON, HORSE, IN_DUNGEON, KARMA, MOONS, ORC, PIRATES, PROJECT,
                        SHALLOWS_X, SHIP, START, game_dir, gamedata, make_game, party_new, read, real_save_root,
                        synthetic_dungeon, synthetic_monsters, synthetic_party, synthetic_world, write)

from u4save import objects as O
from u4save.__main__ import main as cli
from u4save.character import FIELDS, NAME_FIELD, NAME_OFF, RECORD_SIZE, RECORDS_AT, SaveFormatError
from u4save.gamedata import GameData, decode_shapes, find_ci, probe_path, unpack_exe
from u4save.party import HEADER, KARMA_KEYS, NO_LEVEL, PARTY_BYTES, PartyFile, stock_key
from u4save.savegame import (BACKUP_DIR_NAME, KEEP_BACKUPS, MANIFEST, SaveGame, check_file, find_save_root,
                             is_save_root, save_files)
from u4save.world import DungeonMap, Monster, MonsterTable, WorldMap, dungeon_can_stand, world_index

REAL_ROOT = real_save_root()
LAUNCHER = "u4editor.py"


def changed_offsets(a: bytes, b: bytes) -> set:
    return {i for i in range(len(a)) if a[i] != b[i]}


def party() -> PartyFile:
    """The made-up game: Tester (a fighter, level 3) leads Iolo and Jaana."""
    return PartyFile(synthetic_party())


class TableTests(unittest.TestCase):
    def test_lists(self):
        self.assertEqual(len(O.CLASSES), 8)
        self.assertEqual(len(O.VIRTUES), 8)
        self.assertEqual(len(O.WEAPONS), 16)
        self.assertEqual(len(O.ARMOUR), 8)
        self.assertEqual(len(O.REAGENTS), 8)
        self.assertEqual(len(O.SPELLS), 26)
        self.assertEqual(len(O.PLACES), 32)
        self.assertEqual(len(O.GATES), 8)
        self.assertEqual(len(O.TILE_NAMES), 256)
        self.assertEqual([p.location for p in O.PLACES], list(range(1, 33)))
        self.assertEqual(O.WEAPONS[O.MYSTIC_SWORD], "Mystic Sword")
        self.assertEqual(O.ARMOUR[O.MYSTIC_ROBE], "Mystic Robe")
        self.assertEqual(O.slug("Sulfur Ash"), "sulfur_ash")
        self.assertEqual(O.tile_name(O.TILE_SHIP + 2), "Ship")
        self.assertEqual(O.transport_name(O.ON_FOOT), "On foot")

    def test_magic_and_arms_by_class(self):
        mage, bard, fighter, druid, tinker, paladin, ranger, shepherd = range(8)
        self.assertEqual([O.max_mp(c, 20) for c in range(8)], [40, 20, 0, 30, 10, 20, 20, 0])
        self.assertEqual(O.max_mp(mage, 50), O.MP_MAX)             # 100, but never past 99
        for cls in range(8):
            self.assertTrue(O.may_use(O.WEAPON_MASKS, O.MYSTIC_SWORD, cls), O.CLASSES[cls])
            self.assertTrue(O.may_use(O.ARMOUR_MASKS, O.MYSTIC_ROBE, cls), O.CLASSES[cls])
        self.assertFalse(O.may_use(O.WEAPON_MASKS, O.WEAPONS.index("Halberd"), mage))
        self.assertTrue(O.may_use(O.WEAPON_MASKS, O.WEAPONS.index("Halberd"), fighter))

    def test_levels(self):
        self.assertEqual([O.level_for_xp(x) for x in (0, 99, 100, 199, 200, 400, 800, 1600, 3200, 6399, 6400, 9999)],
                         [1, 1, 2, 2, 3, 4, 5, 6, 7, 7, 8, 8])
        self.assertEqual(O.max_hp_top(250), 300)
        self.assertEqual(O.max_hp_top(9999), O.HP_GAME_MAX)
        self.assertTrue(O.is_game_max_hp(800))
        self.assertFalse(O.is_game_max_hp(850))
        self.assertFalse(O.is_game_max_hp(0))
        self.assertFalse(O.is_game_max_hp(900))

    def test_where_the_party_may_stand(self):
        self.assertEqual(O.can_stand(O.TILE_GRASS), (True, ""))
        self.assertFalse(O.can_stand(O.TILE_MOUNTAINS)[0])
        self.assertFalse(O.can_stand(O.TILE_DEEP_WATER)[0])
        ok, why = O.can_stand(O.TILE_LAVA)
        self.assertTrue(ok)
        self.assertIn("burns", why)                 # the way into the Abyss crosses lava
        self.assertTrue(O.can_stand(O.TILE_DEEP_WATER, O.TILE_SHIP)[0])
        self.assertEqual(O.can_stand(O.TILE_SHALLOWS, O.TILE_SHIP), (False, "a ship needs deeper water"))
        self.assertFalse(O.can_stand(O.TILE_GRASS, O.TILE_SHIP)[0])
        self.assertTrue(O.can_stand(O.TILE_MOUNTAINS, O.TILE_BALLOON, True)[0])
        self.assertFalse(O.can_stand(O.TILE_FOREST, O.TILE_BALLOON)[0])
        self.assertTrue(O.can_stand(O.TILE_GRASS, O.TILE_BALLOON)[0])
        self.assertTrue(O.can_stand(O.TILE_LCB_ENTRANCE)[0])
        self.assertTrue(O.can_leave(O.TILE_DEEP_WATER, O.TILE_SHIP)[0])
        self.assertFalse(O.can_leave(O.TILE_GRASS, O.TILE_SHIP)[0])


class FieldTests(unittest.TestCase):
    def test_fields_do_not_overlap(self):
        for fields, size, skip in ((FIELDS, RECORD_SIZE, ()), (HEADER, PARTY_BYTES,
                                                                 range(RECORDS_AT, RECORDS_AT + 8 * RECORD_SIZE))):
            used = {}
            for k, f in fields.items():
                for i in range(f.offset, f.offset + f.size):
                    self.assertLess(i, size, k)
                    self.assertNotIn(i, skip, k)
                    self.assertNotIn(i, used, f"{k} overlaps {used.get(i)}")
                    used[i] = k
        self.assertEqual(NAME_OFF + NAME_FIELD, FIELDS["sex"].offset)

    def test_every_field_round_trips_and_touches_only_its_bytes(self):
        p = party()
        rec = p.records[2]
        for key, f in FIELDS.items():
            before = p.to_bytes()
            v = 1 if rec.get(key) != 1 else 2
            rec.set_raw(key, v)
            self.assertEqual(rec.get(key), v, key)
            base = rec.base + f.offset
            self.assertEqual(changed_offsets(before, p.to_bytes()) - set(range(base, base + f.size)), set(), key)
            self.assertEqual(PartyFile(p.to_bytes()).records[2].get(key), v)
        for key, f in HEADER.items():
            before = p.to_bytes()
            v = 1 if p.get(key) != 1 else 2
            p.set_raw(key, v)
            self.assertEqual(p.get(key), v, key)
            self.assertEqual(changed_offsets(before, p.to_bytes()) - set(range(f.offset, f.offset + f.size)), set(),
                             key)
        with self.assertRaises(ValueError):
            p.set_raw("gold", 0x10000)

    def test_party_new(self):
        p = PartyFile(party_new())
        self.assertFalse(p.started())
        self.assertEqual([r.name for r in p.records], O.COMPANIONS)
        self.assertEqual([r.cls for r in p.records], list(range(8)))
        self.assertTrue(all(r.looks_valid() for r in p.records))
        self.assertEqual(p.food, 300)
        self.assertEqual(p.get("gold"), 200)
        self.assertEqual(p.to_bytes(), party_new())

    def test_name(self):
        p = party()
        rec = p.records[1]                          # Iolo; the bytes after the NUL are the game's leftovers
        tail = bytes(rec.raw()[NAME_OFF + 5:NAME_OFF + NAME_FIELD])
        rec.name = "Iolo"
        self.assertFalse(p.is_modified())
        rec.name = "Iolo the Bard"[:11]
        self.assertEqual(rec.name, "Iolo the Ba")
        rec.name = "Io"
        self.assertEqual(rec.raw()[NAME_OFF:NAME_OFF + NAME_FIELD], b"Io" + bytes(14))
        rec.name = "Iolo"
        self.assertNotEqual(bytes(rec.raw()[NAME_OFF + 5:NAME_OFF + NAME_FIELD]), tail)
        for bad in ("", "x" * 12, "Ioloé"):
            with self.assertRaises(ValueError):
                rec.name = bad

    def test_ranges(self):
        rec = party().records[0]
        for key, v in (("str", 51), ("xp", 10000), ("mp", 100), ("weapon", 16), ("armour", 8), ("class", 8),
                       ("sex", 0x0A), ("status", ord("A")), ("max_hp", 900)):
            with self.assertRaises(ValueError, msg=key):
                rec.set(key, v)
        rec.set("str", 50)
        self.assertEqual(rec.get("str"), 50)
        self.assertEqual(rec.set("status", O.POISONED), [])

    def test_max_hp_follows_experience(self):
        p = party()
        avatar, iolo = p.records[0], p.records[1]
        self.assertEqual((avatar.get("xp"), avatar.get("max_hp"), avatar.level), (205, 300, 3))
        with self.assertRaisesRegex(ValueError, "at most 300 with 205 experience"):
            avatar.set("max_hp", 400)
        with self.assertRaisesRegex(ValueError, "100, 200"):
            iolo.set("max_hp", 250)
        notes = avatar.set("xp", 6400)
        self.assertEqual(notes, [])
        avatar.set("max_hp", 800)
        self.assertEqual(avatar.level, 8)
        avatar.set("hp", 800)
        notes = avatar.set("xp", 150)              # down to level 2: two of the three must go
        self.assertEqual(avatar.get("max_hp"), 200)
        self.assertEqual(avatar.get("hp"), 200)
        self.assertEqual(p.members, 2)
        self.assertEqual(notes[0], "Maximum hit points lowered to 200, the most with 150 experience.")
        self.assertIn("Hit points lowered to 200, the maximum.", notes)
        self.assertIn("Jaana left the party", notes[-1])
        with self.assertRaisesRegex(ValueError, "leads a party of 2"):
            avatar.set("max_hp", 100)
        self.assertEqual(avatar.nearest_max_hp(170), 200)
        self.assertEqual(avatar.nearest_max_hp(740), 200)
        self.assertEqual(iolo.nearest_max_hp(0), 100)

    def test_set_level(self):
        p = party()
        jaana = p.records[2]
        self.assertEqual(jaana.set_level(5), ["Experience raised to 800, the least for level 5."])
        self.assertEqual((jaana.get("xp"), jaana.get("max_hp")), (800, 500))
        self.assertEqual(jaana.set_level(2), ["Hit points lowered to 200, the maximum."] if jaana.get("hp") > 200
                         else [])
        self.assertEqual(jaana.get("xp"), 800)       # experience past what the level needs is kept
        with self.assertRaisesRegex(ValueError, "leads a party of 3"):
            p.records[0].set_level(2)

    def test_hit_points_and_status(self):
        p = party()
        iolo = p.records[1]
        with self.assertRaisesRegex(ValueError, "at most the maximum, 300"):
            iolo.set("hp", 301)
        self.assertEqual(iolo.set("status", O.DEAD), ["Hit points set to 0: the dead have none."])
        self.assertEqual(iolo.get("hp"), 0)
        with self.assertRaisesRegex(ValueError, "dead character has no hit points"):
            iolo.set("hp", 10)
        iolo.heal()
        self.assertEqual((iolo.get("status"), iolo.get("hp")), (O.GOOD, 300))

    def test_magic_follows_class_and_intelligence(self):
        p = party()
        jaana = p.records[2]                        # a druid: 1.5 x intelligence
        self.assertEqual(jaana.max_mp(), 19)
        with self.assertRaisesRegex(ValueError, "only up to 19"):
            jaana.set("mp", 20)
        jaana.set("mp", 19)
        notes = jaana.set("int", 10)
        self.assertEqual(jaana.get("mp"), 15)
        self.assertEqual(notes, ["Jaana's magic points lowered to 15, the most for a druid with 10 intelligence."])

    def test_class_is_an_exchange(self):
        p = party()
        avatar = p.records[0]
        dupre = next(r for r in p.records if r.name == "Dupre")
        notes = avatar.set("class", 5)              # the avatar becomes a paladin
        self.assertEqual((avatar.cls, dupre.cls), (5, 2))
        self.assertIn("Dupre is now the fighter", notes[0])
        self.assertEqual(sorted(r.cls for r in p.records), list(range(8)))
        iolo = p.records[1]
        iolo.set("int", 20)
        iolo.set("mp", 20)
        notes = p.set_class(1, 7)                   # a bard becomes a shepherd: no spells, a sling at most
        self.assertEqual(iolo.get("mp"), 0)
        self.assertTrue(any("magic points lowered to 0" in n for n in notes), notes)
        self.assertTrue(iolo.allowed("weapon", iolo.get("weapon")))
        self.assertEqual(p.warnings(), [])

    def test_ready_and_wear(self):
        p = party()
        iolo = p.records[1]                         # a bard with a sling; the party has another sling and 2 maces
        sling, mace = (O.WEAPONS.index(n) for n in ("Sling", "Mace"))
        axe = next(i for i in range(1, len(O.WEAPONS)) if not O.may_use(O.WEAPON_MASKS, i, iolo.cls))
        self.assertEqual(iolo.get("weapon"), sling)
        self.assertEqual(p.ready(1, "weapon", mace), [])
        self.assertEqual((iolo.get("weapon"), p.count("weapon", mace), p.count("weapon", sling)), (mace, 1, 2))
        with self.assertRaisesRegex(ValueError, f"A Bard may NOT use {O.WEAPONS[axe]}"):
            p.ready(1, "weapon", axe)
        with self.assertRaisesRegex(ValueError, "None owned"):
            p.ready(1, "weapon", O.WEAPONS.index("Dagger"))
        p.set(stock_key("weapon", mace), 99)
        notes = p.ready(1, "weapon", sling)
        self.assertIn("the one put back is lost", notes[0])
        self.assertEqual(p.count("weapon", mace), 99)
        self.assertEqual(p.unready(1, "weapon")[0], "Iolo put the Sling back into the party's weapons.")
        self.assertEqual(iolo.get("weapon"), O.HANDS)

    def test_give_best(self):
        p = party()
        for rec in p.records:
            p.give_best(rec.index)
            self.assertEqual((rec.get("weapon"), rec.get("armour")), (O.MYSTIC_SWORD, O.MYSTIC_ROBE))
        self.assertEqual(p.count("weapon", O.MYSTIC_SWORD), 0)

    def test_joining(self):
        p = party()
        julia = next(r for r in p.records if r.name == "Julia")
        self.assertIn("not experienced enough", p.join_problem(julia.index))
        p.records[0].set("xp", 400)
        p.records[0].set("max_hp", 400)
        self.assertIsNone(p.join_problem(julia.index))
        self.assertIn("Sacrifice", p.karma_problem(julia.index))     # karma 25: only reported
        new = p.join(julia.index)
        self.assertEqual((new, p.members, p.records[3].name), (3, 4, "Julia"))
        self.assertEqual(p.records[julia.index].name if julia.index != 3 else "Mariah", "Mariah")
        p.records[0].set("xp", 6400)
        p.records[0].set("max_hp", 800)
        p.records[5]._put("class", p.avatar.cls)    # only a broken save has two of a class
        self.assertIn("I cannot join thee", p.join_problem(5))
        with self.assertRaisesRegex(ValueError, "already in the party"):
            p.join(1)

    def test_leave_and_swap(self):
        p = party()
        with self.assertRaisesRegex(ValueError, "You must lead"):
            p.swap(0, 1)
        with self.assertRaisesRegex(ValueError, "cannot leave"):
            p.leave(0)
        p.swap(1, 2)
        self.assertEqual([r.name for r in p.party()], [AVATAR, "Jaana", "Iolo"])
        self.assertEqual(p.leave(1), 2)
        self.assertEqual([r.name for r in p.party()], [AVATAR, "Iolo"])
        self.assertEqual(p.records[2].name, "Jaana")

    def test_karma_eighths_and_runes(self):
        p = party()
        self.assertEqual([p.karma(v) for v in range(8)], KARMA)
        self.assertEqual(p.eighths(), [0])
        self.assertEqual(p.set_eighth(1, True), ["Added the rune of Compassion: partial Avatarhood is gained with it."])
        self.assertTrue(p.has_bit("runes", 2))
        notes = p.set_bit("runes", 1, False)
        self.assertEqual(p.karma(0), 99)
        self.assertIn("Honesty", notes[0])
        with self.assertRaises(ValueError):
            p.set_karma(2, 100)
        self.assertEqual(p.set(KARMA_KEYS[2], 0), [])     # the rune of Valor is there
        self.assertEqual(p.warnings(), [])

    def test_items(self):
        p = party()
        notes = p.set_item(O.CANDLE_USED, True)
        self.assertTrue(p.has_item(O.BOOK) and p.has_item(O.CANDLE) and p.has_item(O.BELL_USED))
        self.assertIn("Added the Book of Truth: 'Book read' needs it.", notes)
        notes = p.set_item(O.BOOK, False)
        self.assertFalse(p.has_item(O.BOOK_USED) or p.has_item(O.CANDLE_USED))
        self.assertTrue(p.has_item(O.BELL_USED))
        self.assertEqual(len(notes), 2)
        with self.assertRaisesRegex(ValueError, "needs the Candle"):
            p.set("items", O.BELL | O.BELL_USED | O.BOOK | O.BOOK_USED | O.CANDLE_USED)
        p.set_skull_state(1)
        self.assertTrue(p.has_item(O.SKULL))
        p.set_item(O.SKULL_DESTROYED, True)
        self.assertEqual(p.skull_state(), 2)
        self.assertFalse(p.has_item(O.SKULL))

    def test_hull_needs_the_wheel(self):
        p = party()
        with self.assertRaisesRegex(ValueError, "only up to 50"):
            p.set("hull", 99)
        p.set_item(O.WHEEL, True)
        p.set("hull", 99)
        self.assertEqual(p.set_item(O.WHEEL, False), ["The hull lowered to 50: without the Wheel it mends only to 50."])
        self.assertEqual(p.get("hull"), 50)

    def test_food_and_members(self):
        p = party()
        self.assertEqual(p.food, 250)
        p._put("food", 25037)
        p.set_food(9999)
        self.assertEqual(p.get("food"), O.FOOD_MAX)
        p.set_food(12)
        self.assertEqual(p.get("food"), 1200)
        with self.assertRaises(ValueError):
            p.set_food(10000)
        with self.assertRaisesRegex(ValueError, "needs the avatar at level 4"):
            p.set("members", 4)
        self.assertEqual(p.set("members", 1), [])
        self.assertEqual(p.members, 1)

    def test_warnings(self):
        p = party()
        self.assertEqual(p.warnings(), [])
        p.records[1]._put("class", 2)
        p._put("hull", 70)
        p._put("members", 5)
        w = " ".join(p.warnings())
        self.assertIn("More than one character is a fighter", w)
        self.assertIn("hull is above 50", w)
        self.assertIn("party of 5 needs the avatar at level 5", w)
        rec = p.records[2]
        rec._put("hp", 900)
        rec._put("max_hp", 250)
        rec._put("weapon", O.WEAPONS.index("Halberd"))
        w = " ".join(rec.warnings())
        for text in ("Hit points are above the maximum", "100, 200", "a druid may not use"):
            self.assertIn(text, w)


class WorldTests(unittest.TestCase):
    def test_world_map(self):
        raw = synthetic_world()
        world = WorldMap(raw)
        self.assertEqual(world.tile_at(*START), O.TILE_GRASS)
        self.assertEqual(world.tile_at(SHALLOWS_X, 5), O.TILE_SHALLOWS)
        self.assertEqual(world.tile_at(85, 107), O.TILE_LCB_WEST)
        self.assertEqual(world_index(32, 0), 1024)
        self.assertEqual(world_index(0, 1), 32)
        self.assertEqual(raw[world_index(86, 107)], O.TILE_LCB_ENTRANCE)
        with self.assertRaises(SaveFormatError):
            WorldMap(raw[:-1])
        with self.assertRaises(ValueError):
            world.tile_at(256, 0)

    def test_monster_table(self):
        t = MonsterTable(synthetic_monsters())
        self.assertEqual([m.slot for m in t.creatures()], [0, 1])
        self.assertEqual([(m.slot, m.name) for m in t.vehicles()], [(8, "Ship"), (9, "Horse"), (10, "Balloon")])
        self.assertEqual(t.at(*ORC).name, "Orc")
        self.assertEqual(t.at(*PIRATES).name, "Pirate ship")
        m = t.add_object(O.TILE_HORSE, 50, 50)
        self.assertEqual(m.slot, 11)
        t.remove(9)
        self.assertEqual(t.add_object(O.TILE_SHIP, 3, 3, tile=O.TILE_SHIP + 2).slot, 9)
        self.assertEqual(t.slot(9).tile, O.TILE_SHIP + 2)
        self.assertEqual(t.remove_creatures(), 2)
        self.assertEqual(t.creatures(), [])
        self.assertEqual(MonsterTable(t.to_bytes()).to_bytes(), t.to_bytes())
        with self.assertRaises(ValueError):
            t.set_slot(Monster(0, 256, 0, 0, 1))

    def test_dungeon_map(self):
        d = DungeonMap(synthetic_dungeon())
        self.assertEqual(d.at(0, 1, 1), 0x10)
        self.assertEqual(d.at(3, 3, 3), 0xF0)
        self.assertFalse(dungeon_can_stand(0xF0)[0])
        self.assertFalse(dungeon_can_stand(0xD0)[0])
        self.assertTrue(dungeon_can_stand(0x40)[0])
        self.assertEqual(len(d.to_bytes()), 4608)
        self.assertFalse(d.is_blank())
        self.assertTrue(DungeonMap(bytes(512)).is_blank())


@unittest.skipUnless(REAL_ROOT, "no Ultima IV save found (set U4_SAVES)")
class RealSaveTests(unittest.TestCase):
    def test_round_trip_is_byte_identical(self):
        g = SaveGame(REAL_ROOT)
        for f in g.files():
            name = f.name
            raw = g._read(name)[0]
            if raw is not None:
                self.assertEqual(f.to_bytes(), raw, name)
        self.assertFalse(g.modified)
        self.assertTrue(g.looks_valid())

    def test_reading_changes_nothing(self):
        before = {n: os.path.getmtime(os.path.join(REAL_ROOT, n)) for n in os.listdir(REAL_ROOT)}
        g = SaveGame(REAL_ROOT)
        g.warnings()
        g.entries()
        self.assertEqual({n: os.path.getmtime(os.path.join(REAL_ROOT, n)) for n in os.listdir(REAL_ROOT)}, before)
        self.assertFalse(g.changed_on_disk())


@unittest.skipUnless(game_dir(), "the Ultima IV game files were not found (set U4_GAME)")
class GameDataTests(unittest.TestCase):
    """The built-in tables, checked against the player's own copy of the game."""

    @classmethod
    def setUpClass(cls):
        cls.gd = gamedata()
        cls.exe = cls.gd.exe

    def test_files(self):
        self.assertEqual(self.gd.problems, [])
        self.assertTrue(self.gd.has_tiles)
        self.assertTrue(self.gd.has_map)
        self.assertIsNotNone(self.exe)
        self.assertTrue(self.exe.looks_right())
        self.assertEqual(len(self.gd.tiles), O.NUM_TILES)
        self.assertEqual(self.gd.file_bytes("PARTY.NEW"), party_new())

    def test_names_match_the_game(self):
        x = self.exe
        for first, names in ((O.STRINGS_WEAPONS, O.WEAPONS), (O.STRINGS_ARMOUR, O.ARMOUR),
                             (O.STRINGS_WEAPON_ABBREVIATIONS, O.WEAPON_ABBREVIATIONS),
                             (O.STRINGS_CLASSES, O.CLASSES), (O.STRINGS_PEOPLE, O.PEOPLE),
                             (O.STRINGS_REAGENTS, O.REAGENTS), (O.STRINGS_SPELLS, O.SPELLS),
                             (O.STRINGS_VIRTUES, O.VIRTUES), (O.STRINGS_MONSTERS, O.MONSTER_NAMES)):
            self.assertEqual(x.strings(first, len(names)), list(names))
        towns = [p for p in O.PLACES if p.location <= O.ABYSS]
        self.assertEqual([n.rstrip("!") for n in x.strings(O.STRINGS_PLACES, len(towns))], [p.name for p in towns])
        for p in towns:
            file = x.dungeon_file(p.location) if O.is_dungeon(p.location) else x.town_file(p.location)
            self.assertEqual(file.upper(), p.file, p.name)       # DOS names: the game writes "Deceit.Dng"

    def test_rules_match_the_game(self):
        x = self.exe
        self.assertEqual(x.masks(), (O.WEAPON_MASKS, O.ARMOUR_MASKS))
        self.assertEqual(x.gates(), O.GATES)
        self.assertEqual(x.place_squares(), [(p.x, p.y) for p in O.PLACES])
        self.assertEqual(x.walkable(), sorted(O.WALKABLE))
        self.assertEqual(x.karma_offsets(), [HEADER[k].offset for k in KARMA_KEYS])
        title = self.gd.title()
        self.assertEqual(title.class_starts(), list(zip(O.CLASS_START_X, O.CLASS_START_Y)))

    def test_places_match_the_surface(self):
        world = self.gd.world
        for p in O.PLACES:
            if p.location != O.SPIRITUALITY:
                self.assertIn(world.tile_at(p.x, p.y), O.PLACE_TILES[p.kind], p.name)
        for x, y in O.GATES:
            self.assertTrue(O.can_stand(world.tile_at(x, y))[0], (x, y))
        for x, y in zip(O.CLASS_START_X, O.CLASS_START_Y):
            self.assertTrue(O.can_stand(world.tile_at(x, y))[0], (x, y))
        self.assertEqual(world.tile_at(*O.LCB_START), O.TILE_GRASS)
        ax, ay = O.place(O.ABYSS).x, O.place(O.ABYSS).y
        self.assertEqual({world.tile_at(ax + dx, ay + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                          if dx or dy}, {O.TILE_LAVA})

    def test_dungeons_start_on_a_ladder_up(self):
        for p in O.PLACES:
            if O.is_dungeon(p.location):
                d = DungeonMap(self.gd.file_bytes(p.file)[:O.DUNGEON_MAP_BYTES], p.file)
                self.assertTrue(d.at(0, *O.DUNGEON_START) & 0x10, p.name)

    def test_shapes_decoding(self):
        raw = bytes([0x12, 0x34]) + bytes(126)
        tile = decode_shapes(raw)[0]
        self.assertEqual(tile[:4], bytes([1, 2, 3, 4]))
        self.assertEqual(len(tile), 256)
        with self.assertRaises(ValueError):
            unpack_exe(b"NOTANEXE" * 10)


class GameDataWithoutFilesTests(unittest.TestCase):
    def test_nothing_found(self):
        gd = GameData(None)
        self.assertFalse(gd.has_game_files)
        self.assertFalse(gd.has_tiles)
        self.assertIsNone(gd.exe)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(probe_path(tmp))
            self.assertIsNone(find_ci(tmp, "PARTY.SAV"))


class SaveGameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="u4editor-test-")
        self.game_dir, self.saves = make_game(self.tmp, real_files=False)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open(self) -> SaveGame:
        return SaveGame(self.saves, game_dir=self.game_dir)

    def test_find(self):
        self.assertEqual(find_save_root(self.game_dir), self.saves)
        self.assertEqual(find_save_root(self.saves), self.saves)
        self.assertEqual(find_save_root(os.path.join(self.saves, "PARTY.SAV")), self.saves)
        self.assertTrue(is_save_root(self.saves))
        self.assertEqual(save_files(self.saves), ["MONSTERS.SAV", "PARTY.SAV"])
        self.assertEqual(SaveGame(self.saves).game_dir, self.game_dir)
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(find_save_root(empty))

    def test_files_come_from_the_game_folder_until_saved(self):
        g = self.open()
        self.assertEqual(g.source_of("PARTY.SAV"), "save folder")
        self.assertEqual(g.source_of("OUTMONST.SAV"), "game folder")
        self.assertTrue(g.party.started())
        self.assertEqual(g.where(), f"on the surface at {START[0]}, {START[1]}")

    def test_empty_save_folder(self):
        shutil.rmtree(self.tmp)
        os.makedirs(self.tmp)
        game, saves = make_game(self.tmp, real_files=False, saved=False)
        self.assertEqual(find_save_root(game), saves)
        g = SaveGame(saves)
        self.assertFalse(g.party.started())
        self.assertEqual(g.warnings(), [])
        self.assertEqual(g.entries()[0].label, "Not in the party")
        g.party.set("gold", 300)
        backup = g.save()
        self.assertEqual(set(os.listdir(saves)), {BACKUP_DIR_NAME, "PARTY.SAV"})
        self.assertEqual(read(os.path.join(game, "PARTY.SAV")), party_new())     # the game folder's stays
        self.assertEqual(save_files(backup), [])
        self.assertTrue(os.path.isfile(os.path.join(backup, MANIFEST)))
        g.restore(backup)                       # back to before the game saved: the game folder's files
        self.assertEqual(save_files(saves), [])
        self.assertEqual(g.party.get("gold"), 200)

    def test_without_game_folder(self):
        g = SaveGame(self.saves, game_dir="")
        self.assertIsNone(g.world)
        self.assertIn("not found", g.map_problem)
        self.assertEqual(g.check_move(*START), (True, "terrain not checked: WORLD.MAP was not found"))
        self.assertIn(g.map_problem, g.warnings())
        self.assertIn("not found in the game folder", g.enter_problem(17))

    def test_entries(self):
        g = self.open()
        e = g.entries()
        self.assertEqual([x.record.name for x in e[:3]], [AVATAR, "Iolo", "Jaana"])
        self.assertEqual([x.member for x in e], [0, 1, 2, None, None, None, None, None])
        self.assertEqual(e[0].label, "The avatar · leads the party")
        self.assertEqual(e[2].label, "Party 3")
        self.assertEqual({k: e[0].record.get(k) for k in AVATAR_STATS}, AVATAR_STATS)

    def test_check_move(self):
        g = self.open()
        self.assertEqual(g.check_move(*START), (True, ""))
        self.assertEqual(g.check_move(5, 50), (False, "water"))
        self.assertEqual(g.check_move(5, 50, O.TILE_SHIP), (True, ""))
        self.assertEqual(g.check_move(SHALLOWS_X, 50, O.TILE_SHIP), (False, "a ship needs deeper water"))
        self.assertEqual(g.check_move(*ORC), (False, "an orc is there"))
        self.assertFalse(g.check_move(121, 121)[0])
        self.assertTrue(g.check_move(121, 121, O.TILE_BALLOON, True)[0])
        self.assertEqual(g.check_move(*HORSE), (True, ""))                 # on foot beside a horse
        self.assertEqual(g.check_move(*HORSE, O.TILE_SHIP)[0], False)
        self.assertEqual(g.check_move(256, 0), (False, "outside the map"))

    def test_boarding_and_exiting(self):
        g = self.open()
        g.party._put("hull", 20)
        notes = g.move_party(*SHIP, O.TILE_SHIP)
        self.assertEqual(notes, ["The party boarded the ship there."])
        self.assertEqual((g.party.transport, g.position, g.party.get("hull")), (O.TILE_SHIP, SHIP, 50))
        self.assertIsNone(g.surface.at(*SHIP))
        g.move_party(5, 50)                                     # sailing on
        self.assertEqual(g.party.get("hull"), 50)
        self.assertEqual(g.exit_vehicle(), [])
        self.assertEqual(g.party.transport, O.ON_FOOT)
        self.assertEqual(g.surface.at(5, 50).name, "Ship")
        self.assertFalse(g.check_move(5, 50)[0])               # on foot at sea
        g.move_party(*HORSE, O.TILE_HORSE)
        self.assertEqual(g.party.transport, O.TILE_HORSE)
        self.assertIsNone(g.surface.at(*HORSE))
        ok, why = g.can_exit()
        self.assertTrue(ok, why)
        g.move_party(*BALLOON, O.TILE_BALLOON, True)
        self.assertTrue(g.party.flying)
        self.assertEqual(g.can_exit(), (False, "the balloon is flying: it must D)escend (land) first"))
        g.move_party(*BALLOON, O.TILE_BALLOON, False)
        self.assertFalse(g.party.flying)
        self.assertTrue(g.can_exit()[0])
        g.exit_vehicle()
        self.assertEqual(g.surface.at(*BALLOON).name, "Balloon")
        self.assertEqual(g.warnings(), [])

    def test_vehicles_creatures_moons(self):
        g = self.open()
        self.assertEqual(g.check_vehicle(*START, O.TILE_HORSE)[0], True)
        self.assertEqual(g.check_vehicle(*ORC, O.TILE_HORSE), (False, "an orc is there"))
        self.assertFalse(g.check_vehicle(*START, O.TILE_SHIP)[0])
        slot = g.put_vehicle(5, 60, O.TILE_SHIP)
        self.assertEqual(g.surface.slot(slot).name, "Ship")
        g.remove_object(slot)
        self.assertIsNone(g.surface.at(5, 60))
        self.assertEqual(g.remove_creatures(), 2)
        self.assertEqual(g.gate_square(), O.GATES[MOONS[0]])
        self.assertIn(O.GATE_NEAR[MOONS[1]], g.gate_target())
        g.set_moons(4, 4)
        self.assertEqual(g.gate_target(), "the Shrine of Spirituality")
        with self.assertRaises(ValueError):
            g.set_moons(8, 0)

    def test_places(self):
        g = self.open()
        places = g.places()
        self.assertEqual(len(places), 31 + 8)
        yew = next(p for p in places if p.name == "Yew")
        self.assertEqual(g.arrival(yew), (yew.x, yew.y))
        gate = next(p for p in places if p.name == "Moongate near Britain")
        spot = g.arrival(gate)
        self.assertNotEqual(spot, (gate.x, gate.y))
        self.assertLessEqual(max(abs(spot[0] - gate.x), abs(spot[1] - gate.y)), 1)
        self.assertIn("Britain", g.describe_square(*O.GATES[1]) + gate.name)
        self.assertEqual(g.describe_square(*ORC), "Orc, creature slot 0 (on grass)")

    def test_dungeons(self):
        g = self.open()
        self.assertIsNone(g.enter_problem(17))
        self.assertIn("Candle", g.enter_problem(O.ABYSS))
        before = g.monsters.to_bytes()
        self.assertEqual(g.enter_dungeon(17), ["The party entered Deceit."])
        self.assertTrue(g.in_dungeon)
        self.assertEqual((g.position, g.party.get("dng_level"), g.party.get("orientation")), ((1, 1), 0, 2))
        self.assertEqual(g.surface_position, O.place(17)[2:4])
        self.assertEqual(g.outmonst.to_bytes(), before)
        self.assertEqual(g.monsters.monsters(), [])
        self.assertEqual(g.dungeon.to_bytes(), synthetic_dungeon()[:512])
        self.assertEqual(g.warnings(), [])
        self.assertEqual(g.check_dungeon_move(0, 3, 3), (False, "a wall"))
        self.assertIn("room", g.check_dungeon_move(0, 5, 5)[1])
        g.move_in_dungeon(4, 6, 6, 1)
        self.assertEqual((g.position, g.party.get("dng_level")), ((6, 6), 4))
        with self.assertRaises(ValueError):
            g.move_in_dungeon(0, 3, 3)
        self.assertIn("in Deceit, level 5", g.where())
        self.assertEqual(g.leave_dungeon(), ["The party left Deceit."])
        self.assertEqual((g.location, g.position, g.party.get("dng_level")), (0, O.place(17)[2:4], NO_LEVEL))
        self.assertEqual(g.monsters.to_bytes(), before)
        g.party.set_item(O.CANDLE_USED, True)
        g.move_party(5, 50, O.TILE_SHIP)
        self.assertIn("on foot", g.enter_problem(O.ABYSS))

    def test_saved_in_a_dungeon(self):
        shutil.rmtree(self.tmp)
        os.makedirs(self.tmp)
        game, saves = make_game(self.tmp, real_files=False, in_dungeon=True)
        g = SaveGame(saves)
        self.assertEqual(g.location, IN_DUNGEON)
        self.assertEqual(g.surface.to_bytes(), synthetic_monsters())
        self.assertEqual(g.warnings(), [])
        g.move_party(*START)                                  # leaves the dungeon first
        self.assertEqual((g.location, g.position), (0, START))
        self.assertEqual(g.party.get("balloon"), 0)           # no torchlight on the surface

    def test_warnings(self):
        g = self.open()
        self.assertEqual(g.warnings(), [])
        g.party._put("x", 5)
        self.assertIn("could not be: water", " ".join(g.warnings()))
        g.surface.set_slot(Monster(2, 0x14, 50, 50, 0x14))
        self.assertIn("creature slot 2", " ".join(g.warnings()))

    def test_save_backup_restore(self):
        g = self.open()
        original = read(os.path.join(self.saves, "PARTY.SAV"))
        g.party.set("gold", 1234)
        g.entries()[1].record.set("str", 30)
        self.assertEqual([n for n, _ in g.pending()], ["PARTY.SAV"])
        backup = g.save()
        self.assertFalse(g.modified)
        self.assertEqual(read(os.path.join(backup, "PARTY.SAV")), original)
        self.assertEqual(g.party.get("gold"), 1234)
        self.assertEqual(SaveGame(self.saves).party.records[1].get("str"), 30)
        self.assertEqual(g.list_backups(), [backup])
        g.restore(backup)
        self.assertEqual(read(os.path.join(self.saves, "PARTY.SAV")), original)
        self.assertEqual(len(g.list_backups()), 2)
        self.assertFalse(any(n.endswith(".tmp-u4editor") for n in os.listdir(self.saves)))

    def test_backups_are_pruned(self):
        g = self.open()
        for _ in range(KEEP_BACKUPS + 3):
            g.backup()
        self.assertEqual(len(g.list_backups()), KEEP_BACKUPS)

    def test_changed_on_disk(self):
        g = self.open()
        self.assertFalse(g.changed_on_disk())
        time.sleep(0.01)
        path = os.path.join(self.saves, "PARTY.SAV")
        write(path, read(path))
        os.utime(path, (time.time() + 5, time.time() + 5))
        self.assertTrue(g.changed_on_disk())
        write(os.path.join(self.saves, "OUTMONST.SAV"), bytes(256))
        g.reload()
        self.assertFalse(g.changed_on_disk())

    def test_restore_refuses_non_saves(self):
        g = self.open()
        bad = os.path.join(self.tmp, "bad")
        os.makedirs(bad)
        with self.assertRaises(OSError):
            g.restore(bad)
        write(os.path.join(bad, "PARTY.SAV"), b"x" * 10)
        with self.assertRaises(ValueError):
            g.restore(bad)
        with self.assertRaises(ValueError):
            check_file("PARTY.SAV", bytes(PARTY_BYTES - 1))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="u4editor-cli-")
        self.game_dir, self.saves = make_game(self.tmp, real_files=False)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args) -> tuple[int, str]:
        out = io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                cli(list(args))
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
                if not isinstance(e.code, int) and e.code:
                    out.write(str(e.code))
        return code, out.getvalue()

    def test_list_show_fields_places(self):
        code, out = self.run_cli("list", self.saves)
        self.assertEqual(code, 0)
        self.assertIn("Party of 3, on foot, on the surface at 86, 108", out)
        self.assertIn("Julia, level 2 tinker, good, 200/200 hit points  (joins in Minoc)", out)
        code, out = self.run_cli("show", self.saves)
        self.assertIn("Karma     Honesty (Avatar)", out)
        self.assertIn("Items     Bell of Courage, Silver Horn", out)
        code, out = self.run_cli("show", self.saves, "jaana")
        self.assertIn("Jaana (Party 3, record 3): level 2 druid, female, good", out)
        self.assertIn("level", self.run_cli("fields")[1])
        self.assertIn("Shrine of Spirituality", self.run_cli("places")[1])

    def test_set_and_check(self):
        code, out = self.run_cli("set", self.saves, "p1", "hp=800", "max_hp=800", "xp=9999", "str=50")
        self.assertEqual(code, 0, out)
        self.assertIn("backup in", out)
        rec = SaveGame(self.saves).party.records[0]
        self.assertEqual((rec.get("xp"), rec.get("max_hp"), rec.get("hp"), rec.get("str")), (9999, 800, 800, 50))
        code, out = self.run_cli("set", self.saves, "iolo", "class=shepherd", "weapon=sling")
        self.assertEqual(code, 0, out)
        self.assertIn("Katrina is now the bard", out)
        code, out = self.run_cli("set", self.saves, "jaana", "max_hp=900")
        self.assertEqual(code, 1)
        code, out = self.run_cli("set", self.saves, "jaana", "level=6", "status=d")
        self.assertIn("Experience raised to 1600", out)
        self.assertIn("Hit points set to 0", out)
        code, out = self.run_cli("set", self.saves, "nobody", "str=1")
        self.assertIn("nobody called", out)
        code, out = self.run_cli("check", self.saves)
        self.assertEqual(code, 0, out)
        self.assertIn("PARTY.SAV: OK  round-trip=True  party of 3  (from the save folder)", out)
        self.assertIn("OUTMONST.SAV: OK  round-trip=True  0 in use  (from the game folder)", out)

    def test_party_goto_moons_dungeon(self):
        code, out = self.run_cli("party", self.saves, "join", "julia")
        self.assertEqual(code, 1)
        self.assertIn("not experienced enough", out)
        self.run_cli("set", self.saves, "p1", "xp=800", "max_hp=500")
        code, out = self.run_cli("party", self.saves, "join", "julia")
        self.assertEqual(code, 0, out)
        self.assertIn("Julia joins the party as member 4", out)
        self.assertIn("note: in the game Julia joins only while Sacrifice", out)
        code, out = self.run_cli("party", self.saves, "swap", "p2", "p4")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("party", self.saves, "leave", "iolo")
        self.assertEqual(code, 0, out)
        self.assertEqual([r.name for r in SaveGame(self.saves).party.party()], [AVATAR, "Julia", "Jaana"])
        code, out = self.run_cli("party", self.saves, "set", "gold=9999", "item_candle_lit=1", "skull=destroyed",
                                 "stone_black=1", "karma_humility=0")
        self.assertEqual(code, 0, out)
        p = SaveGame(self.saves).party
        self.assertEqual((p.get("gold"), p.skull_state(), p.karma(7)), (9999, 2, 0))
        self.assertTrue(p.has_item(O.CANDLE_USED) and p.has_bit("stones", 0x80) and p.has_bit("runes", 0x80))
        code, out = self.run_cli("goto", self.saves, "moongate near britain")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("goto", self.saves, "5,5")
        self.assertEqual(code, 1)
        self.assertIn("water", out)
        code, out = self.run_cli("moons", self.saves, "4", "4")
        self.assertIn("Shrine of Spirituality", out)
        code, out = self.run_cli("dungeon", self.saves, "enter", "deceit")
        self.assertEqual(code, 0, out)
        self.assertIn("in Deceit", self.run_cli("list", self.saves)[1])
        code, out = self.run_cli("dungeon", self.saves, "leave")
        self.assertEqual(code, 0, out)
        self.assertEqual(SaveGame(self.saves).location, 0)

    def test_check_reports_problems(self):
        write(os.path.join(self.saves, "MONSTERS.SAV"), b"short")
        code, out = self.run_cli("check", self.saves)
        self.assertEqual(code, 1)
        self.assertIn("MONSTERS.SAV: PROBLEM", out)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="u4editor-install-")
        self.dest = os.path.join(self.tmp, "u4-save-editor")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def install(self) -> str:
        done = subprocess.run([sys.executable, os.path.join(PROJECT, "tools", "install.py"), self.dest],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_launcher_is_executable(self):
        self.assertTrue(os.access(os.path.join(PROJECT, LAUNCHER), os.X_OK),
                        f"{LAUNCHER} starts with a double-click (or as ./{LAUNCHER}) only when it is executable")

    def test_install_keeps_permissions(self):
        self.install()
        launcher = os.path.join(self.dest, LAUNCHER)
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertFalse(os.path.exists(os.path.join(self.dest, "config.mk")))
        os.chmod(launcher, 0o644)           # an install from before the launcher was executable
        self.assertIn("1 file(s) updated", self.install())
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertIn("0 file(s) updated", self.install())


if __name__ == "__main__":
    unittest.main()
