# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import argparse
import math
import os
import socket
import struct
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from interview_coach.session import Adapter
from interview_coach.voice import _remaining


@dataclass(frozen=True)
class _RelaySettings:
    path: Path
    remote: str
    key: Path
    known_hosts: Path
    adapter: Adapter
    timeout: float
    ssh: str


def _ssh_arguments(settings: _RelaySettings) -> list[str]:
    return [
        settings.ssh,
        "-F",
        "/dev/null",
        "-i",
        str(settings.key),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        f"UserKnownHostsFile={settings.known_hosts}",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "ConnectionAttempts=1",
        "-o",
        "ForwardAgent=no",
        "-o",
        "ClearAllForwardings=yes",
        "-o",
        "IdentityAgent=none",
        "-T",
        "--",
        settings.remote,
    ]


def _receive_exact(connection: socket.socket, length: int, deadline: float) -> bytes:
    data = bytearray()
    while len(data) < length:
        connection.settimeout(_remaining(deadline))
        chunk = connection.recv(min(65536, length - len(data)))
        if not chunk:
            raise ConnectionError("Incomplete request")
        data.extend(chunk)
    return bytes(data)


def _relay_connection(connection: socket.socket, settings: _RelaySettings) -> None:
    deadline = time.monotonic() + settings.timeout
    try:
        length = struct.unpack("<I", _receive_exact(connection, 4, deadline))[0]
        limit = 4096 if settings.adapter is Adapter.TEXT_TO_SPEECH else 16_000 * 2 * 120
        if not 0 < length <= limit or (
            settings.adapter is Adapter.SPEECH_TO_TEXT and length % 2
        ):
            raise ValueError("Invalid request length")
        data = _receive_exact(connection, length, deadline)
        result = subprocess.run(
            _ssh_arguments(settings),
            input=data,
            capture_output=True,
            timeout=_remaining(deadline),
            check=True,
        )
        if not result.stdout:
            raise ValueError("No reply")
        connection.settimeout(_remaining(deadline))
        connection.sendall(b"\x00" + result.stdout)
    except OSError, subprocess.SubprocessError, ValueError:
        connection.settimeout(0.1)
        try:
            connection.sendall(b"\x01")
        except OSError:
            return


def _serve_relay(settings: _RelaySettings) -> None:
    if settings.path.is_socket() and not settings.path.is_symlink():
        settings.path.unlink()
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(settings.path))
        os.chmod(settings.path, 0o600)
        server.listen(4)
        print("ready", file=sys.stderr, flush=True)
        while True:
            connection, _ = server.accept()
            with connection:
                _relay_connection(connection, settings)


def _main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--remote", required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--known-hosts", type=Path, required=True)
    parser.add_argument(
        "--adapter",
        type=Adapter,
        choices=(Adapter.SPEECH_TO_TEXT, Adapter.TEXT_TO_SPEECH),
        required=True,
    )
    parser.add_argument("--timeout", type=float, required=True)
    parser.add_argument("--ssh", default="/usr/bin/ssh")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("timeout must be positive and finite")
    _serve_relay(
        _RelaySettings(
            args.socket,
            args.remote,
            args.key,
            args.known_hosts,
            args.adapter,
            args.timeout,
            args.ssh,
        )
    )


if __name__ == "__main__":
    _main()
