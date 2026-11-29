# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json

import pytest
from fastapi.testclient import TestClient

from interview_coach.assessment import (
    Assessment,
    AssessmentStatus,
    AssessmentUnavailable,
)
from interview_coach.fakes import Calls, FakeLLM, FakeSpeechToText, FakeTextToSpeech
from interview_coach.practice import ResilientLLM
from interview_coach.session import (
    Adapter,
    AdapterFailed,
    Answer,
    ExchangeRound,
    FailedItem,
    JobPosting,
    Question,
    Session,
)
from interview_coach.web import create_app
from tests.failing_adapters import QuestionsFailingLLM, ScoreFailingLLM
from tests.postings import ENGLISH
from tests.scripted_llm import ScriptedScoreLLM


class LocalScorer:
    def __init__(self, unavailable: bool = False) -> None:
        self.unavailable = unavailable
        self.seen: list[tuple[JobPosting, Question, Answer]] = []

    def score(
        self, posting: JobPosting, question: Question, answer: Answer
    ) -> Assessment:
        self.seen.append((posting, question, answer))
        if self.unavailable:
            raise AssessmentUnavailable
        return Assessment(reward=3.125)


def _session(llm: FakeLLM | ResilientLLM, scorer: LocalScorer) -> Session:
    calls: Calls = []
    return Session(
        FakeSpeechToText(calls), FakeTextToSpeech(calls), llm, secondary=scorer
    )


@pytest.mark.parametrize("primary_fails", [False, True])
def test_secondary_assessment_stays_with_each_answer(primary_fails: bool) -> None:
    scorer = LocalScorer()
    llm = ScoreFailingLLM([]) if primary_fails else FakeLLM([])
    report = _session(llm, scorer).start(ENGLISH)
    assert len(report.entries) == 3
    rounds: list[ExchangeRound] = []
    for entry in report.entries:
        assert isinstance(entry.follow_up, ExchangeRound)
        rounds.extend((entry.main, entry.follow_up))
    assert len(scorer.seen) == 6
    for exchange_round, seen in zip(rounds, scorer.seen, strict=True):
        assert seen == (ENGLISH, exchange_round.question, exchange_round.answer)
        assert exchange_round.assessment == Assessment(reward=3.125)
        assert isinstance(exchange_round.score, FailedItem) is primary_fails


def test_unavailable_secondary_keeps_hosted_marks_and_transcripts() -> None:
    report = _session(FakeLLM([]), LocalScorer(unavailable=True)).start(ENGLISH)
    assert report.entries[0].main.assessment is AssessmentStatus.UNAVAILABLE
    assert not isinstance(report.entries[0].main.score, FailedItem)
    assert report.entries[0].main.answer


def test_malformed_hosted_scores_keep_secondary_assessment() -> None:
    llm = ScriptedScoreLLM([], tuple("not json" for _ in range(12)))
    report = _session(llm, LocalScorer()).start(ENGLISH)
    assert isinstance(report.entries[0].main.score, FailedItem)
    assert report.entries[0].main.assessment == Assessment(reward=3.125)


def test_report_keeps_secondary_separate_from_rubric_and_printable() -> None:
    response = TestClient(
        create_app(lambda: _session(ScoreFailingLLM([]), LocalScorer()))
    ).post("/report", data={"job_posting": ENGLISH})
    assert response.status_code == 200
    page = response.text
    assert page.count("Experimental local assessment") == 6
    assert page.count("Raw reward: 3.125") == 6
    assert "not a score out of 5" in page
    assert "Skywork-Reward-V2-Qwen3-0.6B" in page
    assert "hosted scoring unavailable" in page
    assert "/5" not in page
    assert "window.print()" in page
    assert "I enjoy coordinating public projects." in page


def test_report_explains_secondary_unavailability_without_hiding_hosted_marks() -> None:
    page = (
        TestClient(
            create_app(lambda: _session(FakeLLM([]), LocalScorer(unavailable=True)))
        )
        .post("/report", data={"job_posting": ENGLISH})
        .text
    )
    assert "Local assessment unavailable" in page
    assert page.count("/5") == 24


def test_failed_questions_switch_to_labelled_fixed_practice_without_more_calls() -> (
    None
):
    calls: Calls = []
    llm = ResilientLLM(QuestionsFailingLLM(calls))
    report = _session(llm, LocalScorer()).start(ENGLISH)
    assert len(report.entries) == 3
    assert all("General practice" in entry.main.question for entry in report.entries)
    assert all(isinstance(entry.main.score, FailedItem) for entry in report.entries)
    assert calls == [("questions", ENGLISH)]


def test_known_unavailable_primary_never_requests_a_completion() -> None:
    calls: Calls = []
    llm = ResilientLLM(FakeLLM(calls), available=False)
    report = _session(llm, LocalScorer()).start(ENGLISH)
    assert len(report.entries) == 3
    assert calls == []


def test_resilient_primary_preserves_working_generated_questions() -> None:
    llm = ResilientLLM(FakeLLM([]))
    assert (
        json.loads(llm.questions(ENGLISH))["questions"][0]
        == "Why do you want this role?"
    )


def test_secondary_does_not_hide_a_non_llm_adapter_failure() -> None:
    class WrongAdapter(FakeLLM):
        def score(self, posting: JobPosting, question: Question, answer: Answer) -> str:
            raise AdapterFailed(Adapter.SPEECH_TO_TEXT)

    with pytest.raises(AdapterFailed) as failed:
        _session(WrongAdapter([]), LocalScorer()).start(ENGLISH)
    assert failed.value.adapter is Adapter.SPEECH_TO_TEXT
