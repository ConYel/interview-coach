# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from html import escape
from typing import Annotated, Literal

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from interview_coach.posting_check import PostingRefused
from interview_coach.session import (
    AdapterFailed,
    ExchangeRound,
    FailedItem,
    JobPosting,
    ReportEntry,
    Score,
    Session,
)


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


def _score_html(score: Score | FailedItem) -> str:
    if isinstance(score, FailedItem):
        return _failed_item_html(score)
    marks = "".join(
        f"<dt>{mark.criterion.value}: {mark.value}/5</dt><dd>{escape(mark.reason)}</dd>"
        for mark in score
    )
    return f"<dl>{marks}</dl>"


def _exchange_round_html(
    heading: Literal["h2", "h3"], exchange_round: ExchangeRound
) -> str:
    return (
        f"<{heading}>{escape(exchange_round.question)}</{heading}>"
        f"<p>{escape(exchange_round.answer)}</p>{_score_html(exchange_round.score)}"
    )


def _failed_item_html(failed: FailedItem) -> str:
    return f"<p>{failed.kind.value.capitalize()} failed: {escape(failed.message)}</p>"


def _follow_up_html(follow_up: ExchangeRound | FailedItem) -> str:
    if isinstance(follow_up, FailedItem):
        return _failed_item_html(follow_up)
    return _exchange_round_html("h3", follow_up)


def _report_entry_html(entry: ReportEntry) -> str:
    return (
        f"<section>{_exchange_round_html('h2', entry.main)}"
        f"{_follow_up_html(entry.follow_up)}</section>"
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
        except AdapterFailed as failed:
            return HTMLResponse(
                _page("Interview Coach", f"<p>{escape(str(failed))}</p>"),
                status_code=502,
            )
        return HTMLResponse(
            _page(
                "Report",
                "".join(_report_entry_html(entry) for entry in report.entries)
                + "".join(_failed_item_html(failed) for failed in report.failed),
            )
        )

    return app
