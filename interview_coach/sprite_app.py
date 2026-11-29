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
from interview_coach.local_reward import LocalRewardScorer
from interview_coach.practice import ResilientLLM
from interview_coach.session import AdapterFailed, Session
from interview_coach.web import create_app

_DEEPGRAM = os.environ["DEEPGRAM_GATEWAY"]
_OPENROUTER = os.environ["OPENROUTER_GATEWAY"]
_LOCAL_SCORER = LocalRewardScorer(
    os.environ.get("LOCAL_SCORER_URL", "http://127.0.0.1:8090")
)
_MODELS = (
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "baidu/ernie-5.5-flash-preview:free",
)
_HOSTED = OpenRouterLLM(_OPENROUTER, _MODELS)


def _hosted_available() -> bool:
    try:
        _HOSTED.check_available()
    except AdapterFailed:
        return False
    return True


def _check_available() -> None:
    if _hosted_available() or _LOCAL_SCORER.check_available():
        return
    _HOSTED.check_available()


def _sprite_session(play: Play, record: Record) -> Session:
    return Session(
        DeepgramSpeechToText(_DEEPGRAM, record),
        DeepgramTextToSpeech(_DEEPGRAM, play),
        ResilientLLM(_HOSTED, available=_hosted_available()),
        secondary=_LOCAL_SCORER,
    )


app = create_app(
    lambda: fake_session([]),
    voice_session=_sprite_session,
    check_available=_check_available,
)
