# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from interview_coach.fakes import FakeLLM, FakeSpeechToText, FakeTextToSpeech
from interview_coach.session import (
    Adapter,
    AdapterFailed,
    Answer,
    JobPosting,
    Question,
)


class QuestionsFailingLLM(FakeLLM):
    def questions(self, job_posting: JobPosting) -> str:
        self.calls.append(("questions", job_posting))
        raise AdapterFailed(Adapter.LLM)


class ScoreFailingLLM(FakeLLM):
    def score(self, job_posting: JobPosting, question: Question, answer: Answer) -> str:
        self.calls.append(("score", job_posting, question, answer))
        raise AdapterFailed(Adapter.LLM)


class FailingSpeechToText(FakeSpeechToText):
    def next_answer(self) -> Answer:
        self.calls.append(("answer",))
        raise AdapterFailed(Adapter.SPEECH_TO_TEXT)


class FailingTextToSpeech(FakeTextToSpeech):
    def speak(self, question: Question) -> None:
        self.calls.append(("speak", question))
        raise AdapterFailed(Adapter.TEXT_TO_SPEECH)
