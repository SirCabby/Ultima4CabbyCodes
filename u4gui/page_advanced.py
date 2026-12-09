"""Advanced page: every field of the character record and of the party as raw numbers, the monster tables,
and a hex view of the files."""

from __future__ import annotations

import html

from u4save import objects as O
from u4save.character import FIELDS, RECORD_SIZE
from u4save.party import HEADER
from u4save.world import CREATURE_SLOTS, MON_SLOTS

from . import theme
from .page_character import Page
from .qt import QtGui, QtWidgets, Qt
from .widgets import Combo, banner, card, label

MON_HEADERS = ["Tile", "What", "X", "Y", "Kind", "X before", "Y before", "Moves", "Talks"]
MON_FIELD = {0: "tile", 2: "x", 3: "y", 4: "kind", 5: "prev_x", 6: "prev_y", 7: "move", 8: "talk"}
TABLES = [("MONSTERS.SAV: where the party is", "monsters"), ("OUTMONST.SAV: the surface, kept while in a "
                                                             "dungeon", "outmonst")]
HEX_VIEWS = [("The character's record", "record"), ("PARTY.SAV", "party"), ("MONSTERS.SAV", "monsters"),
             ("OUTMONST.SAV", "outmonst"), ("DNGMAP.SAV", "dungeon")]
# Fields that keep to the game's rules even here: maximum hit points follow the experience, hit points stay
# at or below the maximum, the eight classes stay different, and the party is no bigger than the avatar's
# level allows (Record.set, PartyFile.set).
RULED = ("hp", "max_hp", "xp", "class")
HEAD_RULED = ("members",)


def parse_number(text: str) -> int:
    """'12', '0x0c' or a single letter (its character code, for the status)."""
    text = text.strip()
    if len(text) == 1 and not text.isdigit():
        return ord(text)
    word = text.split()[0] if text else ""
    return int(word, 16) if word.lower().startswith("0x") else int(word, 10)


class FieldTable(QtWidgets.QTableWidget):
    """Offset, field and value rows for a dict of fields (the character record or the party)."""

    def __init__(self, fields: dict, min_height: int):
        super().__init__(len(fields), 3)
        self.fields = fields
        self.keys = list(fields)
        self.setHorizontalHeaderLabels(["Offset", "Field", "Value"])
        self.verticalHeader().hide()
        self.setAlternatingRowColors(True)
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.setMinimumHeight(min_height)
        mono = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        for r, key in enumerate(self.keys):
            f = fields[key]
            off = QtWidgets.QTableWidgetItem(f"{f.offset:#06x}")
            off.setFont(mono)
            off.setFlags(Qt.ItemFlag.ItemIsEnabled)
            name = QtWidgets.QTableWidgetItem(f"{f.label}  ({key}{f' · {f.size} bytes' if f.size > 1 else ''})")
            name.setFlags(Qt.ItemFlag.ItemIsEnabled)
            name.setToolTip(f.tip)
            self.setItem(r, 0, off)
            self.setItem(r, 1, name)
            self.setItem(r, 2, QtWidgets.QTableWidgetItem(""))

    def show_values(self, values: list[str], editable: bool):
        for r, text in enumerate(values):
            it = self.item(r, 2)
            it.setText(text)
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            if editable:
                flags |= Qt.ItemFlag.ItemIsEditable
            it.setFlags(flags)


