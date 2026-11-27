# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from interview_coach.session import Criterion, Mark, Score, Session


class FakeSpeechToText:
    def __init__(self) -> None:
        self.answers = iter(
            (
                "I enjoy coordinating public projects.",
                "I scheduled volunteers for a book drive and filled every shift.",
                "I would ask the team which deadline matters most.",
            )
        )

    def next_answer(self) -> str:
        return next(self.answers)


class FakeTextToSpeech:
    def __init__(self) -> None:
        self.spoken: list[str] = []

    def speak(self, question: str) -> None:
        self.spoken.append(question)


class FakeLLM:
    def questions(self, job_posting: str) -> tuple[str, str, str]:
        return (
            f"Why this role: {job_posting}?",
            "Which past project prepared you for this work?",
            "How would you choose what to do first?",
        )

    def score(self, job_posting: str, question: str, answer: str) -> Score:
        return (
            Mark(Criterion.RELEVANCE, 3, "The answer mentions the work."),
            Mark(Criterion.STRUCTURE, 4, "One main point is easy to follow."),
            Mark(Criterion.EXAMPLE, 2, "More detail would make the example clearer."),
            Mark(Criterion.LENGTH, 3, "There is room for one more sentence."),
        )


def fake_session() -> Session:
    return Session(FakeSpeechToText(), FakeTextToSpeech(), FakeLLM())
