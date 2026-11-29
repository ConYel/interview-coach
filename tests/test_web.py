# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from interview_coach.fakes import (
    Calls,
    FakeLLM,
    FakeSpeechToText,
    FakeTextToSpeech,
    fake_session,
)
from interview_coach.posting_check import _check_posting
from interview_coach.session import Adapter, AdapterFailed, DailyQuotaExhausted, Session
from interview_coach.web import _asset_url, create_app
from tests.failing_adapters import (
    FailingSpeechToText,
    FailingTextToSpeech,
    FollowUpFailingLLM,
    ScoreFailingLLM,
)
from tests.postings import ENGLISH
from tests.scripted_llm import ScriptedFollowUpLLM, ScriptedScoreLLM


def test_posting_without_job_posting_field_shows_the_empty_posting_message() -> None:
    client = TestClient(create_app(lambda: fake_session([])))

    response = client.post("/report", data={})

    assert response.status_code == 422
    assert (
        "The job posting is empty. Paste the full text of the job posting."
        in response.text
    )


def test_report_page_shows_each_score_under_its_own_answer() -> None:
    client = TestClient(create_app(lambda: fake_session([])))

    page = client.post("/report", data={"job_posting": ENGLISH}).text

    assert (
        page.index("Why do you want this role?")
        < page.index("I enjoy coordinating public projects.")
        < page.index("Relevant: I enjoy coordinating public projects.")
        < page.index(
            "You said: I enjoy coordinating public projects. Can you give an example?"
        )
        < page.index("I ran a reading club for twenty children every Saturday.")
        < page.index(
            "Relevant: I ran a reading club for twenty children every Saturday."
        )
        < page.index("Which past project prepared you for this work?")
    )


def test_report_page_shows_every_failed_question_and_its_error() -> None:
    def new_session() -> Session:
        calls: Calls = []
        llm = FakeLLM(calls, questions_replies=("Not JSON.", "Still not JSON."))
        return Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm)

    response = TestClient(create_app(new_session)).post(
        "/report", data={"job_posting": ENGLISH}
    )

    assert response.status_code == 200
    assert response.text.count("Question failed: reply is not JSON") == 3
    assert "/5" not in response.text
    assert "I enjoy coordinating public projects." not in response.text


def _session_whose_first_follow_up_fails() -> Session:
    calls: Calls = []
    llm = ScriptedFollowUpLLM(
        calls,
        (
            "Good answer! Tell me more.",
            "Tell me more about that project.",
            json.dumps({"follow_up": "Can you give an example?"}),
            json.dumps({"follow_up": "Can you give an example?"}),
        ),
    )
    return Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm)


def test_report_page_shows_a_failed_follow_up_and_its_error_under_its_question() -> (
    None
):
    client = TestClient(create_app(_session_whose_first_follow_up_fails))

    page = client.post("/report", data={"job_posting": ENGLISH}).text

    assert (
        page.index("Why do you want this role?")
        < page.index("Relevant: I enjoy coordinating public projects.")
        < page.index("Follow-up failed: reply is not JSON")
        < page.index("Which past project prepared you for this work?")
    )


@pytest.mark.parametrize(
    ("malformed", "message"),
    [
        (
            '{"marks":[{"criterion":"Structure","value":7,"reason":"Clear."}]}',
            "Score failed: score out of range",
        ),
        (
            '{"marks":[{"criterion":"Structure","value":4}]}',
            "Score failed: missing field: reason",
        ),
    ],
    ids=["out-of-range", "missing-reason"],
)
def test_report_page_shows_score_error_without_invented_marks(
    malformed: str, message: str
) -> None:
    valid = json.dumps(
        {
            "marks": [
                {
                    "criterion": "Relevance to the job posting",
                    "value": 3,
                    "reason": "Fits.",
                },
                {"criterion": "Structure", "value": 4, "reason": "Clear."},
                {"criterion": "Concrete example", "value": 2, "reason": "Thin."},
                {"criterion": "Length", "value": 3, "reason": "Short."},
            ]
        }
    )

    def new_session() -> Session:
        calls: Calls = []
        llm = ScriptedScoreLLM(calls, (malformed, malformed, *[valid] * 5))
        return Session(FakeSpeechToText(calls), FakeTextToSpeech(calls), llm)

    response = TestClient(create_app(new_session)).post(
        "/report", data={"job_posting": ENGLISH}
    )

    assert response.status_code == 200
    page = response.text
    assert (
        page.index("I enjoy coordinating public projects.")
        < page.index(message)
        < page.index("<h3>")
    )
    assert "/5" not in page[: page.index("<h3>")]
    assert page.count("/5") == 20


