# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
ARG TOOLCHAIN_ID
FROM ghcr.io/astral-sh/uv@sha256:d6be4539ed178df7972a67a8a5244b9663974ba9d83f0a9fab0619a585fd42d8 AS uv
FROM docker.io/stagex/core-ca-certificates@sha256:fe24a3809eba30972b64ddd8b611a6494bebea7631f805d795cec4241f5a11c6 AS certificates
FROM docker.io/stagex/pallet-gcc-gnu-busybox@sha256:806bbc0673f65afbf0a9fa68f357900efd4da16bebf822eb63680fe1abeaee13 AS toolchain
ADD https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.15.2%2B20261124-x86_64-unknown-linux-musl-install_only_stripped.tar.gz /tmp/python.tar.gz
RUN echo '2f3a1407f26d14938b592de39195e0de78de501268beac14dbc8be3b14b9c6e4  /tmp/python.tar.gz' | sha256sum -c - && mkdir -p /opt && tar -xzf /tmp/python.tar.gz -C /opt && rm /tmp/python.tar.gz
COPY --from=certificates /etc/ssl/certs/ /etc/ssl/certs/
COPY --from=uv /uv /usr/bin/uv
ENV PATH=/opt/python/bin:$PATH UV_PYTHON_DOWNLOADS=never UV_NATIVE_TLS=true UV_LINK_MODE=copy
ENTRYPOINT []
WORKDIR /app

# The runtime stages start from the toolchain image that make toolchain built
# once, so make build never downloads or rebuilds Python.
FROM ${TOOLCHAIN_ID} AS dependencies
COPY pyproject.toml uv.lock ./
RUN UV_CACHE_DIR=/cache uv sync --locked --offline --no-dev --no-install-project

# python3.15 is statically linked, so libpython and the build/GUI files are unused at runtime.
FROM ${TOOLCHAIN_ID} AS runtime
RUN cd /opt/python && rm -r include share \
    lib/libpython3.15.so lib/libpython3.15.so.1.0 lib/libpython3.so lib/libtcl9.0.so lib/libtcl9tk9.0.so \
    lib/itcl4.3.8 lib/pkgconfig lib/tcl9 lib/tcl9.0 lib/thread3.0.6 lib/tk9.0 \
    bin/pip bin/pip3 bin/pip3.15 bin/idle3 bin/idle3.15 bin/pydoc3 bin/pydoc3.15 bin/python3-config bin/python3.15-config \
    lib/python3.15/ensurepip lib/python3.15/idlelib lib/python3.15/tkinter lib/python3.15/turtledemo lib/python3.15/site-packages \
    lib/python3.15/lib-dynload/_tkinter.cpython-315-x86_64-linux-musl.so

FROM scratch AS app
COPY --from=runtime /lib/ld-musl-x86_64.so.1 /lib/ld-musl-x86_64.so.1
COPY --from=runtime /opt/python/ /opt/python/
COPY --from=dependencies /app/.venv/ /app/.venv/
WORKDIR /app
COPY interview_coach/ interview_coach/
USER 65534:65534
ENTRYPOINT ["/app/.venv/bin/python", "-m", "uvicorn", "interview_coach.web:app", "--host", "0.0.0.0", "--port", "8000"]
