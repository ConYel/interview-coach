# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class AssessmentModel(StrEnum):
    SKYWORK = "Skywork/Skywork-Reward-V2-Qwen3-0.6B"


class Assessment(BaseModel, frozen=True):
    model_config = ConfigDict(extra="forbid")
    model: AssessmentModel = AssessmentModel.SKYWORK
    reward: float = Field(strict=True, allow_inf_nan=False)


class AssessmentRequest(BaseModel, frozen=True):
    model_config = ConfigDict(extra="forbid")
    job_posting: str = Field(min_length=1, max_length=20_000, strict=True)
    question: str = Field(min_length=1, max_length=2_000, strict=True)
    answer: str = Field(min_length=1, max_length=12_000, strict=True)


class AssessmentStatus(StrEnum):
    UNAVAILABLE = "unavailable"


class AssessmentUnavailable(Exception):
    pass


class AssessmentInputTooLong(Exception):
    pass
