# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from html import escape
from typing import Annotated

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from interview_coach.session import JobPosting, ReportEntry, Session


class StartSession(BaseModel):
    job_posting: str


def page(title: str, content: str) -> str:
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><main><h1>{title}</h1>
{content}</main></html>"""


def job_posting_page() -> str:
    return page(
        "Interview Coach",
        """<form method="post" action="/report">
<label for="posting">Paste a job posting</label><br>
<textarea id="posting" name="job_posting" rows="10" cols="40"></textarea><br>
<button type="submit">Start</button></form>""",
    )


def report_entry(entry: ReportEntry) -> str:
    marks = "".join(
        f"<dt>{mark.criterion.value}: {mark.value}/5</dt><dd>{escape(mark.reason)}</dd>"
        for mark in entry.score
    )
    return (
        f"<section><h2>{escape(entry.question)}</h2><p>{escape(entry.answer)}</p>"
        f"<dl>{marks}</dl></section>"
    )


def create_app(new_session: Callable[[], Session]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.get("/", response_class=HTMLResponse)(job_posting_page)

    @app.post("/report", response_class=HTMLResponse)
    def report_page(form: Annotated[StartSession, Form()]) -> str:
        report = new_session().start(JobPosting(form.job_posting))
        return page("Report", "".join(report_entry(entry) for entry in report.entries))

    return app
