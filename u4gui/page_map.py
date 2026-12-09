"""Map page: Britannia's surface, drawn from the game's own files; moving the party, riding, sailing and
flying, the moons and their gates, ships, horses, the balloon and creatures, and the dungeons."""

from __future__ import annotations

from typing import Optional

from u4save import objects as O
from u4save.party import HEADER
from u4save.world import DUNGEON_COLOURS, DUNGEON_KINDS, dungeon_kind

from . import theme
from .page_character import Page
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .widgets import Combo, SideColumn, SpinBox, button, card, cap, label, set_role

SMALL = 8                       # pixels per square in the pre-rendered overview (zooms below 16)
ZOOMS = [(4, "25%"), (8, "50%"), (16, "100%"), (32, "200%")]
DEFAULT_ZOOM = 16
# how the party arrives: (transport, flying)
ARRIVE = [("on foot", O.ON_FOOT, False), ("on a horse", O.TILE_HORSE, False), ("by ship", O.TILE_SHIP, False),
          ("in the balloon, landed", O.TILE_BALLOON, False), ("in the balloon, flying", O.TILE_BALLOON, True)]
VEHICLES = [("Ship", O.TILE_SHIP), ("Horse", O.TILE_HORSE), ("Balloon", O.TILE_BALLOON)]
MOON_NOTE = ("Felucca moves through its phases three times as fast as Trammel. The moongate of Trammel's phase "
             "stands open; stepping in carries the party to the moongate of Felucca's phase, or, while both "
             "moons are full (phase 4), to the Shrine of Spirituality.")
HULL_NOTE = HEADER["hull"].tip
DUNGEON_NOTE = ("The game saves in a dungeon too. The party comes out where it went in (the surface square "
                "kept in PARTY.SAV), on foot, with the surface's creatures and vehicles as they were.")


def arrive_code(party) -> int:
    t = party.transport
    if O.is_horse(t):
        return 1
    if O.is_ship(t):
        return 2
    if t == O.TILE_BALLOON:
        return 4 if party.flying else 3
    return 0