def _speech_to_text_fails() -> Session:
    calls: Calls = []
    return Session(FailingSpeechToText(calls), FakeTextToSpeech(calls), FakeLLM(calls))


def _text_to_speech_fails() -> Session:
    calls: Calls = []
    return Session(FakeSpeechToText(calls), FailingTextToSpeech(calls), FakeLLM(calls))


def _llm_fails_on_a_follow_up() -> Session:
    calls: Calls = []
    return Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), FollowUpFailingLLM(calls)
    )


def _llm_fails_on_a_score() -> Session:
    calls: Calls = []
    return Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), ScoreFailingLLM(calls)
    )


@pytest.mark.parametrize(
    ("new_session", "message"),
    [
        (_speech_to_text_fails, "Speech to text failed"),
        (_text_to_speech_fails, "Text to speech failed"),
        (_llm_fails_on_a_score, "LLM failed"),
        (_llm_fails_on_a_follow_up, "LLM failed"),
    ],
    ids=["speech-to-text", "text-to-speech", "llm", "llm-follow-up"],
)
def test_report_page_names_the_failed_adapter_and_shows_no_score(
    new_session: Callable[[], Session], message: str
) -> None:
    response = TestClient(create_app(new_session)).post(
        "/report", data={"job_posting": ENGLISH}
    )

    assert response.status_code == 502
    assert message in response.text
    assert "/5" not in response.text


def test_report_summary_gives_the_average_and_the_weakest_criterion() -> None:
    page = (
        TestClient(create_app(lambda: fake_session([])))
        .post("/report", data={"job_posting": ENGLISH})
        .text
    )

    summary = page[: page.index("<section")]
    # fake marks per answer: relevance 3, structure 4, example 2, length 3
    assert "Average 3.0 out of 5" in summary
    assert "Work on: Concrete example (2.0)" in summary


def test_report_marks_each_score_with_its_band_and_offers_print() -> None:
    page = (
        TestClient(create_app(lambda: fake_session([])))
        .post("/report", data={"job_posting": ENGLISH})
        .text
    )

    assert page.count('class="mark low"') == 6
    assert page.count('class="mark mid"') == 12
    assert page.count('class="mark high"') == 6
    assert "window.print()" in page
    assert '<a class="restart" href="/">Start another interview</a>' in page


def test_sample_posting_is_served_and_passes_the_real_posting_guard() -> None:
    client = TestClient(create_app(lambda: fake_session([])))
    response = client.get("/static/sample-posting.txt")
    assert response.status_code == 200
    _check_posting(response.text)


def test_voice_start_page_explains_the_journey_and_offers_a_sample() -> None:
    client = TestClient(
        create_app(
            lambda: fake_session([]), voice_session=lambda p, r: fake_session([])
        )
    )
    page = client.get("/").text
    assert "Try a sample posting" in page
    assert 'id="word-count"' in page
    assert "Free AI providers may retain your content" in page
    assert "Talk it through" in page
    assert 'id="interview" class="card interview" hidden' in page


def test_asset_url_changes_when_content_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _asset_url("voice.js")
    monkeypatch.setattr(Path, "read_bytes", lambda self: b"updated script")
    after = _asset_url("voice.js")
    assert before != after
    assert after.startswith("/static/voice.js?v=")


@pytest.mark.parametrize("failure", [DailyQuotaExhausted(), AdapterFailed(Adapter.LLM)])
def test_unavailable_ai_blocks_preflight_and_session_creation(
    failure: AdapterFailed,
) -> None:
    def unavailable() -> None:
        raise failure

    client = TestClient(
        create_app(
            lambda: fake_session([]),
            voice_session=lambda p, r: pytest.fail("Must not start an interview"),
            check_available=unavailable,
        )
    )
    preflight = client.get("/voice/availability")
    start = client.post("/voice", data={"job_posting": ENGLISH})
    assert preflight.status_code == start.status_code == 503
    assert preflight.json()["detail"] == str(failure)
    assert start.json()["detail"] == str(failure)


def test_available_ai_preflight_does_not_create_a_session() -> None:
    checked: list[bool] = []
    client = TestClient(
        create_app(
            lambda: fake_session([]),
            voice_session=lambda p, r: pytest.fail(
                "Preflight must not start a session"
            ),
            check_available=lambda: checked.append(True),
        )
    )
    response = client.get("/voice/availability")
    assert response.status_code == 204
    assert response.headers["cache-control"] == "no-store"
    assert checked == [True]
