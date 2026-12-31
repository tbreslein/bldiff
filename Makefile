BLOOD ?= blood
PYTHON ?= python3
BENCH_SAMPLES ?= 3
BENCH_MIN_MS ?= 5

export BLOOD_TOOLCHAIN ?= local

.PHONY: all build check test lint smoke bench clean

all: check test build

build:
	$(BLOOD) build -o bldiff

check:
	$(BLOOD) check

test:
	$(BLOOD) test

lint:
	$(BLOOD) lint

smoke: build
	$(PYTHON) tests/fake_forge_cli.py
	$(PYTHON) tests/lsp_smoke.py
	$(PYTHON) tests/pty_smoke.py
	$(PYTHON) tests/perf_smoke.py

bench:
	$(BLOOD) bench bench_tests.blood --samples $(BENCH_SAMPLES) --min-ms $(BENCH_MIN_MS)

clean:
	rm -f bldiff
