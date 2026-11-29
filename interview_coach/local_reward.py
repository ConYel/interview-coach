# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass

from pydantic import ValidationError

from interview_coach.assessment import (
    Assessment,
    AssessmentRequest,
    AssessmentUnavailable,
)
from interview_coach.session import Answer, JobPosting, Question

log = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class LocalRewardScorer:
    url: str
    timeout: float = 20.0

    def score(
        self, job_posting: JobPosting, question: Question, answer: Answer
    ) -> Assessment:
        try:
            body = AssessmentRequest(
                job_posting=job_posting, question=question, answer=answer
            ).model_dump_json()
        except ValidationError as error:
            raise AssessmentUnavailable from error
        request = urllib.request.Request(
            f"{self.url}/score",
            data=body.encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return Assessment.model_validate_json(response.read())
        except urllib.error.HTTPError as error:
            error.close()
            log.warning("Local assessment: HTTP %d", error.code)
            raise AssessmentUnavailable from error
        except (OSError, ValueError, ValidationError) as error:
            log.warning("Local assessment: %s", type(error).__name__)
            raise AssessmentUnavailable from error

    def check_available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=3) as response:
                return bool(json.loads(response.read()).get("ready") is True)
        except urllib.error.HTTPError as error:
            error.close()
            return False
        except OSError, ValueError:
            return False
