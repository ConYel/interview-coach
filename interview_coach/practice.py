# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
from collections.abc import Callable
from dataclasses import dataclass

from interview_coach.session import (
    LLM,
    Adapter,
    AdapterFailed,
    Answer,
    JobPosting,
    Question,
)

_PRACTICE_QUESTIONS = (
    "General practice: Which experience best prepares you for the role in this posting?",
    "General practice: Tell me about a difficult problem you solved. What did you personally do?",
    "General practice: Describe a disagreement with a teammate and how you handled it.",
)
_PRACTICE_FOLLOW_UP = (
    "General practice follow-up: Give a specific example, your personal action, "
    "and the outcome. Connect it to the question if you have not yet answered it."
)


@dataclass
class ResilientLLM:
    primary: LLM
    available: bool = True

    def _try(self, call: Callable[[], str]) -> str | None:
        if not self.available:
            return None
        try:
            return call()
        except AdapterFailed as failed:
            if failed.adapter is not Adapter.LLM:
                raise
            self.available = False
            return None

    def questions(self, job_posting: JobPosting) -> str:
        reply = self._try(lambda: self.primary.questions(job_posting))
        if reply is not None:
            return reply
        return json.dumps({"questions": _PRACTICE_QUESTIONS})

    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> str:
        reply = self._try(lambda: self.primary.follow_up(job_posting, question, answer))
        if reply is not None:
            return reply
        return json.dumps({"follow_up": _PRACTICE_FOLLOW_UP})

    def score(self, job_posting: JobPosting, question: Question, answer: Answer) -> str:
        reply = self._try(lambda: self.primary.score(job_posting, question, answer))
        if reply is None:
            raise AdapterFailed(Adapter.LLM)
        return reply