class AdvancedPage(Page):
    needs_character = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self._loading = False
        inner = QtWidgets.QWidget()
        root = QtWidgets.QVBoxLayout(inner)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)
        root.addWidget(banner("<b>Raw values.</b> Numbers typed here go into the files exactly as given, without "
                              "the checks and the keeping-in-step the other tabs do (a location typed here does "
                              "not load a dungeon's map, and a transport typed here does not board anything). "
                              "The exceptions keep the characters valid: hit points, maximum hit points (100, "
                              "200 … up to what the experience allows), experience and class keep to the game's "
                              "rules here too, and so does the size of the party. The status takes a letter "
                              "(G, P, S, D). The editor makes a backup on every save.", warn=True))

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        box, g = card("Character record", QtWidgets.QVBoxLayout)
        self.rec_title = label("", "hint", True)
        g.addWidget(self.rec_title)
        self.rec_table = FieldTable(FIELDS, 420)
        self.rec_table.itemChanged.connect(self._record_edited)
        g.addWidget(self.rec_table)
        row.addWidget(box, 1)
        box, g = card("PARTY.SAV", QtWidgets.QVBoxLayout)
        self.head_title = label("", "hint", True)
        g.addWidget(self.head_title)
        self.head_table = FieldTable(HEADER, 420)
        self.head_table.itemChanged.connect(self._header_edited)
        g.addWidget(self.head_table)
        row.addWidget(box, 1)
        root.addLayout(row)

        box, g = card("Monster tables", QtWidgets.QVBoxLayout)
        bar = QtWidgets.QHBoxLayout()
        self.table_choice = Combo(TABLES)
        self.table_choice.currentIndexChanged.connect(lambda _: self.load(self.game, self.entry))
        bar.addWidget(self.table_choice)
        bar.addStretch(1)
        g.addLayout(bar)
        g.addWidget(label(f"32 slots, each column an array of 32 bytes. On the surface slots 0-{CREATURE_SLOTS - 1} "
                          f"are creatures and {CREATURE_SLOTS}-31 ships, horses and the balloon. Kind 0 is an "
                          "empty slot (dimmed). Moves and Talks are used in towns.", "hint", True))
        self.mons = QtWidgets.QTableWidget(MON_SLOTS, len(MON_HEADERS))
        self.mons.setHorizontalHeaderLabels(MON_HEADERS)
        self.mons.setVerticalHeaderLabels([str(i) for i in range(MON_SLOTS)])
        self.mons.setAlternatingRowColors(True)
        hh = self.mons.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.mons.setMinimumHeight(360)
        for r in range(MON_SLOTS):
            for c in range(len(MON_HEADERS)):
                it = QtWidgets.QTableWidgetItem("")
                if c == 1:
                    it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.mons.setItem(r, c, it)
        self.mons.itemChanged.connect(self._monster_edited)
        g.addWidget(self.mons)
        root.addWidget(box)

        box, g = card("Raw data", QtWidgets.QVBoxLayout)
        bar = QtWidgets.QHBoxLayout()
        self.hex_choice = Combo(HEX_VIEWS)
        self.hex_choice.currentIndexChanged.connect(lambda _: self.refresh_raw())
        bar.addWidget(self.hex_choice)
        self.hex_note = label("", "hint", True)
        bar.addWidget(self.hex_note, 1)
        g.addLayout(bar)
        mono = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        self.raw = QtWidgets.QTextEdit()
        self.raw.setReadOnly(True)
        self.raw.setFont(mono)
        self.raw.setMinimumHeight(340)
        self.raw.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.NoWrap)
        g.addWidget(self.raw)
        root.addWidget(box)
        root.addStretch(1)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._scroll(inner))

    def _table(self):
        return getattr(self.game, self.table_choice.currentData() or "monsters")

    # -- data in/out ----------------------------------------------------------------------------
    def load(self, game, entry):
        super().load(game, entry)
        if game is None:
            return
        self._loading = True
        g = self.game
        if entry is not None:
            rec = self.rec
            self.rec_title.setText(f"{rec.name}: record {entry.index + 1} of PARTY.SAV, bytes {rec.base:#06x}-"
                                   f"{rec.base + RECORD_SIZE - 1:#06x}.")
            values = []
            for key in self.rec_table.keys:
                v = rec.get(key)
                values.append(f"{v} ({chr(v)})" if key == "status" and 32 <= v < 127 else
                              f"{v} ({v:#04x})" if key == "sex" else str(v))
            self.rec_table.show_values(values, True)
        else:
            self.rec_title.setText("Pick a character in the list to see their record.")
            self.rec_table.show_values([""] * len(self.rec_table.keys), False)
        src = g.source_of("PARTY.SAV")
        self.head_title.setText((f"From the {src}. " if src else "") +
                                "The eight records lie at 0x08, 39 bytes each, between moves and food.")
        self.head_table.show_values([str(g.party.get(k)) for k in self.head_table.keys], True)
        dim = QtGui.QColor(theme.CURRENT["dim"])
        text = QtGui.QColor(theme.CURRENT["text"])
        table = self._table()
        for r in range(MON_SLOTS):
            m = table.slot(r)
            values = [m.tile, m.name if m.live else "-", m.x, m.y, m.kind, m.prev_x, m.prev_y, m.move, m.talk]
            for c, v in enumerate(values):
                it = self.mons.item(r, c)
                it.setText(str(v))
                it.setForeground(text if m.live else dim)
                if c == 0 and m.live:
                    it.setToolTip(O.tile_name(m.tile))
        self._loading = False
        self.refresh_raw()

    def _hex_source(self):
        """(bytes now, bytes as loaded, first address, note) for the chosen view."""
        g = self.game
        which = self.hex_choice.currentData()
        if which == "record":
            if self.entry is None:
                return b"", b"", 0, "Pick a character in the list."
            rec = self.rec
            return rec.raw(), rec.original_raw(), rec.base, f"{RECORD_SIZE} bytes at {rec.base:#06x} in PARTY.SAV."
        f = getattr(g, which)
        src = g.source_of(f.name)
        return (bytes(f.data), f.original, 0,
                f"{len(f.data)} bytes, " + (f"from the {src}." if src else "not on disk yet."))

    def refresh_raw(self):
        if self.game is None:
            return
        cur, orig, start, note = self._hex_source()
        self.hex_note.setText(note + " Bytes changed since the save was read are highlighted; read-only.")
        accent = theme.CURRENT["accent"]
        dim = theme.CURRENT["dim"]
        lines = []
        for row in range(0, len(cur), 16):
            cells, chars = [], []
            for i in range(row, min(row + 16, len(cur))):
                b = cur[i]
                h = f"{b:02x}"
                ch = html.escape(chr(b)) if 32 <= b < 127 else "."
                if i >= len(orig) or b != orig[i]:
                    h = f"<span style='color:{accent};font-weight:700'>{h}</span>"
                    ch = f"<span style='color:{accent};font-weight:700'>{ch}</span>"
                cells.append(h)
                chars.append(ch)
            lines.append(f"<span style='color:{dim}'>{start + row:04x}</span>  {' '.join(cells)}  {''.join(chars)}")
        self.raw.setHtml("<pre style='margin:0'>" + "<br>".join(lines) + "</pre>")

    # -- edits -----------------------------------------------------------------------------------------
    def _edit(self, it, table: FieldTable, getter, setter, what: str):
        if self._loading or self.game is None or it.column() != 2:
            return
        key = table.keys[it.row()]
        try:
            v = parse_number(it.text())
            if v != getter(key):
                setter(key, v)
                self.changed.emit()
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, what, f"{table.fields[key].label}: {e or 'not a number'}")
        self.load(self.game, self.entry)

    def _record_edited(self, it):
        if self.entry is None:
            return
        rec = self.rec

        def setter(key, v):
            if key in RULED:                    # the game's rules hold here too
                self.say(rec.set(key, v))
            else:
                rec.set_raw(key, v)
        self._edit(it, self.rec_table, rec.get, setter, "Character")

    def _header_edited(self, it):
        party = self.game.party if self.game else None
        if party is None:
            return

        def setter(key, v):
            if key in HEAD_RULED:
                self.say(party.set(key, v))
            else:
                party.set_raw(key, v)
        self._edit(it, self.head_table, party.get, setter, "Party")

    def _monster_edited(self, it: QtWidgets.QTableWidgetItem):
        if self._loading or self.game is None or it.column() not in MON_FIELD:
            return
        table = self._table()
        try:
            v = parse_number(it.text())
            if not 0 <= v <= 0xFF:
                raise ValueError("a monster value is one byte, 0-255")
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Monster", str(e) or "not a number")
            self.load(self.game, self.entry)
            return
        m = table.slot(it.row())
        field = MON_FIELD[it.column()]
        if getattr(m, field) != v:
            setattr(m, field, v)
            table.set_slot(m)
            self.changed.emit()
        self.load(self.game, self.entry)

