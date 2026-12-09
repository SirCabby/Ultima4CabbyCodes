# Ultima4CabbyCodes – Ultima IV Save Editor

A modern, cross-platform (Linux and Windows) save-game editor for
*Ultima IV: Quest of the Avatar* – the PC version sold by GOG. It edits the
party, everything it carries, its virtues and where it is in Britannia
(`PARTY.SAV`, `MONSTERS.SAV`, `OUTMONST.SAV`, `DNGMAP.SAV`) without needing
DOSBox.

* **Character** – the list shows the party in its marching order, then the
  companions still waiting in their towns. Name, sex, class and status;
  strength, dexterity and intelligence; level, hit points and maximum hit
  points (*Heal and restore*, *Visit Lord British*); experience and magic
  points (with what the class regains). The level follows the experience the
  way Lord British gives it, the avatar keeps a level for every member of the
  party, and changing a class swaps it with the companion who had it, so the
  eight always stay different. Every rule is explained beside its control.
* **Inventory** – food, gold, torches, gems, keys and sextants (*Fill up*);
  every weapon, armour, reagent and mixed spell the party carries (*99 of
  each* / *None*); what the selected character readies and wears, the way
  R)eady and W)ear do it: only what the class may use (*A Bard may NOT use…*)
  and only what the party owns, the old one going back into the stock.
* **Virtues** – the karma of the eight virtues and partial Avatarhood in each
  (an eighth comes with its rune); the eight stones and runes; the Bell, Book
  and Candle and their use at the Abyss (each step needs the one before), the
  three parts of the Key, the Silver Horn, the Wheel of H.M.S. Cape and the
  Skull of Mondain (not found, carried or destroyed). *Everything for the
  Abyss* sets it all at once.
* **Party** – who is in the party and in what order: join, leave and reorder
  the way the game does it (a party no bigger than the avatar's level, the
  avatar always first: *You must lead!*), with each companion's town and why
  one cannot join yet; the moves counter; heal, level up or arm everybody.
* **Map** – Britannia drawn with the game's own tiles, with the party, the
  open moongate and where it leads, ships, horses, the balloon and creatures.
  Click a square or pick a castle, towne, village, dungeon, shrine or moongate
  and move there on foot, on a horse, by ship or in the balloon (landed or
  flying; arriving where one stands boards it), X-it, put a vehicle down,
  remove creatures, set the moons and the ship's hull. Moves are checked with
  the game's own rules, so the party never ends up inside a mountain or on a
  ship on dry land. In a dungeon the level map is shown; move the party
  around in it, or enter or leave a dungeon the way E)nter and the ladders do.
* **Advanced** – every field of the character record and of `PARTY.SAV` as
  raw numbers, the 32 slots of both monster tables, and a hex view of each
  file with your changes highlighted. Hit points, maximum hit points,
  experience, class and the size of the party keep to the game's rules here
  too.

## Running it

### Linux

Needs Python 3.9+ and Qt for Python: `sudo pacman -S pyside6` (Arch/CachyOS),
`sudo apt install python3-pyside6.qtwidgets` (Debian/Ubuntu) or
`pip install PySide6`. PyQt6 works too.

```sh
python3 u4editor.py "/path/to/the save folder"
```

With GOG (Heroic or Galaxy) the save folder is the game's `cloud_saves` folder.
It stays empty until the game first saves; until then the game – and the
editor – read the files from the game folder. Passing the game folder works
too. Without an argument the editor reopens the last folder, or looks next to
itself and in the usual install places. `u4editor.py` is executable, so a file
manager can start it directly.

A save in which no game has been started yet (the one GOG ships) is shown, but
not edited: Initiate New Game makes a new `PARTY.SAV` from `PARTY.NEW` and the
gypsy's answers, so start a game, Q)uit, and open it then.

### Windows

