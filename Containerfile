# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
FROM ghcr.io/astral-sh/uv@sha256:d6be4539ed178df7972a67a8a5244b9663974ba9d83f0a9fab0619a585fd42d8 AS uv
FROM docker.io/stagex/core-ca-certificates@sha256:fe24a3809eba30972b64ddd8b611a6494bebea7631f805d795cec4241f5a11c6 AS certificates
FROM docker.io/stagex/pallet-gcc-gnu-busybox@sha256:806bbc0673f65afbf0a9fa68f357900efd4da16bebf822eb63680fe1abeaee13 AS python
ADD https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.15.2%2B20261124-x86_64-unknown-linux-musl-install_only_stripped.tar.gz /tmp/python.tar.gz
RUN echo '2f3a1407f26d14938b592de39195e0de78de501268beac14dbc8be3b14b9c6e4  /tmp/python.tar.gz' | sha256sum -c - && mkdir -p /opt && tar -xzf /tmp/python.tar.gz -C /opt
COPY --from=certificates /etc/ssl/certs/ /etc/ssl/certs/
COPY --from=uv /uv /usr/bin/uv
ENV PATH=/opt/python/bin:$PATH UV_PYTHON_DOWNLOADS=never UV_NATIVE_TLS=true UV_LINK_MODE=copy
ENTRYPOINT []
WORKDIR /app

FROM python AS checks
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
ENV PATH=/app/.venv/bin:/opt/python/bin:$PATH
COPY interview_coach/ interview_coach/
COPY tests/ tests/
COPY tests/package_types.py interview_coach/_test_types.py
USER 65534:65534

FROM python AS dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM scratch AS app
COPY --from=python /lib/ /lib/
COPY --from=python /opt/python/ /opt/python/
COPY --from=dependencies /app/.venv/ /app/.venv/
WORKDIR /app
COPY interview_coach/ interview_coach/
USER 65534:65534
ENTRYPOINT ["/app/.venv/bin/python", "-m", "uvicorn", "interview_coach.web:app", "--host", "0.0.0.0", "--port", "8000"]
