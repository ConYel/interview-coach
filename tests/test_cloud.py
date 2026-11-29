# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import io
import json
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

import pytest

from interview_coach.cloud import (
    DeepgramSpeechToText,
    DeepgramTextToSpeech,
    OpenRouterLLM,
)
from interview_coach.session import (
    Adapter,
    AdapterFailed,
    Answer,
    Criterion,
    DailyQuotaExhausted,
    JobPosting,
    LLMBusy,
    NothingHeard,
    Question,
)
from tests.postings import ENGLISH

type Seen = list[tuple[str, bytes]]


@contextmanager
def _gateway(
    status: int, reply: bytes, hang: Event | None = None
) -> Iterator[tuple[str, Seen]]:
    seen: Seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            seen.append((self.path, self.rfile.read(length)))
            if hang is not None:
                hang.wait(5)
            self.send_response(status)
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def do_GET(self) -> None:
            self.do_POST()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", seen
    finally:
        if hang is not None:
            hang.set()
        server.shutdown()
        server.server_close()


def _transcript(text: str) -> bytes:
    return json.dumps(
        {"results": {"channels": [{"alternatives": [{"transcript": text}]}]}}
    ).encode()


def _completion(content: str) -> bytes:
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


def test_deepgram_speaks_the_question_as_a_playable_wav() -> None:
    heard: list[tuple[Question, bytes]] = []
    pcm = b"\x01\x02" * 2400
    with _gateway(200, pcm) as (url, seen):
        DeepgramTextToSpeech(url, lambda q, audio: heard.append((q, audio))).speak(
            Question("Why this role?")
        )

    path, body = seen[0]
    assert path.startswith("/v1/speak?") and "container=none" in path
    assert json.loads(body) == {"text": "Why this role?"}
    [(question, audio)] = heard
    assert question == "Why this role?"
    with wave.open(io.BytesIO(audio)) as recording:
        assert recording.getframerate() == 24_000
        assert recording.readframes(recording.getnframes()) == pcm


@pytest.mark.parametrize("reply", [b"", b"\x01"])
def test_deepgram_rejects_empty_or_odd_audio(reply: bytes) -> None:
    with _gateway(200, reply) as (url, _), pytest.raises(AdapterFailed) as failed:
        DeepgramTextToSpeech(url, lambda q, audio: None).speak(Question("Why?"))
    assert failed.value.adapter is Adapter.TEXT_TO_SPEECH


def test_deepgram_transcribes_the_recorded_pcm() -> None:
    pcm = b"\x00\x01" * 160
    with _gateway(200, _transcript(" I ran a book drive. ")) as (url, seen):
        answer = DeepgramSpeechToText(url, lambda: pcm).next_answer()

    assert answer == "I ran a book drive."
    path, body = seen[0]
    assert "sample_rate=16000" in path and "encoding=linear16" in path
    assert body == pcm


@pytest.mark.parametrize("reply", [b"not json", b'{"results": {"channels": []}}'])
def test_deepgram_rejects_malformed_transcripts(reply: bytes) -> None:
    with _gateway(200, reply) as (url, _), pytest.raises(AdapterFailed) as failed:
        DeepgramSpeechToText(url, lambda: b"\x00\x00").next_answer()
    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT


def test_deepgram_blank_transcript_means_nothing_heard() -> None:
    with _gateway(200, _transcript("  ")) as (url, _), pytest.raises(NothingHeard):
        DeepgramSpeechToText(url, lambda: b"\x00\x00").next_answer()


def test_openrouter_returns_the_reply_without_a_code_fence() -> None:
    fenced = '```json\n{"follow_up": "Which tool?"}\n```'
    with _gateway(200, _completion(fenced)) as (url, seen):
        reply = OpenRouterLLM(url, ("a:free", "b:free")).follow_up(
            JobPosting(ENGLISH), Question("Why?"), Answer("I like it.")
        )

    assert json.loads(reply) == {"follow_up": "Which tool?"}
    path, body = seen[0]
    assert path == "/v1/chat/completions"
    request = json.loads(body)
    assert request["models"] == ["a:free", "b:free"]
    assert "I like it." in request["messages"][-1]["content"]
    prompt = request["messages"][-1]["content"]
    assert "politely ask the candidate to answer it directly" in prompt
    assert "Do not assume they are joking" in prompt


