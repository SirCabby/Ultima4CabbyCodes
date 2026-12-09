"""Inventory page: the party's food, gold and supplies, its weapons, armour, reagents and mixtures, and
what the selected character readies and wears."""

from __future__ import annotations

from u4save import objects as O
from u4save.character import FIELDS, ITEM_LISTS
from u4save.party import HEADER, STOCK_LISTS, STOCK_TITLES, SUPPLIES, stock_key

from .page_character import Page, class_text
from .qt import QtWidgets, Qt
from .widgets import Combo, SpinBox, button, card, label

FILL_TIP = (f"Food and gold to {O.GOLD_MAX}, torches, gems, keys and sextants to {O.COUNT_MAX}: the most the "
            "game ever holds (it stops adding there).")
STOCK_HINTS = {
    "weapon": "Weapons the party carries beyond those readied. R)eady takes one from here and puts the old one "
              "back; the weaponsmith buys them back.",
    "armour": "Armour the party carries beyond what is worn. W)ear takes one from here and puts the old one back.",
    "reagent": "Mixed into spells at M)ix: each spell needs its own reagents. Mandrake and nightshade are only "
               "found by S)earching at certain spots while both moons are new.",
    "mixture": "Spells mixed and ready: C)ast uses one and the caster's magic points.",
}
COLUMNS = {"weapon": 3, "armour": 2, "reagent": 2, "mixture": 4}


def give_best(party, index: int) -> list[str]:
    return party.give_best(index)


