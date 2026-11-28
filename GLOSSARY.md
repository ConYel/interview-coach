# Interview Coach

A voice agent that rehearses a job interview for one pasted job posting, then reports how each answer did.

## Language

**Job posting**:
The English text of a job advert, pasted by the candidate. The only input of a session.
_Avoid_: job ad, offer, description

**Session**:
One sitting: one job posting, its questions, the candidate's answers and one report.
_Avoid_: mock interview, run, attempt

**Question**:
An interview question generated from the job posting. A session has a fixed number of them.
_Avoid_: prompt, item

**Follow-up**:
Exactly one extra spoken question asked after each answer, about that answer.
_Avoid_: probe, second question

**Answer**:
What the candidate says to one question or follow-up, as transcribed text.
_Avoid_: response, reply, turn

**Exchange round**:
One question or follow-up, the candidate's answer to it, and that answer's score.
_Avoid_: turn, pair, step

**Answered question**:
One question, its answer, its follow-up and the follow-up's answer, before scoring.
_Avoid_: exchange, turn

**End of answer**:
The moment an answer stops: a fixed silence limit, or the candidate pressing done, whichever comes first.
_Avoid_: turn end, endpoint

**Rubric**:
The fixed criteria every answer is marked on: relevance to the job posting, structure, concrete example, length.
_Avoid_: model answer, grading scheme

**Score**:
The marks one answer gets on the rubric.
_Avoid_: grade, rating

**Report**:
The page shown in the browser at the end of a session with every question, answer and score.
_Avoid_: summary, feedback

**Failed item**:
A question, follow-up or score whose LLM output remains malformed after one retry. The report shows its named error instead of an invented result. A failed question is not asked; a failed follow-up stays under its main question; a failed score stays with its answer.
_Avoid_: fallback, fake score

**Adapter failure**:
Speech to text, text to speech or the LLM gave no reply, timed out or returned an HTTP error. The session stops at once with no retry, and the page names the failed adapter. No report is shown, so no score is shown either.
_Avoid_: outage, crash, service error
