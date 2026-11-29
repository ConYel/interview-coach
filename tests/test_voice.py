# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import io
import socket
import struct
import wave
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event

import pytest

from interview_coach.session import (
    Adapter,
    AdapterFailed,
    Answer,
    NothingHeard,
    Question,
)
from interview_coach.voice import SocketSpeechToText, SocketTextToSpeech


def _wav(pcm: bytes = b"\x00\x01" * 240) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24_000)
        audio.writeframes(pcm)
    return output.getvalue()


def test_kokoro_speaks_the_question_audio(tmp_path: Path) -> None:
    path = tmp_path / "tts.sock"
    request = bytearray()
    reply = b"\x00" + _wav()
    heard: list[tuple[Question, bytes]] = []
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        server.listen(1)
        server.settimeout(2)

        def serve() -> None:
            connection, _ = server.accept()
            with connection:
                connection.settimeout(2)
                while chunk := connection.recv(4096):
                    request.extend(chunk)
                connection.sendall(reply)

        with ThreadPoolExecutor(max_workers=1) as worker:
            served = worker.submit(serve)
            adapter = SocketTextToSpeech(
                path, lambda question, audio: heard.append((question, audio))
            )
            adapter.speak(Question("Why this role?"))
            served.result(timeout=2)

    assert bytes(request) == struct.pack("<I", 14) + b"Why this role?"
    assert heard == [(Question("Why this role?"), _wav())]


def test_qwen_transcribes_the_recorded_answer(tmp_path: Path) -> None:
    path = tmp_path / "stt.sock"
    request = bytearray()
    pcm = b"\x00\x01" * 160
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        server.listen(1)
        server.settimeout(2)

        def serve() -> None:
            connection, _ = server.accept()
            with connection:
                connection.settimeout(2)
                while chunk := connection.recv(4096):
                    request.extend(chunk)
                connection.sendall(b"\x00I organised a book drive.\n")

        with ThreadPoolExecutor(max_workers=1) as worker:
            served = worker.submit(serve)
            answer = SocketSpeechToText(path, lambda: pcm).next_answer()
            served.result(timeout=2)

    assert answer == Answer("I organised a book drive.")
    assert bytes(request) == struct.pack("<I", 320) + pcm


@contextmanager
def _reply_server(path: Path, reply: bytes) -> Iterator[None]:
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        server.listen(1)
        server.settimeout(2)

        def serve() -> None:
            connection, _ = server.accept()
            with connection:
                connection.settimeout(2)
                while connection.recv(4096):
                    pass
                connection.sendall(reply)

        with ThreadPoolExecutor(max_workers=1) as worker:
            served = worker.submit(serve)
            yield
            served.result(timeout=2)


def _speak(path: Path, timeout: float = 0.1) -> None:
    SocketTextToSpeech(path, lambda question, audio: None, timeout).speak(
        Question("Why this role?")
    )


def _transcribe(path: Path, timeout: float = 0.1) -> None:
    SocketSpeechToText(path, lambda: b"\x00\x01" * 160, timeout).next_answer()


@pytest.mark.parametrize(
    ("operation", "adapter"),
    [(_speak, Adapter.TEXT_TO_SPEECH), (_transcribe, Adapter.SPEECH_TO_TEXT)],
)
@pytest.mark.parametrize("reply", [b"", b"\x00", b"\x01ssh failed"])
def test_adapter_rejects_no_reply_and_relay_errors(
    tmp_path: Path, operation: Callable[[Path], None], adapter: Adapter, reply: bytes
) -> None:
    path = tmp_path / "voice.sock"
    with _reply_server(path, reply), pytest.raises(AdapterFailed) as failed:
        operation(path)
    assert failed.value.adapter is adapter


@pytest.mark.parametrize(
    ("operation", "adapter"),
    [(_speak, Adapter.TEXT_TO_SPEECH), (_transcribe, Adapter.SPEECH_TO_TEXT)],
)
def test_adapter_names_a_missing_socket(
    tmp_path: Path, operation: Callable[[Path], None], adapter: Adapter
) -> None:
    with pytest.raises(AdapterFailed) as failed:
        operation(tmp_path / "missing.sock")
    assert failed.value.adapter is adapter


@pytest.mark.parametrize(
    ("operation", "adapter"),
    [(_speak, Adapter.TEXT_TO_SPEECH), (_transcribe, Adapter.SPEECH_TO_TEXT)],
)
def test_adapter_times_out_when_relay_never_replies(
    tmp_path: Path, operation: Callable[[Path], None], adapter: Adapter
) -> None:
    path = tmp_path / "hung.sock"
    release = Event()
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        server.listen(1)
        server.settimeout(2)

        def hang() -> None:
            connection, _ = server.accept()
            with connection:
                connection.settimeout(2)
                while connection.recv(4096):
                    pass
                release.wait(timeout=2)

        with ThreadPoolExecutor(max_workers=1) as worker:
            served = worker.submit(hang)
            try:
                with pytest.raises(AdapterFailed) as failed:
                    operation(path)
                assert isinstance(failed.value.__cause__, TimeoutError)
                assert failed.value.adapter is adapter
            finally:
                release.set()
                served.result(timeout=2)


@pytest.mark.parametrize("reply", [b"\x00\xff", b"\x00[stt error: ValueError]\n"])
def test_qwen_rejects_invalid_and_error_transcripts(
    tmp_path: Path, reply: bytes
) -> None:
    path = tmp_path / "stt.sock"
    with _reply_server(path, reply), pytest.raises(AdapterFailed) as failed:
        _transcribe(path)
    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT


def test_qwen_blank_transcript_means_nothing_heard(tmp_path: Path) -> None:
    path = tmp_path / "stt.sock"
    with _reply_server(path, b"\x00 \n"), pytest.raises(NothingHeard):
        _transcribe(path)


@pytest.mark.parametrize(
    "reply",
    [
        b"\x00not a WAV",
        b"\x00" + _wav()[:20],
        b"\x00" + _wav()[:-2],
        b"\x00" + _wav(b""),
    ],
)
def test_kokoro_rejects_invalid_audio(tmp_path: Path, reply: bytes) -> None:
    path = tmp_path / "tts.sock"
    with _reply_server(path, reply), pytest.raises(AdapterFailed) as failed:
        _speak(path)
    assert failed.value.adapter is Adapter.TEXT_TO_SPEECH