class MapView(QtWidgets.QWidget):
    """The 256 x 256 surface. Click selects a square, double-click asks to go there."""

    squareClicked = Signal(int, int)
    squareActivated = Signal(int, int)
    squareHovered = Signal(int, int)

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.game = None
        self.zoom = DEFAULT_ZOOM
        self.selected: Optional[tuple[int, int]] = None
        self.small: Optional[QtGui.QPixmap] = None
        self._small_key = None
        self._hover = (-1, -1)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._resize()

    def _resize(self):
        self.setFixedSize(O.MAP_W * self.zoom, O.MAP_H * self.zoom)

    def set_zoom(self, z: int):
        self.zoom = z
        self._resize()
        self.update()

    def rebuild(self, force: bool = False):
        """Forget the overview when the map or the tile pictures changed (it is drawn again when needed)."""
        world = self.game.world if self.game is not None else None
        key = (id(self.ctx.tiles), id(world))
        if force or key != self._small_key:
            self.small = None
            self._small_key = key
        self.update()

    def _overview(self) -> Optional[QtGui.QPixmap]:
        world = self.game.world if self.game is not None else None
        if world is None:
            return None
        if self.small is None:
            img = QtGui.QImage(O.MAP_W * SMALL, O.MAP_H * SMALL, QtGui.QImage.Format.Format_RGB32)
            p = QtGui.QPainter(img)
            rows = world.tiles()
            images = {t: self.ctx.tiles.image(t).scaled(SMALL, SMALL, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                         Qt.TransformationMode.SmoothTransformation)
                      for t in set(rows)}
            for y in range(O.MAP_H):
                for x in range(O.MAP_W):
                    p.drawImage(x * SMALL, y * SMALL, images[rows[y * O.MAP_W + x]])
            p.end()
            self.small = QtGui.QPixmap.fromImage(img)
        return self.small

    def square_rect(self, x: int, y: int) -> QtCore.QRect:
        z = self.zoom
        return QtCore.QRect(x * z, y * z, z, z)

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        z = self.zoom
        r = e.rect()
        c = theme.CURRENT
        g = self.game
        world = g.world if g is not None else None
        x0, y0 = max(0, r.left() // z), max(0, r.top() // z)
        x1, y1 = min(O.MAP_W - 1, r.right() // z), min(O.MAP_H - 1, r.bottom() // z)
        if world is None:
            p.fillRect(r, QtGui.QColor(c["base"]))
        elif z < 16:
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, z < SMALL)
            s = SMALL / z
            p.drawPixmap(QtCore.QRectF(r), self._overview(),
                         QtCore.QRectF(r.x() * s, r.y() * s, r.width() * s, r.height() * s))
        else:
            rows = world.tiles()
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    p.drawPixmap(x * z, y * z, self.ctx.tiles.pixmap(rows[y * O.MAP_W + x], z))
        if g is None:
            return
        tiles = self.ctx.tiles
        gx, gy = g.gate_square()                            # the open moongate
        p.drawPixmap(self.square_rect(gx, gy), tiles.pixmap(O.TILE_MOONGATE, z))
        for m in g.surface.monsters():
            if 0 <= m.x < O.MAP_W and 0 <= m.y < O.MAP_H:
                p.drawPixmap(self.square_rect(m.x, m.y), tiles.pixmap(m.tile or m.kind, z))
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        t, f = g.party.phases()
        if (t & 7, f & 7) != O.SPIRITUALITY_PHASES:          # where the moongate leads now
            tx, ty = O.GATES[f & 7]
            pen = QtGui.QPen(QtGui.QColor(c["accent"]), max(1.0, z / 10), Qt.PenStyle.DotLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QtCore.QRectF(tx * z, ty * z, z, z).adjusted(1, 1, -1, -1), z / 5, z / 5)
        if g.party.started():
            px, py = g.surface_position
            if not g.in_dungeon:
                tile = g.party.transport if g.party.transport in O.TRANSPORT_TILES else O.TILE_AVATAR
                p.drawPixmap(self.square_rect(px, py), tiles.pixmap(O.TILE_AVATAR if tile == O.ON_FOOT else tile, z))
            pen = QtGui.QPen(QtGui.QColor(c["accent"]), max(2.0, z / 6),
                             Qt.PenStyle.DashLine if g.in_dungeon else Qt.PenStyle.SolidLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QtCore.QPointF((px + 0.5) * z, (py + 0.5) * z), z * 1.1, z * 1.1)
        if self.selected is not None:
            sx, sy = self.selected
            pen = QtGui.QPen(QtGui.QColor("#ffffff"), max(1.5, z / 8))
            p.setPen(pen)
            p.drawRect(QtCore.QRectF(sx * z, sy * z, z, z).adjusted(-1, -1, 1, 1))
            pen.setColor(QtGui.QColor("#000000"))
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawRect(QtCore.QRectF(sx * z, sy * z, z, z).adjusted(-1, -1, 1, 1))

    def _square(self, e) -> tuple[int, int]:
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        return pos.x() // self.zoom, pos.y() // self.zoom

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            x, y = self._square(e)
            if 0 <= x < O.MAP_W and 0 <= y < O.MAP_H:
                self.squareClicked.emit(x, y)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            x, y = self._square(e)
            if 0 <= x < O.MAP_W and 0 <= y < O.MAP_H:
                self.squareActivated.emit(x, y)

    def mouseMoveEvent(self, e):
        sq = self._square(e)
        if sq != self._hover and 0 <= sq[0] < O.MAP_W and 0 <= sq[1] < O.MAP_H:
            self._hover = sq
            self.squareHovered.emit(*sq)


class DungeonView(QtWidgets.QWidget):
    """One level of the party's dungeon (DNGMAP.SAV): 8 x 8 squares; click one to select it."""

    squareClicked = Signal(int, int)
    CELL = 26

    def __init__(self, parent=None):
        super().__init__(parent)
        self.game = None
        self.level = 0
        self.selected: Optional[tuple[int, int]] = None
        n = O.DUNGEON_SIZE * self.CELL + 1
        self.setFixedSize(n, n)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        g = self.game
        c, n = self.CELL, O.DUNGEON_SIZE
        p.fillRect(self.rect(), QtGui.QColor(theme.CURRENT["base"]))
        if g is None:
            return
        f = p.font()
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        for y in range(n):
            for x in range(n):
                b = g.dungeon.at(self.level, x, y)
                rect = QtCore.QRect(x * c, y * c, c, c)
                p.fillRect(rect, QtGui.QColor(*DUNGEON_COLOURS[b & 0xF0]))
                kind = b & 0xF0
                if kind not in (0x00, 0xF0):
                    p.setPen(QtGui.QColor("#000000" if sum(DUNGEON_COLOURS[kind]) > 380 else "#ffffff"))
                    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, DUNGEON_KINDS[kind][:2])
        p.setPen(QtGui.QColor(theme.CURRENT["border"]))
        for i in range(n + 1):
            p.drawLine(i * c, 0, i * c, n * c)
            p.drawLine(0, i * c, n * c, i * c)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if g.in_dungeon and g.party.get("dng_level") == self.level:
            px, py = g.position
            p.setPen(QtGui.QPen(QtGui.QColor(theme.CURRENT["accent"]), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QtCore.QRectF(px * c + 4, py * c + 4, c - 8, c - 8))
        if self.selected is not None:
            sx, sy = self.selected
            p.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 2, Qt.PenStyle.DashLine))
            p.drawRect(QtCore.QRectF(sx * c + 1, sy * c + 1, c - 2, c - 2))

    def mousePressEvent(self, e):
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        x, y = pos.x() // self.CELL, pos.y() // self.CELL
        if 0 <= x < O.DUNGEON_SIZE and 0 <= y < O.DUNGEON_SIZE:
            self.squareClicked.emit(x, y)


