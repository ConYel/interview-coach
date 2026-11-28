# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from interview_coach.session import (
    Answer,
    Criterion,
    JobPosting,
    Mark,
    Question,
    Score,
    Session,
)

type Calls = list[tuple[str, ...]]


class FakeSpeechToText:
    def __init__(self, calls: Calls) -> None:
        self.calls = calls
        self.answers = iter(
            (
                Answer("I enjoy coordinating public projects."),
                Answer("I ran a reading club for twenty children every Saturday."),
                Answer(
                    "I scheduled volunteers for a book drive and filled every shift."
                ),
                Answer("I phoned each volunteer the day before their shift."),
                Answer("I would ask the team which deadline matters most."),
                Answer("Last spring I moved a school visit to meet a grant deadline."),
            )
        )

    def next_answer(self) -> Answer:
        answer = next(self.answers)
        self.calls.append(("answer", answer))
        return answer


class FakeTextToSpeech:
    def __init__(self, calls: Calls) -> None:
        self.calls = calls

    def speak(self, question: Question) -> None:
        self.calls.append(("speak", question))


class FakeLLM:
    def __init__(self, calls: Calls) -> None:
        self.calls = calls

    def questions(self, job_posting: JobPosting) -> tuple[Question, Question, Question]:
        self.calls.append(("questions", job_posting))
        return (
            Question("Why do you want this role?"),
            Question("Which past project prepared you for this work?"),
            Question("How would you choose what to do first?"),
        )

    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Question:
        self.calls.append(("follow_up", job_posting, question, answer))
        return Question(f"You said: {answer} Can you give an example?")

    def score(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Score:
        self.calls.append(("score", job_posting, question, answer))
        return (
            Mark(Criterion.RELEVANCE, 3, f"Relevant: {answer}"),
            Mark(Criterion.STRUCTURE, 4, "One main point is easy to follow."),
            Mark(Criterion.EXAMPLE, 2, "More detail would make the example clearer."),
            Mark(Criterion.LENGTH, 3, "There is room for one more sentence."),
        )


def fake_session(calls: Calls) -> Session:
    return Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), FakeLLM(calls))
