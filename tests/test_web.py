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
