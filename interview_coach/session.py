# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, NewType, Protocol, runtime_checkable

from pydantic import AfterValidator, BaseModel, Field, ValidationError, field_validator

from interview_coach.assessment import (
    Assessment,
    AssessmentStatus,
    AssessmentUnavailable,
)
from interview_coach.posting_check import _check_posting

JobPosting = NewType("JobPosting", str)
Question = NewType("Question", str)
Answer = NewType("Answer", str)


class Criterion(StrEnum):
    RELEVANCE = "Relevance to the job posting"
    STRUCTURE = "Structure"
    EXAMPLE = "Concrete example"
    LENGTH = "Length"


class Mark(BaseModel, frozen=True):
    criterion: Criterion
    value: int = Field(ge=1, le=5, strict=True)
    reason: str

    @field_validator("reason")
    @classmethod
    def _one_line_reason(cls, reason: str) -> str:
        if not reason.strip() or reason.splitlines() != [reason]:
            raise ValueError("Reason must be nonblank and single-line")
        return reason


type Score = tuple[Mark, Mark, Mark, Mark]

QUESTIONS_PER_SESSION = 3


class ItemKind(StrEnum):
    QUESTION = "question"
    FOLLOW_UP = "follow-up"
    SCORE = "score"


class ReplyError(StrEnum):
    NOT_JSON = "reply is not JSON"
    WRONG_SHAPE = "reply has the wrong shape"
    OUT_OF_RANGE = "score out of range"
    MISSING_FIELD = "missing field"
    UNAVAILABLE = "hosted scoring unavailable"


class _ValidationIssue(StrEnum):
    NOT_JSON = "json_invalid"
    MISSING = "missing"
    BELOW_MINIMUM = "greater_than_equal"
    ABOVE_MAXIMUM = "less_than_equal"


_REPLY_ERRORS = {
    _ValidationIssue.NOT_JSON: ReplyError.NOT_JSON,
    _ValidationIssue.MISSING: ReplyError.MISSING_FIELD,
    _ValidationIssue.BELOW_MINIMUM: ReplyError.OUT_OF_RANGE,
    _ValidationIssue.ABOVE_MAXIMUM: ReplyError.OUT_OF_RANGE,
}


@dataclass(frozen=True)
class FailedItem:
    kind: ItemKind
    error: ReplyError
    field: str = ""

    @property
    def message(self) -> str:
        if self.error is ReplyError.MISSING_FIELD:
            return f"{self.error.value}: {self.field}"
        return self.error.value


def _reply_error(invalid: ValidationError, kind: ItemKind) -> FailedItem:
    detail = invalid.errors()[0]
    try:
        issue = _ValidationIssue(detail["type"])
    except ValueError:
        return FailedItem(kind, ReplyError.WRONG_SHAPE)
    location = detail["loc"][-1] if detail["loc"] else None
    if issue is _ValidationIssue.MISSING and not isinstance(location, str):
        return FailedItem(kind, ReplyError.WRONG_SHAPE)
    field = str(location) if location is not None else ""
    return FailedItem(kind, _REPLY_ERRORS[issue], field)


class Adapter(StrEnum):
    SPEECH_TO_TEXT = "Speech to text"
    TEXT_TO_SPEECH = "Text to speech"
    LLM = "LLM"


class AdapterFailed(Exception):
    def __init__(self, adapter: Adapter) -> None:
        super().__init__(f"{adapter.value} failed")
        self.adapter = adapter


class DailyQuotaExhausted(AdapterFailed):
    def __init__(self) -> None:
        super().__init__(Adapter.LLM)

    def __str__(self) -> str:
        return (
            "Today's free AI allowance is used up. Please try after the daily reset "
            "at 00:00 UTC (01:00 Paris in winter)."
        )


class LLMBusy(AdapterFailed):
    def __init__(self) -> None:
        super().__init__(Adapter.LLM)

    def __str__(self) -> str:
        return "The AI provider is rate-limiting requests. Please try again later."


class NothingHeard(Exception):
    """The answer was transcribed but held no words: ask again, not a failure."""


SPEECH_ATTEMPTS = 3
NOT_HEARD = "Sorry, I did not catch that."


@runtime_checkable
class SpeechToText(Protocol):
    def next_answer(self) -> Answer: ...


@runtime_checkable
class TextToSpeech(Protocol):
    def speak(self, question: Question) -> None: ...


