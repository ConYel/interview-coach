# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from beartype.claw import beartype_package

# before any interview_coach import, else no type check
beartype_package("interview_coach")
