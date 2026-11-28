# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from fastapi.testclient import TestClient

from interview_coach.fakes import fake_session
from interview_coach.web import create_app
from tests.postings import ENGLISH


def test_posting_without_job_posting_field_shows_the_empty_posting_message() -> None:
    client = TestClient(create_app(lambda: fake_session([])))

    response = client.post("/report", data={})

    assert response.status_code == 422
    assert (
        "The job posting is empty. Paste the full text of the job posting."
        in response.text
    )


def test_report_page_shows_the_follow_up_its_answer_and_both_scores() -> None:
    client = TestClient(create_app(lambda: fake_session([])))

    response = client.post("/report", data={"job_posting": ENGLISH})

    assert response.status_code == 200
    assert (
        "You said: I enjoy coordinating public projects. Can you give an example?"
        in response.text
    )
    assert "I ran a reading club for twenty children every Saturday." in response.text
    assert "Relevance to the job posting: 3/5" in response.text
    assert "Relevance to the job posting: 4/5" in response.text