@runtime_checkable
class LLM(Protocol):
    def questions(self, job_posting: JobPosting) -> str: ...

    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> str: ...

    def score(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> str: ...


@runtime_checkable
class SecondaryScorer(Protocol):
    def score(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Assessment: ...


@dataclass(frozen=True)
class ExchangeRound:
    question: Question
    answer: Answer
    score: Score | FailedItem
    assessment: Assessment | AssessmentStatus | None = None


@dataclass(frozen=True)
class ReportEntry:
    main: ExchangeRound
    follow_up: ExchangeRound | FailedItem


@dataclass(frozen=True)
class Report:
    entries: tuple[ReportEntry, ...]
    failed: tuple[FailedItem, ...]


@dataclass(frozen=True)
class AnsweredQuestion:
    question: Question
    answer: Answer
    follow_up: tuple[Question, Answer] | FailedItem


def _nonblank_question(question: Question) -> Question:
    if not question.strip():
        raise ValueError("Question must not be blank")
    return question


type _ReplyQuestion = Annotated[Question, AfterValidator(_nonblank_question)]


class _QuestionsReply(BaseModel, frozen=True):
    questions: tuple[_ReplyQuestion, _ReplyQuestion, _ReplyQuestion]


class _FollowUpReply(BaseModel, frozen=True):
    follow_up: _ReplyQuestion


class _ScoreReply(BaseModel, frozen=True):
    marks: Score

    @field_validator("marks")
    @classmethod
    def _complete_rubric(cls, marks: Score) -> Score:
        if {mark.criterion for mark in marks} != set(Criterion):
            raise ValueError("Each rubric criterion must appear exactly once")
        return marks


ATTEMPTS = 2


def _parsed[Reply: BaseModel](
    reply_model: type[Reply], ask_llm: Callable[[], str], kind: ItemKind
) -> Reply | FailedItem:
    error = FailedItem(kind, ReplyError.NOT_JSON)
    for _ in range(ATTEMPTS):
        try:
            return reply_model.model_validate_json(ask_llm())
        except ValidationError as invalid:
            error = _reply_error(invalid, kind)
    return error


@dataclass(frozen=True)
class Session:
    speech_to_text: SpeechToText
    text_to_speech: TextToSpeech
    llm: LLM
    secondary: SecondaryScorer | None = None

    def start(self, job_posting: JobPosting) -> Report:
        _check_posting(job_posting)
        questions = self._questions(job_posting)
        if isinstance(questions, FailedItem):
            return Report(
                (),
                tuple(questions for _ in range(QUESTIONS_PER_SESSION)),
            )
        answered_questions = [
            self._answered_question(job_posting, question) for question in questions
        ]
        return Report(
            tuple(
                self._report_entry(job_posting, answered_question)
                for answered_question in answered_questions
            ),
            (),
        )

    def _questions(self, job_posting: JobPosting) -> tuple[Question, ...] | FailedItem:
        reply = _parsed(
            _QuestionsReply, lambda: self.llm.questions(job_posting), ItemKind.QUESTION
        )
        if isinstance(reply, FailedItem):
            return reply
        return reply.questions

    def _answered_question(
        self, job_posting: JobPosting, question: Question
    ) -> AnsweredQuestion:
        answer = self._ask(question)
        reply = _parsed(
            _FollowUpReply,
            lambda: self.llm.follow_up(job_posting, question, answer),
            ItemKind.FOLLOW_UP,
        )
        if isinstance(reply, FailedItem):
            return AnsweredQuestion(question, answer, reply)
        return AnsweredQuestion(
            question, answer, (reply.follow_up, self._ask(reply.follow_up))
        )

    def _ask(self, question: Question) -> Answer:
        spoken = question
        for _ in range(SPEECH_ATTEMPTS):
            self.text_to_speech.speak(spoken)
            try:
                return self.speech_to_text.next_answer()
            except NothingHeard:
                spoken = Question(f"{NOT_HEARD} {question}")
        raise AdapterFailed(Adapter.SPEECH_TO_TEXT)

    def _report_entry(
        self, job_posting: JobPosting, answered_question: AnsweredQuestion
    ) -> ReportEntry:
        main = self._scored_round(
            job_posting, answered_question.question, answered_question.answer
        )
        if isinstance(answered_question.follow_up, FailedItem):
            return ReportEntry(main, answered_question.follow_up)
        return ReportEntry(
            main, self._scored_round(job_posting, *answered_question.follow_up)
        )

    def _scored_round(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> ExchangeRound:
        reply = self._score_reply(job_posting, question, answer)
        assessment = self._assessment(job_posting, question, answer)
        if isinstance(reply, FailedItem):
            return ExchangeRound(question, answer, reply, assessment)
        return ExchangeRound(question, answer, reply.marks, assessment)

    def _score_reply(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> _ScoreReply | FailedItem:
        try:
            return _parsed(
                _ScoreReply,
                lambda: self.llm.score(job_posting, question, answer),
                ItemKind.SCORE,
            )
        except AdapterFailed as failed:
            if self.secondary is None or failed.adapter is not Adapter.LLM:
                raise
            return FailedItem(ItemKind.SCORE, ReplyError.UNAVAILABLE)

    def _assessment(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Assessment | AssessmentStatus | None:
        if self.secondary is None:
            return None
        try:
            return self.secondary.score(job_posting, question, answer)
        except AssessmentUnavailable:
            return AssessmentStatus.UNAVAILABLE
