# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from interview_coach.assessment import Assessment, AssessmentUnavailable
from interview_coach.local_reward import LocalRewardScorer
from interview_coach.session import Answer, JobPosting, Question


@contextmanager
def _scorer(status: int, reply: bytes) -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.do_GET()

        def do_GET(self) -> None:
            self.send_response(status)
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _score(url: str, answer: str = "I fixed it.") -> Assessment:
    return LocalRewardScorer(url).score(
        JobPosting("Rust job"), Question("Why?"), Answer(answer)
    )


def test_local_reward_is_returned() -> None:
    with _scorer(200, json.dumps({"reward": 1.5}).encode()) as url:
        assert _score(url).reward == 1.5


@pytest.mark.parametrize(
    ("status", "reply"),
    [
        (500, b"{}"),
        (422, b"{}"),
        (200, b"not json"),
        (200, b'{"reward": "high"}'),
        (200, b'{"reward": NaN}'),
        (200, b'{"reward": 1, "extra": 2}'),
    ],
)
def test_local_reward_fails_closed(status: int, reply: bytes) -> None:
    with _scorer(status, reply) as url, pytest.raises(AssessmentUnavailable):
        _score(url)


def test_local_reward_fails_closed_when_nothing_listens() -> None:
    with pytest.raises(AssessmentUnavailable):
        _score("http://127.0.0.1:1")


def test_oversized_answer_is_refused_before_any_request() -> None:
    with pytest.raises(AssessmentUnavailable):
        _score("http://127.0.0.1:1", "x" * 12_001)


@pytest.mark.parametrize(
    ("status", "reply", "ready"),
    [
        (200, b'{"ready": true}', True),
        (200, b'{"ready": false}', False),
        (503, b"{}", False),
        (200, b"nope", False),
    ],
)
def test_health_is_true_only_when_ready(status: int, reply: bytes, ready: bool) -> None:
    with _scorer(status, reply) as url:
        assert LocalRewardScorer(url).check_available() is ready
