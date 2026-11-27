# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
.DEFAULT_GOAL := build
IMAGE := localhost/interview-coach
BUILD := podman build --timestamp 1
SAFE := podman run --rm --cap-drop=all --security-opt=no-new-privileges --read-only --tmpfs /tmp:rw,nosuid,nodev
CHECK := $(SAFE) --network=none $(IMAGE)-checks
.PHONY: build lock checks lint typecheck test check run format
format: checks
	podman run --rm --network=none --userns=keep-id -v $(CURDIR):/app/src:Z $(IMAGE)-checks ruff format --no-cache /app/src/interview_coach /app/src/tests
build:
	$(BUILD) --target app -t $(IMAGE) .
lock:
	$(BUILD) --target python -t $(IMAGE)-python .
	podman run --rm --userns=keep-id -e UV_CACHE_DIR=/tmp/uv -v $(CURDIR):/app:Z $(IMAGE)-python uv lock
checks:
	$(BUILD) --target checks -t $(IMAGE)-checks .
lint: checks
	$(CHECK) ruff check --no-cache .
	$(CHECK) ruff format --no-cache --check .
typecheck: checks
	$(CHECK) mypy --strict --cache-dir=/tmp/mypy interview_coach tests
test: checks
	$(CHECK) python -m pytest -p interview_coach._test_types -p no:cacheprovider
check: lint typecheck test
run: build
	$(SAFE) -p 127.0.0.1:8000:8000 $(IMAGE)