Install Python 3.9+ from [python.org](https://www.python.org/downloads/)
(tick *Add python.exe to PATH*) and double-click **`Ultima 4 Save Editor.bat`**.
The first run installs PySide6 for you.

To get a single `.exe` that runs without Python, run
`tools\build_windows_exe.bat` once on a Windows machine; it produces
`dist\Ultima4SaveEditor.exe` (PyInstaller).

### Installing a ready-to-run copy

```sh
cp config.mk.example config.mk     # then set SAVES, GAME and INSTALL_DIR in it
make install
```

`make install` copies the editor to `INSTALL_DIR` (by default a
`u4-save-editor` folder inside your save folder, where it finds the save and
the game files by itself) and verifies every copied file and its permissions.
Run the installed copy with `python3 u4editor.py` (or open it from the file
manager) or `Ultima 4 Save Editor.bat` from that folder.

### Game files

The map is drawn from your own copy of the game: `WORLD.MAP` is the surface,
`SHAPES.EGA` holds the tile pictures, and the `.DNG` files are the dungeons a
party enters. The game folder also holds the files the game has not saved over
yet. The editor finds the game folder by itself (it is the folder above GOG's
`cloud_saves`), or you can point it there with *Locate game files…*. Without
them the map is not drawn and moves are not checked.

## Safety

* Quit the game with **Q)uit** before editing – on the surface or in a dungeon,
  the only places it saves (in a town it says *Not Here!*) – then start it
  again with *Journey Onward*. A game that is still running saves over your
  edits.
* GOG runs the game with `cloud_saves` laid over the game folder: whatever the
  game saves lands in `cloud_saves`, and a file missing there is read from the
  game folder. The editor works the same way and only ever writes into the save
  folder; the game folder is never changed.
