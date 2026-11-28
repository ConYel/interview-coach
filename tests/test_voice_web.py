# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from interview_coach.fakes import Calls, FakeLLM
from interview_coach.session import Adapter, Answer, Question, Session
from interview_coach.web import create_app
from tests.failing_adapters import (
    FailingTextToSpeech,
    FollowUpFailingLLM,
    ScoreFailingLLM,
)
from tests.postings import ENGLISH
from tests.test_voice import _wav


class BrowserQuestions:
    def __init__(self, play: Callable[[Question, bytes], None]) -> None:
        self.play = play

    def speak(self, question: Question) -> None:
        self.play(question, _wav())


class BrowserAnswers:
    def __init__(self, record: Callable[[], bytes], recordings: list[bytes]) -> None:
        self.record = record
        self.recordings = recordings

    def next_answer(self) -> Answer:
        self.recordings.append(self.record())
        return Answer("I organised a book drive.")


def test_browser_hears_questions_and_its_answers_appear_in_the_report() -> None:
    recordings: list[bytes] = []
    calls: Calls = []

    def session(
        play: Callable[[Question, bytes], None], record: Callable[[], bytes]
    ) -> Session:
        return Session(
            BrowserAnswers(record, recordings), BrowserQuestions(play), FakeLLM(calls)
        )

    with TestClient(
        create_app(
            lambda: session(lambda question, audio: None, lambda: b""),
            voice_session=session,
        )
    ) as client:
        started = client.post("/voice", data={"job_posting": ENGLISH})
        assert started.status_code == 201
        path = started.json()["url"]
        for sequence in range(1, 7):
            event = client.get(f"{path}/event", params={"after": sequence - 1})
            assert event.status_code == 200
            assert event.json()["phase"] == "ready"
            assert event.json()["sequence"] == sequence
            assert event.json()["question"]
            audio = client.get(f"{path}/audio", params={"sequence": sequence})
            assert audio.headers["content-type"] == "audio/wav"
            assert audio.content == _wav()
            uploaded = client.post(
                f"{path}/answer",
                params={"sequence": sequence},
                content=b"\x00\x01" * 160,
                headers={"Content-Type": "application/octet-stream"},
            )
            assert uploaded.status_code == 204
        event = client.get(f"{path}/event", params={"after": 6})
        assert event.json()["phase"] == "complete"
        report = client.get(f"{path}/report")
        assert report.status_code == 200
        assert report.text.count("I organised a book drive.") >= 6
        assert report.text.count("/5") == 24
    assert recordings == [b"\x00\x01" * 160] * 6
    answer = "I organised a book drive."
    follow_up = "You said: I organised a book drive. Can you give an example?"
    assert calls == [
        ("questions", ENGLISH),
        ("follow_up", ENGLISH, "Why do you want this role?", answer),
        (
            "follow_up",
            ENGLISH,
            "Which past project prepared you for this work?",
            answer,
        ),
        ("follow_up", ENGLISH, "How would you choose what to do first?", answer),
        ("score", ENGLISH, "Why do you want this role?", answer),
        ("score", ENGLISH, follow_up, answer),
        ("score", ENGLISH, "Which past project prepared you for this work?", answer),
        ("score", ENGLISH, follow_up, answer),
        ("score", ENGLISH, "How would you choose what to do first?", answer),
        ("score", ENGLISH, follow_up, answer),
    ]


def test_voice_page_offers_done_and_listening_status() -> None:
    with TestClient(
        create_app(
            lambda: _browser_factory(lambda question, audio: None, lambda: b""),
            voice_session=_browser_factory,
        )
    ) as client:
        page = client.get("/")
        assert 'id="voice-form"' in page.text
        assert 'id="done"' in page.text
        assert 'id="listening"' in page.text
        assert 'src="/static/voice.js"' in page.text
        assert client.get("/static/voice.js").status_code == 200


def _browser_factory(
    play: Callable[[Question, bytes], None], record: Callable[[], bytes]
) -> Session:
    return Session(BrowserAnswers(record, []), BrowserQuestions(play), FakeLLM([]))


