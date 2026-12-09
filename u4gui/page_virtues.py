"""Virtues page: karma and partial Avatarhood, the stones and runes, and the quest's items."""

from __future__ import annotations

from u4save import objects as O

from .page_character import Page
from .qt import QtWidgets
from .widgets import Combo, SpinBox, button, card, label

STONE_TIP = "One bit each in PARTY.SAV. The altars deep in the Abyss ask for the stones."
RUNE_TIP = ("A virtue's rune, with 99 karma, lets the avatar meditate at its shrine for partial Avatarhood in it. "
            "Taking a rune away takes that too.")
EIGHTH_TIP = ("Partial Avatarhood (an eighth): karma 0 in PARTY.SAV. Meditating at the shrine with the rune and "
              "99 karma gives it; a bad deed loses it again ('Thou hast lost an Eighth!'), leaving 99 less the "
              "loss. The end of the Abyss asks for all eight.")


class VirtuesPage(Page):
    needs_character = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        inner = QtWidgets.QWidget()
        root = QtWidgets.QGridLayout(inner)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        # karma ---------------------------------------------------------------------------
        box, g = card("Karma")
        g.addWidget(label("Virtue", "dim"), 0, 0)
        g.addWidget(label("Karma", "dim"), 0, 1)
        g.addWidget(label("Avatarhood", "dim"), 0, 2)
        g.addWidget(label("Companion", "dim"), 0, 3)
        self.karma, self.eighth, self.who = {}, {}, {}
        for v, virtue in enumerate(O.VIRTUES):
            s = SpinBox(1, O.KARMA_MAX)
            s.setToolTip(O.KARMA_NOTE)
            s.valueChanged.connect(lambda value, v=v: self._karma_changed(v, value))
            c = QtWidgets.QCheckBox("Eighth")
            c.setToolTip(EIGHTH_TIP)
            c.toggled.connect(lambda on, v=v: self._eighth_changed(v, on))
            who = label("", "hint")
            self.karma[v], self.eighth[v], self.who[v] = s, c, who
            g.addWidget(label(virtue), v + 1, 0)
            g.addWidget(s, v + 1, 1)
            g.addWidget(c, v + 1, 2)
            g.addWidget(who, v + 1, 3)
        self.karma_hint = label("", "hint", True)
        g.addWidget(self.karma_hint, 9, 0, 1, 4)
        bar = QtWidgets.QHBoxLayout()
        for text, fn in (("All to 99", self.all_99), ("All eight eighths", self.all_eighths)):
            b = button(text, flat=True)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        g.addLayout(bar, 10, 0, 1, 4)
        g.setColumnStretch(3, 1)
        root.addWidget(box, 0, 0, 2, 1)

        # stones and runes ------------------------------------------------------------------
        self.bits = {}
        for row, (key, title, names, tip) in enumerate((("stones", "Stones", O.STONES, STONE_TIP),
                                                         ("runes", "Runes", O.VIRTUES, RUNE_TIP))):
            box, g = card(title)
            for i, name in enumerate(names):
                c = QtWidgets.QCheckBox(name)
                c.setToolTip(tip)
                c.toggled.connect(lambda on, k=key, i=i: self._bit_changed(k, 1 << i, on))
                self.bits[key, i] = c
                g.addWidget(c, i // 4, i % 4)
            bar = QtWidgets.QHBoxLayout()
            for text, on in (("All", True), ("None", False)):
                b = button(text, flat=True)
                b.clicked.connect(lambda _, k=key, on=on: self.set_all(k, on))
                bar.addWidget(b)
            bar.addStretch(1)
            g.addLayout(bar, 2, 0, 1, 4)
            g.addWidget(label(tip, "hint", True), 3, 0, 1, 4)
            root.addWidget(box, row, 1)

        # items --------------------------------------------------------------------------------
        box, g = card("Items")
        self.items = {}
        quest = [(bit, name, tip) for bit, name, tip in O.ITEMS if bit != O.SKULL]
        for n, (bit, name, tip) in enumerate(quest):
            c = QtWidgets.QCheckBox(name)
            c.setToolTip(tip)
            c.toggled.connect(lambda on, b=bit: self._item_changed(b, on))
            self.items[bit] = c
            g.addWidget(c, n % 4, n // 4)
        steps = label("At the entrance of the Abyss:", "dim")
        g.addWidget(steps, 4, 0, 1, 3)
        for n, (item, used, what) in enumerate(O.ITEM_STEPS):
            c = QtWidgets.QCheckBox(what)
            c.setToolTip(dict((b, t) for b, _, t in O.ITEMS)[item] + " Each step needs the one before it.")
            c.toggled.connect(lambda on, b=used: self._item_changed(b, on))
            self.items[used] = c
            g.addWidget(c, 5, n)
        self.skull = Combo([(s, i) for i, s in enumerate(O.SKULL_STATES)])
        self.skull.setToolTip(dict((b, t) for b, _, t in O.ITEMS)[O.SKULL])
        self.skull.currentIndexChanged.connect(self._skull_changed)
        g.addWidget(label("Skull of Mondain"), 6, 0)
        g.addWidget(self.skull, 6, 1, 1, 2)
        self.items_hint = label("", "hint", True)
        g.addWidget(self.items_hint, 7, 0, 1, 3)
        bar = QtWidgets.QHBoxLayout()
        b = button("Everything for the Abyss", flat=True,
                   tip="The Bell, Book and Candle used, the three parts of the Key, every stone and rune.")
        b.clicked.connect(self.ready_for_abyss)
        bar.addWidget(b)
        bar.addStretch(1)
        g.addLayout(bar, 8, 0, 1, 3)
        root.addWidget(box, 2, 0, 1, 2)
        root.setColumnStretch(0, 1)
        root.setColumnStretch(1, 1)
        root.setRowStretch(3, 1)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._scroll(inner))

    # -- data in/out ---------------------------------------------------------------------------
    def load(self, game, entry):
        super().load(game, entry)
        p = self.party
        companions = {r.cls: r for r in p.records}
        for v in range(len(O.VIRTUES)):
            k = p.karma(v)
            s, c = self.karma[v], self.eighth[v]
            s.setEnabled(k != O.KARMA_EIGHTH)
            s.set_silently(max(k, 1) if k != O.KARMA_EIGHTH else O.KARMA_MAX)
            c.blockSignals(True)
            c.setChecked(k == O.KARMA_EIGHTH)
            c.blockSignals(False)
            rec = companions.get(v)
            text = ""
            if rec is not None and not rec.is_avatar:
                joined = rec.in_party
                low = 0 < k < O.KARMA_JOIN
                text = f"{rec.name}" + (" (in the party)" if joined else " (will not join: below 40)" if low else "")
            elif rec is not None:
                text = f"{rec.name} (the avatar's class)"
            self.who[v].setText(text)
        n = len(p.eighths())
        self.karma_hint.setText(
            f"{O.KARMA_NOTE} A companion joins only while their virtue's karma is 0 or at least {O.KARMA_JOIN}. "
            f"Eighths now: {n} of 8" + (" - the avatar is ready for the Codex." if n == 8 else "."))
        for (key, i), c in self.bits.items():
            c.blockSignals(True)
            c.setChecked(p.has_bit(key, 1 << i))
            c.blockSignals(False)
        for bit, c in self.items.items():
            c.blockSignals(True)
            c.setChecked(p.has_item(bit))
            c.blockSignals(False)
        self.skull.set_data_silently(p.skull_state())
        problem = p.items_problem(p.get("items"))
        self.items_hint.setText((f"⚠ {problem[:1].upper()}{problem[1:]}. " if problem else "") +
                                "The Bell, Book and Candle are used in that order at the entrance of the Abyss "
                                "(233, 233); then the Abyss opens. The Wheel lets a full hull reach 99.")

    # -- edits ------------------------------------------------------------------------------------
    def _done(self, title, fn, *args):
        if self.apply(title, fn, *args):
            self.load(self.game, self.entry)
            self.changed.emit()

    def _karma_changed(self, v: int, value: int):
        if self.party.karma(v) != value and self.party.karma(v) != O.KARMA_EIGHTH:
            self._done(f"Karma: {O.VIRTUES[v]}", self.party.set_karma, v, value)

    def _eighth_changed(self, v: int, on: bool):
        self._done(f"Partial Avatarhood: {O.VIRTUES[v]}", self.party.set_eighth, v, on)

    def _bit_changed(self, key: str, bit: int, on: bool):
        self._done(key.capitalize(), self.party.set_bit, key, bit, on)

    def _item_changed(self, bit: int, on: bool):
        self._done("Items", self.party.set_item, bit, on)

    def _skull_changed(self):
        state = self.skull.currentData()
        if state is not None and state != self.party.skull_state():
            self._done("Skull of Mondain", self.party.set_skull_state, state)

    # -- actions ------------------------------------------------------------------------------------
    def all_99(self):
        p = self.party
        for v in range(len(O.VIRTUES)):
            if p.karma(v) != O.KARMA_EIGHTH:
                p.set_karma(v, O.KARMA_MAX)
        self.load(self.game, self.entry)
        self.changed.emit()

    def all_eighths(self):
        notes = []
        for v in range(len(O.VIRTUES)):
            notes += self.party.set_eighth(v, True)
        self.say(notes)
        self.load(self.game, self.entry)
        self.changed.emit()

    def set_all(self, key: str, on: bool):
        self._done(key.capitalize(), self.party.set, key, 0xFF if on else 0)

    def ready_for_abyss(self):
        p = self.party
        notes = p.set_item(O.CANDLE_USED, True)
        for bit in (O.KEY_T, O.KEY_L, O.KEY_C):
            notes += p.set_item(bit, True)
        notes += p.set("stones", 0xFF) + p.set("runes", 0xFF)
        self.say(notes)
        self.load(self.game, self.entry)
        self.changed.emit()

