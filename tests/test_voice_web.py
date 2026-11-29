# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from threading import Event

import anyio
import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Scope

from interview_coach.browser_session import MAX_ANSWER_BYTES
from interview_coach.fakes import Calls, FakeLLM
from interview_coach.session import Adapter, AdapterFailed, Answer, Question, Session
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
        assert 'src="/static/voice.js?v=' in page.text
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


def test_answer_for_another_question_is_refused_and_the_real_one_still_counts() -> None:
    with TestClient(
        create_app(
            lambda: _browser_factory(lambda question, audio: None, lambda: b""),
            voice_session=_browser_factory,
        )
    ) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        assert client.get(f"{path}/event").json()["sequence"] == 1
        for sequence in (2, 3):
            stale = client.post(
                f"{path}/answer", params={"sequence": sequence}, content=b"\x00\x01"
            )
            assert stale.status_code == 409
            assert (
                client.get(f"{path}/audio", params={"sequence": sequence}).status_code
                == 409
            )
        assert (
            client.post(
                f"{path}/answer", params={"sequence": 1}, content=b"\x00\x01"
            ).status_code
            == 204
        )
        assert client.get(f"{path}/event", params={"after": 1}).json()["sequence"] == 2


def test_new_start_closes_the_previous_browser_session() -> None:
    plays: list[Callable[[Question, bytes], None]] = []

    def factory(
        play: Callable[[Question, bytes], None], record: Callable[[], bytes]
    ) -> Session:
        plays.append(play)
        return _browser_factory(play, record)

    with TestClient(
        create_app(
            lambda: factory(lambda question, audio: None, lambda: b""),
            voice_session=factory,
            answer_timeout=30.0,
        )
    ) as client:
        old = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        assert client.get(f"{old}/event").json()["phase"] == "ready"
        new = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        assert new != old
        assert client.get(f"{old}/event").status_code == 404
        assert (
            client.post(
                f"{old}/answer", params={"sequence": 1}, content=b"\x00\x01"
            ).status_code
            == 404
        )
        with pytest.raises(AdapterFailed) as failed:
            plays[0](Question("Why this role?"), _wav())
        assert failed.value.adapter is Adapter.TEXT_TO_SPEECH
        assert client.get(f"{new}/event").json()["phase"] == "ready"


def _answer_scope(app: object, path: str) -> Scope:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": f"{path}/answer",
        "raw_path": f"{path}/answer".encode(),
        "query_string": b"sequence=1",
        "root_path": "",
        "headers": [(b"content-type", b"application/octet-stream")],
        "client": ("127.0.0.1", 1),
        "server": ("testserver", 80),
        "app": app,
    }


def test_oversized_upload_is_refused_before_the_body_is_read() -> None:
    chunk = b"\x00\x01" * 32_768
    limit = 2 * MAX_ANSWER_BYTES // len(chunk)
    app = create_app(
        lambda: _browser_factory(lambda question, audio: None, lambda: b""),
        voice_session=_browser_factory,
    )
    with TestClient(app) as client:
        path = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
        client.get(f"{path}/event")
        sent = 0
        messages: list[Message] = []

        async def receive() -> Message:
            nonlocal sent
            sent += 1
            return {"type": "http.request", "body": chunk, "more_body": sent < limit}

        async def send(message: Message) -> None:
            messages.append(message)

        anyio.run(app, _answer_scope(app, path), receive, send)
    assert messages[0]["status"] == 502
    assert sent * len(chunk) <= MAX_ANSWER_BYTES + len(chunk)


def test_upload_to_a_session_replaced_mid_request_is_refused() -> None:
    hold = Event()

    def factory(
        play: Callable[[Question, bytes], None], record: Callable[[], bytes]
    ) -> Session:
        def held() -> bytes:
            hold.wait(5)
            return record()

        return _browser_factory(play, held)

    app = create_app(
        lambda: factory(lambda question, audio: None, lambda: b""),
        voice_session=factory,
        answer_timeout=30.0,
    )
    try:
        with TestClient(app) as client:
            old = client.post("/voice", data={"job_posting": ENGLISH}).json()["url"]
            assert client.get(f"{old}/event").json()["phase"] == "ready"
            messages: list[Message] = []

            async def receive() -> Message:
                client.post("/voice", data={"job_posting": ENGLISH})
                return {"type": "http.request", "body": b"\x00\x01", "more_body": False}

            async def send(message: Message) -> None:
                messages.append(message)

            anyio.run(app, _answer_scope(app, old), receive, send)
    finally:
        hold.set()
    assert messages[0]["status"] == 409
