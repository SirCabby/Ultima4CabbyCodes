"""Command-line interface:  python3 -m u4save COMMAND ...

  list    [PATH]                     the party and the companions who have not joined
  show    [PATH] [WHO]               a character in full (default: the whole party and what it carries)
  set     [PATH] WHO key=value ...   change a character (a backup is made first)
  party   [PATH] set key=value ...   change what the party has: gold, food, karma, arms, items ...
  party   [PATH] join WHO            a companion joins (the game's rules)
  party   [PATH] leave WHO           a companion leaves the party
  party   [PATH] swap WHO WHO        two members change places (the avatar always leads)
  goto    [PATH] PLACE               move the party to a place ("yew", "moongate near britain") or X,Y
  moons   [PATH] TRAMMEL FELUCCA     set the moons' phases (0-7)
  dungeon [PATH] leave               bring the party out of its dungeon
  dungeon [PATH] enter NAME          take the party into a dungeon ("deceit")
  check   [PATH]                     verify that the save files read and write back identically
  fields                             list the keys usable with "set" and "party set"
  places                             list the places of Britannia and the moongates

WHO is a record (1-8), a place in the party (p1-p8) or a name. PATH is the save folder (with GOG:
cloud_saves), the game folder above it, or a save file; it defaults to the current folder.
"""

from __future__ import annotations

import os
import sys

from . import objects as O
from .character import CHOICE_NAMES, FIELDS, ITEM_LISTS, Record
from .gamedata import discover, find_ci
from .party import HEADER, STOCK_LISTS, STOCK_TITLES, PartyFile
from .savegame import (LOADERS, PARTY_FILE, SAVE_NAMES, SaveGame, check_file, find_save_root)

STONE_KEYS = {f"stone_{O.slug(s)}": 1 << i for i, s in enumerate(O.STONES)}
RUNE_KEYS = {f"rune_{O.slug(v)}": 1 << i for i, v in enumerate(O.VIRTUES)}
ITEM_KEYS = {"item_bell": O.BELL, "item_book": O.BOOK, "item_candle": O.CANDLE, "item_key_truth": O.KEY_T,
             "item_key_love": O.KEY_L, "item_key_courage": O.KEY_C, "item_horn": O.HORN, "item_wheel": O.WHEEL,
             "item_skull": O.SKULL, "item_bell_rung": O.BELL_USED, "item_book_read": O.BOOK_USED,
             "item_candle_lit": O.CANDLE_USED}
ON = ("1", "on", "yes", "true")


def _root(args) -> str:
    root = find_save_root(args[0] if args else os.getcwd())
    if not root:
        sys.exit("no Ultima IV save found; pass the game's save folder (with GOG: cloud_saves) or the game "
                 "folder")
    return root


def _game(args) -> tuple[SaveGame, list]:
    """The save in the PATH at the front of args (or the current folder), and the rest."""
    if args and os.path.exists(args[0]):
        root, rest = _root(args[:1]), args[1:]
    else:
        root, rest = _root([]), args
    try:
        return SaveGame(root), rest
    except (OSError, ValueError) as e:
        sys.exit(f"cannot read the save in {root}: {e}")


def _started(g: SaveGame):
    if not g.party.started():
        sys.exit("no game has been started: PARTY.SAV has no party yet. Start one in the game (Initiate New "
                 "Game), Q)uit on the surface, then edit")


def _number(text: str) -> int:
    text = text.strip()
    return int(text, 16) if text.lower().startswith("0x") else int(text, 10)


