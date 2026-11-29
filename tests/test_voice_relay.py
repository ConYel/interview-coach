# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import os
import selectors
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from interview_coach.session import Adapter, AdapterFailed, Answer, Question
from interview_coach.voice import SocketSpeechToText, SocketTextToSpeech
from tests.test_voice import _wav


@contextmanager
def _relay(
    tmp_path: Path, program: str, adapter: Adapter = Adapter.SPEECH_TO_TEXT
) -> Iterator[Path]:
    ssh = tmp_path / "ssh"
    ssh.write_text(f"#!{sys.executable}\n" + program)
    ssh.chmod(0o700)
    path = tmp_path / "relay.sock"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "interview_coach.relay",
            "--socket",
            str(path),
            "--remote",
            "test@127.0.0.1",
            "--key",
            "/unused/key",
            "--known-hosts",
            "/unused/known_hosts",
            "--adapter",
            str(adapter),
            "--timeout",
            "0.2",
            "--ssh",
            str(ssh),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=os.environ.copy(),
    )
    try:
        assert process.stderr is not None
        with selectors.DefaultSelector() as selector:
            selector.register(process.stderr, selectors.EVENT_READ)
            assert selector.select(timeout=2), "relay did not start"
            assert process.stderr.readline().strip() == b"ready"
        yield path
    finally:
        process.terminate()
        process.wait(timeout=2)
        if process.stderr is not None:
            process.stderr.close()


def test_qwen_adapter_uses_the_relay_without_http_or_a_shell(tmp_path: Path) -> None:
    with _relay(
        tmp_path,
        "import sys\nsys.stdin.buffer.read()\nsys.stdout.write('I organised a book drive.')\n",
    ) as path:
        answer = SocketSpeechToText(path, lambda: b"\x00\x01" * 160).next_answer()
    assert answer == Answer("I organised a book drive.")


def test_kokoro_audio_crosses_the_real_relay(tmp_path: Path) -> None:
    program = (
        "import sys\nsys.stdin.buffer.read()\nsys.stdout.buffer.write("
        + repr(_wav())
        + ")\n"
    )
    heard: list[bytes] = []
    with _relay(tmp_path, program, Adapter.TEXT_TO_SPEECH) as path:
        SocketTextToSpeech(
            path, lambda question, audio: heard.append(audio), 1.0
        ).speak(Question("Why this role?"))
    assert heard == [_wav()]


@pytest.mark.parametrize("adapter", [Adapter.SPEECH_TO_TEXT, Adapter.TEXT_TO_SPEECH])
@pytest.mark.parametrize(
    "program",
    [
        "import sys\nsys.stdin.buffer.read()\nsys.exit(23)\n",
        "import sys\nsys.stdin.buffer.read()\nsys.stdout.write('partial')\nsys.exit(1)\n",
        "import sys\nsys.stdin.buffer.read()\n",
        "import sys, threading\nsys.stdin.buffer.read()\nthreading.Event().wait(5)\n",
    ],
)
def test_ssh_failure_no_reply_or_hang_names_the_adapter(
    tmp_path: Path, adapter: Adapter, program: str
) -> None:
    with (
        _relay(tmp_path, program, adapter) as path,
        pytest.raises(AdapterFailed) as failed,
    ):
        operations: dict[Adapter, Callable[[], object]] = {
            Adapter.SPEECH_TO_TEXT: lambda: SocketSpeechToText(
                path, lambda: b"\x00\x01", 1.0
            ).next_answer(),
            Adapter.TEXT_TO_SPEECH: lambda: SocketTextToSpeech(
                path, lambda question, audio: None, 1.0
            ).speak(Question("Why this role?")),
        }
        operations[adapter]()
    assert failed.value.adapter is adapter


def test_hung_ssh_is_cut_by_the_relay_timeout_not_the_client(tmp_path: Path) -> None:
    program = (
        "import sys, threading\nsys.stdin.buffer.read()\nthreading.Event().wait(5)\n"
    )
    with _relay(tmp_path, program) as path:
        started = time.monotonic()
        with pytest.raises(AdapterFailed):
            SocketSpeechToText(path, lambda: b"\x00\x01", 3.0).next_answer()
    assert time.monotonic() - started < 1.5


@pytest.mark.parametrize("pcm", [b"", b"x", b"\x00\x01" * (16_000 * 120 + 1)])
def test_invalid_pcm_never_reaches_ssh(tmp_path: Path, pcm: bytes) -> None:
    marker = tmp_path / "invoked"
    program = (
        "from pathlib import Path\nimport sys\nPath("
        + repr(str(marker))
        + ").touch()\nsys.stdin.buffer.read()\nsys.stdout.write('unexpected transcript')\n"
    )
    with _relay(tmp_path, program) as path, pytest.raises(AdapterFailed):
        SocketSpeechToText(path, lambda: pcm, 1.0).next_answer()
    assert not marker.exists()


@pytest.mark.parametrize("timeout", ["0", "-1", "nan", "inf"])
def test_relay_refuses_unbounded_timeout(tmp_path: Path, timeout: str) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "interview_coach.relay",
            "--socket",
            str(tmp_path / "none.sock"),
            "--remote",
            "test@127.0.0.1",
            "--key",
            "/unused/key",
            "--known-hosts",
            "/unused/known_hosts",
            "--adapter",
            str(Adapter.SPEECH_TO_TEXT),
            "--timeout",
            timeout,
        ],
        capture_output=True,
        timeout=2,
        check=False,
    )
    assert result.returncode != 0
    assert b"positive and finite" in result.stderr
    assert not (tmp_path / "none.sock").exists()
