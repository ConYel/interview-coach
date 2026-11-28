# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import struct
import time
import wave
from io import BytesIO
from pathlib import Path

from interview_coach.session import Question
from interview_coach.voice import SocketSpeechToText, SocketTextToSpeech


def _pcm_16k(wav: bytes) -> bytes:
    with wave.open(BytesIO(wav), "rb") as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        rate = audio.getframerate()
        frames = audio.readframes(audio.getnframes())
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    count = len(samples) * 16_000 // rate
    pcm = bytearray(count * 2)
    for index in range(count):
        position = index * rate / 16_000
        lower = int(position)
        upper = min(lower + 1, len(samples) - 1)
        fraction = position - lower
        sample = round(samples[lower] * (1 - fraction) + samples[upper] * fraction)
        struct.pack_into("<h", pcm, index * 2, sample)
    return bytes(pcm)


def test_kokoro_question_is_transcribed_by_qwen_through_the_same_adapters() -> None:
    spoken: list[bytes] = []
    question = Question(
        "I scheduled volunteers for a book drive and filled every shift."
    )
    started = time.monotonic()
    tts = SocketTextToSpeech(
        Path("/voice/tts.sock"), lambda question, audio: spoken.append(audio)
    )
    tts.speak(question)
    spoken_at = time.monotonic()
    pcm = _pcm_16k(spoken[0])
    answer = SocketSpeechToText(Path("/voice/stt.sock"), lambda: pcm).next_answer()
    finished = time.monotonic()
    assert all(word in answer.casefold() for word in ("volunteers", "book", "shift"))
    print(f"Kokoro: {spoken_at - started:.2f}s; Qwen: {finished - spoken_at:.2f}s")