class MapPage(Page):
    needs_character = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 16)
        outer.setSpacing(12)

        # the map --------------------------------------------------------------------------
        left = QtWidgets.QVBoxLayout()
        left.setSpacing(8)
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(label("Zoom"))
        self.zoom = Combo([(text, z) for z, text in ZOOMS])
        self.zoom.set_data_silently(DEFAULT_ZOOM)
        self.zoom.currentIndexChanged.connect(self._zoom_changed)
        bar.addWidget(self.zoom)
        find = button("Show the party", flat=True)
        find.clicked.connect(self.centre_on_party)
        bar.addWidget(find)
        bar.addStretch(1)
        self.hover = label("", "dim")
        bar.addWidget(self.hover)
        left.addLayout(bar)
        self.view = MapView(ctx)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setProperty("role", "map")
        self.scroll.setWidget(self.view)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.scroll, 1)
        self.no_map = label("", "hint", True)
        left.addWidget(self.no_map)
        left.addWidget(label("Click a square to select it, double-click to move the party there. The open "
                             "moongate is drawn on the map; the dotted square is where it leads. Edit with the "
                             "game closed (Q)uit first, on the surface or in a dungeon, where it saves).",
                             "hint", True))
        outer.addLayout(left, 1)

        # side panel -----------------------------------------------------------------------
        side_inner = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(side_inner)
        side.setContentsMargins(0, 0, 4, 0)
        side.setSpacing(12)

        box, g = card("The party")
        self.pos_label = label("", wrap=True)
        g.addWidget(self.pos_label, 0, 0, 1, 2)
        self.exit_btn = button("X-it", tip="Leave the ship, horse or balloon here and go on foot, as X-it does.")
        self.exit_btn.clicked.connect(self.exit_vehicle)
        g.addWidget(self.exit_btn, 1, 0, Qt.AlignmentFlag.AlignLeft)
        self.exit_note = label("", "hint", True)
        g.addWidget(self.exit_note, 1, 1)
        self.hull = SpinBox(0, O.HULL_WHEEL)
        self.hull.setToolTip(HULL_NOTE)
        self.hull.valueChanged.connect(self._hull_changed)
        g.addWidget(label("Ship's hull"), 2, 0)
        g.addWidget(self.hull, 2, 1, Qt.AlignmentFlag.AlignLeft)
        self.hull_note = label("", "hint", True)
        g.addWidget(self.hull_note, 3, 0, 1, 2)
        g.setColumnStretch(1, 1)
        side.addWidget(box)

        box, g = card("Selected square")
        self.sel_x = SpinBox(0, O.MAP_W - 1)
        self.sel_y = SpinBox(0, O.MAP_H - 1)
        self.sel_x.setMinimumWidth(60)
        self.sel_y.setMinimumWidth(60)
        xy = QtWidgets.QHBoxLayout()
        xy.addWidget(label("X"))
        xy.addWidget(self.sel_x)
        xy.addSpacing(8)
        xy.addWidget(label("Y"))
        xy.addWidget(self.sel_y)
        xy.addStretch(1)
        g.addLayout(xy, 0, 0, 1, 2)
        self.sel_desc = label("", wrap=True)
        g.addWidget(self.sel_desc, 1, 0, 1, 2)
        self.arrive = Combo([(text, n) for n, (text, _, _) in enumerate(ARRIVE)])
        self.arrive.setToolTip("How the party gets there. Arriving by ship, on a horse or in the balloon where "
                               "one stands boards it (a ship not the party's own has a hull of 50); a vehicle the "
                               "party rode is not left behind (X-it first, or put one on the map, to keep it).")
        self.arrive.currentIndexChanged.connect(lambda _: self._describe_selection())
        self.move_btn = button("Move the party here", primary=True)
        self.move_btn.clicked.connect(self.move_here)
        g.addWidget(self.arrive, 2, 0, 1, 2)
        g.addWidget(self.move_btn, 3, 0, 1, 2)
        self.sel_status = label("", wrap=True)
        g.addWidget(self.sel_status, 4, 0, 1, 2)
        self.remove_here = button("Remove it")
        self.remove_here.clicked.connect(self._remove_selected_square)
        g.addWidget(self.remove_here, 5, 0, 1, 2)
        self.put_kind = Combo(VEHICLES)
        self.put_kind.currentIndexChanged.connect(lambda _: self._describe_selection())
        self.put_btn = button("Put here", tip="Leave a ship (facing west), horse or balloon on the selected "
                                              "square, as the game's X-it would.")
        self.put_btn.clicked.connect(self.put_vehicle)
        g.addWidget(self.put_kind, 6, 0)
        g.addWidget(self.put_btn, 6, 1)
        self.put_note = label("", "hint", True)
        g.addWidget(self.put_note, 7, 0, 1, 2)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        side.addWidget(box)
        self.sel_x.valueChanged.connect(lambda _: self._select(self.sel_x.value(), self.sel_y.value(), centre=True))
        self.sel_y.valueChanged.connect(lambda _: self._select(self.sel_x.value(), self.sel_y.value(), centre=True))

        box, g = card("Moons and moongates")
        self.moons = []
        for r, (text, tip) in enumerate((("Trammel", "Trammel's phase picks the moongate that stands open: the "
                                                    "one near this town."),
                                         ("Felucca", "Felucca's phase picks where the open moongate leads: to the "
                                                     "one near this town, or to the Shrine of Spirituality while "
                                                     "both moons are full."))):
            c = Combo([(f"{n} · {O.PHASE_NAMES[n]} · {O.GATE_NEAR[n]}", n) for n in range(O.MOON_PHASES)])
            c.setToolTip(tip)
            c.currentIndexChanged.connect(self._moons_changed)
            name = label(text)
            name.setToolTip(tip)
            g.addWidget(name, r, 0)
            g.addWidget(c, r, 1)
            self.moons.append(c)
        self.moon_state = label("", "hint", True)
        g.addWidget(self.moon_state, 2, 0, 1, 2)
        g.addWidget(label(MOON_NOTE, "hint", True), 3, 0, 1, 2)
        g.setColumnStretch(1, 1)
        side.addWidget(box)

        box, g = card("Dungeon")
        self.dng_state = label("", wrap=True)
        g.addWidget(self.dng_state, 0, 0, 1, 4)
        self.dng_view = DungeonView()
        self.dng_view.squareClicked.connect(self._dungeon_clicked)
        g.addWidget(self.dng_view, 1, 0, 1, 4, Qt.AlignmentFlag.AlignHCenter)
        self.dng_level = SpinBox(1, O.DUNGEON_SIZE)
        self.dng_level.setToolTip("The level shown (1-8).")
        self.dng_level.valueChanged.connect(self._dungeon_level_shown)
        self.dng_facing = Combo([(d.capitalize(), i) for i, d in enumerate(O.DIRECTIONS)])
        self.dng_facing.setToolTip("The way the party faces in the dungeon.")
        self.dng_facing.currentIndexChanged.connect(self._facing_changed)
        g.addWidget(label("Level"), 2, 0)
        g.addWidget(self.dng_level, 2, 1)
        g.addWidget(label("Facing"), 2, 2)
        g.addWidget(self.dng_facing, 2, 3)
        self.dng_sel = label("", wrap=True)
        g.addWidget(self.dng_sel, 3, 0, 1, 4)
        self.dng_move = button("Move here", primary=True, tip="Move the party to the square picked on this "
                                                              "level, facing the way chosen.")
        self.dng_move.clicked.connect(self.move_in_dungeon)
        self.dng_leave = button("Leave the dungeon", tip="Back on the surface where the party went in, on foot, "
                                                         "as climbing out does.")
        self.dng_leave.clicked.connect(self.leave_dungeon)
        g.addWidget(self.dng_move, 4, 0, 1, 2)
        g.addWidget(self.dng_leave, 4, 2, 1, 2)
        self.enter_combo = Combo([(p.name, p.location) for p in O.PLACES if O.is_dungeon(p.location)])
        self.enter_combo.currentIndexChanged.connect(lambda _: self._refresh_dungeon())
        self.enter_btn = button("Enter", tip="Take the party into a dungeon as E)nter does: level 1, at 1, 1 "
                                             "facing east; the surface waits in OUTMONST.SAV.")
        self.enter_btn.clicked.connect(self.enter_dungeon)
        g.addWidget(self.enter_combo, 5, 0, 1, 3)
        g.addWidget(self.enter_btn, 5, 3)
        self.enter_note = label("", "hint", True)
        g.addWidget(self.enter_note, 6, 0, 1, 4)
        g.addWidget(label(DUNGEON_NOTE, "hint", True), 7, 0, 1, 4)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        side.addWidget(box)

        box, g = card("Places", QtWidgets.QVBoxLayout)
        self.place_filter = QtWidgets.QLineEdit()
        self.place_filter.setPlaceholderText("Find a town, castle, dungeon, shrine or moongate...")
        self.place_filter.setClearButtonEnabled(True)
        self.place_filter.textChanged.connect(self._filter_places)
        g.addWidget(self.place_filter)
        self.places = QtWidgets.QListWidget()
        self.places.setIconSize(QtCore.QSize(16, 16))
        self.places.setMinimumHeight(190)
        self.places.currentItemChanged.connect(self._place_chosen)
        self.places.itemDoubleClicked.connect(self._place_activated)
        g.addWidget(self.places, 1)
        g.addWidget(label("Double-click a place to take the party there (onto its entrance; beside a moongate). "
                          "In the game, E)nter goes in.", "hint", True))
        side.addWidget(box, 1)

        box, g = card("On the surface", QtWidgets.QVBoxLayout)
        self.obj_count = label("", "hint", True)
        g.addWidget(self.obj_count)
        self.objects = QtWidgets.QListWidget()
        self.objects.setIconSize(QtCore.QSize(16, 16))
        self.objects.setMinimumHeight(130)
        self.objects.currentItemChanged.connect(self._object_chosen)
        g.addWidget(self.objects, 1)
        row = QtWidgets.QHBoxLayout()
        self.remove_btn = button("Remove")
        self.remove_btn.clicked.connect(self.remove_selected_object)
        self.clear_btn = button("Remove all creatures")
        self.clear_btn.clicked.connect(self.remove_monsters)
        row.addWidget(self.remove_btn)
        row.addWidget(self.clear_btn)
        row.addStretch(1)
        g.addLayout(row)
        side.addWidget(box, 1)

        self.side = SideColumn(side_inner, 390)
        outer.addWidget(self.side)

        self.view.squareClicked.connect(lambda x, y: self._select(x, y))
        self.view.squareActivated.connect(self._activated)
        self.view.squareHovered.connect(self._hovered)

    # -- data in/out ----------------------------------------------------------------------------
    def load(self, game, entry):
        first = self.game is not game
        super().load(game, entry)
        self.view.game = game
        self.dng_view.game = game
        self.view.rebuild(force=first)
        if first or self.view.selected is None:
            self._select(*game.surface_position, centre=False)
            self.arrive.set_data_silently(arrive_code(game.party))
            self.dng_view.selected = None
            self.dng_view.level = max(0, min(7, game.party.get("dng_level"))) if game.in_dungeon else 0
        self.refresh()
        if first:
            QtCore.QTimer.singleShot(0, self.centre_on_party)

    def refresh(self):
        g = self.game
        self.view.rebuild()
        self.no_map.setText(f"{g.map_problem} Use 'Locate game files...'; until then the map cannot be drawn "
                            "or checked." if g.world is None else "")
        self.no_map.setVisible(g.world is None)
        party = g.party
        started = party.started()
        if not started:
            self.pos_label.setText("No game has been started yet.")
        else:
            x, y = g.surface_position
            here = g.describe_square(x, y) if not g.in_dungeon else ""
            src = g.source_of("PARTY.SAV")
            self.pos_label.setText(f"<b>{O.transport_name(party.transport)}</b>, {g.where()}"
                                   + (f"<br>{here}" if here else "")
                                   + (f"<br><span style='opacity:.7'>PARTY.SAV from the {src}</span>" if src else ""))
        can, why = g.can_exit() if started else (False, "no game has been started")
        self.exit_btn.setEnabled(can)
        self.exit_note.setText("" if can else f"No X-it here: {why}.")
        wheel = party.has_item(O.WHEEL)
        hull = party.get("hull")
        self.hull.set_range_silently(0, max(O.HULL_WHEEL if wheel else O.HULL_FULL, hull))
        self.hull.set_silently(hull)
        self.hull.set_soft_max(O.HULL_WHEEL if wheel else O.HULL_FULL)
        self.hull_note.setText(("With the Wheel, a full hull goes to 99." if wheel else
                                "Without the Wheel of H.M.S. Cape the hull mends only to 50.")
                               + (" The party is at sea now." if O.is_ship(party.transport) and not g.in_dungeon
                                  else ""))
        for c, phase in zip(self.moons, party.phases()):
            c.set_data_silently(phase & 7)
        gx, gy = g.gate_square()
        self.moon_state.setText(f"The moongate near {O.GATE_NEAR[party.get('trammel') & 7]} ({gx}, {gy}) stands "
                                f"open and leads to {g.gate_target()}.")
        self._refresh_dungeon()
        self._fill_places()
        self._fill_objects()
        self._describe_selection()
        self.view.update()

    def _refresh_dungeon(self):
        g = self.game
        if g is None:
            return
        inside = g.in_dungeon
        self.dng_view.setVisible(inside)
        for w in (self.dng_level, self.dng_facing, self.dng_move, self.dng_leave, self.dng_sel):
            w.setVisible(inside)
        for w in (self.enter_combo, self.enter_btn, self.enter_note):
            w.setVisible(not inside)
        if inside:
            x, y = g.position
            self.dng_state.setText(f"<b>{O.location_name(g.location)}</b>, level {g.party.get('dng_level') + 1}, "
                                   f"at {x}, {y}, facing {O.DIRECTIONS[g.party.get('orientation') & 3]}. Comes "
                                   f"out at {g.surface_position[0]}, {g.surface_position[1]}.")
            self.dng_level.set_silently(self.dng_view.level + 1)
            self.dng_facing.set_data_silently(g.party.get("orientation") & 3)
            self._describe_dungeon_selection()
            self.dng_view.update()
        else:
            self.dng_state.setText("The party is not in a dungeon." if g.party.started() else
                                   "No game has been started yet.")
            problem = g.enter_problem(self.enter_combo.currentData()) if g.party.started() else "no game yet"
            self.enter_btn.setEnabled(problem is None)
            self.enter_note.setText("" if problem is None else f"Not now: {problem}.")

    def _describe_dungeon_selection(self):
        g = self.game
        sel = self.dng_view.selected
        if sel is None:
            self.dng_sel.setText("Click a square to move the party there.")
            self.dng_move.setEnabled(False)
            return
        x, y = sel
        level = self.dng_view.level
        what = dungeon_kind(g.dungeon.at(level, x, y))
        ok, why = g.check_dungeon_move(level, x, y)
        self.dng_sel.setText(f"Level {level + 1}, {x}, {y}: {what.lower()}" + ("" if ok else f" (✗ {why})"))
        self.dng_move.setEnabled(ok)

    def _fill_places(self):
        cur = self.places.currentItem()
        cur_name = cur.text() if cur else None
        self.places.blockSignals(True)
        self.places.clear()
        self._places = self.game.places()
        for n, pl in enumerate(self._places):
            text = f"{pl.name}  ({pl.x}, {pl.y})"
            it = QtWidgets.QListWidgetItem(self.ctx.tiles.icon(pl.tile, 16), text)
            it.setData(Qt.ItemDataRole.UserRole, n)
            it.setToolTip(pl.note)
            self.places.addItem(it)
            if text == cur_name:
                self.places.setCurrentItem(it)
        self.places.blockSignals(False)
        self._filter_places(self.place_filter.text())

    def _filter_places(self, text: str):
        text = text.strip().lower()
        for i in range(self.places.count()):
            it = self.places.item(i)
            hay = f"{it.text()} {it.toolTip()}".lower()
            it.setHidden(bool(text) and text not in hay)

    def _fill_objects(self):
        g = self.game
        cur = self.objects.currentItem()
        cur_key = cur.data(Qt.ItemDataRole.UserRole) if cur else None
        self.objects.blockSignals(True)
        self.objects.clear()
        monsters = g.surface.monsters()
        for m in monsters:
            kind = "object" if m.is_vehicle else "creature"
            it = QtWidgets.QListWidgetItem(self.ctx.tiles.icon(m.tile or m.kind, 16),
                                           f"{m.name} at {m.x}, {m.y}")
            it.setData(Qt.ItemDataRole.UserRole, m.slot)
            it.setToolTip(f"{kind.capitalize()} slot {m.slot} of "
                          f"{'OUTMONST.SAV' if g.in_dungeon else 'MONSTERS.SAV'}.")
            self.objects.addItem(it)
            if m.slot == cur_key:
                self.objects.setCurrentItem(it)
        self.objects.blockSignals(False)
        creatures = sum(1 for m in monsters if m.is_creature)
        n = len(monsters) - creatures
        self.obj_count.setText(f"{creatures} creature{'' if creatures == 1 else 's'} (slots 0-7) and {n} "
                               f"ship{'' if n == 1 else 's'}, horse{'' if n == 1 else 's'} or balloon (slots "
                               "8-31)." + (" The surface waits in OUTMONST.SAV while the party is in a dungeon."
                                           if g.in_dungeon else ""))
        self.remove_btn.setEnabled(self.objects.currentItem() is not None)
        self.clear_btn.setEnabled(creatures > 0)

    # -- selection ---------------------------------------------------------------------------------
    def _select(self, x: int, y: int, centre: bool = False):
        x = max(0, min(O.MAP_W - 1, x))
        y = max(0, min(O.MAP_H - 1, y))
        old = self.view.selected
        self.view.selected = (x, y)
        for s, v in ((self.sel_x, x), (self.sel_y, y)):
            s.set_silently(v)
        if old is not None:
            self.view.update(self.view.square_rect(*old).adjusted(-4, -4, 4, 4))
        self.view.update(self.view.square_rect(x, y).adjusted(-4, -4, 4, 4))
        if centre:
            self.centre_on(x, y)
        if self.game is not None:
            self._describe_selection()

    def _how(self) -> tuple[str, int, bool]:
        """How the party is to arrive: (words, transport, flying). A party already on a ship or horse keeps
        the way it faces."""
        text, t, fly = ARRIVE[self.arrive.currentData() or 0]
        cur = self.game.party.transport
        if (O.is_ship(t) and O.is_ship(cur)) or (O.is_horse(t) and O.is_horse(cur)):
            t = cur
        return text, t, fly

    def _describe_selection(self):
        if self.view.selected is None or self.game is None:
            return
        g = self.game
        x, y = self.view.selected
        desc = g.describe_square(x, y)
        self.sel_desc.setText(f"<b>{x}, {y}</b>" + (f" · {desc}" if desc else ""))
        text, how, fly = self._how()
        if not g.party.started():
            ok = False
            self.sel_status.setText("No game has been started yet.")
            set_role(self.sel_status, "dim")
        elif (x, y) == g.position and not g.in_dungeon and self.arrive.currentData() == arrive_code(g.party):
            ok = False
            self.sel_status.setText("The party is here.")
            set_role(self.sel_status, "dim")
        else:
            ok, why = g.check_move(x, y, how, fly)
            if ok:
                m = g.surface.at(x, y)
                boards = m is not None and m.is_vehicle and how != O.ON_FOOT
                self.sel_status.setText(f"✓ The party can be here {text}."
                                        + (" It boards the one standing there." if boards else "")
                                        + (" It leaves its dungeon first." if g.in_dungeon else "")
                                        + (f" ({cap(why)})" if why else ""))
                set_role(self.sel_status, "ok")
            else:
                self.sel_status.setText(f"✗ Not {text}: {why}.")
                set_role(self.sel_status, "bad")
        self.move_btn.setEnabled(ok)
        m = g.surface.at(x, y)
        self.remove_here.setVisible(m is not None)
        if m is not None:
            self.remove_here.setText(f"Remove the {m.name.lower()}")
        vehicle = self.put_kind.currentData()
        can, note = g.check_vehicle(x, y, vehicle)
        if can and (x, y) == g.surface_position and g.party.started():
            can, note = False, "the party stands there"
        self.put_btn.setEnabled(can)
        self.put_note.setText("" if can else f"Not here: {note}.")

    def _hovered(self, x: int, y: int):
        if self.game is None:
            return
        desc = self.game.describe_square(x, y)
        if (x, y) == self.game.surface_position and self.game.party.started():
            desc = (desc + ", " if desc else "") + ("the way out of the dungeon" if self.game.in_dungeon
                                                    else "the party")
        self.hover.setText(f"{x}, {y}  {desc}")

    def centre_on(self, x: int, y: int):
        z = self.view.zoom
        vp = self.scroll.viewport()
        self.scroll.horizontalScrollBar().setValue(int((x + 0.5) * z - vp.width() / 2))
        self.scroll.verticalScrollBar().setValue(int((y + 0.5) * z - vp.height() / 2))

    def centre_on_party(self):
        if self.game is not None:
            try:
                self.centre_on(*self.game.surface_position)
            except RuntimeError:            # the window closed before the timer from load() fired
                pass

    def _zoom_changed(self):
        vp = self.scroll.viewport()
        old = self.view.zoom
        cx = (self.scroll.horizontalScrollBar().value() + vp.width() / 2) / old
        cy = (self.scroll.verticalScrollBar().value() + vp.height() / 2) / old
        self.view.set_zoom(self.zoom.currentData())
        self.centre_on(int(cx), int(cy))

    def _place_chosen(self, cur, _prev=None):
        if cur is None:
            return
        pl = self._places[cur.data(Qt.ItemDataRole.UserRole)]
        self._select(pl.x, pl.y, centre=True)

    def _place_activated(self, it):
        pl = self._places[it.data(Qt.ItemDataRole.UserRole)]
        text, how, _ = self._how()
        spot = self.game.arrival(pl, how)
        if spot is None:
            QtWidgets.QMessageBox.warning(self, "Move", f"There is nowhere to be at {pl.name} {text}.")
            return
        self._select(*spot, centre=True)
        self.move_here()

    def _object_chosen(self, cur, _prev=None):
        self.remove_btn.setEnabled(cur is not None)
        if cur is not None:
            m = self.game.surface.slot(cur.data(Qt.ItemDataRole.UserRole))
            self._select(m.x, m.y, centre=True)

    def _activated(self, x: int, y: int):
        self._select(x, y)
        if self.move_btn.isEnabled():
            self.move_here()

    # -- edits ---------------------------------------------------------------------------------------
    def _edited(self, notes=()):
        self.say(list(notes))
        self.refresh()
        self.changed.emit()

    def move_here(self):
        g = self.game
        if g is None or self.view.selected is None or not g.party.started():
            return
        x, y = self.view.selected
        text, how, fly = self._how()
        ok, why = g.check_move(x, y, how, fly)
        if not ok:
            QtWidgets.QMessageBox.warning(self, "Move", f"The party cannot be at {x}, {y} {text}: {why}.")
            return
        try:
            notes = g.move_party(x, y, how, fly)
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Move", cap(e))
            return
        self.arrive.set_data_silently(arrive_code(g.party))
        self._edited(notes)

    def exit_vehicle(self):
        try:
            notes = self.game.exit_vehicle()
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "X-it", cap(e))
            return
        self.arrive.set_data_silently(0)
        self._edited(notes)

    def put_vehicle(self):
        if self.game is None or self.view.selected is None:
            return
        x, y = self.view.selected
        try:
            self.game.put_vehicle(x, y, self.put_kind.currentData())
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Put", cap(e))
            return
        self._edited()

    def _remove_selected_square(self):
        if self.game is None or self.view.selected is None:
            return
        m = self.game.surface.at(*self.view.selected)
        if m is not None:
            self.game.remove_object(m.slot)
            self._edited()

    def remove_selected_object(self):
        cur = self.objects.currentItem()
        if self.game is None or cur is None:
            return
        self.game.remove_object(cur.data(Qt.ItemDataRole.UserRole))
        self._edited()

    def remove_monsters(self):
        if self.game is not None and self.game.remove_creatures():
            self._edited()

    def _moons_changed(self):
        if self.game is None:
            return
        t, f = (c.currentData() for c in self.moons)
        if (t, f) == self.game.party.phases():
            return
        self.game.set_moons(t, f)
        self._edited()

    def _hull_changed(self, v: int):
        p = self.game.party
        if p.get("hull") == v:
            return
        if self.apply("Ship's hull", p.set, "hull", v):
            self._edited(self.notes)

    # -- dungeons ------------------------------------------------------------------------------------
    def _dungeon_level_shown(self, level: int):
        self.dng_view.level = level - 1
        self.dng_view.selected = None
        self._describe_dungeon_selection()
        self.dng_view.update()

    def _dungeon_clicked(self, x: int, y: int):
        self.dng_view.selected = (x, y)
        self._describe_dungeon_selection()
        self.dng_view.update()

    def _facing_changed(self):
        g = self.game
        f = self.dng_facing.currentData()
        if g is None or not g.in_dungeon or f is None or f == g.party.get("orientation"):
            return
        g.party.set("orientation", f)
        self._edited()

    def move_in_dungeon(self):
        sel = self.dng_view.selected
        if sel is None:
            return
        try:
            self.game.move_in_dungeon(self.dng_view.level, *sel, self.dng_facing.currentData())
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Move", cap(e))
            return
        self.dng_view.selected = None
        self._edited()

    def leave_dungeon(self):
        try:
            notes = self.game.leave_dungeon()
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Leave the dungeon", cap(e))
            return
        self.arrive.set_data_silently(0)
        self._select(*self.game.position, centre=True)
        self._edited(notes)

    def enter_dungeon(self):
        loc = self.enter_combo.currentData()
        try:
            notes = self.game.enter_dungeon(loc)
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Enter", cap(e))
            return
        self.dng_view.level = 0
        self.dng_view.selected = None
        self._edited(notes)

    def refresh_tiles(self):
        """The tile pictures changed (game files): redraw everything."""
        self.view.rebuild(force=True)
        if self.game is not None:
            self.refresh()
