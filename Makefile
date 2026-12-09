# Ultima4CabbyCodes - Ultima IV save editor (Python + Qt, nothing to compile)
PY ?= python3

# Per-machine paths, kept out of git: copy config.mk.example to config.mk and set
# them there (or pass them on the command line). They may contain spaces and are
# only ever used quoted below.
#   SAVES        the save folder (with GOG: cloud_saves; default: the folder above this one)
#   GAME         the Ultima IV game folder (AVATAR.EXE, WORLD.MAP, SHAPES.EGA, ...); found from SAVES if empty
#   INSTALL_DIR  where `make install` puts a ready-to-run copy of the editor
SAVES       ?= ..
GAME        ?=
INSTALL_DIR ?=
-include config.mk

export PYTHONDONTWRITEBYTECODE = 1

.PHONY: run test check install

run:            ## start the editor on $(SAVES)
	$(PY) u4editor.py "$(SAVES)"

test:           ## unit + headless GUI tests (real saves and game files are only ever read)
	U4_SAVES="$(SAVES)" U4_GAME="$(GAME)" QT_QPA_PLATFORM=offscreen $(PY) -m unittest discover -s tests

check:          ## verify the save files in $(SAVES) read and write back identically
	$(PY) -m u4save check "$(SAVES)"

install:        ## copy the editor to $(INSTALL_DIR) and verify the copy
	@test -n "$(INSTALL_DIR)" || { echo "Set INSTALL_DIR in config.mk (e.g. <your save folder>/u4-save-editor)"; exit 1; }
	$(PY) tools/install.py "$(INSTALL_DIR)"
