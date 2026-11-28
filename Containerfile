# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
ARG TOOLCHAIN_ID
ARG SSH_IMAGE
FROM ${SSH_IMAGE} AS ssh
FROM docker.io/stagex/core-openssl@sha256:0ea25b654c044622a62c0a8707123a9ca5c87b6ef39dc178e3fe6d972c7e690d AS ssh-crypto
FROM docker.io/stagex/core-zlib@sha256:4e04df81afff7711584c59f3d8c44d8fda5887378fc972e910f871330337db90 AS ssh-zlib
FROM ghcr.io/astral-sh/uv@sha256:d6be4539ed178df7972a67a8a5244b9663974ba9d83f0a9fab0619a585fd42d8 AS uv
FROM docker.io/stagex/core-ca-certificates@sha256:fe24a3809eba30972b64ddd8b611a6494bebea7631f805d795cec4241f5a11c6 AS certificates
FROM docker.io/stagex/pallet-gcc-gnu-busybox@sha256:806bbc0673f65afbf0a9fa68f357900efd4da16bebf822eb63680fe1abeaee13 AS toolchain
ADD https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.15.2%2B20261124-x86_64-unknown-linux-musl-install_only_stripped.tar.gz /tmp/python.tar.gz
RUN echo '2f3a1407f26d14938b592de39195e0de78de501268beac14dbc8be3b14b9c6e4  /tmp/python.tar.gz' | sha256sum -c - && mkdir -p /opt && tar -xzf /tmp/python.tar.gz -C /opt && rm /tmp/python.tar.gz
COPY --from=certificates /etc/ssl/certs/ /etc/ssl/certs/
COPY --from=uv /uv /usr/bin/uv
ENV PATH=/opt/python/bin:$PATH UV_PYTHON_DOWNLOADS=never UV_SYSTEM_CERTS=true UV_LINK_MODE=copy
ENTRYPOINT []
WORKDIR /app

# FROM toolchain image: build never downloads Python
FROM ${TOOLCHAIN_ID} AS dependencies
COPY pyproject.toml uv.lock ./
RUN UV_CACHE_DIR=/cache uv sync --locked --offline --no-dev --no-install-project

FROM dependencies AS runtime
WORKDIR /opt/python/lib/python3.15
RUN rm -r ensurepip idlelib tkinter turtledemo site-packages config-* lib-dynload/_tkinter*.so && \
    mv lib-dynload /opt/python/lib-dynload && mkdir lib-dynload && \
    find . -type d -name __pycache__ -prune -exec rm -r {} + && \
    find . -exec touch -t 198001010000 {} + && \
    PYTHONDONTWRITEBYTECODE=1 python3.15 -m zipfile -c ../python315.zip *

# CPython reads python315.zip natively; fixed timestamps = same zip every build
FROM scratch AS app
COPY --from=runtime /lib/ld-musl-x86_64.so.1 /lib/ld-musl-x86_64.so.1
# uv venv links python3, not python3.15
COPY --from=runtime /opt/python/bin/python3.15 /opt/python/bin/python3
COPY --from=runtime /opt/python/lib/python315.zip /opt/python/lib/python315.zip
COPY --from=runtime /opt/python/lib-dynload/ /opt/python/lib/python3.15/lib-dynload/
COPY --from=runtime /etc/ssl/certs/ /etc/ssl/certs/
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
COPY --from=dependencies /app/.venv/ /app/.venv/
WORKDIR /app
COPY interview_coach/ interview_coach/
USER 65534:65534
ENTRYPOINT ["/app/.venv/bin/python", "-m", "uvicorn", "interview_coach.demo:app", "--host", "0.0.0.0", "--port", "8000"]

FROM app AS relay
COPY --from=ssh /usr/bin/ssh /usr/bin/ssh
COPY --from=ssh-crypto /usr/lib/libcrypto.so.3 /usr/lib/libcrypto.so.3
COPY --from=ssh-zlib /usr/lib/libz.so.1.3.2 /usr/lib/libz.so.1
COPY deploy/relay-passwd /etc/passwd
ENTRYPOINT ["/app/.venv/bin/python", "-m", "interview_coach.relay"]
