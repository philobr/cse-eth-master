# The interpreter and its Jinja2 come from the flake: run these inside
# `nix develop`, or as `nix develop -c make` (or a Python >= 3.11 venv with Jinja2).
BUILD_DIR := build
PYTHON := python3

.PHONY: all
all: build

# Your plan. A fresh clone has none: start from the template.
config.toml:
	cp config.example.toml config.toml
	@echo "Created config.toml from config.example.toml — edit it to make your plan."

# Build the static dashboard into $(BUILD_DIR)/. Course facts, timetables and
# semester dates come from the caches in data/; missing ones are fetched.
.PHONY: build
build: | config.toml
	$(PYTHON) src/main.py

# Build without touching the network (cache only).
.PHONY: offline
offline: | config.toml
	VVZ_OFFLINE=1 $(PYTHON) src/main.py

# Re-fetch course facts, timetables and semester dates, then build.
.PHONY: vvz
vvz: | config.toml
	$(PYTHON) src/vvz.py
	$(PYTHON) src/main.py

# Build, then serve the dashboard locally.
.PHONY: serve
serve: build
	$(PYTHON) -m http.server -d $(BUILD_DIR)

# Parser tests against saved VVZ markup.
.PHONY: test
test:
	$(PYTHON) -m unittest discover -s tests

.PHONY: clean
clean:
	rm -rf $(BUILD_DIR)
