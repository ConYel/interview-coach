# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from html import escape
from typing import Annotated, Literal

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from interview_coach.posting_check import PostingRefused
from interview_coach.session import ExchangeRound, JobPosting, ReportEntry, Session


class StartSession(BaseModel):
    # FastAPI: empty field = missing, own 422; posting check must refuse it
    job_posting: str = ""


def _page(title: str, content: str) -> str:
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><main><h1>{title}</h1>
{content}</main></html>"""


def _job_posting_page() -> str:
    return _page(
        "Interview Coach",
        """<form method="post" action="/report">
<label for="posting">Paste a job posting</label><br>
<textarea id="posting" name="job_posting" rows="10" cols="40"></textarea><br>
<button type="submit">Start</button></form>""",
    )


def _exchange_round_html(
    heading: Literal["h2", "h3"], exchange_round: ExchangeRound
) -> str:
    marks = "".join(
        f"<dt>{mark.criterion.value}: {mark.value}/5</dt><dd>{escape(mark.reason)}</dd>"
        for mark in exchange_round.score
    )
    return (
        f"<{heading}>{escape(exchange_round.question)}</{heading}>"
        f"<p>{escape(exchange_round.answer)}</p><dl>{marks}</dl>"
    )


def _report_entry_html(entry: ReportEntry) -> str:
    return (
        f"<section>{_exchange_round_html('h2', entry.main)}"
        f"{_exchange_round_html('h3', entry.follow_up)}</section>"
    )


def create_app(new_session: Callable[[], Session]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.get("/", response_class=HTMLResponse)(_job_posting_page)

    @app.post("/report", response_class=HTMLResponse)
    def report_page(form: Annotated[StartSession, Form()]) -> HTMLResponse:
        try:
            report = new_session().start(JobPosting(form.job_posting))
        except PostingRefused as refused:
            return HTMLResponse(
                _page("Interview Coach", f"<p>{escape(str(refused))}</p>"),
                status_code=422,
            )
        return HTMLResponse(
            _page(
                "Report", "".join(_report_entry_html(entry) for entry in report.entries)
            )
        )

    return app
