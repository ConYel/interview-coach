# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
from collections.abc import Callable
from html import escape
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from interview_coach.browser_session import (
    MAX_ANSWER_SECONDS,
    PCM_SAMPLE_RATE,
    SILENCE_SECONDS,
    VoiceFactory,
    VoicePhase,
)
from interview_coach.posting_check import PostingRefused
from interview_coach.session import (
    Adapter,
    AdapterFailed,
    ExchangeRound,
    FailedItem,
    JobPosting,
    Report,
    ReportEntry,
    Score,
    Session,
)
from interview_coach.voice_web import _mount_voice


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


def _voice_page() -> str:
    phases = escape(
        json.dumps({phase.name: phase.value for phase in VoicePhase}), quote=True
    )
    adapters = escape(
        json.dumps({adapter.name: adapter.value for adapter in Adapter}), quote=True
    )
    return _page(
        "Interview Coach",
        f'''<form id="voice-form" method="post" action="/voice"
 data-silence="{SILENCE_SECONDS}" data-maximum="{MAX_ANSWER_SECONDS}"
 data-rate="{PCM_SAMPLE_RATE}" data-phases="{phases}" data-adapters="{adapters}">
<label for="posting">Paste a job posting</label><br>
<textarea id="posting" name="job_posting" rows="10" cols="40"></textarea><br>
<button id="start" type="submit">Start</button></form>
<p id="status" role="status" aria-live="polite">Ready.</p>
<h2 id="question"></h2><audio id="question-audio" controls hidden></audio>
<p id="listening" hidden>Listening...</p>
<button id="done" type="button" disabled>Done</button>
<script src="/static/voice.js" defer></script>''',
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


def _failure_response(failed: AdapterFailed) -> HTMLResponse:
    return HTMLResponse(
        _page("Interview Coach", f"<p>{escape(str(failed))}</p>"), status_code=502
    )


def _report_response(report: Report) -> HTMLResponse:
    return HTMLResponse(
        _page(
            "Report",
            "".join(_report_entry_html(entry) for entry in report.entries)
            + "".join(_failed_item_html(failed) for failed in report.failed),
        )
    )


def create_app(
    new_session: Callable[[], Session],
    voice_session: VoiceFactory | None = None,
    answer_timeout: float = 180.0,
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    if voice_session is not None:
        _mount_voice(
            app, voice_session, _report_response, _failure_response, answer_timeout
        )
        app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")))
        app.get("/", response_class=HTMLResponse)(_voice_page)
    else:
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
            return _failure_response(failed)
        return _report_response(report)

    return app
