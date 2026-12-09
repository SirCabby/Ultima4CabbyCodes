"""Character page: who they are, attributes, level and hit points, experience and magic."""

from __future__ import annotations

from u4save import objects as O
from u4save.character import FIELDS, NAME_CHARS, NAME_LEN

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .widgets import Combo, SliderSpin, SpinBox, button, card, cap, label, limits_box, set_role

KEYS = [k for k, _ in O.ATTRIBUTES]
VISIT_TIP = ("What a visit to Lord British does: he raises the level as far as the experience allows (maximum "
             "hit points level × 100) and heals. A visit that raises the level also adds 1-8 at random to "
             "strength, dexterity and intelligence (once, however many levels it gives; never past 50): the "
             "editor leaves those to you.")
HEAL_TIP = ("Status good (even from dead), hit points to the maximum and magic points to what the class regains "
            "up to.")
MAX_HP_TIP = ("The level is maximum hit points / 100, and only Lord British raises it, as the experience reaches "
              "100, 200, 400, 800, 1600, 3200 and 6400. So the editor offers 100, 200 … up to what the "
              "experience allows (800 at most); lowering the experience lowers them too. The avatar needs a "
              "level for each member of the party. Type a number and press Enter.")
LEVEL_TIP = ("The level the game shows (Z)tats 'LV'): maximum hit points / 100. Setting it sets maximum hit "
             "points, and raises the experience to the least that level needs if it is lower.")


class Page(QtWidgets.QWidget):
    """A tab. ``game`` is the open save; ``entry`` the character picked in the list (or None)."""

    changed = Signal()
    message = Signal(str)       # what else an edit changed, for the status bar
    needs_character = True

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.game = None
        self.entry = None
        self.notes = []         # what the last edit changed besides itself

    @property
    def rec(self):
        return self.entry.record

    @property
    def party(self):
        return self.game.party

    def load(self, game, entry):
        self.game = game
        self.entry = entry
        self.notes = []

    def _scroll(self, inner: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
        sa = QtWidgets.QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        sa.setWidget(inner)
        return sa

    def apply(self, title: str, fn, *args) -> bool:
        """Run an edit; show why it was refused, or what else it changed. True if it was made."""
        try:
            result = fn(*args)
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, title, cap(e))
            self.load(self.game, self.entry)
            return False
        notes = result if isinstance(result, list) else []      # some edits return an index instead
        self.notes = notes
        self.say(notes)
        return True

    def _set(self, key, value):
        if self.entry is None or value is None or self.rec.get(key) == value:
            return
        if self.apply(FIELDS[key].label, self.rec.set, key, value):
            self.after_set(key)
            self.changed.emit()

    def say(self, notes: list[str]):
        """Tell what else an edit changed to keep the save valid."""
        if notes:
            self.message.emit(" ".join(notes))

    def after_set(self, key):
        """Hook for pages that show values derived from what was just set."""


def name_validator(parent) -> QtGui.QValidator:
    chars = QtCore.QRegularExpression.escape(NAME_CHARS)
    return QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(f"[{chars}]{{0,{NAME_LEN}}}"), parent)


def class_text(cls: int) -> str:
    """What a class may use and how it gets its magic back."""
    if not 0 <= cls < len(O.CLASSES):
        return ""
    weapons = [O.WEAPONS[i] for i in range(1, len(O.WEAPONS)) if O.may_use(O.WEAPON_MASKS, i, cls)]
    armour = [O.ARMOUR[i] for i in range(1, len(O.ARMOUR)) if O.may_use(O.ARMOUR_MASKS, i, cls)]
    every_w, every_a = len(weapons) == len(O.WEAPONS) - 1, len(armour) == len(O.ARMOUR) - 1
    out = (f"A {O.CLASSES[cls].lower()} readies " + ("any weapon" if every_w else ", ".join(weapons).lower())
           + " and wears " + ("any armour" if every_a else ", ".join(armour).lower()) + ". ")
    if O.max_mp(cls, O.ATTR_MAX):
        out += f"Magic points come back up to {O.MP_RULES[cls]}."
    else:
        out += "Casts no spells."
    return out


def heal(rec):
    """Status good, hit points to the maximum, magic up to what the class regains."""
    rec.heal()
    rec.set("mp", max(rec.get("mp"), rec.max_mp()))


class CharacterPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        inner = QtWidgets.QWidget()
        root = QtWidgets.QVBoxLayout(inner)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        grid = QtWidgets.QGridLayout()
        grid.setSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        root.addLayout(grid)
        self.limits = limits_box()                       # under the cards: how far each number goes
        root.addWidget(self.limits)
        root.addStretch(1)

        # identity ---------------------------------------------------------------------
        box, g = card("Identity")
        self.name = QtWidgets.QLineEdit()
        self.name.setMaxLength(NAME_LEN)
        self.name.setValidator(name_validator(self.name))
        self.name.setToolTip(f"Up to {NAME_LEN} characters, as the game's Initiate New Game takes them.")
        self.sex = Combo([(n, v) for v, n in O.SEXES.items()])
        self.sex.setToolTip(FIELDS["sex"].tip)
        self.char_class = Combo([(n, i) for i, n in enumerate(O.CLASSES)])
        self.char_class.setToolTip(FIELDS["class"].tip)
        self.status = Combo([(n, v) for v, n in O.STATUSES.items()])
        self.status.setToolTip("\n".join(f"{O.STATUSES[v]}: {t}" for v, t in O.STATUS_TIPS.items() if t))
        for r, (text, w) in enumerate((("Name", self.name), ("Sex", self.sex), ("Class", self.char_class),
                                       ("Status", self.status))):
            g.addWidget(label(text), r, 0)
            g.addWidget(w, r, 1)
        self.class_hint = label("", "hint", True)
        g.addWidget(self.class_hint, 4, 0, 1, 2)
        self.status_hint = label("", "hint", True)
        g.addWidget(self.status_hint, 5, 0, 1, 2)
        g.setColumnStretch(1, 1)
        g.setRowStretch(6, 1)
        grid.addWidget(box, 0, 0)

        # attributes -------------------------------------------------------------------
        box, g = card("Attributes")
        self.attrs = {}
        for r, (key, text) in enumerate(O.ATTRIBUTES):
            w = SliderSpin(O.ATTR_MAX, O.ATTR_MAX)
            w.setToolTip(FIELDS[key].tip)
            self.attrs[key] = w
            g.addWidget(label(text), r, 0)
            g.addWidget(w, r, 1)
            w.valueChanged.connect(lambda v, k=key: self._set(k, v))
        self.attr_hint = label(O.LIMITS[5][2] + " Intelligence sets the magic points most classes regain up "
                               "to.", "hint", True)
        g.addWidget(self.attr_hint, 3, 0, 1, 2)
        g.setColumnStretch(1, 1)
        g.setRowStretch(4, 1)
        grid.addWidget(box, 0, 1)

        # level and hit points -----------------------------------------------------------
        box, g = card("Level and hit points")
        self.level = SpinBox(1, O.LEVEL_MAX)
        self.level.setToolTip(LEVEL_TIP)
        self.level.setKeyboardTracking(False)
        self.max_hp = SpinBox(O.HP_MIN, O.HP_GAME_MAX)
        self.max_hp.setSingleStep(O.HP_STEP)
        self.max_hp.setKeyboardTracking(False)          # typing 800 passes 8 and 80: not maximums the game has
        self.max_hp.setToolTip(MAX_HP_TIP)
        self.max_hp.set_valid(lambda v: self.entry is None or self.rec.max_hp_problem(v) is None)
        self.hp = SpinBox(0, O.HP_GAME_MAX)
        self.hp.setToolTip(FIELDS["hp"].tip)
        for w in (self.level, self.max_hp, self.hp):
            w.setMinimumWidth(96)
        for r, (text, w) in enumerate((("Level", self.level), ("Maximum hit points", self.max_hp),
                                       ("Hit points", self.hp))):
            lab = label(text)
            lab.setToolTip(w.toolTip())
            g.addWidget(lab, r, 0)
            g.addWidget(w, r, 1, Qt.AlignmentFlag.AlignLeft)
        self.level_hint = label("", "hint", True)
        g.addWidget(self.level_hint, 0, 2)
        self.max_hint = label("", "hint", True)
        g.addWidget(self.max_hint, 1, 2)
        self.hp_hint = label("", "hint", True)
        g.addWidget(self.hp_hint, 2, 2)
        bar = QtWidgets.QHBoxLayout()
        heal_btn = button("Heal and restore", tip=HEAL_TIP)
        heal_btn.clicked.connect(self.heal)
        self.visit_btn = button("Visit Lord British", tip=VISIT_TIP)
        self.visit_btn.clicked.connect(self.visit_british)
        bar.addWidget(heal_btn)
        bar.addWidget(self.visit_btn)
        bar.addStretch(1)
        g.addLayout(bar, 3, 0, 1, 3)
        g.setColumnStretch(2, 1)
        grid.addWidget(box, 1, 0)

        # experience and magic -----------------------------------------------------------
        box, g = card("Experience and magic")
        self.xp = SpinBox(0, O.XP_MAX)
        self.xp.setMinimumWidth(96)
        self.xp.setKeyboardTracking(False)              # typing 6400 passes 6 and 64, which lower the level
        self.xp.setToolTip(FIELDS["xp"].tip + " Lowering it lowers maximum hit points to what is left.")
        self.mp = SpinBox(0, O.MP_MAX)
        self.mp.setToolTip(FIELDS["mp"].tip)
        self.xp_hint = label("", "hint", True)
        self.mp_hint = label("", "hint", True)
        g.addWidget(label("Experience"), 0, 0)
        g.addWidget(self.xp, 0, 1, Qt.AlignmentFlag.AlignLeft)
        g.addWidget(self.xp_hint, 1, 0, 1, 2)
        g.addWidget(label("Magic points"), 2, 0)
        g.addWidget(self.mp, 2, 1, Qt.AlignmentFlag.AlignLeft)
        g.addWidget(self.mp_hint, 3, 0, 1, 2)
        g.setColumnStretch(1, 1)
        g.setRowStretch(4, 1)
        grid.addWidget(box, 1, 1)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._scroll(inner))

        # wiring -----------------------------------------------------------------------------
        self.name.editingFinished.connect(self._name_done)
        self.name.textEdited.connect(self._name_live)
        for key, combo in (("sex", self.sex), ("class", self.char_class), ("status", self.status)):
            combo.currentIndexChanged.connect(lambda _, k=key, c=combo: self._choice_changed(k, c))
        self.level.valueChanged.connect(self._level_changed)
        self.max_hp.valueChanged.connect(self._max_hp_changed)
        self.hp.valueChanged.connect(self._hp_changed)
        self.xp.valueChanged.connect(lambda v: self._set("xp", v))
        self.mp.valueChanged.connect(self._mp_changed)

    # -- data in/out ----------------------------------------------------------------------
    def load(self, game, entry):
        super().load(game, entry)
        if entry is None:
            return
        rec = self.rec
        self.name.setText(rec.name)
        for key, combo in (("sex", self.sex), ("class", self.char_class), ("status", self.status)):
            v = rec.get(key)
            unknown = combo.findData(-1)
            known = combo.findData(v) >= 0 and v != -1
            if not known and unknown < 0:
                combo.addItem(f"Unknown ({v:#04x})", -1)
            elif known and unknown >= 0:
                combo.removeItem(unknown)
            combo.set_data_silently(v if known else -1)
        for key, w in self.attrs.items():
            w.set_silently(rec.get(key))
        self.xp.set_silently(rec.get("xp"))
        self._load_hp()
        self._refresh_hints()

    def after_set(self, key):
        self._load_hp()
        self._refresh_hints()

    def _load_hp(self):
        """Level, hit points and their maximum, with the ranges the game allows this character (wider only
        to show a value the game could not have made, from another editor)."""
        rec = self.rec
        hp, top, mp = rec.get("hp"), rec.get("max_hp"), rec.get("mp")
        limit = max(rec.max_hp_top(), rec.max_hp_floor())
        self.max_hp.set_range_silently(min(O.HP_MIN, top), max(limit, top))
        self.max_hp.set_silently(top)
        self.max_hp.set_valid(self.max_hp.valid)                 # re-check the flag
        self.level.set_range_silently(min(1, rec.level), max(O.LEVEL_MAX, rec.level))
        self.level.set_silently(rec.level)
        self.hp.set_range_silently(0, max(top, hp))
        self.hp.set_silently(hp)
        self.hp.set_soft_max(top)
        self.hp.setEnabled(rec.alive() or hp > 0)
        self.mp.set_range_silently(0, max(O.MP_MAX, mp))
        self.mp.set_silently(mp)
        self.mp.set_soft_max(rec.max_mp())

    def _refresh_hints(self):
        rec, p = self.rec, self.party
        cls = rec.cls
        text = class_text(cls)
        town = p.companion_town(rec)
        if rec.is_avatar:
            text += (" The avatar leads the party. The companion of the avatar's class never joins: 'I cannot "
                     "join thee.'")
        elif town is not None:
            text += f" Waits to join in {town.name}, the town of {O.VIRTUES[cls]}." if not rec.in_party else \
                f" Joined in {town.name}, the town of {O.VIRTUES[cls]}."
        self.class_hint.setText(text)
        self.status_hint.setText(O.STATUS_TIPS.get(rec.get("status"), "") or "")
        hp, top = rec.get("hp"), rec.get("max_hp")
        if not rec.alive():
            self.hp_hint.setText("Dead: 0 hit points. Heal (or set the status) to bring them back.")
        else:
            self.hp_hint.setText(f"{top - hp} below the maximum" if hp < top else
                                 "above the maximum, which the game never allows" if hp > top else "full")
        limit = rec.max_hp_top()
        problem = rec.max_hp_problem(top)
        if self.notes:
            text = " ".join(self.notes)
        elif problem:
            text = cap(problem)
        elif top < limit:
            text = f"Lord British would raise them to {limit} (level {limit // 100}) for this experience."
        else:
            text = "The most this experience allows." if top < O.HP_GAME_MAX else "The most the game has."
        self.max_hint.setText(text)
        set_role(self.max_hint, "bad" if problem and not self.notes else "hint")
        floor = rec.max_hp_floor()
        self.level_hint.setText(
            f"{O.HP_STEP} maximum hit points a level. " +
            (f"The avatar leads {p.members}, so at least level {floor // 100}." if rec.is_avatar and p.members > 1
             else ""))
        self.visit_btn.setEnabled(top < limit or hp < top or not rec.alive())
        xp, lv = rec.get("xp"), rec.xp_level()
        nxt = O.LEVEL_XP[lv] if lv < O.LEVEL_MAX else None
        self.xp_hint.setText(
            f"Lord British gives level {lv} at this experience"
            + (f"; level {lv + 1} at {nxt} ({nxt - xp} to go)." if nxt is not None else
               f", the highest. Kills add experience up to {O.XP_MAX}."))
        mp_max = rec.max_mp()
        if not O.max_mp(cls, O.ATTR_MAX):
            self.mp_hint.setText(f"A {rec.class_name.lower()} casts no spells, so has no magic points.")
        else:
            self.mp_hint.setText(f"Come back a point a turn up to {mp_max}: {O.MP_RULES[cls]} "
                                 f"({rec.get('int')}), at most {O.MP_MAX}.")

    def _choice_changed(self, key: str, combo):
        v = combo.currentData()
        if self.entry is None or v is None or v < 0 or v == self.rec.get(key):
            return
        self._set(key, v)
        self.load(self.game, self.entry)
        self.notes and self._refresh_hints()

    def _level_changed(self, level: int):
        if self.entry is None or level == self.rec.level:
            return
        if self.apply("Level", self.rec.set_level, level):
            self.xp.set_silently(self.rec.get("xp"))
            self.after_set("max_hp")
            self.changed.emit()

    def _max_hp_changed(self, v: int):
        """A maximum typed or stepped to: the nearest one the game allows this character."""
        if self.entry is None:
            return
        rec = self.rec
        want = rec.nearest_max_hp(v)
        if want != rec.get("max_hp"):
            self._set("max_hp", want)
        else:
            self.notes = []
        if want != v:
            self.notes = [f"The game has no maximum of {v} for this character: they go 100, 200 … up to "
                          f"{max(rec.max_hp_top(), rec.max_hp_floor())}, so {want}."] + self.notes
            self.say(self.notes)
            self._load_hp()
            self._refresh_hints()

    def _hp_changed(self, v: int):
        if self.entry is None:
            return
        top = self.rec.get("max_hp")
        self._set("hp", min(v, top))
        if v > top:                                 # only a record from elsewhere starts above it
            self._load_hp()
            self._refresh_hints()

    def _mp_changed(self, v: int):
        if self.entry is None:
            return
        top = self.rec.max_mp()
        if v > top and self.rec.get("mp") <= top:
            self.say([f"Magic points come back only up to {top} for this character."])
            self.mp.set_silently(self.rec.get("mp"))
            if self.rec.get("mp") != top:
                self._set("mp", top)
                self.mp.set_silently(top)
            return
        self._set("mp", v)

    def _name_live(self, text: str):
        """Apply the name as it is typed (so Ctrl+S right after typing saves it)."""
        text = text.strip()
        if text and text != self.rec.name:
            try:
                self.rec.name = text
            except ValueError:
                return
            self.changed.emit()

    def _name_done(self):
        if self.entry is None:
            return
        text = self.name.text().strip()
        if not text:
            self.name.setText(self.rec.name)
            return
        if text != self.rec.name:
            try:
                self.rec.name = text
            except ValueError as e:
                QtWidgets.QMessageBox.warning(self, "Name", cap(e))
                self.name.setText(self.rec.name)
                return
            self.changed.emit()

    # -- actions -----------------------------------------------------------------------------
    def heal(self):
        heal(self.rec)
        self.load(self.game, self.entry)
        self.changed.emit()

    def visit_british(self):
        """Raise the level as far as the experience allows, and heal, as Lord British does."""
        rec = self.rec
        notes = []
        if rec.get("max_hp") < rec.max_hp_top():
            notes = rec.set("max_hp", rec.max_hp_top())
        rec.heal()
        self.load(self.game, self.entry)
        self.say(notes)
        self.changed.emit()
