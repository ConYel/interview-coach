# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Iterator

from interview_coach.fakes import Calls, FakeLLM, FakeSpeechToText, FakeTextToSpeech
from interview_coach.session import (
    Adapter,
    AdapterFailed,
    Answer,
    JobPosting,
    NothingHeard,
    Question,
)


def _once_then_fail(adapter: Adapter) -> Iterator[None]:
    yield
    raise AdapterFailed(adapter)


class QuestionsFailingLLM(FakeLLM):
    def questions(self, job_posting: JobPosting) -> str:
        self.calls.append(("questions", job_posting))
        raise AdapterFailed(Adapter.LLM)


class FollowUpFailingLLM(FakeLLM):
    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> str:
        self.calls.append(("follow_up", job_posting, question, answer))
        raise AdapterFailed(Adapter.LLM)


class ScoreFailingLLM(FakeLLM):
    def score(self, job_posting: JobPosting, question: Question, answer: Answer) -> str:
        self.calls.append(("score", job_posting, question, answer))
        raise AdapterFailed(Adapter.LLM)


class FollowUpScoreFailingLLM(FakeLLM):
    def __init__(self, calls: Calls) -> None:
        super().__init__(calls)
        self.scores = _once_then_fail(Adapter.LLM)

    def score(self, job_posting: JobPosting, question: Question, answer: Answer) -> str:
        reply = super().score(job_posting, question, answer)
        next(self.scores)
        return reply


class FailingSpeechToText(FakeSpeechToText):
    def next_answer(self) -> Answer:
        self.calls.append(("answer",))
        raise AdapterFailed(Adapter.SPEECH_TO_TEXT)


class SilentSpeechToText(FakeSpeechToText):
    def __init__(self, calls: Calls, silent_turns: int) -> None:
        super().__init__(calls)
        self.silent_turns = silent_turns

    def next_answer(self) -> Answer:
        if self.silent_turns:
            self.silent_turns -= 1
            self.calls.append(("silence",))
            raise NothingHeard
        return super().next_answer()


class FollowUpFailingSpeechToText(FakeSpeechToText):
    def __init__(self, calls: Calls) -> None:
        super().__init__(calls)
        self.turns = _once_then_fail(Adapter.SPEECH_TO_TEXT)

    def next_answer(self) -> Answer:
        answer = super().next_answer()
        next(self.turns)
        return answer


class FailingTextToSpeech(FakeTextToSpeech):
    def speak(self, question: Question) -> None:
        self.calls.append(("speak", question))
        raise AdapterFailed(Adapter.TEXT_TO_SPEECH)


class FollowUpFailingTextToSpeech(FakeTextToSpeech):
    def __init__(self, calls: Calls) -> None:
        super().__init__(calls)
        self.turns = _once_then_fail(Adapter.TEXT_TO_SPEECH)

    def speak(self, question: Question) -> None:
        super().speak(question)
        next(self.turns)
