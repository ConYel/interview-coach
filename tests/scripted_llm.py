# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from interview_coach.fakes import Calls, FakeLLM
from interview_coach.session import Answer, JobPosting, Question


class ScriptedFollowUpLLM(FakeLLM):
    def __init__(self, calls: Calls, follow_up_replies: tuple[str, ...]) -> None:
        super().__init__(calls)
        self.follow_up_replies = iter(follow_up_replies)

    def follow_up(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> str:
        self.calls.append(("follow_up", job_posting, question, answer))
        return next(self.follow_up_replies)


class ScriptedScoreLLM(FakeLLM):
    def __init__(self, calls: Calls, score_replies: tuple[str, ...]) -> None:
        super().__init__(calls)
        self.score_replies = iter(score_replies)

    def score(self, job_posting: JobPosting, question: Question, answer: Answer) -> str:
        self.calls.append(("score", job_posting, question, answer))
        return next(self.score_replies)