def test_openrouter_rejects_a_reply_without_choices() -> None:
    with (
        _gateway(200, b'{"choices": []}') as (url, _),
        pytest.raises(AdapterFailed) as failed,
    ):
        OpenRouterLLM(url, ("a:free",)).questions(JobPosting(ENGLISH))
    assert failed.value.adapter is Adapter.LLM


@pytest.mark.parametrize("status", [402, 404, 429, 500])
def test_every_cloud_adapter_fails_closed_on_http_errors(status: int) -> None:
    with _gateway(status, b"{}") as (url, _):
        for adapter, call in (
            (
                Adapter.LLM,
                lambda: OpenRouterLLM(url, ("a",)).questions(JobPosting(ENGLISH)),
            ),
            (
                Adapter.TEXT_TO_SPEECH,
                lambda: DeepgramTextToSpeech(url, lambda q, a: None).speak(
                    Question("Why?")
                ),
            ),
            (
                Adapter.SPEECH_TO_TEXT,
                lambda: DeepgramSpeechToText(url, lambda: b"\0\0").next_answer(),
            ),
        ):
            with pytest.raises(AdapterFailed) as failed:
                call()
            assert failed.value.adapter is adapter


def test_cloud_adapter_times_out_when_the_gateway_never_replies() -> None:
    with (
        _gateway(200, b"{}", hang=Event()) as (url, _),
        pytest.raises(AdapterFailed) as failed,
    ):
        OpenRouterLLM(url, ("a",), timeout=0.2).questions(JobPosting(ENGLISH))
    assert failed.value.adapter is Adapter.LLM


def test_cloud_adapter_fails_closed_when_nothing_listens() -> None:
    with pytest.raises(AdapterFailed) as failed:
        DeepgramSpeechToText("http://127.0.0.1:1", lambda: b"\0\0").next_answer()
    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT


def test_openrouter_score_prompt_names_every_rubric_criterion() -> None:
    with _gateway(200, _completion("{}")) as (url, seen):
        OpenRouterLLM(url, ("a",)).score(
            JobPosting(ENGLISH), Question("Why?"), Answer("Yes.")
        )

    prompt = json.loads(seen[0][1])["messages"][-1]["content"]
    assert all(criterion.value in prompt for criterion in Criterion)


@pytest.mark.parametrize("remaining", [0, 1, 50])
def test_quota_preflight_never_requests_a_completion(remaining: int) -> None:
    reply = json.dumps(
        {"data": {"free_model_daily_requests": {"remaining": remaining}}}
    ).encode()
    with _gateway(200, reply) as (url, seen):
        llm = OpenRouterLLM(url, ("a:free",))
        if remaining == 0:
            with pytest.raises(DailyQuotaExhausted, match="allowance is used up"):
                llm.check_available()
        else:
            llm.check_available()
    assert seen == [("/v1/key", b"")]


@pytest.mark.parametrize("reply", [b"{}", b"not json", b'{"data": null}'])
def test_quota_preflight_fails_closed_on_unreadable_state(reply: bytes) -> None:
    with _gateway(200, reply) as (url, _), pytest.raises(AdapterFailed):
        OpenRouterLLM(url, ("a:free",)).check_available()


def test_provider_429_does_not_claim_the_daily_quota_is_exhausted() -> None:
    with _gateway(429, b"{}") as (url, _), pytest.raises(LLMBusy) as failed:
        OpenRouterLLM(url, ("a:free",)).questions(JobPosting(ENGLISH))
    assert "rate-limiting" in str(failed.value)
    assert "allowance is used up" not in str(failed.value)