* Before every save the game's save files in the save folder are copied to
  `u4editor-backups/<date-time>/` (the newest 25 are kept). *File → Backups…*
  restores one; files the game or the editor saved since are then taken away,
  so the game sees exactly the state of that moment (restoring the backup of an
  empty `cloud_saves` goes back to the game folder's files).
* Files are written atomically, re-read and checked before they replace the
  originals. A save you open and save without changes stays byte-for-byte
  identical, and nothing is written at all.
* If the game writes to the save after you opened it in the editor, you are
  warned before anything is overwritten.
* Ultima IV checks before it adds, so nothing wraps round, and the editor lets
  every number go exactly as high as the game does: gold, experience and food
  9999; torches, gems, keys, sextants and every weapon, armour, reagent and
  mixture 99; strength, dexterity and intelligence 50; magic points 99 (and no
  more than the class regains); karma 99.
* Maximum hit points only take values the game itself gives. The level is
  maximum hit points / 100, and only Lord British raises it, as the experience
  reaches 100, 200, 400, 800, 1600, 3200 and 6400 – so maximum hit points are
  100, 200 … 800, at most what the experience allows. Lowering the experience
  lowers them (and the party, if the avatar's level no longer carries it);
  setting a level raises the experience to what it needs. Hit points never go
  above the maximum, and the dead have none. A value the game could not have
  made (from another editor) is shown as it is, flagged, and put right as soon
  as you change it.

Note: with GOG/Heroic cloud saves enabled, everything in `cloud_saves` –
including an editor installed there and the backups folder – is synchronised
as well. The game itself ignores the extra folders.

## Command line

```sh
python3 -m u4save list SAVES_FOLDER                 # the party and who waits to join
python3 -m u4save show SAVES_FOLDER iolo            # a character in full (default: the party and its stock)
python3 -m u4save set SAVES_FOLDER p1 str=50 xp=9999 level=8 hp=800 class=paladin weapon="mystic sword"
python3 -m u4save party SAVES_FOLDER set gold=9999 food=9999 item_candle_lit=1 stone_black=1 karma_honesty=0
python3 -m u4save party SAVES_FOLDER join julia     # also: leave WHO, swap WHO WHO
python3 -m u4save goto SAVES_FOLDER yew             # onto a place, beside a moongate, or X,Y
python3 -m u4save moons SAVES_FOLDER 4 4            # set Trammel and Felucca
python3 -m u4save dungeon SAVES_FOLDER enter deceit # or: dungeon SAVES_FOLDER leave
python3 -m u4save check SAVES_FOLDER                # verify the save files round-trip
python3 -m u4save fields                            # names usable with "set" and "party set"
python3 -m u4save places                            # the places of Britannia and the moongates
```

`WHO` is a record (1–8), a place in the party (`p1`–`p8`) or a name. Values
are set in the order the rules need (experience before the level, the level
before hit points), whatever order they are given in. Every command that
changes something makes a backup first.

## Development

| Path | |
| --- | --- |
| `u4save/` | the save-format library: the character record (`character.py`), `PARTY.SAV` (`party.py`), the surface, the monster tables and the dungeons (`world.py`), the game's tables and rules (`objects.py`), the program and the tile pictures (`gamedata.py`), the save folder, moving and backups (`savegame.py`), the command line; no dependencies |
| `u4gui/` | the Qt user interface (PySide6, or PyQt6) |
| `tests/` | unit tests and headless GUI tests |
| `tools/` | `install.py`, `build_windows_exe.bat` |

```sh
make run      # start the editor on SAVES
make test     # unit + headless GUI tests
make check    # verify the save files in SAVES read and write back identically
U4EDITOR_QT=pyqt6 make test      # run against PyQt6 instead of PySide6
```

Most tests use a save and game folder built from scratch. The rest read the
real save in `SAVES` (read-only) and the game files in `GAME` – they check the
names, the class tables, the places, the moongates, the start squares and
`PARTY.NEW` against `AVATAR.EXE`, `TITLE.EXE` and the game's maps – and are
skipped when those are missing.

## File format notes

No checksums, no encryption. Numbers are little-endian, two bytes unless said
otherwise.

**`PARTY.SAV`** (502 bytes):

| Offset | Contents |
| --- | --- |
| `0x000` | 4 bytes the game does not use; `0x004` moves (4 bytes): one more every turn |
| `0x008` | the eight characters, 39 bytes each; the first ones are the party, the avatar first |
| `0x140` | food in hundredths (4 bytes): the party eats a hundredth a member each turn |
| `0x144` | gold; `0x146` the karma of the eight virtues, Honesty to Humility (0: partial Avatarhood) |
| `0x156` | torches, gems, keys, sextants |
| `0x15E` `0x16E` | how many of each armour (skin not counted) and weapon (hands not counted) |
| `0x18E` `0x19E` | how many of each reagent and of each of the 26 spells, mixed |
| `0x1D2` | items, a bit each: `0x01` Skull, `0x02` Skull destroyed, `0x04` Candle, `0x08` Book, `0x10` Bell, `0x20` `0x40` `0x80` the keys of Courage, Love and Truth, `0x100` Horn, `0x200` Wheel, `0x400` Candle lit, `0x800` Book read, `0x1000` Bell rung |
| `0x1D4` `0x1D5` | X and Y (one byte each): on the surface 0–255, in a dungeon 0–7 |
| `0x1D6` `0x1D7` | stones (`0x01` blue … `0x80` black) and runes (`0x01` Honesty … `0x80` Humility), a bit each |
| `0x1D8` | how many characters are in the party (0: no game started yet) |
| `0x1DA` | the party's tile: `0x1F` on foot, `0x10`–`0x13` a ship facing west, north, east, south, `0x14` `0x15` a horse, `0x18` the balloon |
| `0x1DC` | on the surface 1 while the balloon flies; in a dungeon the light left from torches (100 a torch) |
| `0x1DE` `0x1E0` | Trammel's and Felucca's phases (0–7) |
| `0x1E2` | the ship's hull: cannon fire and storms take 10 (at 0 the ship sinks); it mends a point now and then up to 50; the Wheel raises a full hull to 99 |
| `0x1E4` | 1 once Lord British has welcomed the avatar |
| `0x1E6`–`0x1EC` | the turn the party last camped, found reagents, meditated, and (÷ 16) gave to a beggar |
| `0x1EE` `0x1EF` | the surface square the party went into a dungeon from, where it comes out |
| `0x1F0` | facing in a dungeon (0 west, 1 north, 2 east, 3 south); `0x1F2` the level (0–7, `0xFFFF` outside) |
| `0x1F4` | location: 0 the surface, 17–24 the dungeons Deceit … the Abyss |

The character record:

| Offset | Contents |
| --- | --- |
| `0x00` `0x02` `0x04` | hit points, maximum hit points (the level × 100), experience |
| `0x06` `0x08` `0x0A` | strength, dexterity, intelligence |
| `0x0C` | magic points; `0x0E` two bytes the game does not use |
| `0x10` `0x12` | weapon readied (0 hands … 15 Mystic Sword), armour worn (0 skin … 7 Mystic Robe) |
| `0x14` | name, NUL-terminated (up to 11 characters; the bytes after the NUL are left over from the game's own files) |
| `0x24` `0x25` `0x26` | sex (`0x0B` male, `0x0C` female), class (0–7), status (`G`ood, `P`oisoned, `S`leeping, `D`ead) |

**`MONSTERS.SAV`** and **`OUTMONST.SAV`** (256 bytes each) are monster tables:
eight arrays of 32 bytes – the tile shown, X, Y, what it is (0: an empty
slot), X and Y a turn ago, and how it moves and whom it talks as in towns. On
the surface slots 0–7 are creatures and 8–31 the ships, horses and balloon
left there. `MONSTERS.SAV` is the table of where the party is; while it is in a
dungeon, `OUTMONST.SAV` keeps the surface's, which comes back when the party
climbs out. **`DNGMAP.SAV`** (512 bytes) is the party's dungeon as it is now:
eight levels of 8 × 8 squares, the high four bits the kind (`0x10` ladder up,
`0x20` down, `0x40` chest, `0xB0` altar, `0xD0` room, `0xF0` wall …). Entering
a dungeon copies the first 512 bytes of its `.DNG` file there and puts the
party on the first level at 1, 1 (a ladder up in every dungeon), facing east.

**`WORLD.MAP`** (65536 bytes, never written) is the surface: 256 × 256 tiles
in 8 × 8 chunks of 32 × 32. **`SHAPES.EGA`** holds the 256 tiles, 16 × 16
pixels, four bits a pixel (the left pixel in the high bits), 128 bytes each.

What each class may ready and wear (`AVATAR.EXE`, `DS:2334` and `DS:2344`),
how its magic comes back, and where its companion joins:

| Class | Weapons | Armour | Magic points come back up to | Virtue, town, companion |
| --- | --- | --- | --- | --- |
| Mage | staff, dagger, sling, flaming oil, magic wand, Mystic Sword | cloth, Mystic Robe | twice the intelligence | Honesty, Moonglow, Mariah |
| Bard | all but the halberd, magic axe and magic sword | cloth, leather, Mystic Robe | the intelligence | Compassion, Britain, Iolo |
| Fighter | all but the magic axe, magic bow and magic wand | all but the magic plate | – | Valor, Jhelom, Geoffrey |
| Druid | staff, dagger, sling, mace, bows, crossbow, flaming oil, magic bow and wand, Mystic Sword | cloth, leather, Mystic Robe | one and a half times the intelligence | Justice, Yew, Jaana |
| Tinker | all but the magic wand | all but the magic chain and plate | half the intelligence | Sacrifice, Minoc, Julia |
| Paladin | all but the magic wand | all | the intelligence | Honor, Trinsic, Dupre |
| Ranger | all but the halberd, magic axe and magic wand | cloth, leather, Mystic Robe | the intelligence | Spirituality, Skara Brae, Shamino |
| Shepherd | staff, dagger, sling, mace, axe, sword, flaming oil, Mystic Sword | cloth, leather, Mystic Robe | – | Humility, Magincia, Katrina |

Magic points never pass 99. Initiate New Game (`TITLE.EXE`) gives the avatar
the record of the class the gypsy's answers chose (the companion of that class
never joins: *I cannot join thee*), 15 in each attribute plus what the answers
add, and 50 karma in each virtue plus 5 for each virtue chosen, and starts the
party on the square of that class's virtue.

A companion joins (`AVATAR.EXE`) when spoken to in their town if the party is
smaller than the avatar's level (*Thou art not experienced enough…*) and their
virtue's karma is 0 or at least 40 (*Thou art not honest enough…*); they swap
records with the first one outside the party. N)ew order never moves the
avatar. Lord British is the only one who raises a level: as the experience
reaches 100, 200, 400, 800, 1600, 3200 and 6400. A visit that raises it also
heals the character and adds 1–8 at random to strength, dexterity and
intelligence – once, however many levels it gives, and never past 50.

Felucca moves through its phases three times as fast as Trammel. The moongate
of Trammel's phase stands open; stepping in carries the party to the moongate
of Felucca's phase, or to the Shrine of Spirituality while both moons are full
(phase 4). The squares, phases 0–7 (`DS:0814`): 224, 133 · 96, 102 · 38, 224
· 50, 37 · 166, 19 · 104, 194 · 23, 126 · 187, 167.

B)oarding a ship that is not the one the party just left makes its hull 50.
K)limb lifts the balloon and D)escend lands it, on grass only; X-it leaves a
ship only on water. The Bell, Book and Candle are used in that order at the
entrance of the Abyss (233, 233, in the lava); only then does it open.

`AVATAR.EXE` is packed with EXEPACK; unpacked, its data segment starts at
`0xF0D0`. Its tables of names (`DS:1E98`), places (`DS:0844`), moongates,
class rules and the tiles the party may walk on (`DS:0904`) are what
`u4save/objects.py` copies, and the tests unpack your copy and check them.

Everything here comes from disassembling the game's own `AVATAR.EXE` and
`TITLE.EXE`, from its files and from its manual.
