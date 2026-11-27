# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from typing import cast

import pytest
from beartype.roar import BeartypeCallHintParamViolation

from interview_coach.fakes import Calls, fake_session
from interview_coach.session import JobPosting

JOB_POSTING = JobPosting("Public library coordinator")
QUESTIONS = (
    "Why this role: Public library coordinator?",
    "Which past project prepared you for this work?",
    "How would you choose what to do first?",
)
ANSWERS = (
    "I enjoy coordinating public projects.",
    "I scheduled volunteers for a book drive and filled every shift.",
    "I would ask the team which deadline matters most.",
)


def test_session_asks_every_question_then_scores_every_answer() -> None:
    calls: Calls = []
    fake_session(calls).start(JOB_POSTING)

    assert calls == [
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("speak", QUESTIONS[1]),
        ("answer", ANSWERS[1]),
        ("speak", QUESTIONS[2]),
        ("answer", ANSWERS[2]),
        ("score", JOB_POSTING, QUESTIONS[0], ANSWERS[0]),
        ("score", JOB_POSTING, QUESTIONS[1], ANSWERS[1]),
        ("score", JOB_POSTING, QUESTIONS[2], ANSWERS[2]),
    ]


def test_report_shows_each_question_with_its_answer() -> None:
    report = fake_session([]).start(JOB_POSTING)

    assert [(entry.question, entry.answer) for entry in report.entries] == list(
        zip(QUESTIONS, ANSWERS, strict=True)
    )


def test_every_answer_has_four_rubric_marks_with_one_line_reasons() -> None:
    report = fake_session([]).start(JOB_POSTING)

    for entry in report.entries:
        assert [mark.criterion.value for mark in entry.score] == [
            "Relevance to the job posting",
            "Structure",
            "Concrete example",
            "Length",
        ]
        for mark in entry.score:
            assert 1 <= mark.value <= 5
            assert mark.reason.strip() and len(mark.reason.splitlines()) == 1


def test_session_rejects_a_job_posting_of_the_wrong_type_in_tests() -> None:
    with pytest.raises(BeartypeCallHintParamViolation):
        fake_session([]).start(cast(JobPosting, 42))
