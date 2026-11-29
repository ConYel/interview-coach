# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
from collections.abc import Callable
from enum import StrEnum
from hashlib import sha256
from html import escape
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from interview_coach.assessment import Assessment, AssessmentStatus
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
    Criterion,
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


def _asset_url(name: str) -> str:
    content = Path(__file__).with_name("static").joinpath(name).read_bytes()
    return f"/static/{name}?v={sha256(content).hexdigest()[:12]}"


def _page(title: str, content: str) -> str:
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="{_asset_url("coach.css")}">
<body><main><h1>{title}</h1>
{content}</main>
<footer><div id="plankton-canvas"></div>
<p>Interview Coach on a Fly.io Sprite, speech by Deepgram, questions by OpenRouter or a built-in practice set</p>
<p class="made-by">Made by <img src="/static/logo.jpg" alt="Company logo" width="28" height="28"></p>
</footer><script src="{_asset_url("plankton.js")}" defer></script></body></html>"""


class _Band(StrEnum):
    LOW = "low"
    MID = "mid"
    HIGH = "high"


def _band(value: int) -> _Band:
    if value <= 2:
        return _Band.LOW
    if value == 3:
        return _Band.MID
    return _Band.HIGH


def _rounds(report: Report) -> list[ExchangeRound]:
    rounds = [entry.main for entry in report.entries]
    rounds += [
        entry.follow_up
        for entry in report.entries
        if isinstance(entry.follow_up, ExchangeRound)
    ]
    return rounds


def _summary_html(report: Report) -> str:
    marks = [
        mark
        for exchange_round in _rounds(report)
        if not isinstance(exchange_round.score, FailedItem)
        for mark in exchange_round.score
    ]
    if not marks:
        return f'<div class="card summary">{_PRINT}</div>'
    average = sum(mark.value for mark in marks) / len(marks)
    by_criterion = {
        criterion: [mark.value for mark in marks if mark.criterion is criterion]
        for criterion in Criterion
    }
    weakest, values = min(
        ((c, v) for c, v in by_criterion.items() if v),
        key=lambda item: sum(item[1]) / len(item[1]),
    )
    return (
        f'<div class="card summary"><p class="average">Average {average:.1f} out of 5'
        f"</p><p>Work on: {weakest.value} ({sum(values) / len(values):.1f})</p>"
        f"{_PRINT}</div>"
    )


_PRINT = (
    '<button class="print" type="button" onclick="window.print()">'
    "Print or save as PDF</button>"
)


def _assessment_html(assessment: Assessment | AssessmentStatus | None) -> str:
    if assessment is None:
        return ""
    if isinstance(assessment, AssessmentStatus):
        return '<p class="assessment">Local assessment unavailable.</p>'
    return (
        '<div class="assessment"><p><strong>Experimental local assessment</strong>'
        f" ({assessment.model.value})</p><p>Raw reward: {assessment.reward:.3f}</p>"
        '<p class="hint">Higher means a stronger answer to this question. '
        "Uncalibrated, not a score out of 5.</p></div>"
    )


def _job_posting_page() -> str:
    return _page(
        "Interview Coach",
        """<form method="post" action="/report">
<label for="posting">Paste a job posting (at least 150 words)</label><br>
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
        f'''<p class="eyebrow">YOUR NEXT INTERVIEW, REHEARSED</p>
<p class="intro">Practice out loud. Leave with a clearer answer.</p>
<ol class="journey"><li>Paste a posting</li><li>Talk it through</li><li>Get your report</li></ol>
<form id="voice-form" class="card" method="post" action="/voice"
 data-silence="{SILENCE_SECONDS}" data-maximum="{MAX_ANSWER_SECONDS}"
 data-rate="{PCM_SAMPLE_RATE}" data-phases="{phases}" data-adapters="{adapters}">
<label for="posting">Paste a job posting (at least 150 words)</label><br>
<textarea id="posting" name="job_posting" rows="10" cols="40" aria-describedby="word-count privacy-note"></textarea>
<p id="word-count" class="hint" aria-live="polite">0 words · minimum 150</p>
<p id="privacy-note" class="hint">Use public postings and invented answers only. Free AI providers may retain your content.</p>
<div class="actions"><button id="start" type="submit" disabled>Start interview</button>
<button id="sample" class="secondary" type="button">Try a sample posting</button></div></form>
<div id="interview" class="card interview" hidden>
<p class="eyebrow">YOUR PRACTICE SESSION</p>
<p id="status" role="status" aria-live="polite">Ready.</p>
<h2 id="question"></h2><audio id="question-audio" controls hidden></audio>
<p id="listening" hidden>Listening to you...</p>
<button id="done" type="button" disabled>Finish answer</button></div>
<script src="{_asset_url("voice.js")}" defer></script>''',
    )


def _score_html(score: Score | FailedItem) -> str:
    if isinstance(score, FailedItem):
        return _failed_item_html(score)
    marks = "".join(
        f'<div class="mark {_band(mark.value)}"><dt><span>{mark.criterion.value}'
        f"</span><span>{mark.value}/5</span></dt>"
        f'<div class="bar"><span style="width:{mark.value * 20}%"></span></div>'
        f"<dd>{escape(mark.reason)}</dd></div>"
        for mark in score
    )
    return f"<dl>{marks}</dl>"


def _exchange_round_html(
    heading: Literal["h2", "h3"], exchange_round: ExchangeRound
) -> str:
    return (
        f"<{heading}>{escape(exchange_round.question)}</{heading}>"
        f'<p class="answer">{escape(exchange_round.answer)}</p>'
        f"{_score_html(exchange_round.score)}"
        f"{_assessment_html(exchange_round.assessment)}"
    )


def _failed_item_html(failed: FailedItem) -> str:
    return f"<p>{failed.kind.value.capitalize()} failed: {escape(failed.message)}</p>"


def _follow_up_html(follow_up: ExchangeRound | FailedItem) -> str:
    if isinstance(follow_up, FailedItem):
        return _failed_item_html(follow_up)
    return f'<div class="follow-up">{_exchange_round_html("h3", follow_up)}</div>'


def _report_entry_html(entry: ReportEntry) -> str:
    return (
        f"<section>{_exchange_round_html('h2', entry.main)}"
        f"{_follow_up_html(entry.follow_up)}</section>"
    )


def _failure_response(failed: AdapterFailed) -> HTMLResponse:
    return HTMLResponse(
        _page(
            "Interview Coach",
            f"<p>{escape(str(failed))}</p>"
            '<p><a class="restart" href="/">Start another interview</a></p>',
        ),
        status_code=502,
    )


def _report_response(report: Report) -> HTMLResponse:
    return HTMLResponse(
        _page(
            "Report",
            _summary_html(report)
            + '<p><a class="restart" href="/">Start another interview</a></p>'
            + "".join(_report_entry_html(entry) for entry in report.entries)
            + "".join(_failed_item_html(failed) for failed in report.failed),
        )
    )


def create_app(
    new_session: Callable[[], Session],
    voice_session: VoiceFactory | None = None,
    answer_timeout: float = 180.0,
    check_available: Callable[[], None] | None = None,
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")))
    if voice_session is not None:
        _mount_voice(
            app,
            voice_session,
            _report_response,
            _failure_response,
            answer_timeout,
            check_available,
        )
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
