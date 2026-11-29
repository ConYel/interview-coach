# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from interview_coach.browser_session import (
    MAX_ANSWER_BYTES,
    VoiceEvent,
    VoiceFactory,
    _BrowserSession,
)
from interview_coach.posting_check import PostingRefused, _check_posting
from interview_coach.session import Adapter, AdapterFailed, JobPosting, Report


class _Started(BaseModel, frozen=True):
    url: str


class _BrowserFailure(BaseModel, frozen=True):
    adapter: Adapter


class _VoiceForm(BaseModel):
    job_posting: str = ""


def _mount_voice(
    app: FastAPI,
    factory: VoiceFactory,
    render: Callable[[Report], HTMLResponse],
    failure: Callable[[AdapterFailed], HTMLResponse],
    answer_timeout: float,
    check_available: Callable[[], None] | None = None,
) -> None:
    current: _BrowserSession | None = None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if current is not None:
                current._close()

    app.router.lifespan_context = lifespan

    def _session(identifier: UUID) -> _BrowserSession:
        if current is None or current.id != identifier:
            raise HTTPException(404, "Session not found.")
        return current

    def _available() -> None:
        if check_available is not None:
            try:
                check_available()
            except AdapterFailed as failed:
                raise HTTPException(503, str(failed)) from failed

    @app.get("/voice/availability", status_code=204)
    def availability() -> Response:
        _available()
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/voice", status_code=201)
    def start_voice(form: Annotated[_VoiceForm, Form()]) -> _Started:
        nonlocal current
        posting = JobPosting(form.job_posting)
        try:
            _check_posting(posting)
        except PostingRefused as refused:
            raise HTTPException(422, str(refused)) from refused
        _available()
        if current is not None:
            current._close()
        current = _BrowserSession(factory, posting, answer_timeout)
        return _Started(url=f"/voice/{current.id}")

    @app.get("/voice/{identifier}/event")
    def voice_event(
        identifier: UUID, after: Annotated[int, Query(ge=0)] = 0
    ) -> VoiceEvent:
        return _session(identifier)._event(after)

    @app.get("/voice/{identifier}/audio")
    def voice_audio(
        identifier: UUID, sequence: Annotated[int, Query(gt=0)]
    ) -> Response:
        return Response(
            _session(identifier)._question_audio(sequence),
            media_type="audio/wav",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/voice/{identifier}/answer", status_code=204)
    async def voice_answer(
        identifier: UUID, sequence: Annotated[int, Query(gt=0)], request: Request
    ) -> Response:
        session = _session(identifier)
        pcm = bytearray()
        try:
            async for chunk in request.stream():
                if len(pcm) + len(chunk) > MAX_ANSWER_BYTES:
                    session._answer(sequence, b"")
                pcm.extend(chunk)
            session._answer(sequence, bytes(pcm))
        except AdapterFailed as failed:
            return failure(failed)
        return Response(status_code=204)

    @app.post("/voice/{identifier}/failure", response_class=HTMLResponse)
    def voice_failure(identifier: UUID, failed: _BrowserFailure) -> HTMLResponse:
        return failure(_session(identifier)._abort(failed.adapter))

    @app.get("/voice/{identifier}/report", response_class=HTMLResponse)
    def voice_report(identifier: UUID) -> HTMLResponse:
        try:
            report = _session(identifier)._result()
        except AdapterFailed as failed:
            return failure(failed)
        return render(report)
