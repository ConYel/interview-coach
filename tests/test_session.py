# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
from typing import cast

import pytest
from beartype.roar import BeartypeCallHintParamViolation

from interview_coach.fakes import (
    Calls,
    FakeLLM,
    FakeSpeechToText,
    FakeTextToSpeech,
    fake_session,
)
from interview_coach.posting_check import (
    EmptyPosting,
    PostingNotEnglish,
    PostingRefused,
    PostingTooShort,
)
from interview_coach.session import (
    NOT_HEARD,
    SPEECH_ATTEMPTS,
    Adapter,
    AdapterFailed,
    ExchangeRound,
    FailedItem,
    JobPosting,
    Question,
    ReportEntry,
    Score,
    Session,
)
from tests.failing_adapters import (
    FailingSpeechToText,
    FailingTextToSpeech,
    FollowUpFailingLLM,
    FollowUpFailingSpeechToText,
    FollowUpFailingTextToSpeech,
    FollowUpScoreFailingLLM,
    QuestionsFailingLLM,
    ScoreFailingLLM,
    SilentSpeechToText,
)
from tests.postings import ENGLISH, FRENCH, first_words
from tests.scripted_llm import ScriptedFollowUpLLM, ScriptedScoreLLM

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


def _answered_follow_up(entry: ReportEntry) -> ExchangeRound:
    assert isinstance(entry.follow_up, ExchangeRound)
    return entry.follow_up


def _successful_score(exchange_round: ExchangeRound) -> Score:
    assert not isinstance(exchange_round.score, FailedItem)
    return exchange_round.score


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
            _answered_follow_up(entry).question,
            _answered_follow_up(entry).answer,
        )
        for entry in report.entries
    ] == list(zip(QUESTIONS, ANSWERS, FOLLOW_UPS, FOLLOW_UP_ANSWERS, strict=True))


def test_every_answer_has_four_rubric_marks_with_one_line_reasons() -> None:
    report = fake_session([]).start(ENGLISH)

    for entry in report.entries:
        for exchange_round in (entry.main, _answered_follow_up(entry)):
            score = _successful_score(exchange_round)
            assert [mark.criterion.value for mark in score] == [
                "Relevance to the job posting",
                "Structure",
                "Concrete example",
                "Length",
            ]
            for mark in score:
                assert 1 <= mark.value <= 5
                assert mark.reason.strip() and len(mark.reason.splitlines()) == 1


