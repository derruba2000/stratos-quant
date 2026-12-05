POETRY ?= poetry

.PHONY: all help build verify verify-static test clean

all: build

help:
	@echo Targets:
	@echo   make build           Build release executables in dist/stratos-quant/
	@echo   make verify          Verify binary headers, bundle contents, and smoke tests
	@echo   make verify-static   Verify binary headers and bundle contents only
	@echo   make test            Run pytest unit tests
	@echo   make clean           Remove build/, dist/, and release/ directories

build:
	$(POETRY) run python scripts/build_release.py build

verify:
	$(POETRY) run python scripts/build_release.py verify

verify-static:
	$(POETRY) run python scripts/build_release.py verify --static-only

test:
	$(POETRY) run pytest -q

clean:
	$(POETRY) run python scripts/build_release.py clean