class InventoryPage(Page):
    needs_character = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        inner = QtWidgets.QWidget()
        root = QtWidgets.QGridLayout(inner)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        # supplies ------------------------------------------------------------------------
        box, g = card("Food, gold and supplies")
        self.food = SpinBox(0, O.FOOD_MAX // 100)
        self.food.setToolTip(HEADER["food"].tip)
        self.gold = SpinBox(0, O.GOLD_MAX)
        self.gold.setToolTip(HEADER["gold"].tip)
        self.supplies = {}
        rows = [("Food", self.food), ("Gold", self.gold)]
        for key, text, _, tip in SUPPLIES:
            s = SpinBox(0, O.COUNT_MAX)
            s.setToolTip(tip)
            self.supplies[key] = s
            rows.append((text, s))
        for r, (text, w) in enumerate(rows):
            lab = label(text)
            lab.setToolTip(w.toolTip())
            g.addWidget(lab, r, 0)
            g.addWidget(w, r, 1, Qt.AlignmentFlag.AlignLeft)
        self.food_hint = label("", "hint", True)
        g.addWidget(self.food_hint, 0, 2)
        fill = button("Fill up", tip=FILL_TIP)
        fill.clicked.connect(self.fill_up)
        g.addWidget(fill, len(rows), 0, 1, 2, Qt.AlignmentFlag.AlignLeft)
        g.setColumnStretch(2, 1)
        root.addWidget(box, 0, 0)

        # the selected character's arms -----------------------------------------------------
        self.arms_box, g = card("Arms")
        self.ready = {}
        for r, (kind, text) in enumerate((("weapon", "Weapon readied"), ("armour", "Armour worn"))):
            c = Combo()
            c.setToolTip(FIELDS[kind].tip)
            c.currentIndexChanged.connect(lambda _, k=kind: self._ready_changed(k))
            self.ready[kind] = c
            g.addWidget(label(text), r, 0)
            g.addWidget(c, r, 1)
        self.arms_hint = label("", "hint", True)
        g.addWidget(self.arms_hint, 2, 0, 1, 2)
        best = button("Ready the best", tip="The best weapon and armour the class may use (the party gets one of "
                                            "each if it has none).")
        best.clicked.connect(self.give_best)
        g.addWidget(best, 3, 0, 1, 2, Qt.AlignmentFlag.AlignLeft)
        g.setColumnStretch(1, 1)
        g.setRowStretch(4, 1)
        root.addWidget(self.arms_box, 0, 1)

        # stock -------------------------------------------------------------------------------
        self.counts = {}
        for n, kind in enumerate(STOCK_LISTS):
            box, g = card(STOCK_TITLES[kind])
            names = STOCK_LISTS[kind][1]
            first = 1 if kind in ("weapon", "armour") else 0
            cols = COLUMNS[kind]
            per = (len(names) - first + cols - 1) // cols
            for i in range(first, len(names)):
                s = SpinBox(0, O.COUNT_MAX)
                s.setMinimumWidth(64)
                s.valueChanged.connect(lambda v, k=kind, i=i: self._count_changed(k, i, v))
                self.counts[kind, i] = s
                r, c = (i - first) % per, (i - first) // per
                g.addWidget(label(names[i]), r, 2 * c)
                g.addWidget(s, r, 2 * c + 1)
            g.addWidget(label(STOCK_HINTS[kind], "hint", True), per, 0, 1, 2 * cols)
            bar = QtWidgets.QHBoxLayout()
            for text, value in (("99 of each", O.COUNT_MAX), ("None", 0)):
                b = button(text, flat=True)
                b.clicked.connect(lambda _, k=kind, v=value: self.set_all(k, v))
                bar.addWidget(b)
            bar.addStretch(1)
            g.addLayout(bar, per + 1, 0, 1, 2 * cols)
            root.addWidget(box, 1 + n // 2, n % 2)
        root.setColumnStretch(0, 1)
        root.setColumnStretch(1, 1)
        root.setRowStretch(4, 1)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._scroll(inner))
        self.food.valueChanged.connect(self._food_changed)
        self.gold.valueChanged.connect(lambda v: self._party_set("gold", v))
        for key, s in self.supplies.items():
            s.valueChanged.connect(lambda v, k=key: self._party_set(k, v))

    # -- data in/out -----------------------------------------------------------------------
    def load(self, game, entry):
        super().load(game, entry)
        p = self.party
        self.food.set_silently(p.food)
        self.gold.set_silently(p.get("gold"))
        for key, s in self.supplies.items():
            s.set_silently(p.get(key))
        for (kind, i), s in self.counts.items():
            s.set_silently(p.count(kind, i))
        self._refresh()

    def _refresh(self):
        p = self.party
        hundredths = p.get("food") % 100
        eaters = max(p.members, 1)
        self.food_hint.setText(("Starving!" if p.get("food") == 0 else
                                f"and {hundredths} hundredths; lasts about {p.get('food') // eaters} turns for "
                                f"{eaters}"))
        rec = self.entry.record if self.entry is not None else None
        self.arms_box.setEnabled(rec is not None)
        if rec is None:
            return
        self.arms_box.setTitle(f"{rec.name}'s arms")
        for kind, combo in self.ready.items():
            names = ITEM_LISTS[kind]
            items = []
            for i, name in enumerate(names):
                if i == 0:
                    items.append((name, i))
                elif not rec.allowed(kind, i):
                    items.append((f"{name}  (a {rec.class_name.lower()} may NOT use it)", i))
                else:
                    n = p.count(kind, i)
                    items.append((f"{name}  ({n} more in the party)" if n else f"{name}  (none owned)", i))
            cur = rec.get(kind)
            if cur >= len(names):
                items.append((f"Unknown ({cur})", cur))
            combo.set_items(items, cur)
            model = combo.model()
            for row, (_, i) in enumerate(items):
                if 0 < i < len(names) and not rec.allowed(kind, i):
                    it = model.item(row)
                    if it is not None and i != cur:
                        it.setEnabled(False)
        self.arms_hint.setText(class_text(rec.cls) + " Readying takes one from the party's stock below and "
                               "puts the old one back, as the game does.")

    # -- edits ------------------------------------------------------------------------------
    def _party_set(self, key: str, value: int):
        p = self.party
        if p.get(key) == value:
            return
        if self.apply(HEADER[key].label, p.set, key, value):
            self._refresh()
            self.changed.emit()

    def _food_changed(self, units: int):
        if units != self.party.food and self.apply("Food", self.party.set_food, units):
            self._refresh()
            self.changed.emit()

    def _count_changed(self, kind: str, i: int, value: int):
        p = self.party
        if p.count(kind, i) == value:
            return
        if self.apply(STOCK_LISTS[kind][1][i], p.set_count, kind, i, value):
            self._refresh()
            self.changed.emit()

    def _ready_changed(self, kind: str):
        if self.entry is None:
            return
        item = self.ready[kind].currentData()
        rec = self.entry.record
        if item is None or item == rec.get(kind):
            return
        if not self.apply("Ready" if kind == "weapon" else "Wear", self.party.ready, self.entry.index, kind, item):
            return
        self.load(self.game, self.entry)
        self.changed.emit()

    # -- actions -----------------------------------------------------------------------------
    def fill_up(self):
        p = self.party
        p.set_food(O.FOOD_MAX // 100)
        p.set("gold", O.GOLD_MAX)
        for key in self.supplies:
            p.set(key, O.COUNT_MAX)
        self.load(self.game, self.entry)
        self.changed.emit()

    def set_all(self, kind: str, value: int):
        p = self.party
        first = 1 if kind in ("weapon", "armour") else 0
        for i in range(first, len(STOCK_LISTS[kind][1])):
            p.set(stock_key(kind, i), value)
        self.load(self.game, self.entry)
        self.changed.emit()

    def give_best(self):
        if self.entry is None:
            return
        self.say(give_best(self.party, self.entry.index))
        self.load(self.game, self.entry)
        self.changed.emit()
