# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
.DEFAULT_GOAL := help
IMAGE := localhost/interview-coach
TOOLCHAIN := $(IMAGE)-toolchain
SSH_IMAGE := quay.io/stagex/user-openssh@sha256:91138b74e8c92b5d3e60116a57d9b64d1358fd00b6d2ece827b923e8051fdbea
SSH_CRYPTO_IMAGE := docker.io/stagex/core-openssl@sha256:0ea25b654c044622a62c0a8707123a9ca5c87b6ef39dc178e3fe6d972c7e690d
SSH_ZLIB_IMAGE := docker.io/stagex/core-zlib@sha256:4e04df81afff7711584c59f3d8c44d8fda5887378fc972e910f871330337db90
RELAY_IMAGE := $(IMAGE)-relay
# local image: no registry @sha256, ID = pin
TOOLCHAIN_ID := 7ab2c50e9a7954e76b500df1b3b5012c3f9631366a682f9b8a04b295a1dea6d3
VENV_VOL := interview-coach-venv
CACHE_VOL := interview-coach-uv-cache
PORT := 8000
ROOTLESS = $(shell podman info --format '{{.Host.Security.Rootless}}')
SOURCE_MODE := ro
VENV_MODE := ro
NETWORK := none
BUILD = podman build --timestamp 1 --pull=never --network=none --build-arg SSH_IMAGE=$(SSH_IMAGE) \
	--build-arg SSH_CRYPTO_IMAGE=$(SSH_CRYPTO_IMAGE) --build-arg SSH_ZLIB_IMAGE=$(SSH_ZLIB_IMAGE) $(BUILD_CACHE)

SAFE = podman run --rm --init --pull=never --network=$(NETWORK) \
	--read-only --cap-drop=all --security-opt=no-new-privileges \
	--tmpfs /tmp:rw,nosuid,nodev
DEV = $(SAFE) --name interview-coach-$@ --userns=keep-id \
	-e UV_PROJECT_ENVIRONMENT=/venv -e UV_CACHE_DIR=/cache -e PATH=/venv/bin:/opt/python/bin:/usr/bin:/bin \
	-v "$(CURDIR):/app:$(SOURCE_MODE),Z" \
	-v $(VENV_VOL):/venv:$(VENV_MODE) -v $(CACHE_VOL):/cache:$(VENV_MODE) $(LOCK_MOUNT) $(DEV_MOUNTS) \
	-w /app $(TOOLCHAIN_ID)

.PHONY: help rootless inputs toolchain-check volumes toolchain fetch fetch-relay format lint typecheck test check build build-relay relay-check run guards
help:
	@printf '%s\n' \
		'make toolchain   # build Python + uv image (no code, no deps), then pin TOOLCHAIN_ID' \
		'make fetch       # only online dev step: update uv.lock, fill venv volume' \
		'make check       # offline lint, format check, typecheck, test' \
		'make format      # offline, rewrites source' \
		'make build run   # shipped runtime image' \
		'make fetch-relay build-relay # pinned SSH relay dependency and offline image' \
		'make integration VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE=user@host # live voice roundtrip, needs a voice host' \
		'make voice VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE=user@host # browser voice app, needs a voice host' \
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

# --reinstall: offline build installs only from cache, fill it even if venv full
# uv lock renames a temp file in its dir: lock in /tmp, /app stays ro
fetch: toolchain-check volumes
	$(DEV) sh -c 'cp pyproject.toml uv.lock /tmp/ && uv lock --project /tmp && cat /tmp/uv.lock > uv.lock && uv sync --locked --reinstall'
fetch: VENV_MODE := rw
fetch: NETWORK := private
fetch: LOCK_MOUNT := -v "$(CURDIR)/uv.lock:/app/uv.lock:rw,Z"

fetch-relay: rootless
	podman pull $(SSH_IMAGE)
	podman pull $(SSH_CRYPTO_IMAGE)
	podman pull $(SSH_ZLIB_IMAGE)

format: toolchain-check volumes
	$(DEV) ruff format --no-cache interview_coach tests integration
format: SOURCE_MODE := rw

lint: toolchain-check volumes
	$(DEV) sh -c 'ruff check --no-cache . && ruff format --no-cache --check .'

typecheck: toolchain-check volumes
	$(DEV) mypy --strict --cache-dir=/tmp/mypy interview_coach tests integration

test: toolchain-check volumes
	$(DEV) python -m pytest -p no:cacheprovider

check: guards lint typecheck test

# build cannot mount named volume; :O overlay because uv writes cache, writes dropped
build: toolchain-check volumes
	$(BUILD) --target app -t $(IMAGE) --build-arg TOOLCHAIN_ID=$(TOOLCHAIN_ID) \
		-v "$$(podman volume inspect --format '{{.Mountpoint}}' $(CACHE_VOL)):/cache:O" .

build-relay: toolchain-check volumes
	$(BUILD) --target relay -t $(RELAY_IMAGE) --build-arg TOOLCHAIN_ID=$(TOOLCHAIN_ID) \
		-v "$$(podman volume inspect --format '{{.Mountpoint}}' $(CACHE_VOL)):/cache:O" .

relay-check: rootless
	$(SAFE) --name interview-coach-relay-check --entrypoint /usr/bin/ssh $$(podman image inspect --format '{{.Id}}' $(RELAY_IMAGE)) -V

run: inputs toolchain-check
	$(SAFE) --name interview-coach-run -p 127.0.0.1:$(PORT):8000 $(IMAGE)
run: NETWORK := private

guards:
	@! $(MAKE) --no-print-directory rootless ROOTLESS=false 2>/dev/null
	@! $(MAKE) --no-print-directory integration-ready VOICE_HOST_DEPLOYED=no VOICE_HOST_REMOTE=user@host 2>/dev/null
	@! $(MAKE) --no-print-directory integration-ready VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE= 2>/dev/null
	@! $(MAKE) --no-print-directory integration-ready VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE='-oProxyCommand=id' 2>/dev/null
	@! $(MAKE) --no-print-directory integration-ready VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE='u@h;id' 2>/dev/null
	@! $(MAKE) --no-print-directory integration-ready VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE=u@h@x 2>/dev/null
	@$(MAKE) --no-print-directory integration-ready VOICE_HOST_DEPLOYED=yes VOICE_HOST_REMOTE=user@host.lan >/dev/null
	@! $(MAKE) --no-print-directory inputs PORT='8000;id' 2>/dev/null
	@! $(MAKE) --no-print-directory inputs PORT=80 2>/dev/null
	@! $(MAKE) --no-print-directory toolchain-check TOOLCHAIN_ID='abc;id' 2>/dev/null
	@! $(MAKE) --no-print-directory toolchain-check TOOLCHAIN_ID=0000000000000000000000000000000000000000000000000000000000000000 2>/dev/null
	@podman volume create interview-coach-guard-cache >/dev/null
	@! $(MAKE) --no-print-directory build CACHE_VOL=interview-coach-guard-cache \
		IMAGE=localhost/interview-coach-guard BUILD_CACHE=--no-cache >/dev/null 2>&1; \
		status=$$?; podman volume rm interview-coach-guard-cache >/dev/null; exit $$status
	@echo 'guards refuse bad input'

include Makefile.voice
include Makefile.sprite
