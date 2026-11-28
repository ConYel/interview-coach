# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json

from interview_coach.session import (
    Answer,
    Criterion,
    JobPosting,
    Question,
    Session,
)

type Calls = list[tuple[str, ...]]

QUESTIONS_REPLY = json.dumps(
    {
        "questions": [
            "Why do you want this role?",
            "Which past project prepared you for this work?",
            "How would you choose what to do first?",
        ]
    }
)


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
    def __init__(
        self, calls: Calls, questions_replies: tuple[str, ...] = (QUESTIONS_REPLY,)
    ) -> None:
        self.calls = calls
        self.questions_replies = iter(questions_replies)

    def questions(self, job_posting: JobPosting) -> str:
        self.calls.append(("questions", job_posting))
        return next(self.questions_replies)

    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> str:
        self.calls.append(("follow_up", job_posting, question, answer))
        return json.dumps({"follow_up": f"You said: {answer} Can you give an example?"})

    def score(self, job_posting: JobPosting, question: Question, answer: Answer) -> str:
        self.calls.append(("score", job_posting, question, answer))
        return json.dumps(
            {
                "marks": [
                    {
                        "criterion": Criterion.RELEVANCE,
                        "value": 3,
                        "reason": f"Relevant: {answer}",
                    },
                    {
                        "criterion": Criterion.STRUCTURE,
                        "value": 4,
                        "reason": "One main point is easy to follow.",
                    },
                    {
                        "criterion": Criterion.EXAMPLE,
                        "value": 2,
                        "reason": "More detail would make the example clearer.",
                    },
                    {
                        "criterion": Criterion.LENGTH,
                        "value": 3,
                        "reason": "There is room for one more sentence.",
                    },
                ]
            }
        )


def fake_session(calls: Calls) -> Session:
    return Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), FakeLLM(calls))
