# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from typing import cast

import pytest
from beartype.roar import BeartypeCallHintParamViolation

from interview_coach.fakes import Calls, fake_session
from interview_coach.posting_check import (
    EmptyPosting,
    PostingNotEnglish,
    PostingRefused,
    PostingTooShort,
)
from interview_coach.session import JobPosting
from tests.postings import ENGLISH, FRENCH, first_words

QUESTIONS = (
    "Why do you want this role?",
    "Which past project prepared you for this work?",
    "How would you choose what to do first?",
)
ANSWERS = (
    "I enjoy coordinating public projects.",
    "I scheduled volunteers for a book drive and filled every shift.",
    "I would ask the team which deadline matters most.",
)
FOLLOW_UPS = (
    "You said: I enjoy coordinating public projects. Can you give an example?",
    (
        "You said: I scheduled volunteers for a book drive and filled every shift. "
        "Can you give an example?"
    ),
    (
        "You said: I would ask the team which deadline matters most. "
        "Can you give an example?"
    ),
)
FOLLOW_UP_ANSWERS = (
    "I ran a reading club for twenty children every Saturday.",
    "I phoned each volunteer the day before their shift.",
    "Last spring I moved a school visit to meet a grant deadline.",
)


def test_session_asks_a_follow_up_after_every_answer_then_scores_all() -> None:
    calls: Calls = []
    fake_session(calls).start(ENGLISH)

    assert calls == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("speak", FOLLOW_UPS[0]),
        ("answer", FOLLOW_UP_ANSWERS[0]),
        ("speak", QUESTIONS[1]),
        ("answer", ANSWERS[1]),
        ("follow_up", ENGLISH, QUESTIONS[1], ANSWERS[1]),
        ("speak", FOLLOW_UPS[1]),
        ("answer", FOLLOW_UP_ANSWERS[1]),
        ("speak", QUESTIONS[2]),
        ("answer", ANSWERS[2]),
        ("follow_up", ENGLISH, QUESTIONS[2], ANSWERS[2]),
        ("speak", FOLLOW_UPS[2]),
        ("answer", FOLLOW_UP_ANSWERS[2]),
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, FOLLOW_UPS[0], FOLLOW_UP_ANSWERS[0]),
        ("score", ENGLISH, QUESTIONS[1], ANSWERS[1]),
        ("score", ENGLISH, FOLLOW_UPS[1], FOLLOW_UP_ANSWERS[1]),
        ("score", ENGLISH, QUESTIONS[2], ANSWERS[2]),
        ("score", ENGLISH, FOLLOW_UPS[2], FOLLOW_UP_ANSWERS[2]),
    ]


def test_report_shows_each_question_answer_follow_up_and_follow_up_answer() -> None:
    report = fake_session([]).start(ENGLISH)

    assert [
        (
            entry.main.question,
            entry.main.answer,
            entry.follow_up.question,
            entry.follow_up.answer,
        )
        for entry in report.entries
    ] == list(zip(QUESTIONS, ANSWERS, FOLLOW_UPS, FOLLOW_UP_ANSWERS, strict=True))


def test_every_answer_has_four_rubric_marks_with_one_line_reasons() -> None:
    report = fake_session([]).start(ENGLISH)

    for entry in report.entries:
        for exchange_round in (entry.main, entry.follow_up):
            assert [mark.criterion.value for mark in exchange_round.score] == [
                "Relevance to the job posting",
                "Structure",
                "Concrete example",
                "Length",
            ]
            for mark in exchange_round.score:
                assert 1 <= mark.value <= 5
                assert mark.reason.strip() and len(mark.reason.splitlines()) == 1


def test_report_puts_each_score_with_its_own_answer() -> None:
    report = fake_session([]).start(ENGLISH)

    assert [
        (entry.main.score[0].reason, entry.follow_up.score[0].reason)
        for entry in report.entries
    ] == [
        (
            "Relevant: I enjoy coordinating public projects.",
            "Relevant: I ran a reading club for twenty children every Saturday.",
        ),
        (
            "Relevant: I scheduled volunteers for a book drive and filled every shift.",
            "Relevant: I phoned each volunteer the day before their shift.",
        ),
        (
            "Relevant: I would ask the team which deadline matters most.",
            "Relevant: Last spring I moved a school visit to meet a grant deadline.",
        ),
    ]


def test_session_rejects_a_job_posting_of_the_wrong_type_in_tests() -> None:
    with pytest.raises(BeartypeCallHintParamViolation):
        fake_session([]).start(cast(JobPosting, 42))


@pytest.mark.parametrize(
    ("job_posting", "refusal", "message"),
    [
        (
            "",
            EmptyPosting,
            "The job posting is empty. Paste the full text of the job posting.",
        ),
        (
            " \n\t ",
            EmptyPosting,
            "The job posting is empty. Paste the full text of the job posting.",
        ),
        (
            first_words(ENGLISH, 149),
            PostingTooShort,
            (
                "The job posting is too short to be a job posting (under 150 words). "
                "Paste the full text of the job posting."
            ),
        ),
        (
            FRENCH,
            PostingNotEnglish,
            (
                "The job posting is not in English. "
                "The coach only works with English job postings."
            ),
        ),
    ],
    ids=["empty", "only-whitespace", "149-words", "french"],
)
def test_refused_posting_starts_no_session(
    job_posting: str, refusal: type[PostingRefused], message: str
) -> None:
    calls: Calls = []

    with pytest.raises(refusal) as refused:
        fake_session(calls).start(JobPosting(job_posting))

    assert str(refused.value) == message
    assert calls == []


def test_posting_of_exactly_150_english_words_starts_the_session() -> None:
    report = fake_session([]).start(first_words(ENGLISH, 150))

    assert len(report.entries) == 3
