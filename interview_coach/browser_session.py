# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from enum import StrEnum
from threading import Condition, Thread
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel

from interview_coach.session import (
    Adapter,
    AdapterFailed,
    JobPosting,
    Question,
    Report,
    Session,
)

PCM_SAMPLE_RATE = 16_000
MAX_ANSWER_SECONDS = 120
SILENCE_SECONDS = 3
MAX_ANSWER_BYTES = PCM_SAMPLE_RATE * 2 * MAX_ANSWER_SECONDS


type Play = Callable[[Question, bytes], None]
type Record = Callable[[], bytes]
type VoiceFactory = Callable[[Play, Record], Session]


class VoicePhase(StrEnum):
    WORKING = "working"
    READY = "ready"
    COMPLETE = "complete"
    FAILED = "failed"


class VoiceEvent(BaseModel, frozen=True):
    phase: VoicePhase
    sequence: int
    question: str


class _BrowserSession:
    def __init__(
        self, factory: VoiceFactory, posting: JobPosting, timeout: float
    ) -> None:
        self.id = uuid4()
        self._condition = Condition()
        self._timeout = timeout
        self._phase = VoicePhase.WORKING
        self._sequence = 0
        self._question = Question("")
        self._audio = b""
        self._pcm: bytes | None = None
        self._report: Report | None = None
        self._failure: AdapterFailed | None = None
        self._closed = False
        self._thread = Thread(target=self._run, args=(factory, posting), daemon=True)
        self._thread.start()

    def _run(self, factory: VoiceFactory, posting: JobPosting) -> None:
        try:
            report = factory(self._play, self._record).start(posting)
        except AdapterFailed as failed:
            with self._condition:
                if self._failure is None:
                    self._failure = failed
                self._phase = VoicePhase.FAILED
                self._audio = b""
                self._pcm = None
                self._condition.notify_all()
            return
        with self._condition:
            if self._closed:
                return
            self._report = report
            self._phase = VoicePhase.COMPLETE
            self._audio = b""
            self._condition.notify_all()

    def _play(self, question: Question, audio: bytes) -> None:
        with self._condition:
            if self._closed:
                raise AdapterFailed(Adapter.TEXT_TO_SPEECH)
            self._sequence += 1
            self._question = question
            self._audio = audio
            self._phase = VoicePhase.READY
            self._condition.notify_all()

    def _record(self) -> bytes:
        with self._condition:
            received = self._condition.wait_for(
                lambda: self._pcm is not None or self._closed, timeout=self._timeout
            )
            if not received or self._closed or self._pcm is None:
                raise AdapterFailed(Adapter.SPEECH_TO_TEXT)
            pcm, self._pcm = self._pcm, None
            return pcm

    def _event(self, after: int) -> VoiceEvent:
        with self._condition:
            self._condition.wait_for(
                lambda: (
                    self._sequence > after
                    or self._phase in (VoicePhase.COMPLETE, VoicePhase.FAILED)
                ),
                timeout=25,
            )
            return VoiceEvent(
                phase=self._phase, sequence=self._sequence, question=self._question
            )

    def _question_audio(self, sequence: int) -> bytes:
        with self._condition:
            self._check_sequence(sequence)
            return self._audio

    def _answer(self, sequence: int, pcm: bytes) -> None:
        with self._condition:
            self._check_sequence(sequence)
            if not pcm or len(pcm) % 2 or len(pcm) > MAX_ANSWER_BYTES:
                raise self._abort(Adapter.SPEECH_TO_TEXT)
            self._pcm = pcm
            self._audio = b""
            self._phase = VoicePhase.WORKING
            self._condition.notify_all()

    def _check_sequence(self, sequence: int) -> None:
        if (
            self._closed
            or self._phase is not VoicePhase.READY
            or sequence != self._sequence
        ):
            raise HTTPException(409, "This question is no longer listening.")

    def _result(self) -> Report:
        with self._condition:
            if self._failure is not None:
                raise self._failure
            if self._report is None:
                raise HTTPException(409, "The session is not complete.")
            return self._report

    def _abort(self, adapter: Adapter) -> AdapterFailed:
        with self._condition:
            self._closed = True
            if self._failure is None:
                self._failure = AdapterFailed(adapter)
            self._phase = VoicePhase.FAILED
            self._audio = b""
            self._pcm = None
            self._report = None
            self._question = Question("")
            self._condition.notify_all()
            return self._failure

    def _close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()
