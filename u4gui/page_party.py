"""Party page: who is in the party and in what order, who waits to join, and whole-party actions."""

from __future__ import annotations

from u4save import objects as O
from u4save.party import HEADER

from .page_character import Page, heal
from .page_inventory import give_best
from .qt import QtWidgets, Qt, Signal
from .widgets import SpinBox, button, card, label

JOIN_NOTE = ("A companion joins as in the game: speak to them in their town and they join if the party is "
             "smaller than the avatar's level ('Thou art not experienced enough…'), they are not of the avatar's "
             f"class ('I cannot join thee.') and their virtue's karma is 0 or at least {O.KARMA_JOIN} ('Thou art "
             "not … enough'; the editor only warns about that one). The joiner swaps records with the first one "
             "outside the party. Leaving is the editor's own: the companion waits to join again.")


def class_tile(cls: int) -> int:
    """The tile the game draws a class with (the first of its two frames)."""
    return 32 + 2 * cls if 0 <= cls < len(O.CLASSES) else O.TILE_AVATAR


class PartyPage(Page):
    """Changes here can move characters between records; ``select`` asks the window to show a record."""

    needs_character = False
    select = Signal(int)

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        inner = QtWidgets.QWidget()
        root = QtWidgets.QGridLayout(inner)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        box, g = card("The party, in marching order")
        self.rows = []
        for i in range(O.MEMBERS_MAX):
            icon = QtWidgets.QLabel()
            icon.setFixedSize(32, 32)
            who = label("")
            up = button("↑", flat=True, tip="Swap with the member above (the game's N)ew order)")
            down = button("↓", flat=True, tip="Swap with the member below")
            show = button("Show", flat=True, tip="Show this character")
            leave = button("Leave", flat=True, tip="Leave the party: they wait to join again")
            up.clicked.connect(lambda _=False, i=i: self.swap(i, i - 1))
            down.clicked.connect(lambda _=False, i=i: self.swap(i, i + 1))
            show.clicked.connect(lambda _=False, i=i: self.select.emit(i))
            leave.clicked.connect(lambda _=False, i=i: self.leave(i))
            g.addWidget(label(f"{i + 1}.", "dim"), i, 0)
            g.addWidget(icon, i, 1)
            g.addWidget(who, i, 2)
            for c, w in enumerate((up, down, show, leave), start=3):
                g.addWidget(w, i, c)
            self.rows.append((icon, who, up, down, show, leave))
        g.addWidget(label("The avatar always leads ('You must lead!'), so only the others change places.",
                          "hint", True), O.MEMBERS_MAX, 0, 1, 7)
        g.setColumnStretch(2, 1)
        root.addWidget(box, 0, 0)

        box, g = card("Waiting to join")
        self.waiting = []
        for i in range(O.MEMBERS_MAX - 1):
            icon = QtWidgets.QLabel()
            icon.setFixedSize(32, 32)
            who = label("", wrap=True)
            join = button("Join", flat=True)
            show = button("Show", flat=True, tip="Show this character")
            join.clicked.connect(lambda _=False, i=i: self.join(i))
            show.clicked.connect(lambda _=False, i=i: self._show_waiting(i))
            g.addWidget(icon, i, 0)
            g.addWidget(who, i, 1)
            g.addWidget(join, i, 2)
            g.addWidget(show, i, 3)
            self.waiting.append((icon, who, join, show))
        self.join_hint = label(JOIN_NOTE, "hint", True)
        g.addWidget(self.join_hint, O.MEMBERS_MAX, 0, 1, 4)
        g.setColumnStretch(1, 1)
        root.addWidget(box, 0, 1)

        box, g = card("The whole party")
        self.moves = SpinBox(0, O.MOVES_MAX)
        self.moves.setMinimumWidth(120)
        self.moves.setToolTip(HEADER["moves"].tip)
        self.moves.valueChanged.connect(self._moves_changed)
        g.addWidget(label("Moves"), 0, 0)
        g.addWidget(self.moves, 0, 1, Qt.AlignmentFlag.AlignLeft)
        self.welcome = QtWidgets.QCheckBox("Lord British has welcomed the avatar")
        self.welcome.setToolTip(HEADER["lb_intro"].tip)
        self.welcome.toggled.connect(lambda on: self._party_set("lb_intro", int(on)))
        g.addWidget(self.welcome, 1, 0, 1, 2)
        bar = QtWidgets.QHBoxLayout()
        for text, fn, tip in (("Heal everybody", self.heal_all, "Status good, hit points full, magic restored."),
                              ("Visit Lord British", self.visit_all, "Everybody's level as far as their "
                               "experience allows, and healed."),
                              ("Ready the best arms", self.arm_all, "Each member readies the best weapon and "
                               "armour their class may use.")):
            b = button(text, tip=tip)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        g.addLayout(bar, 2, 0, 1, 3)
        g.setColumnStretch(2, 1)
        root.addWidget(box, 1, 0, 1, 2)
        root.setColumnStretch(0, 1)
        root.setColumnStretch(1, 1)
        root.setRowStretch(2, 1)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._scroll(inner))

    def load(self, game, entry):
        super().load(game, entry)
        p = self.party
        m = p.members
        tiles = self.ctx.tiles
        for i, (icon, who, up, down, show, leave) in enumerate(self.rows):
            visible = i < m
            for w in (icon, who, up, down, show, leave):
                w.setVisible(visible)
            if not visible:
                continue
            rec = p.records[i]
            icon.setPixmap(tiles.pixmap(class_tile(rec.cls), 32))
            status = rec.choice_name("status").lower()
            who.setText(f"<b>{rec.name}</b>  {rec.describe().lower()}, {status}, {rec.get('hp')}/"
                        f"{rec.get('max_hp')} hit points" + ("  ·  the avatar" if i == 0 else ""))
            up.setEnabled(i > 1)
            down.setEnabled(0 < i < m - 1)
            leave.setEnabled(i > 0)
        waiting = p.records[m:]
        for n, (icon, who, join, show) in enumerate(self.waiting):
            visible = n < len(waiting)
            for w in (icon, who, join, show):
                w.setVisible(visible)
            if not visible:
                continue
            rec = waiting[n]
            icon.setPixmap(tiles.pixmap(class_tile(rec.cls), 32))
            town = p.companion_town(rec)
            problem = p.join_problem(rec.index)
            karma = p.karma_problem(rec.index)
            text = f"<b>{rec.name}</b>  {rec.describe().lower()}" + (f", in {town.name}" if town else "")
            if problem:
                text += f"<br><span style='opacity:.75'>Cannot join: {problem}.</span>"
            elif karma:
                text += f"<br><span style='opacity:.75'>Note: {karma}.</span>"
            who.setText(text)
            join.setEnabled(problem is None)
            join.setToolTip(problem[:1].upper() + problem[1:] + "." if problem else f"{rec.name} joins the party.")
        self.moves.set_silently(min(p.get("moves"), O.MOVES_MAX))
        self.welcome.blockSignals(True)
        self.welcome.setChecked(bool(p.get("lb_intro")))
        self.welcome.blockSignals(False)

    def _edited(self, select=None):
        self.load(self.game, self.entry)
        self.changed.emit()
        if select is not None:
            self.select.emit(select)

    def join(self, n: int):
        p = self.party
        index = p.members + n
        name = p.records[index].name
        try:
            new = p.join(index)
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Join", str(e)[:1].upper() + str(e)[1:] + ".")
            return
        karma = p.karma_problem(new)
        self.say([f"{name} joined the party."] + ([f"Note: {karma}."] if karma else []))
        self._edited(new)

    def leave(self, i: int):
        if self.apply("Leave", self.party.leave, i):
            self._edited()

    def swap(self, a: int, b: int):
        if self.apply("New order", self.party.swap, a, b):
            self._edited(b)

    def _show_waiting(self, n: int):
        self.select.emit(self.party.members + n)

    def _party_set(self, key: str, value: int):
        if self.party.get(key) != value and self.apply(HEADER[key].label, self.party.set, key, value):
            self.changed.emit()

    def _moves_changed(self, v: int):
        self._party_set("moves", v)

    # -- whole-party actions -----------------------------------------------------------------------
    def heal_all(self):
        for rec in self.party.party():
            heal(rec)
        self._edited()

    def visit_all(self):
        notes = []
        for rec in self.party.party():
            if rec.get("max_hp") < rec.max_hp_top():
                notes += rec.set("max_hp", rec.max_hp_top())
            rec.heal()
        self.say(notes)
        self._edited()

    def arm_all(self):
        notes = []
        for rec in self.party.party():
            notes += give_best(self.party, rec.index)
        self.say(notes)
        self._edited()
