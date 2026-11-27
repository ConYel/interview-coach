# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
.DEFAULT_GOAL := help
IMAGE := localhost/interview-coach
TOOLCHAIN := $(IMAGE)-toolchain
# A local image has no registry @sha256, so its image ID is the content pin.
TOOLCHAIN_ID := 1e9f693c8de119d9028571502e75304d5c3e641ad0232d12aef440f8706783b7
VENV_VOL := interview-coach-venv
CACHE_VOL := interview-coach-uv-cache
PORT := 8000
ROOTLESS = $(shell podman info --format '{{.Host.Security.Rootless}}')
SOURCE_MODE := ro
VENV_MODE := ro
NETWORK := none
BUILD = podman build --timestamp 1 --pull=never --network=none $(BUILD_CACHE)

SAFE = podman run --rm --init --pull=never --network=$(NETWORK) \
	--read-only --cap-drop=all --security-opt=no-new-privileges \
	--tmpfs /tmp:rw,nosuid,nodev
DEV = $(SAFE) --name interview-coach-$@ --userns=keep-id \
	-e UV_PROJECT_ENVIRONMENT=/venv -e UV_CACHE_DIR=/cache -e PATH=/venv/bin:/opt/python/bin:/usr/bin:/bin \
	-v "$(CURDIR):/app:$(SOURCE_MODE),Z" \
	-v $(VENV_VOL):/venv:$(VENV_MODE) -v $(CACHE_VOL):/cache:$(VENV_MODE) $(LOCK_MOUNT) \
	-w /app $(TOOLCHAIN_ID)

.PHONY: help rootless inputs toolchain-check volumes toolchain fetch format lint typecheck test check build run guards
help:
	@printf '%s\n' \
		'make toolchain   # build Python + uv image (no code, no deps), then pin TOOLCHAIN_ID' \
		'make fetch       # only online dev step: update uv.lock, fill venv volume' \
		'make check       # offline lint, format check, typecheck, test' \
		'make format      # offline, rewrites source' \
		'make build run   # shipped runtime image' \
		'make guards      # negative tests for the make guards'

rootless:
	@test '$(ROOTLESS)' = true || { echo 'Rootless Podman is required.' >&2; exit 1; }

inputs:
	@case '$(PORT)' in ''|*[!0-9]*) echo 'PORT must be a number.' >&2; exit 1;; esac
	@test '$(PORT)' -ge 1024 -a '$(PORT)' -le 65535 || { echo 'PORT must be 1024-65535.' >&2; exit 1; }

toolchain-check: rootless
	@case '$(TOOLCHAIN_ID)' in ''|*[!0-9a-f]*) echo 'TOOLCHAIN_ID must be hex.' >&2; exit 1;; esac
	@test "$$(podman image inspect --format '{{.Id}}' $(TOOLCHAIN_ID))" = '$(TOOLCHAIN_ID)' || \
		{ echo 'Toolchain image missing or not TOOLCHAIN_ID. Run make toolchain.' >&2; exit 1; }

volumes: rootless
	@podman volume exists $(VENV_VOL) || podman volume create $(VENV_VOL)
	@podman volume exists $(CACHE_VOL) || podman volume create $(CACHE_VOL)

toolchain: rootless
	$(BUILD) --target toolchain -t $(TOOLCHAIN) --build-arg TOOLCHAIN_ID=scratch .
	@podman image inspect --format 'TOOLCHAIN_ID := {{.Id}}' $(TOOLCHAIN)

# --reinstall fills the cache even when the venv is already complete, because
# the offline build installs only from that cache.
fetch: toolchain-check volumes
	$(DEV) sh -c 'uv lock && uv sync --locked --reinstall'
fetch: VENV_MODE := rw
fetch: NETWORK := private
fetch: LOCK_MOUNT := -v "$(CURDIR)/uv.lock:/app/uv.lock:rw,Z"

format: toolchain-check volumes
	$(DEV) ruff format --no-cache interview_coach tests
format: SOURCE_MODE := rw

lint: toolchain-check volumes
	$(DEV) sh -c 'ruff check --no-cache . && ruff format --no-cache --check .'

typecheck: toolchain-check volumes
	$(DEV) mypy --strict --cache-dir=/tmp/mypy interview_coach tests

test: toolchain-check volumes
	$(DEV) python -m pytest -p no:cacheprovider

check: guards lint typecheck test

# podman build cannot mount a named volume, so the host path is mounted as an
# overlay (:O): uv needs to write to its cache, and those writes are discarded.
build: toolchain-check volumes
	$(BUILD) --target app -t $(IMAGE) --build-arg TOOLCHAIN_ID=$(TOOLCHAIN_ID) \
		-v "$$(podman volume inspect --format '{{.Mountpoint}}' $(CACHE_VOL)):/cache:O" .

run: inputs toolchain-check
	$(SAFE) --name interview-coach-run -p 127.0.0.1:$(PORT):8000 $(IMAGE)
run: NETWORK := private

guards:
	@! $(MAKE) --no-print-directory rootless ROOTLESS=false 2>/dev/null
	@! $(MAKE) --no-print-directory inputs PORT='8000;id' 2>/dev/null
	@! $(MAKE) --no-print-directory inputs PORT=80 2>/dev/null
	@! $(MAKE) --no-print-directory toolchain-check TOOLCHAIN_ID='abc;id' 2>/dev/null
	@! $(MAKE) --no-print-directory toolchain-check TOOLCHAIN_ID=0000000000000000000000000000000000000000000000000000000000000000 2>/dev/null
	@podman volume create interview-coach-guard-cache >/dev/null
	@! $(MAKE) --no-print-directory build CACHE_VOL=interview-coach-guard-cache \
		IMAGE=localhost/interview-coach-guard BUILD_CACHE=--no-cache >/dev/null 2>&1; \
		status=$$?; podman volume rm interview-coach-guard-cache >/dev/null; exit $$status
	@echo 'guards refuse bad input'
