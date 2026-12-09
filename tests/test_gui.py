"""GUI tests, run headless (QT_QPA_PLATFORM=offscreen). Needs PySide6 or PyQt6.

Works on a made-up game and save folder in a temporary folder (u4testdata.make_game), so real saves are
never touched. When the real AVATAR.EXE and SHAPES.EGA are found they are copied in for the tile pictures.
"""

import os
import shutil
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import u4testdata as T                                  # noqa: E402
from u4testdata import make_game, read, write           # noqa: E402

try:
    from u4gui.qt import QtCore, QtGui, QtWidgets
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

from u4save import objects as O                         # noqa: E402
from u4save.gamedata import GameData                    # noqa: E402
from u4save.party import PartyFile, stock_key           # noqa: E402
from u4save.savegame import BACKUP_DIR_NAME, MANIFEST   # noqa: E402
from u4save.world import MonsterTable                   # noqa: E402

_APP = None


def app():
    global _APP
    if _APP is None:
        _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def contrast(a: str, b: str) -> float:
    """The WCAG contrast ratio of two '#rrggbb' colours, from 1 (the same) to 21 (black on white)."""
    def luminance(colour):
        def channel(v):
            v /= 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = (channel(int(colour[i:i + 2], 16)) for i in (1, 3, 5))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@unittest.skipUnless(HAVE_QT, "Qt for Python not installed")
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from u4gui import theme
        theme.apply(app(), "dark")

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="u4editor-gui-")
        self.game_dir, self.saves = make_game(self.tmp)
        self.party_path = os.path.join(self.saves, "PARTY.SAV")
        self.raw_party = read(self.party_path)
        self.gd = GameData(self.game_dir)
        self.settings = QtCore.QSettings(os.path.join(self.tmp, "test.ini"), QtCore.QSettings.Format.IniFormat)
        # never block on dialogs during tests
        mb = QtWidgets.QMessageBox
        self._saved = (mb.question, mb.warning, mb.critical, mb.information)
        self.warnings = []
        mb.question = staticmethod(lambda *a, **k: mb.StandardButton.Yes)
        mb.warning = staticmethod(lambda *a, **k: self.warnings.append(a[2] if len(a) > 2 else a))
        mb.critical = staticmethod(lambda *a, **k: self.fail(a[2] if len(a) > 2 else a))
        mb.information = staticmethod(lambda *a, **k: self.warnings.append(a[2] if len(a) > 2 else a))
        self.win = self.make_window()

    def make_window(self):
        from u4gui import app as A
        win = A.MainWindow(A.Context(self.gd), self.settings)
        self.assertTrue(win.open_root(self.saves))
        return win

    def close_window(self):
        self.win.game = None
        self.win.close()
        self.win.deleteLater()                     # or later theme changes restyle every old window
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)

    def tearDown(self):
        self.close_window()
        mb = QtWidgets.QMessageBox
        (mb.question, mb.warning, mb.critical, mb.information) = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    @property
    def g(self):
        return self.win.game

    @property
    def rec(self):
        return self.win.entry.record

    def show(self, key):
        page = self.win.pages[key]
        self.win.tabs.setCurrentWidget(page)
        return page

    def select(self, name):
        self.win.select_record(next(r.index for r in self.g.party.records if r.name == name))
        self.assertEqual(self.rec.name, name)

    def titles(self):
        from u4gui.qt import ROLE_INFO
        return [self.win.slot_list.item(i).data(ROLE_INFO)["title"] for i in range(self.win.slot_list.count())]

    def message(self) -> str:
        return self.win.statusBar().currentMessage()

    # -- tests ---------------------------------------------------------------------------------
    def test_loaded(self):
        win = self.win
        self.assertEqual(self.titles(), [T.AVATAR, "Iolo", "Jaana", "Mariah", "Julia", "Dupre", "Shamino",
                                         "Katrina"])
        self.assertEqual(win.h_title.text(), T.AVATAR)
        self.assertIn("Level 3 Fighter, male", win.h_sub.text())
        self.assertIn("The avatar · leads the party", win.h_sub.text())
        self.assertFalse(win.save_btn.isEnabled())
        self.assertFalse(win.blank.isVisibleTo(win))
        self.assertFalse(win.warn.isVisibleTo(win))
        self.assertIn("Ultima 4", win.data_label.text())
        self.assertTrue(all(win.tabs.isTabEnabled(i) for i in range(win.tabs.count())))

    def test_character_page(self):
        page = self.show("character")
        page.attrs["str"].setValue(50)
        self.assertEqual(self.rec.get("str"), 50)
        self.assertEqual(page.attrs["str"].spin.maximum(), O.ATTR_MAX)
        self.assertTrue(self.win.save_btn.isEnabled())
        self.assertTrue(self.win.windowTitle().endswith(" *"))
        page.name.setText("Avatar")
        page._name_done()
        self.assertEqual(self.rec.name, "Avatar")
        self.assertEqual(self.titles()[0], "Avatar")
        self.select("Jaana")
        self.assertIn("A druid readies", page.class_hint.text())
        self.assertIn("one and a half times the intelligence", page.mp_hint.text())
        page.mp.setValue(30)                                    # a druid with 13 intelligence: 19 at most
        self.assertEqual(self.rec.get("mp"), 19)
        self.assertIn("only up to 19", self.message())
        page.attrs["int"].setValue(10)
        self.assertEqual(self.rec.get("mp"), 15)
        self.assertIn("magic points lowered to 15", self.message())
        page.status.set_data_silently(O.DEAD)
        page._choice_changed("status", page.status)
        self.assertEqual(self.rec.get("hp"), 0)
        self.assertFalse(page.hp.isEnabled())
        self.assertIn("Dead", page.hp_hint.text())
        page.heal()
        self.assertEqual((self.rec.get("status"), self.rec.get("hp"), self.rec.get("mp")), (O.GOOD, 200, 15))
        page.char_class.set_data_silently(O.CLASSES.index("Mage"))
        page._choice_changed("class", page.char_class)
        self.assertEqual(self.rec.class_name, "Mage")
        self.assertIn("Mariah is now the druid", self.message())
        self.assertEqual(sorted(r.cls for r in self.g.party.records), list(range(8)))
        rows = [lab.text() for lab in page.limits.rows]
        self.assertEqual(len(rows), len(O.LIMITS))
        for (what, most, _), text in zip(O.LIMITS, rows):
            self.assertIn(f"<b>{what}</b> ({most})", text)

    def test_level_and_hit_points(self):
        page = self.show("character")
        rec = self.rec                                          # the avatar: 205 experience, level 3, a party of 3
        self.assertEqual((page.level.value(), page.max_hp.value()), (3, 300))
        self.assertFalse(page.visit_btn.isEnabled())
        page.max_hp.setValue(250)                               # snaps to what the game has
        self.assertEqual(rec.get("max_hp"), 300)
        self.assertIn("no maximum of 250", self.message())
        page.xp.setValue(1700)
        self.assertTrue(page.visit_btn.isEnabled())
        self.assertIn("Lord British would raise them to 600", page.max_hint.text())
        page.visit_british()
        self.assertEqual((rec.get("max_hp"), rec.get("hp"), page.level.value()), (600, 600, 6))
        page.level.setValue(8)
        self.assertEqual((rec.get("xp"), rec.get("max_hp")), (6400, 800))
        self.assertIn("Experience raised to 6400", self.message())
        page.xp.setValue(150)                                   # level 2: Jaana must go
        self.assertEqual((rec.get("max_hp"), rec.get("hp"), self.g.party.members), (200, 200, 2))
        self.assertIn("Jaana left the party", self.message())
        self.assertEqual(self.win.slot_list.count(), 8)
        page.level.setValue(1)                                   # the avatar leads two: refused
        self.assertEqual(rec.get("max_hp"), 200)
        self.assertIn("leads a party of 2", " ".join(map(str, self.warnings)))

    def test_max_hp_from_another_editor(self):
        p = PartyFile(self.raw_party)
        p.records[1]._put("max_hp", 350)
        write(self.party_path, p.to_bytes())
        self.close_window()
        self.win = self.make_window()
        self.select("Iolo")
        page = self.show("character")
        self.assertIn("100, 200", page.max_hint.text())
        self.assertIn("100, 200", self.win.warn.text())
        page.max_hp.setValue(300)                               # Iolo has 240 experience: 300 at most
        self.assertEqual(self.rec.get("max_hp"), 300)
        self.assertNotIn("100, 200", self.win.warn.text())

    def test_typed_number_is_kept_on_save(self):
        page = self.show("character")
        self.win.show()
        self.win.activateWindow()
        page.xp.setFocus()
        app().processEvents()
        if QtWidgets.QApplication.focusWidget() is None:
            self.skipTest("no focus on this platform")
        page.xp.lineEdit().setText("1234")                         # typed, Enter not pressed
        self.assertEqual(self.rec.get("xp"), 205)
        self.win.save()
        self.assertEqual(PartyFile(read(self.party_path)).records[0].get("xp"), 1234)

    def test_inventory_page(self):
        page = self.show("inventory")
        page.food.setValue(9999)
        self.assertEqual(self.g.party.get("food"), O.FOOD_MAX)
        page.supplies["torches"].setValue(99)
        self.assertEqual(self.g.party.get("torches"), 99)
        mace = O.WEAPONS.index("Mace")
        page.counts["weapon", mace].setValue(5)
        self.assertEqual(self.g.party.count("weapon", mace), 5)
        self.select("Iolo")
        combo = page.ready["weapon"]
        combo.setCurrentIndex(combo.findData(mace))
        self.assertEqual(self.rec.get("weapon"), mace)
        self.assertEqual(self.g.party.count("weapon", mace), 4)
        self.assertEqual(self.g.party.count("weapon", O.WEAPONS.index("Sling")), 2)
        dagger = O.WEAPONS.index("Dagger")
        combo.setCurrentIndex(combo.findData(dagger))
        self.assertIn("None owned", " ".join(map(str, self.warnings)))
        self.assertEqual(self.rec.get("weapon"), mace)
        page.give_best()
        self.assertEqual((self.rec.get("weapon"), self.rec.get("armour")), (O.MYSTIC_SWORD, O.MYSTIC_ROBE))
        page.set_all("reagent", 99)
        self.assertTrue(all(self.g.party.count("reagent", i) == 99 for i in range(8)))
        page.fill_up()
        self.assertEqual((self.g.party.get("gold"), self.g.party.get("sextants")), (O.GOLD_MAX, 99))

    def test_virtues_page(self):
        page = self.show("virtues")
        self.assertTrue(page.eighth[0].isChecked())
        self.assertFalse(page.karma[0].isEnabled())
        self.assertIn("below 40", page.who[4].text())               # Julia, Sacrifice 25
        page.karma[4].setValue(60)
        self.assertEqual(self.g.party.karma(4), 60)
        page.eighth[6].setChecked(True)
        self.assertEqual(self.g.party.karma(6), 0)
        self.assertTrue(page.bits["runes", 6].isChecked())
        self.assertIn("Added the rune of Spirituality", self.message())
        page.bits["runes", 0].setChecked(False)
        self.assertEqual(self.g.party.karma(0), 99)
        page.items[O.CANDLE_USED].setChecked(True)
        self.assertTrue(page.items[O.BOOK].isChecked() and page.items[O.BELL_USED].isChecked())
        page.skull.setCurrentIndex(2)
        self.assertEqual(self.g.party.skull_state(), 2)
        page.all_eighths()
        self.assertEqual(self.g.party.eighths(), list(range(8)))
        self.assertIn("8 of 8", page.karma_hint.text())
        self.assertEqual(self.g.warnings(), [])

    def test_party_page(self):
        page = self.show("party")
        rows = [who.text() for _, who, *_ in page.rows[:3]]
        self.assertIn("Tester", rows[0])
        self.assertFalse(page.rows[0][5].isEnabled(), "the avatar cannot leave")
        self.assertFalse(page.rows[1][2].isEnabled(), "nobody moves above the avatar")
        self.assertFalse(page.waiting[0][2].isEnabled())           # the avatar is only level 3
        self.assertIn("not experienced enough", page.waiting[0][1].text())
        page.swap(2, 1)
        self.assertEqual([r.name for r in self.g.party.party()], [T.AVATAR, "Jaana", "Iolo"])
        page.leave(2)
        self.assertEqual(self.g.party.members, 2)
        self.assertEqual(self.win.slot_list.count(), 8)
        page.join(0)                                               # Iolo comes back
        self.assertEqual([r.name for r in self.g.party.party()], [T.AVATAR, "Jaana", "Iolo"])
        self.assertEqual(self.rec.name, "Iolo", "the window shows who joined")
        page.moves.setValue(5000)
        self.assertEqual(self.g.party.get("moves"), 5000)
        page.visit_all()
        page.arm_all()
        self.assertTrue(all(r.get("weapon") == O.MYSTIC_SWORD for r in self.g.party.party()))

    def test_menu_join_and_leave(self):
        self.g.party.records[0].set("xp", 800)
        self.g.party.records[0].set("max_hp", 500)
        self.select("Katrina")
        self.win._refresh_header()
        self.assertTrue(self.win.act_join.isEnabled())
        self.win.join_selected()
        self.assertEqual(self.g.party.members, 4)
        self.assertEqual(self.rec.name, "Katrina")
        self.assertTrue(self.win.act_leave.isEnabled())
        self.win.leave_selected()
        self.assertEqual(self.g.party.members, 3)
        self.select(T.AVATAR)
        self.assertFalse(self.win.act_leave.isEnabled())

    def test_map_moves_boarding_and_vehicles(self):
        page = self.show("map")
        self.assertEqual(page.view.selected, T.START)
        page._select(*T.SHIP)
        page.arrive.setCurrentIndex(2)                              # by ship
        self.assertTrue(page.move_btn.isEnabled())
        self.assertIn("boards the one standing there", page.sel_status.text())
        page.move_here()
        self.assertEqual((self.g.party.transport, self.g.position), (O.TILE_SHIP, T.SHIP))
        self.assertIn("boarded the ship", self.message())
        page._select(5, 60)
        self.assertTrue(page.move_btn.isEnabled())
        page.move_here()
        self.assertTrue(page.exit_btn.isEnabled())
        page.exit_vehicle()
        self.assertEqual(self.g.party.transport, O.ON_FOOT)
        self.assertEqual(self.g.surface.at(5, 60).name, "Ship")
        page._select(5, 61)
        self.assertFalse(page.move_btn.isEnabled())                 # on foot at sea
        self.assertIn("water", page.sel_status.text())
        page._activated(*T.HORSE)                                   # double-click: on foot next to the horse
        page._select(*T.HORSE)
        page.arrive.setCurrentIndex(1)
        page.move_here()
        self.assertTrue(O.is_horse(self.g.party.transport))
        page._select(121, 121)
        page.arrive.setCurrentIndex(4)                              # the balloon, flying, over the mountains
        self.assertTrue(page.move_btn.isEnabled())
        page.move_here()
        self.assertTrue(self.g.party.flying)
        self.assertIsNone(self.g.surface.at(*T.BALLOON), "there is only one balloon")
        self.assertIn("The balloon came over from 92, 112", self.message())
        self.assertIn("flying", page.exit_note.text())
        page.arrive.setCurrentIndex(3)                              # land it: not on mountains
        self.assertFalse(page.move_btn.isEnabled())
        self.assertIn("lands only on grass", page.sel_status.text())
        page.put_kind.setCurrentIndex(page.put_kind.findData(O.TILE_HORSE))
        page._select(100, 100)
        self.assertTrue(page.put_btn.isEnabled())
        page.put_vehicle()
        self.assertEqual(self.g.surface.at(100, 100).name, "Horse")
        page._remove_selected_square()
        self.assertIsNone(self.g.surface.at(100, 100))
        self.assertEqual(self.g.warnings(), [])

    def test_map_moons_places_creatures_hull(self):
        page = self.show("map")
        page.moons[0].setCurrentIndex(4)
        page.moons[1].setCurrentIndex(4)
        self.assertEqual(self.g.party.phases(), (4, 4))
        self.assertIn("Shrine of Spirituality", page.moon_state.text())
        page.place_filter.setText("yew")
        visible = [page.places.item(i).text() for i in range(page.places.count()) if not page.places.item(i).isHidden()]
        self.assertTrue(any(t.startswith("Yew") for t in visible), visible)
        items = [page.places.item(i) for i in range(page.places.count())]
        yew = next(item for item in items if item.text().startswith("Yew"))
        page._place_activated(yew)
        self.assertEqual(self.g.position, (O.place(8).x, O.place(8).y))
        self.assertTrue(page.clear_btn.isEnabled())
        page.remove_monsters()
        self.assertEqual(self.g.surface.creatures(), [])
        self.assertFalse(page.clear_btn.isEnabled())
        self.assertEqual(page.hull.maximum(), 50)                   # no Wheel: 50 at most
        self.assertIn("Without the Wheel", page.hull_note.text())
        self.g.party.set_item(O.WHEEL, True)
        page.refresh()
        page.hull.setValue(99)
        self.assertEqual(self.g.party.get("hull"), 99)

    def test_map_dungeons(self):
        page = self.show("map")
        self.assertTrue(page.enter_btn.isEnabled())
        page.enter_combo.setCurrentIndex(page.enter_combo.findData(O.ABYSS))
        self.assertFalse(page.enter_btn.isEnabled())
        self.assertIn("Candle", page.enter_note.text())
        page.enter_combo.setCurrentIndex(page.enter_combo.findData(18))
        page.enter_dungeon()
        self.assertEqual(self.g.location, 18)
        self.assertTrue(page.dng_view.isVisibleTo(page))
        self.assertIn("Despise", page.dng_state.text())
        page._dungeon_clicked(3, 3)
        self.assertFalse(page.dng_move.isEnabled())                 # a wall
        page.dng_level.setValue(3)
        page._dungeon_clicked(6, 6)
        self.assertTrue(page.dng_move.isEnabled())
        page.move_in_dungeon()
        self.assertEqual((self.g.party.get("dng_level"), self.g.position), (2, (6, 6)))
        page.dng_facing.setCurrentIndex(1)
        self.assertEqual(self.g.party.get("orientation"), 1)
        self.assertFalse(page.dng_view.grab().isNull())
        page.leave_dungeon()
        self.assertEqual((self.g.location, self.g.position), (0, (O.place(18).x, O.place(18).y)))
        self.assertFalse(page.dng_view.isVisibleTo(page))
        self.win.save()
        for name in ("PARTY.SAV", "MONSTERS.SAV", "OUTMONST.SAV", "DNGMAP.SAV"):
            self.assertTrue(os.path.isfile(os.path.join(self.saves, name)), name)
        self.assertEqual(read(os.path.join(self.saves, "MONSTERS.SAV")), T.synthetic_monsters())

    def test_map_view_draws(self):
        page = self.show("map")
        for z in (4, 8, 16, 32):
            page.zoom.setCurrentIndex(page.zoom.findData(z))
            self.assertEqual(page.view.width(), O.MAP_W * z)
            self.assertFalse(page.view.grab(QtCore.QRect(80 * z, 80 * z, 300, 300)).isNull())
        self.assertIsNotNone(page.view.small)
        self.assertFalse(page.no_map.isVisibleTo(page))

    def test_map_side_column_is_never_cut_off(self):
        """The cards beside the map fit their column with any font: the column widens rather than cut them."""
        before = app().font()

        def settle():
            for _ in range(3):
                app().processEvents()

        def assert_fits(page, why):
            shown = page.side.viewport().width()
            self.assertLessEqual(page.side.widget().width(), shown, why)
            for box in page.side.widget().findChildren(QtWidgets.QGroupBox):
                if box.isVisibleTo(page.side):
                    self.assertLessEqual(box.geometry().right(), shown, f"{box.title()}: {why}")

        try:
            widths = []
            for points in (10, 14):
                font = QtGui.QFont("Noto Sans")
                font.setPointSize(points)
                app().setFont(font)                                 # the desktop's font, as at start-up
                self.close_window()
                self.win = self.make_window()
                page = self.show("map")
                self.win.resize(1280, 800)
                self.win.show()
                settle()
                assert_fits(page, f"{points} pt, on the surface")
                page.enter_combo.setCurrentIndex(page.enter_combo.findData(18))
                page.enter_dungeon()                                # the dungeon's buttons show up
                settle()
                assert_fits(page, f"{points} pt, in a dungeon")
                widths.append((page.side.width(), QtGui.QFontInfo(font).family()))
                page.leave_dungeon()
            (usual, family), (big, _) = widths
            if family == "Noto Sans":                               # KDE's font, when it is installed
                self.assertEqual(usual, page.side.width_wanted, "at the usual font the column keeps its width")
            self.assertGreater(big, usual, "with a big font it widens")
        finally:
            app().setFont(before)
            settle()

    def test_advanced_page(self):
        page = self.show("advanced")
        row = page.rec_table.keys.index("str")
        page.rec_table.item(row, 2).setText("44")
        self.assertEqual(self.rec.get("str"), 44)
        row = page.rec_table.keys.index("max_hp")
        page.rec_table.item(row, 2).setText("350")                 # ruled: refused
        self.assertEqual(self.rec.get("max_hp"), 300)
        self.assertTrue(self.warnings)
        row = page.head_table.keys.index("gold")
        page.head_table.item(row, 2).setText("0x100")
        self.assertEqual(self.g.party.get("gold"), 256)
        row = page.head_table.keys.index("members")
        page.head_table.item(row, 2).setText("5")                  # ruled: the avatar is level 3
        self.assertEqual(self.g.party.members, 3)
        page.mons.item(0, 2).setText("91")
        self.assertEqual(self.g.monsters.slot(0).x, 91)
        page.mons.item(1, 3).setText("300")
        self.assertIn("one byte", " ".join(map(str, self.warnings)))
        page.hex_choice.setCurrentIndex(page.hex_choice.findData("party"))
        self.assertIn("font-weight:700", page.raw.toHtml().replace(" ", ""))
        page.table_choice.setCurrentIndex(1)
        self.assertEqual(page.mons.item(0, 1).text(), "-")         # OUTMONST.SAV: empty

    def test_save_writes_files_and_backup(self):
        page = self.show("character")
        page.attrs["dex"].setValue(33)
        self.show("map").moons[1].setCurrentIndex(0)
        self.win.save()
        self.assertEqual(PartyFile(read(self.party_path)).records[0].get("dex"), 33)
        self.assertEqual(PartyFile(read(self.party_path)).get("felucca"), 0)
        self.assertEqual(read(os.path.join(self.game_dir, "PARTY.SAV")), T.party_new(), "the game folder is never "
                                                                                       "written")
        (backup,) = os.listdir(os.path.join(self.saves, BACKUP_DIR_NAME))
        backup = os.path.join(self.saves, BACKUP_DIR_NAME, backup)
        self.assertEqual(read(os.path.join(backup, "PARTY.SAV")), self.raw_party)
        self.assertEqual(read(os.path.join(backup, MANIFEST)).decode().split(), ["MONSTERS.SAV", "PARTY.SAV"])
        self.assertFalse(self.win.save_btn.isEnabled())
        self.assertTrue(self.message().startswith(
            f"Saved PARTY.SAV in {self.saves}. The files before are backed up in {backup}"))
        page = self.show("character")
        page.attrs["dex"].setValue(40)
        self.win.revert()
        self.assertEqual(self.rec.get("dex"), 33)
        from u4gui.dialogs import BackupsDialog
        dlg = BackupsDialog(self.g, self.win)
        self.assertEqual(dlg.list.count(), 1)
        self.assertIn(f"party: {T.AVATAR}, Iolo, Jaana; at 86, 108", dlg.list.item(0).text())
        self.g.restore(backup)
        self.assertEqual(read(self.party_path), self.raw_party)

    def test_untouched_save_stays_identical(self):
        for key in self.win.pages:
            self.show(key)
        for i in range(self.win.slot_list.count()):
            self.win.slot_list.setCurrentRow(i)
        self.assertFalse(self.g.modified)
        self.win.save()
        self.assertEqual(read(self.party_path), self.raw_party)
        self.assertEqual(read(os.path.join(self.saves, "MONSTERS.SAV")), T.synthetic_monsters())
        self.assertFalse(os.path.exists(os.path.join(self.saves, BACKUP_DIR_NAME)))
        self.assertFalse(os.path.exists(os.path.join(self.saves, "OUTMONST.SAV")))

    def test_changed_on_disk_is_not_overwritten(self):
        self.show("character").attrs["str"].setValue(40)
        write(self.party_path, self.raw_party)                      # as if the game saved meanwhile
        os.utime(self.party_path, (time.time() + 5, time.time() + 5))
        self.win.save()                                             # the warning answers 'no'
        self.assertEqual(read(self.party_path), self.raw_party)
        self.assertIn("changed on disk", " ".join(map(str, self.warnings)))

    def test_make_legend(self):
        self.select("Jaana")
        self.win.make_legend()
        rec = self.rec
        self.assertEqual([rec.get(k) for k, _ in O.ATTRIBUTES], [O.ATTR_MAX] * 3)
        self.assertEqual((rec.get("xp"), rec.get("max_hp"), rec.get("hp"), rec.get("mp")), (9999, 800, 800, 75))
        self.assertEqual(rec.get("weapon"), O.MYSTIC_SWORD)
        self.assertEqual(rec.warnings(), [])

    def test_first_run_with_empty_cloud_saves(self):
        """GOG before the game ever saved: cloud_saves is empty and the game folder's PARTY.SAV holds no game."""
        self.close_window()
        for name in os.listdir(self.saves):
            os.remove(os.path.join(self.saves, name))
        self.win = self.make_window()
        self.assertEqual(self.g.root, self.saves)
        self.assertEqual(self.titles(), O.COMPANIONS)
        self.assertTrue(self.win.blank.isVisibleTo(self.win))
        self.assertIn("No game has been started", self.win.blank.label.text())
        self.assertEqual([self.win.tabs.isTabEnabled(i) for i in range(6)], [False] * 5 + [True])
        self.assertFalse(self.win.save_btn.isEnabled())
        self.assertEqual(self.g.warnings(), [])
        self.assertEqual(os.listdir(self.saves), [])

    def test_saved_in_a_dungeon(self):
        self.close_window()
        shutil.rmtree(self.tmp)
        os.makedirs(self.tmp)
        self.game_dir, self.saves = make_game(self.tmp, in_dungeon=True)
        self.gd = GameData(self.game_dir)
        self.win = self.make_window()
        page = self.show("map")
        self.assertIn("Despise", page.pos_label.text())
        self.assertEqual(page.view.selected, (O.place(T.IN_DUNGEON).x, O.place(T.IN_DUNGEON).y))
        self.assertEqual(len(self.g.surface.monsters()), 5)         # OUTMONST.SAV: the surface as it waits
        self.assertFalse(self.win.warn.isVisibleTo(self.win))
        page._select(*T.START)
        page.move_here()                                            # out of the dungeon and over there
        self.assertEqual((self.g.location, self.g.position), (0, T.START))
        self.assertEqual(MonsterTable(self.g.monsters.to_bytes()).to_bytes(), T.synthetic_monsters())

    def test_theme_switch(self):
        self.win.set_theme("light")
        self.win.set_theme("dark")
        self.assertEqual(self.settings.value("theme"), "dark")

    def test_scroll_bars_stand_out(self):
        """Every scroll bar draws its handle in the theme's colour on a track of its own: those of the pages and
        the map (scroll areas, whose bars a rule meant for the pages' contents once made transparent) as well
        as those of the tables."""
        from u4gui import theme
        self.win.show()
        seen = set()
        for mode in ("light", "dark"):
            self.win.set_theme(mode)
            for key in ("map", "advanced"):
                page = self.show(key)
                app().processEvents()
                for bar in page.findChildren(QtWidgets.QScrollBar):
                    if not bar.isVisible() or bar.maximum() == 0:
                        continue
                    img = bar.grab().toImage()
                    if bar.orientation() == QtCore.Qt.Orientation.Vertical:       # along its middle
                        line = {img.pixelColor(img.width() // 2, y).name() for y in range(img.height())}
                    else:
                        line = {img.pixelColor(x, img.height() // 2).name() for x in range(img.width())}
                    area = bar.parentWidget().parentWidget()
                    why = f"{mode}: a scroll bar of a {type(area).__name__} on the {key} tab"
                    self.assertIn(theme.CURRENT["scroll"], line, f"{why} shows no handle")
                    self.assertIn(theme.CURRENT["scroll_track"], line, f"{why} shows no track")
                    seen.add(isinstance(area, QtWidgets.QScrollArea))
        self.assertEqual(seen, {True, False}, "scroll areas' bars and tables' bars were both looked at")

    def test_without_game_files(self):
        self.win._set_gamedata(GameData(None))              # as if the game files were nowhere to be found
        self.win._reload_pages()
        page = self.show("map")
        self.assertTrue(page.no_map.isVisibleTo(self.win))
        page._select(2, 2)
        self.assertTrue(page.move_btn.isEnabled(), "the party can still be moved (unchecked)")
        page.move_here()
        self.assertEqual(self.g.position, (2, 2))
        self.assertIn("No WORLD.MAP", self.win.warn.text())
        self.assertFalse(page.view.grab(QtCore.QRect(0, 0, 100, 100)).isNull())
        self.win._set_gamedata(self.gd)
        self.win._reload_pages()
        self.assertFalse(page.no_map.isVisibleTo(self.win))
        self.assertIn("could not be: water", self.win.warn.text())
        self.assertEqual(stock_key("weapon", 1), "weapon_staff")


@unittest.skipUnless(HAVE_QT, "Qt for Python not installed")
class ThemeTests(unittest.TestCase):
    def test_scroll_bar_colours_stand_out(self):
        """In both themes the scroll bar's handle, also under the mouse and while dragged (the accent), stands
        at least 3:1 (WCAG's least for controls) from its track and from every surface a scroll bar lies on."""
        from u4gui import theme
        for name, c in (("dark", theme.DARK), ("light", theme.LIGHT)):
            for handle in ("scroll", "scroll_hover", "accent"):
                for under in ("scroll_track", "window", "panel", "panel2", "base"):
                    self.assertGreaterEqual(contrast(c[handle], c[under]), 3.0, f"{name}: {handle} on {under}")


if __name__ == "__main__":
    unittest.main()
