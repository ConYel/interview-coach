# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from typing import cast

import pytest
from beartype.roar import BeartypeCallHintParamViolation

from interview_coach.fakes import (
    FakeLLM,
    FakeSpeechToText,
    FakeTextToSpeech,
    fake_session,
)
from interview_coach.session import Session


def test_session_reports_three_questions_and_their_answers() -> None:
    speech = FakeTextToSpeech()
    session = Session(FakeSpeechToText(), speech, FakeLLM())
    report = session.start("Public library coordinator")

    questions = [
        "Why this role: Public library coordinator?",
        "Which past project prepared you for this work?",
        "How would you choose what to do first?",
    ]
    assert speech.spoken == questions
    assert [entry.question for entry in report.entries] == questions
    assert [entry.answer for entry in report.entries] == [
        "I enjoy coordinating public projects.",
        "I scheduled volunteers for a book drive and filled every shift.",
        "I would ask the team which deadline matters most.",
    ]


def test_every_answer_has_four_rubric_marks_with_one_line_reasons() -> None:
    report = fake_session().start("Public library coordinator")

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
        fake_session().start(cast(str, 42))