def _who(g: SaveGame, text: str):
    """The entry a WHO names: a record (1-8), p1-p8 or a name."""
    low = text.strip().lower()
    entries = g.entries()
    if low.isdigit():
        n = int(low)
        if not 1 <= n <= len(entries):
            sys.exit(f"PARTY.SAV has records 1-{len(entries)}, not {text}")
        return entries[n - 1]
    if len(low) == 2 and low[0] == "p" and low[1].isdigit():
        n = int(low[1]) - 1
        if not 0 <= n < g.party.members:
            sys.exit(f"the party has {g.party.members} member(s)")
        return entries[n]
    hits = [e for e in entries if e.record.name.lower() == low]
    if not hits:
        hits = [e for e in entries if low in e.record.name.lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        sys.exit(f"nobody called {text!r}; see 'list'")
    sys.exit(f"{text!r} could be: " + ", ".join(f"{e.record.name} ({e.label})" for e in hits))


def cmd_list(args):
    g, _ = _game(args)
    print(f"Save folder: {g.root}")
    if g.game_dir:
        print(f"Game folder: {g.game_dir}")
    if not g.party.started():
        print("No game has been started yet (PARTY.SAV has no party). The eight characters of a new game:")
        for e in g.entries():
            print(f"  {e.index + 1}  {e.record.summary()}")
        return
    print(f"Party of {g.party.members}, {O.transport_name(g.party.transport).lower()}, {g.where()}"
          + (f" - {g.describe_square(*g.position)}" if not g.in_dungeon and g.describe_square(*g.position) else ""))
    for e in g.entries():
        if e.member is not None:
            print(f"  p{e.member + 1}  {e.record.summary()}")
    waiting = [e for e in g.entries() if e.member is None]
    if waiting:
        print("Not in the party:")
        for e in waiting:
            town = g.party.companion_town(e.record)
            print(f"  {e.index + 1}  {e.record.summary()}" + (f"  (joins in {town.name})" if town else ""))
    for w in g.warnings():
        print("  WARNING:", w)


def _show(g: SaveGame, e):
    rec = e.record
    print(f"{rec.name} ({e.label}, record {e.index + 1}): {rec.describe().lower()}, "
          f"{rec.choice_name('sex').lower()}, {rec.choice_name('status').lower()}")
    print("  " + "  ".join(f"{label[:3].upper()} {rec.get(k)}" for k, label in O.ATTRIBUTES))
    print(f"  Hit points {rec.get('hp')}/{rec.get('max_hp')}  Magic {rec.get('mp')} (regains up to "
          f"{rec.max_mp()})  Experience {rec.get('xp')} (Lord British gives level {rec.xp_level()})")
    w, a = rec.get("weapon"), rec.get("armour")
    print(f"  Ready: {O.WEAPONS[w] if w < len(O.WEAPONS) else w}; wearing {O.ARMOUR[a] if a < len(O.ARMOUR) else a}")
    for warning in rec.warnings():
        print("  WARNING:", warning)


def _stock(p: PartyFile, kind: str) -> str:
    names = STOCK_LISTS[kind][1]
    first = 1 if kind in ("weapon", "armour") else 0
    return ", ".join(f"{names[i]} x{p.count(kind, i)}" for i in range(first, len(names)) if p.count(kind, i)) or "-"


def cmd_show(args):
    g, rest = _game(args)
    if rest:
        _show(g, _who(g, " ".join(rest)))
        return
    _started(g)
    for e in g.entries():
        if e.member is not None:
            _show(g, e)
    p = g.party
    print(f"Food {p.food}  Gold {p.get('gold')}  Torches {p.get('torches')}  Gems {p.get('gems')}  "
          f"Keys {p.get('keys')}  Sextants {p.get('sextants')}  Moves {p.get('moves')}")
    for kind in STOCK_LISTS:
        print(f"  {STOCK_TITLES[kind]:9} {_stock(p, kind)}")
    print("  Karma     " + ", ".join(f"{v} {'(Avatar)' if p.karma(i) == 0 else p.karma(i)}"
                                     for i, v in enumerate(O.VIRTUES)))
    stones = [s for i, s in enumerate(O.STONES) if p.has_bit("stones", 1 << i)]
    runes = [v for i, v in enumerate(O.VIRTUES) if p.has_bit("runes", 1 << i)]
    items = [name for bit, name, _ in O.ITEMS if p.has_item(bit)]
    items += [what for _, used, what in O.ITEM_STEPS if p.has_item(used)]
    if p.has_item(O.SKULL_DESTROYED):
        items.append("Skull destroyed")
    print(f"  Stones    {', '.join(stones) or '-'}\n  Runes     {', '.join(runes) or '-'}\n"
          f"  Items     {', '.join(items) or '-'}")
    t, f = p.phases()
    gx, gy = g.gate_square()
    print(f"Moons: Trammel {t}, Felucca {f}: the moongate at {gx},{gy} leads to {g.gate_target()}. "
          f"Hull {p.get('hull')}.")
    if not g.in_dungeon:
        things = [f"{m.name} at {m.x},{m.y}" for m in g.surface.monsters()]
        if things:
            print("On the surface: " + ", ".join(things))


# Experience bounds maximum hit points, those bound hit points, and intelligence and class bound magic
# points, so they are set in that order whatever order they are given in.
SET_ORDER = {"class": 1, "int": 1, "xp": 1, "status": 2, "level": 2, "max_hp": 3, "hp": 4, "mp": 4}


def _set_one(g: SaveGame, rec: Record, key: str, value: str) -> list[str]:
    """Set one key; returns what else changed to keep the character valid."""
    low = value.strip().lower()
    if key == "name":
        rec.name = value
        return []
    if key in CHOICE_NAMES:
        names = {str(n).lower(): v for v, n in CHOICE_NAMES[key].items()}
        if key == "status":
            names.update({chr(v).lower(): v for v in O.STATUSES})
        if key == "sex":
            names.update({"m": O.MALE, "f": O.FEMALE})
        if low in names:
            return rec.set(key, names[low])
        return rec.set(key, _number(value))
    if key == "level":
        return rec.set_level(_number(value))
    if key in ITEM_LISTS:
        names = [n.lower() for n in ITEM_LISTS[key]]
        return g.party.ready(rec.index, key, names.index(low) if low in names else _number(value))
    if key in FIELDS:
        return rec.set(key, _number(value))
    raise KeyError(key)


def cmd_set(args):
    g, rest = _game(args)
    if len(rest) < 2:
        sys.exit("usage: set [PATH] WHO key=value [key=value ...]")
    _started(g)
    e = _who(g, rest[0])
    rec = e.record
    pairs = sorted((pair.partition("=") for pair in rest[1:]), key=lambda p: SET_ORDER.get(p[0], 0))
    for key, _, value in pairs:
        try:
            for note in _set_one(g, rec, key, value):
                print(note)
        except KeyError:
            sys.exit(f"unknown key {key!r}; see 'fields'")
        except ValueError as err:
            sys.exit(f"{key}: {err}")
    _save(g)


def _save(g: SaveGame):
    if not g.modified:
        print("nothing changed")
        return
    names = [n for n, _ in g.pending()]
    backup = g.save()
    print(f"saved {', '.join(names)} in {g.root}\nbackup in {backup}")


def _party_set(g: SaveGame, key: str, value: str) -> list[str]:
    p = g.party
    low = value.strip().lower()
    if key == "food":
        return p.set_food(_number(value))
    if key in STONE_KEYS:
        return p.set_bit("stones", STONE_KEYS[key], low in ON)
    if key in RUNE_KEYS:
        return p.set_bit("runes", RUNE_KEYS[key], low in ON)
    if key in ITEM_KEYS:
        return p.set_item(ITEM_KEYS[key], low in ON)
    if key == "skull":
        hits = [i for i, s in enumerate(O.SKULL_STATES) if s.lower().startswith(low)] if low else []
        return p.set_skull_state(hits[0] if hits else _number(value))
    if key in HEADER and HEADER[key].group not in ("where",):
        return p.set(key, _number(value))
    raise KeyError(key)


def cmd_party(args):
    g, rest = _game(args)
    usage = "usage: party [PATH] set key=value ... | join WHO | leave WHO | swap WHO WHO"
    if not rest:
        sys.exit(usage)
    _started(g)
    what = rest[0].lower()
    p = g.party
    try:
        if what == "set" and len(rest) >= 2:
            for pair in rest[1:]:
                key, _, value = pair.partition("=")
                try:
                    for note in _party_set(g, key, value):
                        print(note)
                except KeyError:
                    sys.exit(f"unknown key {key!r}; see 'fields'")
        elif what == "join" and len(rest) == 2:
            e = _who(g, rest[1])
            i = p.join(e.index)
            print(f"{p.records[i].name} joins the party as member {i + 1}")
            note = p.karma_problem(i)
            if note:
                print(f"note: {note}")
        elif what == "leave" and len(rest) == 2:
            e = _who(g, rest[1])
            name = e.record.name
            p.leave(e.index)
            print(f"{name} leaves the party")
        elif what == "swap" and len(rest) == 3:
            a, b = _who(g, rest[1]), _who(g, rest[2])
            p.swap(a.index, b.index)
        else:
            sys.exit(usage)
    except ValueError as err:
        sys.exit(str(err))
    _save(g)


def _find_place(g: SaveGame, text: str):
    low = text.strip().lower()
    places = g.places()
    hits = [pl for pl in places if pl.name.lower() == low or pl.note.lower().startswith(low + ".")]
    if not hits:
        hits = [pl for pl in places if low in pl.name.lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        sys.exit(f"no place called {text!r}; see 'places'")
    sys.exit(f"{text!r} could be: " + ", ".join(pl.name for pl in hits))


def cmd_goto(args):
    g, rest = _game(args)
    if not rest:
        sys.exit("usage: goto [PATH] PLACE   (or X,Y)")
    _started(g)
    text = " ".join(rest)
    xy = text.replace(" ", "").split(",")
    if len(xy) == 2 and all(v.isdigit() for v in xy):
        spot, name = (int(xy[0]), int(xy[1])), f"{xy[0]},{xy[1]}"
        ok, why = g.check_move(*spot)
        if not ok:
            sys.exit(f"the party cannot be at {spot[0]},{spot[1]}: {why}")
    else:
        place = _find_place(g, text)
        name = place.name
        spot = g.arrival(place)
        if spot is None:
            sys.exit(f"there is nowhere for the party to be at {name}")
    for note in g.move_party(*spot):
        print(note)
    print(f"the party is at {spot[0]},{spot[1]} ({name})")
    _save(g)


def cmd_moons(args):
    g, rest = _game(args)
    if len(rest) != 2 or not all(v.isdigit() and int(v) < O.MOON_PHASES for v in rest):
        sys.exit("usage: moons [PATH] TRAMMEL FELUCCA   (phases 0-7)")
    _started(g)
    g.set_moons(int(rest[0]), int(rest[1]))
    gx, gy = g.gate_square()
    print(f"the moongate opens at {gx},{gy} and leads to {g.gate_target()}")
    _save(g)


def cmd_dungeon(args):
    g, rest = _game(args)
    _started(g)
    try:
        if rest == ["leave"]:
            for note in g.leave_dungeon():
                print(note)
        elif len(rest) >= 2 and rest[0] == "enter":
            name = " ".join(rest[1:]).lower()
            hits = [p for p in O.PLACES if O.is_dungeon(p.location) and name in p.name.lower()]
            if len(hits) != 1:
                sys.exit("enter one of: " + ", ".join(p.name for p in O.PLACES if O.is_dungeon(p.location)))
            for note in g.enter_dungeon(hits[0].location):
                print(note)
        else:
            sys.exit("usage: dungeon [PATH] leave | enter NAME")
    except ValueError as err:
        sys.exit(str(err))
    _save(g)


def cmd_check(args):
    root = _root(args)
    game_dir = discover(root)
    ok = True
    for name in SAVE_NAMES:
        own = find_ci(root, name)
        path = own or (find_ci(game_dir, name) if game_dir else None)
        if not path:
            print(f"{name}: not found" + ("" if name == PARTY_FILE else " (the game makes it when it saves)"))
            ok &= name != PARTY_FILE
            continue
        with open(path, "rb") as fh:
            raw = fh.read()
        src = "save folder" if own else "game folder"
        try:
            check_file(name, raw)
            f = LOADERS[name](raw, name)
        except ValueError as e:
            print(f"{name}: PROBLEM  {e}  (from the {src})")
            ok = False
            continue
        same = f.to_bytes() == raw and LOADERS[name](f.to_bytes(), name).to_bytes() == raw
        detail = ""
        good = same
        if name == PARTY_FILE:
            good &= all(r.looks_valid() for r in f.records)
            detail = f"party of {f.members}" if f.started() else "no game started yet"
        else:
            live = getattr(f, "monsters", None)
            detail = f"{len(live())} in use" if live else ""
        print("  ".join([f"{name}: {'OK' if good else 'PROBLEM'}", f"round-trip={same}"] + [detail] * bool(detail)
                        + [f"(from the {src})"]))
        ok &= good
    if ok:
        g = SaveGame(root, game_dir=game_dir or "")
        for w in g.warnings():
            print("    note:", w)
        for e in g.entries():
            for w in e.record.warnings():
                print(f"    note: {e.record.name}: {w}")
    sys.exit(0 if ok else 1)


def cmd_fields(_args):
    print("Character keys (set WHO key=value):")
    for k, f in FIELDS.items():
        kind = f" (0-{f.maximum})"
        if k == "max_hp":
            kind = f" (100, 200, ... {O.HP_GAME_MAX}: at most what the experience allows)"
        elif k == "hp":
            kind = " (0 to the maximum hit points)"
        elif k == "mp":
            kind = " (0 to what the class and intelligence allow)"
        elif k in CHOICE_NAMES:
            kind = ": " + ", ".join(str(n).lower() for n in CHOICE_NAMES[k].values())
        elif k in ITEM_LISTS:
            kind = f": by name or number, as R)eady and W)ear (from the party's {k}s)"
        print(f"  {k:28} {f.label}{kind}")
    print(f"  {'name':28} the character's name (up to {O.NAME_MAX} characters)")
    print(f"  {'level':28} 1-{O.LEVEL_MAX}: maximum hit points level x 100; experience comes up to what it needs")
    print("Party keys (party set key=value):")
    for k, f in HEADER.items():
        if f.group == "where":
            continue
        print(f"  {k:28} {f.label} (0-{f.maximum if k != 'food' else O.FOOD_MAX // 100})")
    for k in list(STONE_KEYS) + list(RUNE_KEYS) + list(ITEM_KEYS):
        print(f"  {k:28} 1 or 0: has it or not")
    print(f"  {'skull':28} {', '.join(s.lower() for s in O.SKULL_STATES)} (0-2)")


def cmd_places(_args):
    for p in O.PLACES:
        where = f"{p.x:3},{p.y:3}" if p.location != O.SPIRITUALITY else "  -,  -"
        print(f"  {p.location:2}  {p.name:26} {where}  {p.file}")
    print("Moongates (open at Trammel's phase, leading to Felucca's):")
    for n, (x, y) in enumerate(O.GATES):
        print(f"  phase {n}  {x:3},{y:3}  near {O.GATE_NEAR[n]}")
    print("  Both moons at phase 4: the moongate leads to the Shrine of Spirituality.")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmds = {"list": cmd_list, "show": cmd_show, "set": cmd_set, "party": cmd_party, "goto": cmd_goto,
            "moons": cmd_moons, "dungeon": cmd_dungeon, "check": cmd_check, "fields": cmd_fields,
            "places": cmd_places}
    if argv[0] not in cmds:
        sys.exit(f"unknown command {argv[0]!r}\n{__doc__}")
    cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    main()