def test_report_puts_each_score_with_its_own_answer() -> None:
    report = fake_session([]).start(ENGLISH)

    assert [
        (
            _successful_score(entry.main)[0].reason,
            _successful_score(_answered_follow_up(entry))[0].reason,
        )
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


@pytest.mark.parametrize(
    "malformed",
    [
        "Sure! Here are three questions for this role.",
        json.dumps({"questions": ["", *QUESTIONS[1:]]}),
        json.dumps({"questions": [QUESTIONS[0], " \t ", QUESTIONS[2]]}),
        json.dumps({"questions": [*QUESTIONS[:2], "\u2003\u00a0"]}),
    ],
    ids=["not-json", "empty", "ascii-blank", "unicode-blank"],
)
def test_malformed_questions_are_asked_for_once_more_then_the_session_runs(
    malformed: str,
) -> None:
    calls: Calls = []
    llm = FakeLLM(
        calls,
        questions_replies=(
            malformed,
            json.dumps({"questions": QUESTIONS}),
        ),
    )

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls[:3] == [
        ("questions", ENGLISH),
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
    ]
    assert [entry.main.question for entry in report.entries] == list(QUESTIONS)


def test_questions_malformed_twice_are_each_marked_failed_and_none_asked() -> None:
    calls: Calls = []
    llm = FakeLLM(
        calls,
        questions_replies=(
            "Sure! Here are three questions for this role.",
            "Here they are: why this role, which project, what first.",
        ),
    )

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls == [("questions", ENGLISH), ("questions", ENGLISH)]
    assert report.entries == ()
    assert [(failed.kind.value, failed.message) for failed in report.failed] == [
        ("question", "reply is not JSON"),
        ("question", "reply is not JSON"),
        ("question", "reply is not JSON"),
    ]


@pytest.mark.parametrize(
    ("malformed", "message"),
    [
        (json.dumps({"questions": QUESTIONS[:2]}), "reply has the wrong shape"),
        (
            json.dumps({"questions": [*QUESTIONS, "One more?"]}),
            "reply has the wrong shape",
        ),
        (
            '{"questions":[42,"Which project?","What first?"]}',
            "reply has the wrong shape",
        ),
        ("{}", "missing field: questions"),
        ("[]", "reply has the wrong shape"),
        (json.dumps({"questions": ["", *QUESTIONS[1:]]}), "reply has the wrong shape"),
        (
            json.dumps({"questions": [QUESTIONS[0], " \t ", QUESTIONS[2]]}),
            "reply has the wrong shape",
        ),
        (
            json.dumps({"questions": [*QUESTIONS[:2], "\u2003\u00a0"]}),
            "reply has the wrong shape",
        ),
    ],
    ids=[
        "two-questions",
        "four-questions",
        "not-text",
        "missing-questions",
        "not-object",
        "empty-question",
        "ascii-blank-question",
        "unicode-blank-question",
    ],
)
def test_malformed_questions_are_named_and_never_asked(
    malformed: str, message: str
) -> None:
    calls: Calls = []
    llm = FakeLLM(calls, questions_replies=(malformed, malformed))

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls == [("questions", ENGLISH), ("questions", ENGLISH)]
    assert report.entries == ()
    assert [failed.message for failed in report.failed] == [message] * 3


@pytest.mark.parametrize(
    ("malformed", "message"),
    [
        ("Tell me more.", "reply is not JSON"),
        ("{}", "missing field: follow_up"),
        ('{"follow_up":42}', "reply has the wrong shape"),
        (json.dumps({"follow_up": ""}), "reply has the wrong shape"),
        (json.dumps({"follow_up": " \t "}), "reply has the wrong shape"),
        (json.dumps({"follow_up": "\u2003\u00a0"}), "reply has the wrong shape"),
    ],
    ids=[
        "not-json",
        "missing-follow-up",
        "not-text",
        "empty-follow-up",
        "ascii-blank-follow-up",
        "unicode-blank-follow-up",
    ],
)
def test_follow_up_malformed_twice_is_skipped_and_the_next_question_asked(
    malformed: str, message: str
) -> None:
    calls: Calls = []
    llm = ScriptedFollowUpLLM(
        calls,
        (
            malformed,
            malformed,
            json.dumps({"follow_up": "Can you give an example?"}),
            json.dumps({"follow_up": "Can you give an example?"}),
        ),
    )

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls[:6] == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("speak", QUESTIONS[1]),
    ]
    failed = report.entries[0].follow_up
    assert isinstance(failed, FailedItem)
    assert (failed.kind.value, failed.message) == (
        "follow-up",
        message,
    )
    assert len(report.entries) == 3
    assert calls[-5:] == [
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, QUESTIONS[1], FOLLOW_UP_ANSWERS[0]),
        ("score", ENGLISH, "Can you give an example?", ANSWERS[1]),
        ("score", ENGLISH, QUESTIONS[2], FOLLOW_UP_ANSWERS[1]),
        ("score", ENGLISH, "Can you give an example?", ANSWERS[2]),
    ]


@pytest.mark.parametrize(
    "malformed",
    [
        "Tell me more.",
        json.dumps({"follow_up": ""}),
        json.dumps({"follow_up": " \t "}),
        json.dumps({"follow_up": "\u2003\u00a0"}),
    ],
    ids=["not-json", "empty", "ascii-blank", "unicode-blank"],
)
def test_malformed_follow_up_is_retried_once_then_the_session_runs(
    malformed: str,
) -> None:
    calls: Calls = []
    llm = ScriptedFollowUpLLM(
        calls,
        (
            malformed,
            json.dumps({"follow_up": FOLLOW_UPS[0]}),
            json.dumps({"follow_up": FOLLOW_UPS[1]}),
            json.dumps({"follow_up": FOLLOW_UPS[2]}),
        ),
    )

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls[:7] == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("speak", FOLLOW_UPS[0]),
        ("answer", FOLLOW_UP_ANSWERS[0]),
    ]
    assert [entry.main.question for entry in report.entries] == list(QUESTIONS)
    assert [_answered_follow_up(entry).question for entry in report.entries] == list(
        FOLLOW_UPS
    )
    assert report.failed == ()
    for entry in report.entries:
        _successful_score(entry.main)
        _successful_score(_answered_follow_up(entry))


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


def _score_reply(value: int, reason: str | None) -> str:
    mark = {"criterion": "Structure", "value": value, "reason": reason}
    return json.dumps(
        {
            "marks": [
                {
                    "criterion": "Relevance to the job posting",
                    "value": 3,
                    "reason": "Fits.",
                },
                {key: field for key, field in mark.items() if field is not None},
                {"criterion": "Concrete example", "value": 2, "reason": "Thin."},
                {"criterion": "Length", "value": 3, "reason": "Short."},
            ]
        }
    )


