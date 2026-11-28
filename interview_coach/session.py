# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType, Protocol, runtime_checkable

from interview_coach.posting_check import _check_posting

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

    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Question: ...

    def score(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Score: ...


@dataclass(frozen=True)
class ExchangeRound:
    question: Question
    answer: Answer
    score: Score


@dataclass(frozen=True)
class ReportEntry:
    main: ExchangeRound
    follow_up: ExchangeRound


@dataclass(frozen=True)
class Report:
    entries: tuple[ReportEntry, ...]


@dataclass(frozen=True)
class AnsweredQuestion:
    question: Question
    answer: Answer
    follow_up: Question
    follow_up_answer: Answer


@dataclass(frozen=True)
class Session:
    speech_to_text: SpeechToText
    text_to_speech: TextToSpeech
    llm: LLM

    def start(self, job_posting: JobPosting) -> Report:
        _check_posting(job_posting)
        answered_questions = [
            self._answered_question(job_posting, question)
            for question in self.llm.questions(job_posting)
        ]
        return Report(
            tuple(
                self._report_entry(job_posting, answered_question)
                for answered_question in answered_questions
            )
        )

    def _answered_question(
        self, job_posting: JobPosting, question: Question
    ) -> AnsweredQuestion:
        answer = self._ask(question)
        follow_up = self.llm.follow_up(job_posting, question, answer)
        return AnsweredQuestion(question, answer, follow_up, self._ask(follow_up))

    def _ask(self, question: Question) -> Answer:
        self.text_to_speech.speak(question)
        return self.speech_to_text.next_answer()

    def _report_entry(
        self, job_posting: JobPosting, answered_question: AnsweredQuestion
    ) -> ReportEntry:
        return ReportEntry(
            self._scored_round(
                job_posting, answered_question.question, answered_question.answer
            ),
            self._scored_round(
                job_posting,
                answered_question.follow_up,
                answered_question.follow_up_answer,
            ),
        )

    def _scored_round(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> ExchangeRound:
        score = self.llm.score(job_posting, question, answer)
        return ExchangeRound(question, answer, score)