def test_browser_that_sends_no_answer_fails_closed_with_502() -> None:
    with TestClient(
        create_app(
            lambda: _browser_factory(lambda question, audio: None, lambda: b""),
            voice_session=_browser_factory,
            answer_timeout=0.02,
        )
    ) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        event = client.get(f"{path}/event", params={"after": 1})
        assert event.json()["phase"] == "failed"
        report = client.get(f"{path}/report")
        assert report.status_code == 502
        assert "Speech to text failed" in report.text
        assert "/5" not in report.text
        assert "I organised a book drive." not in report.text


@pytest.mark.parametrize("pcm", [b"", b"x", b"\x00\x01" * (16000 * 120 + 1)])
def test_browser_invalid_audio_stops_the_session_without_a_report(pcm: bytes) -> None:
    with TestClient(
        create_app(
            lambda: _browser_factory(lambda question, audio: None, lambda: b""),
            voice_session=_browser_factory,
        )
    ) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        client.get(f"{path}/event")
        failed = client.post(
            f"{path}/answer",
            params={"sequence": 1},
            content=pcm,
            headers={"Content-Type": "application/octet-stream"},
        )
        assert failed.status_code == 502
        assert "Speech to text failed" in failed.text
        report = client.get(f"{path}/report")
        assert report.status_code == 502
        assert "/5" not in report.text


def test_voice_tts_failure_names_the_adapter_and_shows_no_report() -> None:
    def factory(
        play: Callable[[Question, bytes], None], record: Callable[[], bytes]
    ) -> Session:
        return Session(BrowserAnswers(record, []), FailingTextToSpeech([]), FakeLLM([]))

    with TestClient(
        create_app(
            lambda: factory(lambda question, audio: None, lambda: b""),
            voice_session=factory,
        )
    ) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        assert client.get(f"{path}/event").json()["phase"] == "failed"
        report = client.get(f"{path}/report")
        assert report.status_code == 502
        assert "Text to speech failed" in report.text
        assert "/5" not in report.text


@pytest.mark.parametrize(
    ("llm", "answers"), [(FollowUpFailingLLM, 1), (ScoreFailingLLM, 6)]
)
def test_voice_llm_failure_drops_answers_and_partial_scores(
    llm: type[FakeLLM], answers: int
) -> None:
    def factory(
        play: Callable[[Question, bytes], None], record: Callable[[], bytes]
    ) -> Session:
        return Session(BrowserAnswers(record, []), BrowserQuestions(play), llm([]))

    with TestClient(
        create_app(
            lambda: factory(lambda question, audio: None, lambda: b""),
            voice_session=factory,
        )
    ) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        for sequence in range(1, answers + 1):
            assert (
                client.get(f"{path}/event", params={"after": sequence - 1}).json()[
                    "phase"
                ]
                == "ready"
            )
            assert (
                client.post(
                    f"{path}/answer", params={"sequence": sequence}, content=b"\x00\x01"
                ).status_code
                == 204
            )
        assert (
            client.get(f"{path}/event", params={"after": answers}).json()["phase"]
            == "failed"
        )
        report = client.get(f"{path}/report")
        assert report.status_code == 502
        assert "LLM failed" in report.text
        assert "/5" not in report.text
        assert "I organised a book drive." not in report.text


@pytest.mark.parametrize("adapter", [Adapter.SPEECH_TO_TEXT, Adapter.TEXT_TO_SPEECH])
def test_browser_recording_or_playback_failure_names_adapter_and_stops_session(
    adapter: Adapter,
) -> None:
    with TestClient(
        create_app(
            lambda: _browser_factory(lambda question, audio: None, lambda: b""),
            voice_session=_browser_factory,
        )
    ) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        client.get(f"{path}/event")
        failure = client.post(f"{path}/failure", json={"adapter": adapter})
        assert failure.status_code == 502
        assert f"{adapter.value} failed" in failure.text
        assert (
            client.get(f"{path}/event", params={"after": 1}).json()["phase"] == "failed"
        )
        report = client.get(f"{path}/report")
        assert report.status_code == 502
        assert "/5" not in report.text
        repeated = client.post(f"{path}/failure", json={"adapter": Adapter.LLM})
        assert repeated.status_code == 502
        assert f"{adapter.value} failed" in repeated.text
        assert (
            client.post(
                f"{path}/answer", params={"sequence": 1}, content=b"\x00\x01"
            ).status_code
            == 409
        )
