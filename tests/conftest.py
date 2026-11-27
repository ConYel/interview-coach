# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from beartype.claw import beartype_package

# Must run before any test module imports interview_coach, so every call made
# by the test suite checks its argument and return types.
beartype_package("interview_coach")
