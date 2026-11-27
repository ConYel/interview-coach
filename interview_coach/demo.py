# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from interview_coach.fakes import fake_session
from interview_coach.web import create_app

app = create_app(lambda: fake_session([]))