@pytest.mark.parametrize(
    "malformed",
    [
        "Not JSON.",
        _score_reply(4, "Clear.").replace('"Structure"', '"Length"'),
        _score_reply(4, ""),
        _score_reply(4, " \t "),
        _score_reply(4, "\u2003\u00a0"),
        _score_reply(4, "Clear.\nMore."),
    ],
    ids=[
        "not-json",
        "duplicate-criterion",
        "empty-reason",
        "ascii-blank-reason",
        "unicode-blank-reason",
        "multiline-reason",
    ],
)
@pytest.mark.parametrize("value", [1, 5], ids=["minimum", "maximum"])
def test_malformed_score_is_retried_once_then_the_session_runs(
    value: int, malformed: str
) -> None:
    calls: Calls = []
    valid = _score_reply(value, "Clear.")
    llm = ScriptedScoreLLM(calls, (malformed, *[valid] * 6))

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls[-8:] == [
        ("answer", FOLLOW_UP_ANSWERS[2]),
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, FOLLOW_UPS[0], FOLLOW_UP_ANSWERS[0]),
        ("score", ENGLISH, QUESTIONS[1], ANSWERS[1]),
        ("score", ENGLISH, FOLLOW_UPS[1], FOLLOW_UP_ANSWERS[1]),
        ("score", ENGLISH, QUESTIONS[2], ANSWERS[2]),
        ("score", ENGLISH, FOLLOW_UPS[2], FOLLOW_UP_ANSWERS[2]),
    ]
    assert len(report.entries) == 3
    assert report.failed == ()
    for entry in report.entries:
        for exchange_round in (entry.main, _answered_follow_up(entry)):
            assert [mark.value for mark in _successful_score(exchange_round)] == [
                3,
                value,
                2,
                3,
            ]


@pytest.mark.parametrize(
    ("malformed", "message"),
    [
        (_score_reply(7, "Clear."), "score out of range"),
        (
            _score_reply(4, "Clear.").replace('"Structure"', '"Length"'),
            "reply has the wrong shape",
        ),
        (_score_reply(0, "Clear."), "score out of range"),
        (_score_reply(4, None), "missing field: reason"),
        (
            _score_reply(4, "Clear.").replace('"criterion": "Structure", ', ""),
            "missing field: criterion",
        ),
        (
            _score_reply(4, "Clear.").replace('"value": 4, ', ""),
            "missing field: value",
        ),
        (
            json.dumps(
                {
                    "marks": [
                        *json.loads(_score_reply(4, "Clear."))["marks"],
                        {"criterion": "Structure", "value": 4, "reason": "Clear."},
                    ]
                }
            ),
            "reply has the wrong shape",
        ),
        (_score_reply(4, ""), "reply has the wrong shape"),
        (_score_reply(4, " \t "), "reply has the wrong shape"),
        (_score_reply(4, "\u2003\u00a0"), "reply has the wrong shape"),
        (_score_reply(4, "Clear.\nMore."), "reply has the wrong shape"),
        (_score_reply(4, "Clear.\rMore."), "reply has the wrong shape"),
        (_score_reply(4, "Clear.\r\nMore."), "reply has the wrong shape"),
        (_score_reply(4, "Clear.\n"), "reply has the wrong shape"),
        (_score_reply(4, "Clear.\u2028More."), "reply has the wrong shape"),
        (_score_reply(4, "Clear.\u2029More."), "reply has the wrong shape"),
        (
            _score_reply(4, "Clear.").replace('"value": 4', '"value": true'),
            "reply has the wrong shape",
        ),
        (
            _score_reply(4, "Clear.").replace('"value": 4', '"value": 4.5'),
            "reply has the wrong shape",
        ),
        (
            _score_reply(4, "Clear.").replace('"value": 4', '"value": "4"'),
            "reply has the wrong shape",
        ),
        ("Not JSON.", "reply is not JSON"),
        ('{"marks":[]}', "reply has the wrong shape"),
        ("{}", "missing field: marks"),
        (
            _score_reply(4, "Clear.").replace('"Structure"', '"Unknown"'),
            "reply has the wrong shape",
        ),
        (
            _score_reply(4, "Clear.").replace('"Clear."', "42"),
            "reply has the wrong shape",
        ),
    ],
    ids=[
        "above-maximum",
        "duplicate-criterion",
        "below-minimum",
        "missing-reason",
        "missing-criterion",
        "missing-value",
        "five-valid-marks",
        "empty-reason",
        "ascii-blank-reason",
        "unicode-blank-reason",
        "lf-reason",
        "cr-reason",
        "crlf-reason",
        "trailing-newline-reason",
        "unicode-line-separator-reason",
        "unicode-paragraph-separator-reason",
        "boolean-mark",
        "fractional-mark",
        "string-mark",
        "not-json",
        "missing-marks",
        "missing-marks-field",
        "unknown-criterion",
        "reason-not-text",
    ],
)
def test_score_malformed_twice_is_named_and_no_score_invented(
    malformed: str, message: str
) -> None:
    calls: Calls = []
    valid = _score_reply(4, "Clear.")
    llm = ScriptedScoreLLM(calls, (malformed, malformed, *[valid] * 5))

    report = Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm).start(
        ENGLISH
    )

    assert calls[-7:] == [
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, FOLLOW_UPS[0], FOLLOW_UP_ANSWERS[0]),
        ("score", ENGLISH, QUESTIONS[1], ANSWERS[1]),
        ("score", ENGLISH, FOLLOW_UPS[1], FOLLOW_UP_ANSWERS[1]),
        ("score", ENGLISH, QUESTIONS[2], ANSWERS[2]),
        ("score", ENGLISH, FOLLOW_UPS[2], FOLLOW_UP_ANSWERS[2]),
    ]
    failed = report.entries[0].main.score
    assert isinstance(failed, FailedItem)
    assert (failed.kind.value, failed.message) == ("score", message)
    assert len(report.entries) == 3
    _successful_score(_answered_follow_up(report.entries[0]))
    for entry in report.entries[1:]:
        _successful_score(entry.main)
        _successful_score(_answered_follow_up(entry))


