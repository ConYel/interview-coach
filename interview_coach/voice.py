# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import io
import socket
import struct
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from interview_coach.session import (
    Adapter,
    AdapterFailed,
    Answer,
    NothingHeard,
    Question,
)


class _RemoteError(StrEnum):
    SPEECH_TO_TEXT = "[stt error:"


@dataclass(frozen=True)
class SocketTextToSpeech:
    path: Path
    play: Callable[[Question, bytes], None]
    timeout: float = 20.0

    def speak(self, question: Question) -> None:
        audio = _request(
            self.path, question.encode(), self.timeout, Adapter.TEXT_TO_SPEECH
        )
        try:
            with wave.open(io.BytesIO(audio), "rb") as recording:
                frames = recording.getnframes()
                expected = frames * recording.getnchannels() * recording.getsampwidth()
                if frames == 0 or len(recording.readframes(frames)) != expected:
                    raise AdapterFailed(Adapter.TEXT_TO_SPEECH)
        except (wave.Error, EOFError) as error:
            raise AdapterFailed(Adapter.TEXT_TO_SPEECH) from error
        self.play(question, audio)


@dataclass(frozen=True)
class SocketSpeechToText:
    path: Path
    record: Callable[[], bytes]
    timeout: float = 60.0

    def next_answer(self) -> Answer:
        reply = _request(self.path, self.record(), self.timeout, Adapter.SPEECH_TO_TEXT)
        try:
            text = reply.decode("utf-8").strip()
            if text.startswith(_RemoteError.SPEECH_TO_TEXT):
                raise AdapterFailed(Adapter.SPEECH_TO_TEXT)
            if not text:
                raise NothingHeard
            return Answer(text)
        except UnicodeDecodeError as error:
            raise AdapterFailed(Adapter.SPEECH_TO_TEXT) from error


def _request(path: Path, data: bytes, timeout: float, adapter: Adapter) -> bytes:
    deadline = time.monotonic() + timeout
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(_remaining(deadline))
            connection.connect(str(path))
            connection.settimeout(_remaining(deadline))
            connection.sendall(struct.pack("<I", len(data)) + data)
            connection.shutdown(socket.SHUT_WR)
            reply = bytearray()
            while True:
                connection.settimeout(_remaining(deadline))
                chunk = connection.recv(65536)
                if not chunk:
                    break
                reply.extend(chunk)
            if len(reply) < 2 or reply[0] != 0:
                raise AdapterFailed(adapter)
            return bytes(reply[1:])
    except OSError as error:
        raise AdapterFailed(adapter) from error


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    return remaining
