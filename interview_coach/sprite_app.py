# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import os

from interview_coach.browser_session import Play, Record
from interview_coach.cloud import (
    DeepgramSpeechToText,
    DeepgramTextToSpeech,
    OpenRouterLLM,
)
from interview_coach.fakes import fake_session
from interview_coach.session import Session
from interview_coach.web import create_app

_DEEPGRAM = os.environ["DEEPGRAM_GATEWAY"]
_OPENROUTER = os.environ["OPENROUTER_GATEWAY"]
_MODELS = (
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "baidu/ernie-5.5-flash-preview:free",
)


def _sprite_session(play: Play, record: Record) -> Session:
    return Session(
        DeepgramSpeechToText(_DEEPGRAM, record),
        DeepgramTextToSpeech(_DEEPGRAM, play),
        OpenRouterLLM(_OPENROUTER, _MODELS),
    )


app = create_app(lambda: fake_session([]), voice_session=_sprite_session)
