# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

from interview_coach.browser_session import Play, Record
from interview_coach.fakes import FakeLLM, fake_session
from interview_coach.session import Session
from interview_coach.voice import SocketSpeechToText, SocketTextToSpeech
from interview_coach.web import create_app


def _local_voice_session(play: Play, record: Record) -> Session:
    return Session(
        SocketSpeechToText(Path("/voice/stt.sock"), record),
        SocketTextToSpeech(Path("/voice/tts.sock"), play),
        FakeLLM([]),
    )


app = create_app(lambda: fake_session([]), voice_session=_local_voice_session)
