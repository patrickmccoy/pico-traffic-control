# Common tasks. Set PORT to target a specific board, e.g. `make deploy PORT=/dev/cu.usbmodem1101`.
PORT ?= auto
MPREMOTE := uv run mpremote connect $(PORT)
DEVICE_FILES := $(filter-out src/secrets.example.py,$(wildcard src/*.py))
# Every folder in src/ goes to the board, so new ones need no change here.
DEVICE_DIRS := $(sort $(shell find src -mindepth 1 -maxdepth 1 -type d ! -name __pycache__))
DEVICE_SOURCES := $(filter-out src/secrets.example.py,$(sort $(shell find src -name '*.py')))

.PHONY: help setup flash deploy run repl ls reset wipe lint test coverage mpy-check ci check-device

help:
	@echo "setup   Install host tools (mpremote, stubs, ruff) with uv"
	@echo "flash   Download MicroPython and copy it to a board in BOOTSEL mode"
	@echo "deploy  Copy src/ to the board and restart it"
	@echo "run     Run src/main.py on the board without copying it"
	@echo "repl    Open the MicroPython REPL (Ctrl-] to exit)"
	@echo "ls      List files on the board"
	@echo "reset   Restart the board (hard reset, runs main.py)"
	@echo "wipe    Delete all files from the board's filesystem"
	@echo "lint    Lint src/ and tests/ with ruff"
	@echo "test    Run the host-side tests (no board needed)"
	@echo "coverage  Run the tests with a coverage report"
	@echo "mpy-check Compile src/ with MicroPython's own compiler (catches CPython-only code)"
	@echo "ci      Everything CI runs: lint, mpy-check, coverage"

setup:
	uv sync

flash:
	./scripts/flash-firmware.sh

# Fail early with a useful hint if no MicroPython board is on USB.
check-device:
	@uv run mpremote connect list 2>/dev/null | grep -q "2e8a:0005" || { \
	  echo "No MicroPython board found on USB."; \
	  if [ -d /Volumes/RPI-RP2 ]; then \
	    echo "The board is in BOOTSEL mode (RPI-RP2 is mounted): run 'make flash', or unplug and replug it without holding BOOTSEL."; \
	  else \
	    echo "Plug the Pico W in (without holding BOOTSEL), check the cable carries data, and run 'make flash' if MicroPython isn't installed yet."; \
	  fi; exit 1; }

deploy: check-device
	@find src -name __pycache__ -type d -prune -exec rm -rf {} +  # left by the host tests; no use on the board
	$(MPREMOTE) cp $(DEVICE_FILES) : $(foreach d,$(DEVICE_DIRS),+ cp -r $(d) :) + reset

# src is mounted at /remote; put /remote/lib on the path so src/lib modules
# win over any older copies deployed to the board's /lib.
run: check-device
	$(MPREMOTE) mount src exec "import sys; sys.path.insert(0, '/remote/lib')" run src/main.py

repl: check-device
	$(MPREMOTE) repl

ls: check-device
	$(MPREMOTE) fs tree

reset: check-device
	$(MPREMOTE) reset

wipe: check-device
	$(MPREMOTE) rm -rv :

lint:
	uv run ruff check src tests

test:
	uv run pytest

coverage:
	uv run pytest --cov --cov-report=term-missing

# The host tests run on CPython; this makes sure the board's MicroPython (same
# version as the firmware) can compile every file we deploy.
mpy-check:
	@for f in $(DEVICE_SOURCES); do \
		uv run mpy-cross -march=armv6m -o /dev/null $$f || exit 1; \
	done
	@echo "mpy-cross: all files compile for MicroPython"

ci: lint mpy-check coverage
