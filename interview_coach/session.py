# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable


class Criterion(StrEnum):
    RELEVANCE = "Relevance to the job posting"
    STRUCTURE = "Structure"
    EXAMPLE = "Concrete example"
    LENGTH = "Length"


@dataclass(frozen=True)
class Mark:
    criterion: Criterion
    value: int
    reason: str


type Score = tuple[Mark, Mark, Mark, Mark]


@runtime_checkable
class SpeechToText(Protocol):
    def next_answer(self) -> str: ...


@runtime_checkable
class TextToSpeech(Protocol):
    def speak(self, question: str) -> None: ...


@runtime_checkable
class LLM(Protocol):
    def questions(self, job_posting: str) -> tuple[str, str, str]: ...

    def score(self, job_posting: str, question: str, answer: str) -> Score: ...


@dataclass(frozen=True)
class ReportEntry:
    question: str
    answer: str
    score: Score


@dataclass(frozen=True)
class Report:
    entries: tuple[ReportEntry, ...]


@dataclass(frozen=True)
class Session:
    speech_to_text: SpeechToText
    text_to_speech: TextToSpeech
    llm: LLM

    def start(self, job_posting: str) -> Report:
        entries = []
        for question in self.llm.questions(job_posting):
            self.text_to_speech.speak(question)
            answer = self.speech_to_text.next_answer()
            score = self.llm.score(job_posting, question, answer)
            entries.append(ReportEntry(question, answer, score))
        return Report(tuple(entries))