def test_llm_failing_on_questions_stops_the_session_naming_the_llm() -> None:
    calls: Calls = []
    session = Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), QuestionsFailingLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.LLM
    assert calls == [("questions", ENGLISH)]


def test_speech_to_text_failing_stops_the_session_naming_it() -> None:
    calls: Calls = []
    session = Session(
        FailingSpeechToText(calls), FakeTextToSpeech(calls), FakeLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT
    assert calls == [("questions", ENGLISH), ("speak", QUESTIONS[0]), ("answer",)]


def test_text_to_speech_failing_stops_the_session_naming_it() -> None:
    calls: Calls = []
    session = Session(
        FakeSpeechToText(calls), FailingTextToSpeech(calls), FakeLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.TEXT_TO_SPEECH
    assert calls == [("questions", ENGLISH), ("speak", QUESTIONS[0])]


def test_llm_failing_on_a_score_stops_the_session_with_no_report() -> None:
    calls: Calls = []
    session = Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), ScoreFailingLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.LLM
    assert calls[-1] == ("score", ENGLISH, QUESTIONS[0], ANSWERS[0])
    assert [call[0] for call in calls].count("score") == 1


def test_llm_failing_on_a_follow_up_stops_the_session_naming_the_llm() -> None:
    calls: Calls = []
    session = Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), FollowUpFailingLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.LLM
    assert calls == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
    ]


def test_text_to_speech_failing_on_a_follow_up_stops_the_session_naming_it() -> None:
    calls: Calls = []
    session = Session(
        FakeSpeechToText(calls), FollowUpFailingTextToSpeech(calls), FakeLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.TEXT_TO_SPEECH
    assert calls == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("speak", FOLLOW_UPS[0]),
    ]


def test_speech_to_text_failing_on_a_follow_up_answer_stops_the_session() -> None:
    calls: Calls = []
    session = Session(
        FollowUpFailingSpeechToText(calls), FakeTextToSpeech(calls), FakeLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT
    assert calls == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("answer", ANSWERS[0]),
        ("follow_up", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("speak", FOLLOW_UPS[0]),
        ("answer", FOLLOW_UP_ANSWERS[0]),
    ]


def test_llm_failing_on_a_follow_up_score_stops_the_session_with_no_report() -> None:
    calls: Calls = []
    session = Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), FollowUpScoreFailingLLM(calls)
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.LLM
    assert calls[-2:] == [
        ("score", ENGLISH, QUESTIONS[0], ANSWERS[0]),
        ("score", ENGLISH, FOLLOW_UPS[0], FOLLOW_UP_ANSWERS[0]),
    ]
    assert [call[0] for call in calls].count("score") == 2


def test_nothing_heard_asks_the_same_question_again() -> None:
    calls: Calls = []
    session = Session(
        SilentSpeechToText(calls, silent_turns=1),
        FakeTextToSpeech(calls),
        FakeLLM(calls),
    )

    report = session.start(ENGLISH)

    assert calls[:5] == [
        ("questions", ENGLISH),
        ("speak", QUESTIONS[0]),
        ("silence",),
        ("speak", Question(f"{NOT_HEARD} {QUESTIONS[0]}")),
        ("answer", ANSWERS[0]),
    ]
    assert report.entries[0].main.question == QUESTIONS[0]


def test_nothing_heard_too_often_stops_the_session_naming_speech_to_text() -> None:
    calls: Calls = []
    session = Session(
        SilentSpeechToText(calls, silent_turns=SPEECH_ATTEMPTS),
        FakeTextToSpeech(calls),
        FakeLLM(calls),
    )

    with pytest.raises(AdapterFailed) as failed:
        session.start(ENGLISH)

    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT
    assert [call[0] for call in calls].count("silence") == SPEECH_ATTEMPTS
