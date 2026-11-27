# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType, Protocol, runtime_checkable

from interview_coach.posting_check import check_posting

JobPosting = NewType("JobPosting", str)
Question = NewType("Question", str)
Answer = NewType("Answer", str)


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
    def next_answer(self) -> Answer: ...


@runtime_checkable
class TextToSpeech(Protocol):
    def speak(self, question: Question) -> None: ...


@runtime_checkable
class LLM(Protocol):
    def questions(
        self, job_posting: JobPosting
    ) -> tuple[Question, Question, Question]: ...

    def score(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Score: ...


@dataclass(frozen=True)
class ReportEntry:
    question: Question
    answer: Answer
    score: Score


@dataclass(frozen=True)
class Report:
    entries: tuple[ReportEntry, ...]


@dataclass(frozen=True)
class Session:
    speech_to_text: SpeechToText
    text_to_speech: TextToSpeech
    llm: LLM

    def start(self, job_posting: JobPosting) -> Report:
        check_posting(job_posting)
        answered: list[tuple[Question, Answer]] = []
        for question in self.llm.questions(job_posting):
            self.text_to_speech.speak(question)
            answered.append((question, self.speech_to_text.next_answer()))

        entries = []
        for question, answer in answered:
            score = self.llm.score(job_posting, question, answer)
            entries.append(ReportEntry(question, answer, score))
        return Report(tuple(entries))
